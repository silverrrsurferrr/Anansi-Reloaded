"""Live signals that drive reactive lighting: keystrokes, system audio,
screen colour, CPU load and lock-key state. Each source only runs while an
effect (or the UI) actually asks for it."""
import collections
import ctypes
import threading
import time
from ctypes import wintypes as W

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")

# ---------------------------------------------------------------- keyboard hook
SELF_TAG = 0x414E5253          # dwExtraInfo on every keystroke this app sends ("ANRS")
WH_KEYBOARD_LL, WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP = 13, 0x100, 0x104, 0x101, 0x105
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", W.DWORD), ("scanCode", W.DWORD), ("flags", W.DWORD),
                ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


user32.SetWindowsHookExW.restype = W.HHOOK
user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD)
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = (W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM)
user32.GetKeyState.restype = ctypes.c_short
user32.UnhookWindowsHookEx.argtypes = (W.HHOOK,)
user32.PostThreadMessageW.argtypes = (W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
kernel32.GetModuleHandleW.restype = W.HMODULE
CHATTER_SEEN_MS = 30           # with the filter off, a re-press this soon is counted as a possible bounce
NOT_CHATTER = {16, 17, 18, 20, 91, 92, 144, 145, 160, 161, 162, 163, 164, 165}   # modifiers and lock keys


class KeyHook:
    """Global low-level keyboard hook. Never blocks or alters keystrokes:
    it only notes them and passes them straight on."""

    def __init__(self):
        self.pressed = {}                 # key id -> press time
        self.counts = collections.Counter()
        self.events = collections.deque(maxlen=256)   # (seq, id, down)
        self.seq = 0
        self.press_times = collections.deque(maxlen=400)
        self.last_press = 0.0
        self.max_rollover = 0
        self._proc = HOOKPROC(self._cb)
        self.interceptor = None    # fn(kid, down) -> macro key name to swallow, or None
        self.gaming = None         # gaming mode: {"win", "alttab", "altf4"} while on
        self.chatter_ms = 0        # chatter filter: drop a press this soon after the same key's release
        self.chatter = collections.Counter()   # key -> bounces dropped (or, filter off, seen)
        self._down = set()         # real keys held right now, as the filter sees them
        self._up_t = {}            # key -> when it was last released
        self._dropped = set()      # bounces whose press was dropped, so their release is too
        self._blocked = set()      # keys whose press gaming mode swallowed
        self._passed = set()       # keys it could have blocked but Windows saw go down
        self._thread = None
        self.listeners = []

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def start(self):
        """Install the hook (no-op if it is already installed)."""
        if self.running:
            return
        self._tid = None
        self._thread = threading.Thread(target=self._run, daemon=True, name="keyhook")
        self._thread.start()

    def stop(self):
        """Remove the hook entirely, so keystrokes no longer pass through this process."""
        t = self._thread
        if t and t.is_alive() and getattr(self, "_tid", None):
            user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)     # WM_QUIT
            t.join(1)
        self._thread = None
        self.pressed.clear()
        self._blocked.clear()
        self._passed.clear()
        self._down.clear()
        self._dropped.clear()

    def _run(self):
        self._tid = kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            return
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(hook)

    def _cb(self, code, wp, lp):
        if code == 0:
            k = ctypes.cast(lp, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if k.dwExtraInfo == SELF_TAG:
                # Keystrokes this app typed (macro output): pass them on untouched,
                # never count them and never let them trigger another macro.
                return user32.CallNextHookEx(None, code, wp, lp)
            kid = f"{k.vkCode}:{1 if k.flags & 1 else 0}"
            down = wp in (WM_KEYDOWN, WM_SYSKEYDOWN)
            if self.bounce(k.vkCode, kid, down):
                return 1
            icpt = self.interceptor
            if icpt is not None:
                try:
                    name = icpt(kid, down)
                except Exception:
                    name = None
                if name:
                    # A macro key: swallow the keystroke and show it as the macro key itself.
                    self._note(name, down, time.time())
                    return 1
            if self.blocks(k.vkCode, bool(k.flags & 0x20), down):
                return 1
            now = time.time()
            if down and kid not in self.pressed:
                self.pressed[kid] = now
                self.counts[kid] += 1
                self.press_times.append(now)
                self.last_press = now
                self.max_rollover = max(self.max_rollover, len(self.pressed))
                self.seq += 1
                self.events.append((self.seq, kid, True))
                for fn in self.listeners:
                    try:
                        fn(kid)
                    except Exception:
                        pass
            elif not down and kid in self.pressed:
                del self.pressed[kid]
                self.seq += 1
                self.events.append((self.seq, kid, False))
        return user32.CallNextHookEx(None, code, wp, lp)

    def bounce(self, vk, kid, down):
        """Switch chatter: a worn switch can register one press as two, a few milliseconds
        apart. A press this soon after the same key's release is counted and, when the
        filter is on, dropped together with its release. Modifiers are left alone."""
        if vk in NOT_CHATTER:
            return False
        now = time.perf_counter()
        if down:
            if kid in self._dropped:
                return True                         # auto-repeat of a dropped bounce
            if kid in self._down:
                return False                        # auto-repeat of a real press
            gap = (now - self._up_t.get(kid, -1.0)) * 1000
            if gap < (self.chatter_ms or CHATTER_SEEN_MS):
                self.chatter[kid] += 1
                if self.chatter_ms:
                    self._dropped.add(kid)
                    return True
            self._down.add(kid)
            return False
        self._up_t[kid] = now
        if kid in self._dropped:
            self._dropped.discard(kid)
            return True
        self._down.discard(kid)
        return False

    def forget(self):
        """Drop what is thought to be down: releases can go unseen (lock screen, hook off)."""
        self._down.clear()
        self._dropped.clear()
        self.pressed.clear()
        self._blocked.clear()
        self._passed.clear()

    def blocks(self, vk, alt, down):
        """Gaming mode: swallow the Windows keys, Alt+Tab and Alt+F4. A release always
        matches its press, so switching the mode mid-press never leaves a key stuck."""
        if vk not in (9, 91, 92, 115):                  # Tab, Left Win, Right Win, F4
            return False
        if not down:
            if vk in self._passed:
                self._passed.discard(vk)
                self._blocked.discard(vk)
                return False
            if vk in self._blocked:
                self._blocked.discard(vk)
                return True
            return False
        g = self.gaming
        hit = bool(g) and ((vk in (91, 92) and g.get("win")) or
                           (alt and ((vk == 9 and g.get("alttab")) or (vk == 115 and g.get("altf4")))))
        if hit and vk not in self._passed:
            self._blocked.add(vk)
            return True
        if vk not in self._blocked:
            self._passed.add(vk)
            return False
        return True                                     # auto-repeat of a swallowed key

    def _note(self, kid, down, now):
        """Record a press or release for the live views without counting it as typing."""
        if down and kid not in self.pressed:
            self.pressed[kid] = now
            self.seq += 1
            self.events.append((self.seq, kid, True))
        elif not down and kid in self.pressed:
            del self.pressed[kid]
            self.seq += 1
            self.events.append((self.seq, kid, False))

    def wpm(self, window=6.0):
        now = time.time()
        n = sum(1 for t in self.press_times if now - t < window)
        return n / 5 * (60 / window)

    def since(self, seq):
        return [e for e in self.events if e[0] > seq]


def mic_users():
    """Names of the apps using the microphone right now, from the privacy log Windows keeps
    (the same record behind the orange mic dot). Reads the registry only; hears nothing."""
    import winreg
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    found = []
    for sub in ("", "\\NonPackaged"):
        try:
            root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + sub)
        except OSError:
            continue
        with root:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if name == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(root, name) as k:
                        start = winreg.QueryValueEx(k, "LastUsedTimeStart")[0]
                        stop = winreg.QueryValueEx(k, "LastUsedTimeStop")[0]
                except OSError:
                    continue
                if start and not stop:
                    app = name.replace("#", "\\").split("\\")[-1] if sub else name.split("_")[0].split(".")[-1]
                    app = app[:-4] if app.lower().endswith(".exe") else app
                    if app and app.lower() not in ("anansi-reloaded", "anansi reloaded", "python", "pythonw"):
                        found.append(app)
    return sorted(set(found))


def lock_states():
    return {"caps": bool(user32.GetKeyState(0x14) & 1), "num": bool(user32.GetKeyState(0x90) & 1),
            "scroll": bool(user32.GetKeyState(0x91) & 1)}


# ---------------------------------------------------------------- audio
class Audio:
    """System audio (what you hear) via WASAPI loopback. Produces a smoothed
    level, bass/mid/treble bands and a beat flag, all auto-gained to 0..1."""

    def __init__(self):
        self.level = self.bass = self.mid = self.treble = 0.0
        self.beat = 0.0           # 1.0 on a beat, decays
        self.bands = [0.0] * 16
        self.ok = None
        self.error = None
        self._want_until = 0
        self._thread = None
        self._peak = 1e-3
        self._bass_avg = 0.0

    def want(self):
        """Keep capturing for a few more seconds."""
        self._want_until = time.time() + 3
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True, name="audio")
            self._thread.start()

    def _run(self):
        try:
            import warnings
            import numpy as np
            import soundcard as sc
            warnings.filterwarnings("ignore")
            ctypes.windll.ole32.CoInitializeEx(None, 0)
            spk = sc.default_speaker()
            mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
            sr, n = 48000, 1024
            freqs = np.fft.rfftfreq(n, 1 / sr)
            win = np.hanning(n)
            edges = np.geomspace(30, 16000, 17)
            idx = [(np.searchsorted(freqs, edges[i]), max(np.searchsorted(freqs, edges[i + 1]), np.searchsorted(freqs, edges[i]) + 1)) for i in range(16)]
            with mic.recorder(samplerate=sr, channels=2, blocksize=n) as rec:
                self.ok, self.error = True, None
                while time.time() < self._want_until:
                    d = rec.record(numframes=n)
                    if d.size == 0:
                        continue
                    m = d.mean(axis=1)[:n]
                    if len(m) < n:
                        m = np.pad(m, (0, n - len(m)))
                    spec = np.abs(np.fft.rfft(m * win))
                    rms = float(np.sqrt(np.mean(m * m)))
                    self._peak = max(self._peak * 0.9985, rms, 1e-3)
                    g = 1 / self._peak
                    bands = [float(spec[a:b].mean()) for a, b in idx]
                    bmax = max(max(bands), 1e-6)
                    self._bmax = max(getattr(self, "_bmax", 1e-3) * 0.998, bmax)
                    self.bands = [min(1.0, v / self._bmax) ** 0.7 for v in bands]
                    lvl = min(1.0, rms * g)
                    self.level += (lvl - self.level) * (0.6 if lvl > self.level else 0.15)
                    bass = sum(self.bands[0:3]) / 3
                    mid = sum(self.bands[4:10]) / 6
                    tre = sum(self.bands[10:16]) / 6
                    self.bass += (bass - self.bass) * 0.5
                    self.mid += (mid - self.mid) * 0.4
                    self.treble += (tre - self.treble) * 0.4
                    if bass > self._bass_avg * 1.45 and bass > 0.35 and self.beat < 0.4:
                        self.beat = 1.0
                    self._bass_avg += (bass - self._bass_avg) * 0.05
                    self.beat *= 0.86
        except Exception as e:
            self.ok, self.error = False, f"{type(e).__name__}: {e}"
        self.level = self.bass = self.mid = self.treble = self.beat = 0.0


# ---------------------------------------------------------------- screen colour
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                ("biClrImportant", W.DWORD)]


for _f, _r, _a in (
    ("GetDC", W.HDC, (W.HWND,)), ("ReleaseDC", ctypes.c_int, (W.HWND, W.HDC)),
):
    getattr(user32, _f).restype = _r
    getattr(user32, _f).argtypes = _a
gdi32.CreateCompatibleDC.restype = W.HDC
gdi32.CreateCompatibleDC.argtypes = (W.HDC,)
gdi32.CreateCompatibleBitmap.restype = W.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = (W.HDC, ctypes.c_int, ctypes.c_int)
gdi32.SelectObject.restype = W.HGDIOBJ
gdi32.SelectObject.argtypes = (W.HDC, W.HGDIOBJ)
gdi32.StretchBlt.argtypes = (W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.DWORD)
gdi32.SetStretchBltMode.argtypes = (W.HDC, ctypes.c_int)
gdi32.GetDIBits.argtypes = (W.HDC, W.HBITMAP, W.UINT, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT)
gdi32.DeleteObject.argtypes = (W.HGDIOBJ,)
gdi32.DeleteDC.argtypes = (W.HDC,)


class Screen:
    """Average colour of the primary monitor, sampled through a 32x18 GDI
    downscale (a few hundred microseconds, no full-resolution copy)."""
    W, H = 32, 18

    def __init__(self):
        self.rgb = (0, 0, 0)
        self._t = 0

    def sample(self, saturate_bias=True):
        if time.time() - self._t < 0.045:
            return self.rgb
        self._t = time.time()
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        src = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(src)
        bmp = gdi32.CreateCompatibleBitmap(src, self.W, self.H)
        old = gdi32.SelectObject(dc, bmp)
        gdi32.SetStretchBltMode(dc, 4)       # HALFTONE: proper area averaging
        gdi32.StretchBlt(dc, 0, 0, self.W, self.H, src, 0, 0, sw, sh, 0x00CC0020)
        bi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=self.W, biHeight=-self.H,
                              biPlanes=1, biBitCount=32, biCompression=0)
        buf = (ctypes.c_ubyte * (self.W * self.H * 4))()
        gdi32.GetDIBits(dc, bmp, 0, self.H, buf, ctypes.byref(bi), 0)
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(dc)
        user32.ReleaseDC(None, src)
        tr = tg = tb = tw = 0.0
        for i in range(0, len(buf), 4):
            b, g, r = buf[i], buf[i + 1], buf[i + 2]
            mx, mn = max(r, g, b), min(r, g, b)
            w = 1 + ((mx - mn) / 255) * 6 if saturate_bias else 1      # vivid pixels count more
            tr += r * w; tg += g * w; tb += b * w; tw += w
        self.rgb = (tr / tw, tg / tw, tb / tw)
        return self.rgb


# ---------------------------------------------------------------- cpu load
class FILETIME(ctypes.Structure):
    _fields_ = [("lo", W.DWORD), ("hi", W.DWORD)]


class Cpu:
    def __init__(self):
        self.load = 0.0
        self._prev = None
        self._t = 0

    def sample(self):
        if time.time() - self._t < 0.5:
            return self.load
        self._t = time.time()
        i, k, u = FILETIME(), FILETIME(), FILETIME()
        kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        v = [(x.hi << 32) | x.lo for x in (i, k, u)]
        if self._prev:
            di, dk, du = (a - b for a, b in zip(v, self._prev))
            tot = dk + du
            if tot > 0:
                target = max(0.0, min(1.0, (tot - di) / tot))
                self.load += (target - self.load) * 0.5
        self._prev = v
        return self.load


# ---------------------------------------------------------------- session state
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]


def idle_seconds():
    li = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    user32.GetLastInputInfo(ctypes.byref(li))
    return (kernel32.GetTickCount() - li.dwTime) / 1000.0


def workstation_locked():
    hdesk = user32.OpenInputDesktop(0, False, 0x0100)   # DESKTOP_SWITCHDESKTOP
    if not hdesk:
        return True
    ok = user32.SwitchDesktop(hdesk)
    user32.CloseDesktop(hdesk)
    return not ok


def foreground_exe():
    hwnd = user32.GetForegroundWindow()
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(520)
        n = W.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(h)
    return None
