"""Background service: owns the keyboard, runs the lighting engine, shows the
tray icon and serves the control window over a named pipe.

Built to cost next to nothing while it sits in the tray:
  * no web engine: the control window is a separate process that only exists
    while it is open (closing it frees all of its memory);
  * event driven: one native thread sleeps in GetMessage (tray, hotkeys via
    RegisterHotKey, PC lock via session notifications, app switching via a
    foreground WinEvent); the engine sleeps on an event while nothing animates;
  * the global keyboard hook is only installed while something needs it
    (reactive effects, keypress indicators, or the open window);
  * Windows efficiency mode (EcoQoS) for the process; the engine thread opts out
    only while an effect is actually animating;
  * memory is handed back to Windows after start-up and after the window closes.
"""
import collections
import copy
import ctypes
import getpass
import json
import os
import re
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes as W

import anansi as A
import engine as E
import macros as MC
import osd as OSD
import sources as S
import synapse as SY
import updater as UP

APP_NAME = "Anansi Reloaded"
VERSION = "1.5.0"
REPO = "silverrrsurferrr/Anansi-Reloaded"
JUST_UPDATED = False      # set by app.py when this start follows a self-update
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "AnansiReloaded")
OLD_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "AnansiControl")
DATA_FILE = os.path.join(DATA_DIR, "settings.json")
PIPE = "\\\\.\\pipe\\AnansiReloaded-" + "".join(c for c in getpass.getuser() if c.isalnum())
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULT_SETTINGS = {"close_to_tray": True, "start_with_windows": False, "gamma": True, "fps": 60,
                    "off_when_locked": True, "idle_minutes": 0, "hotkeys": True,
                    "heatmap_background": False, "flash_warning_ok": False,
                    "notify_flash": False, "notify_color": "#ffffff", "notify_apps": {}, "notify_skip_fullscreen": True,
                    "night_shift": False, "night_start": 22, "night_end": 7, "night_dim": 35, "night_warm": 70,
                    "macro_keys": {}, "macros_enabled": True, "auto_update": True,
                    "osd": True, "osd_pos": "bottom", "chatter_ms": 0,
                    "onair": False, "onair_color": "#ff1a1a", "onair_style": "pulse", "onair_popup": True,
                    "counters": {}}

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)
WM_NULL, WM_TIMER, WM_HOTKEY, WM_COMMAND = 0x0000, 0x0113, 0x0312, 0x0111
WM_LBUTTONUP, WM_RBUTTONUP, WM_WTSSESSION_CHANGE = 0x0202, 0x0205, 0x02B1
WM_APP = 0x8000
WM_TRAY, WM_CALL = WM_APP + 1, WM_APP + 2
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
MF_STRING, MF_POPUP, MF_SEPARATOR, MF_GRAYED, MF_CHECKED = 0x0, 0x10, 0x800, 0x1, 0x8
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
EVENT_SYSTEM_FOREGROUND = 0x0003
TIMER_TRIM, TIMER_IDLE, TIMER_SAVE, TIMER_AIR = 1, 2, 3, 4
HK_PREV, HK_NEXT, HK_LIGHTS, HK_GAMING, HK_RECORD = 1, 2, 3, 4, 5
CMD_OPEN, CMD_QUIT, CMD_LIGHTS, CMD_MACROS, CMD_STOPMAC, CMD_GAMING, CMD_RECORD, CMD_PROFILE = 1, 2, 3, 4, 5, 6, 7, 100
GAMING_DEFAULT = {"on": False, "win": True, "alttab": False, "altf4": False}


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE),
                ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR), ("hIconSm", W.HICON)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
                ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
                ("uVersion", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", W.HICON)]


class POWER_THROTTLING(ctypes.Structure):
    _fields_ = [("Version", W.ULONG), ("ControlMask", W.ULONG), ("StateMask", W.ULONG)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", W.LONG), ("dwFlags", W.DWORD),
                ("szExeFile", W.WCHAR * 260)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, args


_sig(user32.DefWindowProcW, LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
_sig(user32.RegisterClassExW, W.ATOM, ctypes.POINTER(WNDCLASSEXW))
_sig(user32.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.SetTimer, ctypes.c_size_t, W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID)
_sig(user32.KillTimer, W.BOOL, W.HWND, ctypes.c_size_t)
_sig(user32.RegisterHotKey, W.BOOL, W.HWND, ctypes.c_int, W.UINT, W.UINT)
_sig(user32.UnregisterHotKey, W.BOOL, W.HWND, ctypes.c_int)
_sig(user32.CreatePopupMenu, W.HMENU)
_sig(user32.AppendMenuW, W.BOOL, W.HMENU, W.UINT, ctypes.c_size_t, W.LPCWSTR)
_sig(user32.SetMenuDefaultItem, W.BOOL, W.HMENU, W.UINT, W.UINT)
_sig(user32.TrackPopupMenu, W.BOOL, W.HMENU, W.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.LPVOID)
_sig(user32.DestroyMenu, W.BOOL, W.HMENU)
_sig(user32.LoadImageW, W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT)
_sig(user32.SetWinEventHook, W.HANDLE, W.DWORD, W.DWORD, W.HMODULE, WINEVENTPROC, W.DWORD, W.DWORD, W.DWORD)
_sig(user32.UnhookWinEvent, W.BOOL, W.HANDLE)
_sig(user32.FindWindowW, W.HWND, W.LPCWSTR, W.LPCWSTR)
_sig(user32.ShowWindow, W.BOOL, W.HWND, ctypes.c_int)
_sig(user32.SetForegroundWindow, W.BOOL, W.HWND)
_sig(user32.DestroyWindow, W.BOOL, W.HWND)
_sig(user32.GetWindowThreadProcessId, W.DWORD, W.HWND, ctypes.POINTER(W.DWORD))
_sig(shell32.Shell_NotifyIconW, W.BOOL, W.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
_sig(kernel32.GetModuleHandleW, W.HMODULE, W.LPCWSTR)
_sig(kernel32.OpenProcess, W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
_sig(kernel32.CloseHandle, W.BOOL, W.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD))
_sig(kernel32.CreateMutexW, W.HANDLE, W.LPVOID, W.BOOL, W.LPCWSTR)
_sig(kernel32.CreateToolhelp32Snapshot, W.HANDLE, W.DWORD, W.DWORD)
_sig(kernel32.Process32FirstW, W.BOOL, W.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
_sig(kernel32.Process32NextW, W.BOOL, W.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
_sig(psapi.EmptyWorkingSet, W.BOOL, W.HANDLE)
_sig(wtsapi32.WTSRegisterSessionNotification, W.BOOL, W.HWND, W.DWORD)
_sig(user32.RegisterShellHookWindow, W.BOOL, W.HWND)
_sig(user32.DeregisterShellHookWindow, W.BOOL, W.HWND)
_sig(user32.GetForegroundWindow, W.HWND)
_sig(user32.GetWindowRect, W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
_sig(user32.GetSystemMetrics, ctypes.c_int, ctypes.c_int)
HINST = kernel32.GetModuleHandleW(None)
SELF_EXE = os.path.basename(sys.executable).lower()      # this app's own process name, whatever the exe is called
# Process names that are this app (under any of its names, or run from source): never
# flash for them, switch profiles for them or offer them as apps.
OWN_EXES = frozenset({SELF_EXE, "anansi reloaded.exe", "anansi-reloaded.exe", "anansi control center.exe",
                      "python.exe", "pythonw.exe"})
HSHELL_FLASH = 0x8006


def trim_memory():
    try:
        psapi.EmptyWorkingSet(kernel32.GetCurrentProcess())
    except Exception:
        pass


def efficiency_mode():
    try:
        st = POWER_THROTTLING(1, 1, 1)
        kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass


def process_running(exe):
    """Toolhelp snapshot: a few hundred microseconds, no child process."""
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == W.HANDLE(-1).value:
        return False
    try:
        pe = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
        exe = exe.lower()
        while ok:
            if pe.szExeFile.lower() == exe:
                return True
            ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        kernel32.CloseHandle(snap)
    return False


def exe_of(hwnd):
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = W.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(h)
    return None


# ---------------------------------------------------------------- settings store
def fmt_secs(n):
    n = int(n)
    return f"{n // 60} min {n % 60} s" if n >= 60 and n % 60 else f"{n // 60} min" if n >= 60 else f"{n} s"


def default_profile(name="Default", effect="spectrum"):
    return {"name": name, "effect": effect, "params": {}, "brightness": 100,
            "indicators": {"macro": "caps", "game": "off"}, "apps": [], "gaming": dict(GAMING_DEFAULT)}


STARTER_PROFILES = {
    "Default": default_profile("Default", "spectrum"),
    "Gaming": {**default_profile("Gaming", "reactive"), "indicators": {"macro": "keys", "game": "on"},
               "params": {"reactive": {"base": "#001a05", "flash": "#44d62c", "decay": 420, "mode": "fixed"}}},
    "Music": {**default_profile("Music", "audio"), "indicators": {"macro": "beat", "game": "off"}},
    "Movie": {**default_profile("Movie", "ambient"), "brightness": 70},
}


def imported_profile(name, p):
    """A profile from an exported file, keeping only what is valid."""
    q = default_profile(name)
    if p.get("effect") in E.EFFECTS:
        q["effect"] = p["effect"]
    elif "effect" in p:
        q["effect"] = "static"
    if isinstance(p.get("params"), dict):
        q["params"] = {k: E.clean_params(k, v) for k, v in p["params"].items() if k in E.EFFECTS and isinstance(v, dict)}
    if "brightness" in p:
        q["brightness"] = max(0.0, min(100.0, float(p["brightness"])))
    if isinstance(p.get("gaming"), dict):
        q["gaming"] = {k: bool(p["gaming"].get(k, v)) for k, v in GAMING_DEFAULT.items()}
    if isinstance(p.get("indicators"), dict):
        q["indicators"].update({k: str(v) for k, v in p["indicators"].items() if k in q["indicators"]})
    for field in ("macros", "macros2"):
        acts = {k: MC.clean_action(v) for k, v in (p.get(field) or {}).items() if k in MC.MACRO_KEYS}
        q[field] = {k: v for k, v in acts.items() if v}
    if p.get("layer_key") in MC.MACRO_KEYS:
        q["layer_key"] = p["layer_key"]
    q["apps"] = sorted({str(a).lower() for a in (p.get("apps") or []) if a})[:40]
    return q


def launch_targets(p):
    """The programs a profile's macros would start, as they would be imported."""
    q = imported_profile("check", p)
    return [a["target"] for f in ("macros", "macros2") for a in q[f].values() if a["type"] == "launch"]


def migrate_old_install():
    """Carry settings over from the app's earlier name, and replace its startup entry."""
    old = os.path.join(OLD_DATA_DIR, "settings.json")
    if not os.path.exists(DATA_FILE) and os.path.exists(old):
        try:
            import shutil
            os.makedirs(DATA_DIR, exist_ok=True)
            shutil.copy2(old, DATA_FILE)
        except OSError:
            pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "Anansi Control Center")
            return True                   # it was set: re-create it under the new name
    except OSError:
        return False


class Store:
    """The settings. Every change to self.data is made holding self.lock: pipe calls,
    the native thread and the timers all take it (see Service._serve and _wndproc).
    The keyboard hook thread never does, so it can't be held up by a slow call."""

    def __init__(self):
        self.lock = threading.RLock()
        self._io = threading.Lock()        # one writer of the file at a time
        self._gen = self._written = 0      # so an older snapshot never overwrites a newer one
        self.recovered = None              # set when a damaged settings file was found
        self.data = self._load()

    def _load(self):
        """The settings file, or the backup of the last good one, or the defaults. A file
        that can't be read is moved aside, never overwritten."""
        d = self._read(DATA_FILE)
        if d:
            return d
        kept = None
        if os.path.exists(DATA_FILE):
            kept = f"{DATA_FILE}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
            try:
                os.replace(DATA_FILE, kept)
            except OSError:
                kept = None
        d = self._read(DATA_FILE + ".bak")
        if kept:
            source = "your last backup" if d else "the default settings"
            self.recovered = (f"The settings file was damaged, so {source} was loaded. "
                              f"The damaged file was kept as {os.path.basename(kept)}.")
        return d or {"active": "Default", "profiles": copy.deepcopy(STARTER_PROFILES), "auto_switch": False,
                     "default_profile": "Default", "settings": dict(DEFAULT_SETTINGS), "heat": {}}

    def _read(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("profiles"):
                for n, p in d["profiles"].items():
                    base = default_profile(n)
                    base.update(p)
                    if base["effect"] not in E.EFFECTS:
                        base["effect"] = "static"
                    if not isinstance(base.get("params"), dict):
                        base["params"] = {}
                    base["params"] = {k: E.clean_params(k, v) for k, v in base["params"].items() if k in E.EFFECTS}
                    d["profiles"][n] = base
                d["settings"] = {**DEFAULT_SETTINGS, **{k: v for k, v in d.get("settings", {}).items() if k in DEFAULT_SETTINGS}}
                d.setdefault("heat", {})
                d.setdefault("auto_switch", False)
                d.setdefault("default_profile", next(iter(d["profiles"])))
                if d.get("active") not in d["profiles"]:
                    d["active"] = next(iter(d["profiles"]))
                return d
        except (OSError, ValueError, TypeError, AttributeError, KeyError, StopIteration):
            pass
        return None

    def save(self):
        """Snapshot the settings under the lock, then write them outside it."""
        with self.lock:
            for attempt in range(5):
                try:
                    text = json.dumps(self.data, indent=1)
                    break
                except RuntimeError:       # changed mid-dump by a thread outside the lock
                    if attempt == 4:
                        raise
                    time.sleep(0.005)
            self._gen += 1
            gen = self._gen
        with self._io:
            if gen < self._written:
                return                     # a newer snapshot is already on disk
            os.makedirs(DATA_DIR, exist_ok=True)
            tmp = DATA_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            if os.path.exists(DATA_FILE):
                os.replace(DATA_FILE, DATA_FILE + ".bak")
            os.replace(tmp, DATA_FILE)
            self._written = gen

    @property
    def profile(self):
        return self.data["profiles"][self.data["active"]]


# ---------------------------------------------------------------- the service
class Service:
    def __init__(self):
        had_startup = migrate_old_install()
        self.store = Store()
        if getattr(sys, "frozen", False) and (had_startup or self.store.data["settings"].get("start_with_windows")):
            try:
                self._set_startup(True)          # keep the startup entry pointing at this exe
            except OSError:
                pass
        self.dev = A.Anansi()
        self.keys = S.KeyHook()
        self.macros = MC.Macros(self._macro_app_action)
        self.keys.interceptor = self.macros.intercept
        self.macros.note = self.keys._note          # thumb-key taps light up in the live views
        self.osd = OSD.Osd()
        self.timers = {}                            # running timer keys: name -> {end, label, ...}
        self._timer_thread = None
        self._air = False
        self.macros.on_layer = self._on_layer
        self.macros.on_timer = self._timer_pressed
        self.macros.on_rec = self._on_rec
        self.macros.on_recorded = lambda n, a, l2: self.call(self._apply_recorded, n, a, l2)
        self.macros.on_counter = lambda: self._save_soon()
        self.keys.counts.update(self.store.data.get("heat", {}))
        self.engine = E.Engine(self.dev, self.keys)
        self.engine.on_bootloader = lambda: self.notify(
            "Your Anansi is in firmware-update mode and can't type. Open Anansi Reloaded for the one-step fix.",
            "Keyboard needs a firmware repair")
        self.ui = None
        self.ui_open = False
        self.hwnd = None
        self.lights_off = False
        self.locked = False
        self.toast = None
        self._syn = (0, False)
        self._nid = None
        self._tip = None
        self._calls = collections.deque()
        self._proc = WNDPROC(self._wndproc)
        self._winproc = WINEVENTPROC(self._on_foreground)
        self._winevent = None
        self._hotkeys = False
        self._heat_dirty = False
        self._shellmsg = user32.RegisterWindowMessageW("SHELLHOOK")
        self._shellhook = False
        self._flashed = {}
        self._save_t = None
        self.keys.listeners.append(lambda kid: setattr(self, "_heat_dirty", True))
        self._apply_profile()

    # -------------------------------------------------- plumbing
    def call(self, fn, *args):
        """Run fn on the native thread."""
        self._calls.append((fn, args))
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CALL, 0, 0)

    def _save(self):
        self.store.save()

    def _save_soon(self):
        if self._save_t:
            self._save_t.cancel()
        self._save_t = threading.Timer(0.8, self._save)
        self._save_t.daemon = True
        self._save_t.start()

    def _apply_profile(self):
        p = self.store.profile
        s = self.store.data["settings"]
        eid = p["effect"]
        self.engine.configure(effect=eid, params=p["params"].get(eid, {}), brightness=p["brightness"],
                              indicators=p["indicators"], gamma=s["gamma"], fps=s["fps"])
        self._sync_night()
        self._sync_macros()
        self._sync_gaming()
        self._sync_hook()
        self._update_tip()

    def _sync_night(self):
        s = self.store.data["settings"]
        self.engine.night = {"start": float(s["night_start"]), "end": float(s["night_end"]),
                             "dim": float(s["night_dim"]), "warm": float(s["night_warm"])} if s.get("night_shift") else None
        self.engine.wake()

    def _sync_hook(self):
        """Only keep the global keyboard hook while something actually uses keystrokes."""
        need = (self.engine.needs_keys() or self.ui_open or self.store.data["settings"].get("heatmap_background")
                or self.macros.active() or self.keys.gaming or self.store.data["settings"].get("chatter_ms"))
        if need and not self.keys.running:
            self.keys.start()
        elif not need and self.keys.running:
            self.keys.stop()
            self.macros.reset()             # no more releases will be seen
            self.keys.forget()
            self._save_heat()

    # ------------------------------------------------------------ gaming mode
    def _sync_gaming(self):
        g = self.store.profile.get("gaming") or GAMING_DEFAULT
        self.keys.gaming = dict(g) if g.get("on") else None
        self.engine.gaming = bool(g.get("on"))
        self.engine.wake()

    def rpc_set_gaming(self, key, value):
        if key not in GAMING_DEFAULT:
            return False
        g = {**GAMING_DEFAULT, **(self.store.profile.get("gaming") or {}), key: bool(value)}
        self.store.profile["gaming"] = g
        self._sync_gaming()
        self.call(self._sync_hook)
        self._save_soon()
        return g

    def toggle_gaming(self):
        on = not (self.store.profile.get("gaming") or GAMING_DEFAULT)["on"]
        self.rpc_set_gaming("on", on)
        self._toast("Gaming mode on" if on else "Gaming mode off")

    # ------------------------------------------------------------ macro keys
    def _sync_macros(self):
        s = self.store.data["settings"]
        active = self.store.data["active"]
        if getattr(self, "_macro_profile", active) != active:
            self.macros.stop()              # however the profile changed
        self._macro_profile = active
        p = self.store.profile
        self.macros.counters = s.setdefault("counters", {})
        self.macros.configure(s.get("macro_keys", {}), p.get("macros", {}), s.get("macros_enabled", True),
                              p.get("macros2", {}), p.get("layer_key"))

    def _macro_app_action(self, kind, what):
        """Profile and lighting actions bound to a macro key. Called on the macro thread,
        which holds the macro lock: hand over to the native thread, which takes the
        settings lock, rather than take it here (the two locks must never be taken in
        the opposite order to the pipe calls)."""
        self.call(self._app_action, kind, what)

    def _app_action(self, kind, what):
        if kind == "profile":
            names = list(self.store.data["profiles"])
            if what in ("next", "prev"):
                i = names.index(self.store.data["active"])
                what = names[(i + (1 if what == "next" else -1)) % len(names)]
            if what in names:
                self.select_profile(what)
                self._toast(f"Profile: {what}")
        elif what == "toggle":
            self.lights_off = not self.lights_off
            self.call(self._set_pause)
            self._toast("Lights off" if self.lights_off else "Lights on")
        elif what in ("next_effect", "prev_effect"):
            ids = [k for k in E.EFFECTS if k != "off" and not k.startswith("hw_")]
            cur = self.store.profile["effect"]
            i = ids.index(cur) if cur in ids else -1
            nxt = ids[(i + (1 if what == "next_effect" else -1)) % len(ids)]
            self.rpc_set_effect(nxt)
            self._toast(E.EFFECTS[nxt]["name"])
        elif what in ("bright_up", "bright_down"):
            b = max(0.0, min(100.0, float(self.store.profile["brightness"]) + (10 if what == "bright_up" else -10)))
            self.rpc_set_brightness(b)
            self._toast(f"Brightness {round(b)}%")

    # ------------------------------------------------------------ popups and extras
    def _accent(self):
        c = tuple(int(v) for v in self.engine.raw)
        return c if max(c) > 90 else (68, 214, 44)

    def _osd(self, text, sub="", secs=1.6, accent=None, hold=False):
        """The on-screen popup, unless the window is open (it shows its own messages)."""
        if not self.ui_open and self.store.data["settings"].get("osd", True):
            self.osd.show(text, sub, secs, accent or self._accent(), hold)
            return True
        return False

    def _on_layer(self, on):
        if on:
            self._osd("Layer 2", "Second set of macro keys", hold=True, accent=(120, 140, 255))
        else:
            self.osd.hide()

    def _timer_pressed(self, name, act):
        now = time.time()
        if name in self.timers and act.get("again") == "cancel":
            del self.timers[name]
            self._osd("Timer cancelled", (act.get("label") or name), 1.4, (200, 200, 200))
        else:
            self.timers[name] = {"end": now + act["seconds"], "label": (act.get("label") or name),
                                 "popup": act.get("popup", True), "sound": act.get("sound", False)}
            if act.get("popup", True):
                self._osd((act.get("label") or name), f"Timer started · {fmt_secs(act['seconds'])}", 1.6)
        self._timers_sync()
        if not (self._timer_thread and self._timer_thread.is_alive()) and self.timers:
            self._timer_thread = threading.Thread(target=self._timer_loop, daemon=True, name="timers")
            self._timer_thread.start()

    def _timers_sync(self):
        end = max((t["end"] for t in self.timers.values()), default=0)
        self.engine.timer_led = time.perf_counter() + (end - time.time()) if self.timers else None
        self.engine.wake()

    def _timer_loop(self):
        while self.timers:
            time.sleep(0.25)
            now = time.time()
            for name, t in list(self.timers.items()):
                left = t["end"] - now
                if left <= 0:
                    self.timers.pop(name, None)
                    self._timers_sync()
                    self._osd(f"{t['label']} ready", "Timer finished", 2.5, (68, 214, 44))
                    if not self.engine.paused_reason:
                        self.engine.flash((68, 214, 44), 1.8, "pulse")
                    if t["sound"]:
                        try:
                            user32.MessageBeep(0x40)
                        except Exception:
                            pass
                elif t["popup"] and left <= 3.05 and int(left * 4) % 4 == 0:
                    self._osd(t["label"], f"{max(1, round(left))} s", 1.1)

    def _poll_air(self):
        """The on-air light: the keyboard turns a colour while any app is using the microphone."""
        s = self.store.data["settings"]
        try:
            users = S.mic_users() if s.get("onair") else []
        except Exception:
            users = []
        if bool(users) != self._air:
            self._air = bool(users)
            col = E.hex2rgb(s.get("onair_color") or "#ff1a1a")
            self.engine.onair = (col, s.get("onair_style", "pulse")) if users else None
            self.engine.wake()
            if users and s.get("onair_popup", True):
                self._osd("You're on air", ", ".join(users[:3]), 2.6, col)
            elif not users and s.get("onair_popup", True):
                self._osd("Microphone off", "", 1.2, (150, 158, 172))

    def _on_rec(self, ev, data):
        """Progress of an on-the-fly recording (runs on the keyboard hook thread)."""
        if ev == "start":
            self._osd("Recording macro", "Type the keys · Ctrl+Alt+Insert to finish · Esc cancels",
                      hold=True, accent=(255, 70, 70))
        elif ev == "stop":
            self._osd(f"Recorded {data} key press{'es' if data != 1 else ''}",
                      "Now press the M or T key to save it there · Esc cancels", 20, hold=True, accent=(255, 190, 60))
        elif ev == "saved":
            self._osd(f"Saved to {data}", "Recorded macro, ready to use", 2.2, (68, 214, 44))
        elif ev == "empty":
            self._osd("Nothing was recorded", "", 1.6, (200, 200, 200))
        else:
            self.osd.hide()
            if ev in ("cancel", "timeout"):
                self._osd("Recording discarded", "", 1.4, (200, 200, 200))
        self.call(self._sync_hook)

    def _apply_recorded(self, name, act, layer2):
        key = "macros2" if layer2 else "macros"
        self.store.profile.setdefault(key, {})[name] = act
        self._sync_macros()
        self._save_soon()
        self.toast = {"t": time.time(), "text": f"Recorded macro saved to {name}"}

    def toggle_record(self, armed=True):
        s = self.store.data["settings"]
        m = self.macros
        if m._rec is not None:
            m.rec_stop(trim=not armed)
        elif not s.get("macro_keys"):
            self._osd("Set up an M or T key first", "Macro Keys page: press the key once to teach it", 3, (255, 190, 60))
        elif not s.get("macros_enabled", True):
            self._osd("Macro keys are switched off", "", 2.5, (255, 190, 60))
        else:
            m.rec_start(armed=armed)
        self.call(self._sync_hook)

    def rpc_test_osd(self):
        self.osd.enabled = True
        self.osd.show("Anansi Reloaded", "This is how popups look", 2.2, self._accent())
        return True

    def rpc_record_toggle(self):
        self.call(self.toggle_record, True)
        return True

    def rpc_chatter(self):
        return {"counts": dict(self.keys.chatter), "ms": self.keys.chatter_ms}

    def rpc_reset_chatter(self):
        self.keys.chatter.clear()
        return True

    def _check_learned(self):
        """Store a macro key the hook just learned."""
        ev = self.macros.learned_event
        if ev and ev is not getattr(self, "_learned_seen", None):
            self._learned_seen = ev
            mk = self.store.data["settings"].setdefault("macro_keys", {})
            for n in [n for n, c in mk.items() if c == ev[1] or n == ev[0]]:
                del mk[n]
            mk[ev[0]] = ev[1]
            self._save_soon()
            self.call(self._sync_macros)
            self.call(self._sync_hook)

    def rpc_macro_state(self):
        self._check_learned()
        m = self.macros
        return {"keys": list(MC.MACRO_KEYS), "learned": self.store.data["settings"].get("macro_keys", {}),
                "binds": self.store.profile.get("macros", {}), "binds2": self.store.profile.get("macros2", {}),
                "layer_key": self.store.profile.get("layer_key"), "enabled": m.enabled,
                "profile": self.store.data["active"], "profiles": list(self.store.data["profiles"])}

    def rpc_learn_macro_key(self, name):
        if name not in MC.MACRO_KEYS:
            return False
        self.macros.learn(name)
        self.call(self._sync_hook)
        return True

    def rpc_cancel_learn(self):
        self.macros.learning = None
        self.call(self._sync_hook)
        return True

    def rpc_forget_macro_key(self, name):
        self.store.data["settings"].get("macro_keys", {}).pop(name, None)
        self._sync_macros()
        self.call(self._sync_hook)
        self._save_soon()
        return True

    def rpc_set_layer_key(self, name):
        if name and name not in MC.MACRO_KEYS:
            return False
        if name:
            self.store.profile["layer_key"] = name
        else:
            self.store.profile.pop("layer_key", None)
        self._sync_macros()
        self.call(self._sync_hook)
        self._save_soon()
        return True

    def rpc_set_macro(self, name, action, layer=1):
        if name not in MC.MACRO_KEYS:
            return False
        act = MC.clean_action(action)
        binds = self.store.profile.setdefault("macros2" if int(layer) == 2 else "macros", {})
        if act:
            binds[name] = act
        else:
            binds.pop(name, None)
        self._sync_macros()
        self.call(self._sync_hook)
        self._save_soon()
        return act

    def rpc_test_macro(self, name):
        self.macros.test(name)
        return True

    def rpc_stop_macros(self):
        self.macros.stop()
        return True

    def _save_heat(self):
        if self._heat_dirty:
            self._heat_dirty = False
            with self.store.lock:
                self.store.data["heat"] = dict(self.keys.counts)
            self._save()

    def _set_pause(self):
        s = self.store.data["settings"]
        reason = None
        if self.lights_off:
            reason = "Lights switched off (Ctrl+Alt+End)"
        elif self.locked and s.get("off_when_locked"):
            reason = "PC locked"
        elif s.get("idle_minutes") and S.idle_seconds() > s["idle_minutes"] * 60:
            reason = f"Idle for {s['idle_minutes']} min"
        if reason != self.engine.paused_reason:
            self.engine.paused_reason = reason
            self.engine.wake()
            self._update_tip()

    # -------------------------------------------------- native window
    def run(self, open_ui):
        try:
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        efficiency_mode()
        wc = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self._proc,
                         hInstance=HINST, lpszClassName="AnansiReloaded.Service")
        user32.RegisterClassExW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0x80, "AnansiReloaded.Service", "Anansi Reloaded Service",
                                           0x80000000, 0, 0, 0, 0, None, None, HINST, None)
        wtsapi32.WTSRegisterSessionNotification(self.hwnd, 0)
        self._tray_add()
        self._sync()
        threading.Thread(target=self._pipe_loop, daemon=True, name="pipe").start()
        self.upd = UP.Updater(REPO, "Anansi-Reloaded.exe", VERSION)
        UP.auto_loop(self.upd,
                     wanted=lambda: self.store.data["settings"].get("auto_update", True),
                     can_install_now=lambda: not self.ui_open and not self.macros.running() and not self.macros.learning,
                     do_install=lambda: self._install_update(False),
                     on_available=lambda v: self.notify(f"Version {v} is ready. Open Settings → Updates to install it."))
        if self.store.recovered:
            self.notify(self.store.recovered, "Settings recovered")
        if JUST_UPDATED:
            self.notify(f"Updated to version {VERSION}. Your profiles and settings are kept.")
        if open_ui:
            self.open_ui()
        user32.SetTimer(self.hwnd, TIMER_TRIM, 6000, None)
        user32.SetTimer(self.hwnd, TIMER_SAVE, 300000, None)
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _run_calls(self):
        """Run everything queued by call(). Each call runs on its own, so one that fails
        neither hides its error nor strands the calls queued behind it."""
        while self._calls:
            fn, args = self._calls.popleft()
            try:
                with self.store.lock:
                    fn(*args)
            except Exception as e:
                self._internal_error(getattr(fn, "__name__", "call"), e)

    def _internal_error(self, where, e):
        """Note a failure in the device log (Device & Onboard page) instead of hiding it."""
        try:
            self.dev._note(f"Internal error in {where}: {type(e).__name__}: {e}")
        except Exception:
            pass

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_CALL:
            self._run_calls()
            return 0
        if msg == WM_TRAY:
            try:
                if lp == WM_LBUTTONUP:
                    self.open_ui()
                elif lp == WM_RBUTTONUP:
                    self._menu()            # takes the lock itself, once a choice is made
            except Exception as e:
                self._internal_error("tray", e)
            return 0
        try:
            with self.store.lock:
                if self._handle(msg, wp, lp):
                    return 0
        except Exception as e:
            self._internal_error(f"message {msg:#x}", e)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _handle(self, msg, wp, lp):
        """The service's own window messages (holding the settings lock).
        True if handled; anything else goes on to DefWindowProc."""
        if msg == WM_HOTKEY:
            self._hotkey(wp)
            return True
        if msg == WM_WTSSESSION_CHANGE:
            if wp in (7, 8):            # WTS_SESSION_LOCK / UNLOCK
                self.locked = wp == 7
                self._session_changed()
            return True
        if msg == WM_TIMER:
            if wp == TIMER_TRIM:
                user32.KillTimer(self.hwnd, TIMER_TRIM)
                trim_memory()
            elif wp == TIMER_IDLE:
                self._set_pause()
            elif wp == TIMER_SAVE:
                self._save_heat()
            elif wp == TIMER_AIR:
                self._poll_air()
            return True
        if msg == self._shellmsg and wp == HSHELL_FLASH:
            self._on_flash(lp)
            return True
        if msg == self._taskbar_msg():
            self._tray_add()            # Explorer restarted: add the tray icon again
        return False

    def _session_changed(self):
        # Releases made on the lock screen are never seen: let everything go.
        self.macros.reset(self.locked)
        self.keys.forget()
        self._set_pause()

    def _taskbar_msg(self):
        if not hasattr(self, "_tbm"):
            self._tbm = user32.RegisterWindowMessageW("TaskbarCreated")
        return self._tbm

    def _sync(self):
        """Match hotkeys, foreground watching and the idle timer to the settings."""
        s = self.store.data["settings"]
        want_hk = bool(s.get("hotkeys"))
        if want_hk and not self._hotkeys:
            m = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
            user32.RegisterHotKey(self.hwnd, HK_PREV, m, 0x21)
            user32.RegisterHotKey(self.hwnd, HK_NEXT, m, 0x22)
            user32.RegisterHotKey(self.hwnd, HK_LIGHTS, m, 0x23)
            user32.RegisterHotKey(self.hwnd, HK_GAMING, m, 0x24)
            user32.RegisterHotKey(self.hwnd, HK_RECORD, m, 0x2D)
            self._hotkeys = True
        elif not want_hk and self._hotkeys:
            for i in (HK_PREV, HK_NEXT, HK_LIGHTS, HK_GAMING, HK_RECORD):
                user32.UnregisterHotKey(self.hwnd, i)
            self._hotkeys = False
        want_fg = bool(self.store.data.get("auto_switch"))
        if want_fg and not self._winevent:
            self._winevent = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND,
                                                    None, self._winproc, 0, 0, 0x2)   # OUTOFCONTEXT|SKIPOWNPROCESS
        elif not want_fg and self._winevent:
            user32.UnhookWinEvent(self._winevent)
            self._winevent = None
        want_sh = bool(s.get("notify_flash"))
        if want_sh != self._shellhook:
            (user32.RegisterShellHookWindow if want_sh else user32.DeregisterShellHookWindow)(self.hwnd)
            self._shellhook = want_sh
        self._sync_night()
        self._sync_macros()
        self._sync_gaming()
        self.osd.enabled = bool(s.get("osd", True))
        self.osd.pos = "top" if s.get("osd_pos") == "top" else "bottom"
        self.keys.chatter_ms = max(0, min(100, int(s.get("chatter_ms") or 0)))
        if s.get("onair"):
            user32.SetTimer(self.hwnd, TIMER_AIR, 2000, None)
        else:
            user32.KillTimer(self.hwnd, TIMER_AIR)
            self._air, self.engine.onair = False, None
        if s.get("idle_minutes"):
            user32.SetTimer(self.hwnd, TIMER_IDLE, 5000, None)
        else:
            user32.KillTimer(self.hwnd, TIMER_IDLE)
        self._set_pause()
        self._sync_hook()

    def _hotkey(self, hk):
        names = list(self.store.data["profiles"])
        if hk in (HK_PREV, HK_NEXT):
            i = names.index(self.store.data["active"])
            self.select_profile(names[(i + (1 if hk == HK_NEXT else -1)) % len(names)])
            self._toast(f"Profile: {self.store.data['active']}")
        elif hk == HK_LIGHTS:
            self.lights_off = not self.lights_off
            self._set_pause()
            self._toast("Lights off" if self.lights_off else "Lights on")
        elif hk == HK_GAMING:
            self.toggle_gaming()
        elif hk == HK_RECORD:
            self.toggle_record(False)

    def _fullscreen_app(self):
        fg = user32.GetForegroundWindow()
        if not fg:
            return False
        r = W.RECT()
        user32.GetWindowRect(fg, ctypes.byref(r))
        return (r.right - r.left) >= user32.GetSystemMetrics(0) and (r.bottom - r.top) >= user32.GetSystemMetrics(1)

    def _on_flash(self, hwnd):
        """A window asked for attention (taskbar flash): new message, call, game invite..."""
        s = self.store.data["settings"]
        if self.engine.paused_reason or not hwnd:
            return
        if hwnd == user32.GetForegroundWindow():
            return
        now = time.time()
        if now - self._flashed.get(hwnd, 0) < 8:      # apps re-flash repeatedly; one pulse per 8 s
            return
        self._flashed = {h: t for h, t in self._flashed.items() if now - t < 60}
        self._flashed[hwnd] = now
        exe = exe_of(hwnd) or ""
        if exe in OWN_EXES:
            return
        apps = s.get("notify_apps") or {}
        col = apps.get(exe) or s.get("notify_color") or "#ffffff"
        if col == "off":
            return
        if s.get("notify_skip_fullscreen") and self._fullscreen_app():
            return
        self.engine.flash(E.hex2rgb(col), 1.8, "pulse")
        self.toast = {"t": now, "text": f"{exe or 'An app'} wants your attention"}

    def _toast(self, text):
        self.toast = {"t": time.time(), "text": text}
        if not self.ui_open and not self._osd(text):
            self.notify(text)

    def _on_foreground(self, hook, event, hwnd, obj, child, thread, ms):
        try:
            with self.store.lock:
                self._foreground_changed(hwnd)
        except Exception as e:
            self._internal_error("app switching", e)

    def _foreground_changed(self, hwnd):
        exe = exe_of(hwnd)
        if not exe or exe in OWN_EXES or exe == "explorer.exe":
            return
        prof = self.store.data["profiles"]
        match = next((n for n, p in prof.items() if exe in p.get("apps", [])), None)
        target = match or self.store.data.get("default_profile")
        if target in prof and target != self.store.data["active"]:
            self.macros.stop()              # as for a manual profile change
            self.store.data["active"] = target
            self._apply_profile()
            self._save_soon()
            self.toast = {"t": time.time(), "text": f"Switched to {target}" + (f" for {exe}" if match else "")}
            self._osd(f"Profile: {target}", f"Switched for {exe}" if match else "")

    # -------------------------------------------------- tray
    def _tray_add(self):
        n = NOTIFYICONDATAW(cbSize=ctypes.sizeof(NOTIFYICONDATAW), hWnd=self.hwnd, uID=1,
                            uFlags=NIF_MESSAGE | NIF_ICON | NIF_TIP, uCallbackMessage=WM_TRAY)
        cx = user32.GetSystemMetrics(49)
        n.hIcon = user32.LoadImageW(None, os.path.join(BASE, "icon.ico"), 1, cx, cx, 0x10)
        n.szTip = APP_NAME
        self._nid, self._tip = n, None
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(n))
        self._update_tip()

    def _update_tip(self):
        if not self._nid:
            return
        eff = E.EFFECTS[self.engine.effect]["name"]
        tip = f"{APP_NAME}\n{self.store.data['active']} · {eff}"
        if self.engine.paused_reason:
            tip += " (paused)"
        if tip != self._tip:
            self._tip = tip
            self._nid.uFlags = NIF_TIP
            self._nid.szTip = tip[:127]
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def notify(self, text, title=APP_NAME):
        if not self._nid:
            return
        self._nid.uFlags = NIF_INFO
        self._nid.szInfoTitle = title[:63]
        self._nid.szInfo = text[:255]
        self._nid.dwInfoFlags = 0x1 | 0x10      # NIIF_INFO | NIIF_NOSOUND
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def _menu(self):
        d = self.store.data
        names = list(d["profiles"])
        m, sub = user32.CreatePopupMenu(), user32.CreatePopupMenu()
        for i, nme in enumerate(names):
            user32.AppendMenuW(sub, MF_STRING | (MF_CHECKED if nme == d["active"] else 0), CMD_PROFILE + i, nme)
        eff = E.EFFECTS[self.engine.effect]["name"]
        user32.AppendMenuW(m, MF_STRING | MF_GRAYED, 0, f"Razer Anansi · {eff}")
        user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(m, MF_STRING, CMD_OPEN, "Open Anansi Reloaded")
        user32.SetMenuDefaultItem(m, CMD_OPEN, 0)
        user32.AppendMenuW(m, MF_POPUP, sub, "Profile")
        user32.AppendMenuW(m, MF_STRING | (MF_CHECKED if self.lights_off else 0), CMD_LIGHTS, "Lights off\tCtrl+Alt+End")
        user32.AppendMenuW(m, MF_STRING | (MF_CHECKED if self.engine.gaming else 0), CMD_GAMING,
                           "Gaming mode\tCtrl+Alt+Home")
        if d["settings"].get("macro_keys"):
            user32.AppendMenuW(m, MF_STRING | (MF_CHECKED if d["settings"].get("macros_enabled", True) else 0), CMD_MACROS, "Macro keys")
            user32.AppendMenuW(m, MF_STRING | (MF_CHECKED if self.macros._rec is not None else 0), CMD_RECORD,
                               "Record a macro\tCtrl+Alt+Insert")
        if self.macros.running():
            user32.AppendMenuW(m, MF_STRING, CMD_STOPMAC, "Stop running macros")
        user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(m, MF_STRING, CMD_QUIT, "Quit")
        pt = W.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(m)
        with self.store.lock:
            self._menu_command(cmd, names)

    def _menu_command(self, cmd, names):
        if cmd == CMD_OPEN:
            self.open_ui()
        elif cmd == CMD_QUIT:
            self.quit()
        elif cmd == CMD_LIGHTS:
            self.lights_off = not self.lights_off
            self._set_pause()
        elif cmd == CMD_GAMING:
            self.toggle_gaming()
        elif cmd == CMD_RECORD:
            self.toggle_record(True)
        elif cmd == CMD_MACROS:
            self.rpc_set_setting("macros_enabled", not self.store.data["settings"].get("macros_enabled", True))
        elif cmd == CMD_STOPMAC:
            self.macros.stop()
        elif cmd >= CMD_PROFILE and cmd - CMD_PROFILE < len(names):
            self.select_profile(names[cmd - CMD_PROFILE])

    # -------------------------------------------------- control window process
    def open_ui(self):
        if self.ui and self.ui.poll() is None:
            hwnd = user32.FindWindowW(None, APP_NAME)
            if hwnd:
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
            return
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--ui"]
        else:
            cmd = [sys.executable, os.path.join(BASE, "app.py"), "--ui"]
        user32.AllowSetForegroundWindow(-1)
        self.ui = subprocess.Popen(cmd, creationflags=0x08000000, close_fds=True)
        self.ui_open = True
        self._sync_hook()
        threading.Thread(target=self._wait_ui, args=(self.ui,), daemon=True).start()

    def _wait_ui(self, proc):
        proc.wait()                       # blocks without using CPU
        self.call(self._ui_closed)

    def _ui_closed(self):
        if self.ui and self.ui.poll() is None:
            return
        self.ui_open = False
        self._sync_hook()
        self._save_heat()
        user32.SetTimer(self.hwnd, TIMER_TRIM, 1500, None)

    def quit(self):
        self.macros.stop(wait=True)         # release any key a running macro holds
        self._save_heat()
        self._save()
        self.engine.stop()
        time.sleep(0.05)
        self.engine.restore_onboard()
        self.keys.stop()
        if self.ui and self.ui.poll() is None:
            try:
                self.ui.terminate()
            except Exception:
                pass
        if self._nid:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            self._nid = None
        user32.DestroyWindow(self.hwnd)
        user32.PostQuitMessage(0)

    # -------------------------------------------------- pipe (one persistent connection per window)
    def _pipe_loop(self):
        from multiprocessing.connection import Listener
        lst = Listener(PIPE)
        while True:
            try:
                c = lst.accept()
            except Exception:
                time.sleep(0.2)
                continue
            threading.Thread(target=self._serve, args=(c,), daemon=True, name="client").start()

    def _serve(self, c):
        try:
            while True:
                m = json.loads(c.recv_bytes())
                name, args = m.get("m"), m.get("a", [])
                fn = getattr(self, "rpc_" + str(name), None)
                try:
                    if fn:
                        with self.store.lock:      # one change to the settings at a time
                            reply = {"r": fn(*args)}
                    else:
                        reply = {"e": f"unknown call {name}"}
                except Exception as e:
                    reply = {"e": f"{type(e).__name__}: {e}"}
                c.send_bytes(json.dumps(reply).encode())
        except (EOFError, OSError, ValueError):
            pass
        finally:
            c.close()

    # ================================================== calls from the window
    def rpc_open(self):
        self.call(self.open_ui)
        return True

    def rpc_quit(self):
        self.call(self.quit)
        return True

    def rpc_get_state(self):
        d = self.store.data
        return {
            "effects": E.EFFECTS, "groups": E.GROUPS, "indicator_modes": E.INDICATOR_MODES,
            "profiles": list(d["profiles"]), "active": d["active"], "profile": d["profiles"][d["active"]],
            "summaries": {n: {"effect": p["effect"], "apps": p.get("apps", []), "brightness": p["brightness"]}
                          for n, p in d["profiles"].items()},
            "auto_switch": d.get("auto_switch", False), "default_profile": d.get("default_profile"),
            "settings": d["settings"], "device": self.rpc_device_info(),
        }

    def rpc_device_info(self):
        sn = self.dev.serial
        return {"connected": self.dev.connected, "firmware": self.dev.firmware,
                "serial": (sn[:4] + "••••" + sn[-3:]) if sn else None,
                "path": "USB 1532:010F · interface 2", "writes": self.dev.writes, "errors": self.dev.errors,
                "log": self.dev.log[-12:], "hook": self.keys.running, "animating": self.engine.animating,
                "bootloader": self.engine.bootloader}

    def _synapse(self):
        t, v = self._syn
        if time.time() - t > 5:
            v = process_running("RzSynapse.exe")
            self._syn = (time.time(), v)
        return v

    def _macro_frame(self):
        self._check_learned()
        m = self.macros
        return {"learning": m.learning, "learned": m.learned_event and [m.learned_event[0], m.learned_event[1], m.learned_event[2]],
                "fired": m.fired and [m.fired[0], m.fired[1]], "running": m.running()}

    def rpc_frame(self, seq=0):
        e = self.engine
        a = e.audio
        raw = e.raw
        if e.effect.startswith("hw_") and not e.paused_reason:
            raw = e.render(time.perf_counter() - e._t0, 0)       # preview of the firmware animation
        toast = self.toast if self.toast and time.time() - self.toast["t"] < 0.6 else None
        return {
            "rgb": e.current, "raw": [round(v) for v in raw], "pressed": list(self.keys.pressed.copy()), "leds": e.led_state, "locks": S.lock_states(),
            "fps": round(e.fps_real), "animating": e.animating,
            "macro": self._macro_frame(),
            "update": {k: v for k, v in self.upd.state().items() if k != "notes"} if hasattr(self, "upd") else None,
            "connected": self.dev.connected, "bootloader": e.bootloader, "paused": e.paused_reason, "synapse": self._synapse(),
            "events": self.keys.since(seq), "seq": self.keys.seq, "wpm": round(self.keys.wpm()),
            "rollover": self.keys.max_rollover,
            "audio": {"ok": a.ok, "err": a.error, "level": a.level, "beat": a.beat, "bands": a.bands},
            "writes": self.dev.writes, "toast": toast, "status": e.fx_status, "active": self.store.data["active"], "effect": e.effect,
            "gaming": e.gaming, "layer": self.macros.layer_down, "rec": self.macros._rec is not None,
            "timers": {n: round(t["end"] - time.time(), 1) for n, t in self.timers.items()},
        }

    def rpc_heat(self):
        return dict(self.keys.counts)

    def rpc_reset_heat(self):
        self.keys.counts.clear()
        self.keys.max_rollover = 0
        self.store.data["heat"] = {}
        self._save()
        return True

    def rpc_wants(self, what):
        if what == "audio":
            self.engine.audio.want()
        return True

    # ---- lighting
    def rpc_set_effect(self, eid, params=None):
        if eid not in E.EFFECTS:
            return False
        p = self.store.profile
        p["effect"] = eid
        if params is not None:
            p["params"][eid] = E.clean_params(eid, params)
        self.engine.configure(effect=eid, params=p["params"].get(eid, {}))
        self.call(self._sync_hook)
        self.call(self._update_tip)
        self._save_soon()
        return {**E.defaults(eid), **p["params"].get(eid, {})}

    def rpc_set_params(self, params):
        p = self.store.profile
        params = E.clean_params(p["effect"], params)
        p["params"][p["effect"]] = params
        self.engine.configure(params=params)
        self._save_soon()
        return True

    def rpc_set_brightness(self, v):
        self.store.profile["brightness"] = float(v)
        self.engine.configure(brightness=v)
        self._save_soon()
        return True

    def rpc_set_indicator(self, name, mode):
        self.store.profile["indicators"][name] = mode
        self.engine.configure(indicators={name: mode})
        self.call(self._sync_hook)
        self._save_soon()
        return True

    def rpc_save_onboard(self, mode, color, brightness):
        try:
            self.dev.write_onboard(mode, E.hex2rgb(color), brightness * 2.55)
            self.engine.resync()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def rpc_test_notify(self, color=None):
        self.engine.flash(E.hex2rgb(color or self.store.data["settings"].get("notify_color") or "#ffffff"), 1.8, "pulse")
        return True

    def rpc_running_apps(self):
        """Apps with visible windows right now, for picking notification colours."""
        found = set()
        EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

        def cb(h, _):
            if user32.IsWindowVisible(h) and user32.GetWindowTextLengthW(h) > 0:
                e = exe_of(h)
                if e:
                    found.add(e)
            return True
        user32.EnumWindows(EnumProc(cb), 0)
        found -= OWN_EXES | {"explorer.exe", "textinputhost.exe", "applicationframehost.exe", "systemsettings.exe"}
        return sorted(found)

    def rpc_open_updater(self):
        """Razer's official Anansi firmware updater: the fix for a keyboard stuck in
        its bootloader. Opens in the browser, so the person sees where it comes from."""
        os.startfile(A.UPDATER_URL)
        return True

    def rpc_identify(self):
        self.engine.flash((255, 255, 255), 1.4)
        return True

    def rpc_raw_command(self, cls, cmd, args, size=None):
        try:
            args = [int(x, 16) if isinstance(x, str) else int(x) for x in args][:80]
            return self.dev.raw(int(cls), int(cmd), args, size)
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def rpc_read_onboard(self):
        try:
            st = self.dev.read_state(A.LED_BACKLIGHT, A.VARSTORE)
            st["rgb"] = "#%02x%02x%02x" % tuple(st.get("rgb", (0, 0, 0)))
            return st
        except Exception as e:
            return {"error": str(e)}

    # ---- profiles
    def select_profile(self, name):
        self.macros.stop()                  # never carry a looping macro into another profile
        if name in self.store.data["profiles"]:
            self.store.data["active"] = name
            self._apply_profile()
            self._save_soon()

    def rpc_select_profile(self, name):
        self.call(self.select_profile, name)
        self.store.data["active"] = name if name in self.store.data["profiles"] else self.store.data["active"]
        return self.rpc_get_state()

    def rpc_new_profile(self, name, copy_current=True):
        name = (name or "").strip()[:32]
        prof = self.store.data["profiles"]
        if not name or name in prof:
            return {"error": "Choose a unique name."}
        p = copy.deepcopy(self.store.profile) if copy_current else default_profile(name)
        p["name"], p["apps"] = name, []
        prof[name] = p
        self.call(self.select_profile, name)
        self.store.data["active"] = name
        return self.rpc_get_state()

    def rpc_rename_profile(self, old, new):
        new = (new or "").strip()[:32]
        prof = self.store.data["profiles"]
        if not new or new in prof or old not in prof:
            return {"error": "Choose a unique name."}
        self.store.data["profiles"] = {(new if k == old else k): v for k, v in prof.items()}
        self.store.data["profiles"][new]["name"] = new
        for key in ("active", "default_profile"):
            if self.store.data.get(key) == old:
                self.store.data[key] = new
        self._save()
        return self.rpc_get_state()

    def rpc_delete_profile(self, name):
        prof = self.store.data["profiles"]
        if len(prof) <= 1 or name not in prof:
            return {"error": "You need at least one profile."}
        del prof[name]
        if self.store.data.get("default_profile") == name:
            self.store.data["default_profile"] = next(iter(prof))
        if self.store.data["active"] == name:
            self.store.data["active"] = next(iter(prof))
            self.call(self._apply_profile)
        self._save()
        return self.rpc_get_state()

    def rpc_set_apps(self, name, apps):
        if name in self.store.data["profiles"]:
            self.store.data["profiles"][name]["apps"] = sorted({a.lower() for a in apps if a})[:40]
            self._save()
        return self.rpc_get_state()

    def rpc_set_auto_switch(self, on, default_profile=None):
        self.store.data["auto_switch"] = bool(on)
        if default_profile in self.store.data["profiles"]:
            self.store.data["default_profile"] = default_profile
        self._save()
        self.call(self._sync)
        return True

    def rpc_export_profile_to(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.store.profile, f, indent=2)
        return True

    def rpc_profile_launches(self, path):
        """Programs that a profile file's macros would start, so the window can ask first."""
        try:
            with open(path, encoding="utf-8") as f:
                return launch_targets(json.load(f))
        except (OSError, ValueError, TypeError, AttributeError):
            return []                    # the import itself reports unreadable files

    def rpc_import_profile_from(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                p = json.load(f)
            base = (p.get("name") or "Imported")[:28]
            name, i = base, 2
            while name in self.store.data["profiles"]:
                name, i = f"{base} {i}", i + 1
            q = imported_profile(name, p)
            taken = {a for o in self.store.data["profiles"].values() for a in o.get("apps", [])}
            q["apps"] = [a for a in q["apps"] if a not in taken]
            self.store.data["profiles"][name] = q
            self.call(self.select_profile, name)
            self.store.data["active"] = name
            return self.rpc_get_state()
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as e:
            return {"error": f"Couldn't import: {e}"}

    def rpc_import_synapse_from(self, path):
        """Add the Anansi profiles from a Synapse 2 export. The active profile stays."""
        try:
            found, skipped = SY.read(path)
        except (OSError, ValueError) as e:
            return {"error": f"Couldn't import: {e}"}
        profiles = self.store.data["profiles"]
        learned = self.store.data["settings"].get("macro_keys", {})
        report = []
        for p in found:
            base = p["name"] or "Synapse profile"
            name, i = base, 2
            while name in profiles:
                name, i = f"{base} {i}", i + 1
            q = imported_profile(name, p)
            taken = {a for o in profiles.values() for a in o.get("apps", [])}
            q["apps"] = [a for a in q["apps"] if a not in taken]
            # A key that already sends exactly this needs no action: the real keystroke
            # works everywhere, a simulated one doesn't.
            for k, act in list(q["macros"].items()):
                if act["type"] == "keys" and k in learned and \
                        {int(c.split(":")[0]) for c in learned[k].split("+")} == {x["vk"] for x in act["keys"]}:
                    del q["macros"][k]
            profiles[name] = q
            report.append(f"{name}: {len(q['macros'])} macro/thumb key settings" +
                          "".join(f"\n  - {n}" for n in p["notes"]))
        if skipped:
            report.append("Skipped (not Anansi profiles): " + ", ".join(skipped))
        if any(k[0] == "T" and a.get("hold") for p in found for k, a in p["macros"].items()):
            report.append("Thumb keys that send only Ctrl, Shift or Alt act on a tap. To have one held "
                          "instead, switch on Hold for it on the Macro Keys page.")
        if any(k not in learned for k in MC.MACRO_KEYS):
            report.append("Set up each M and T key once on the Macro Keys page so its setting can run.")
        self._save()
        return {**self.rpc_get_state(), "report": "\n".join(report)}

    # ---- updates
    def _install_update(self, reopen):
        """Runs off the UI thread. On success the new version starts and this one quits."""
        if self.upd.install([] if reopen else ["--tray"]):
            self._save_heat()
            self._save()
            self.call(self.quit)

    def rpc_update_state(self):
        return self.upd.state()

    def rpc_check_update(self):
        threading.Thread(target=self.upd.check, daemon=True).start()
        return True

    def rpc_install_update(self):
        if self.upd.status in ("downloading", "installing"):
            return False
        threading.Thread(target=self._install_update, args=(True,), daemon=True).start()
        return True

    def rpc_open_release(self):
        os.startfile(self.upd.page)
        return True

    # ---- settings
    def rpc_set_setting(self, key, value):
        sets = self.store.data["settings"]
        if key not in DEFAULT_SETTINGS:
            return False
        if key == "start_with_windows":
            try:
                self._set_startup(bool(value))
            except OSError as e:
                return {"error": f"Couldn't change startup: {e}"}
        if key == "notify_apps":
            value = {str(k).lower(): str(v) for k, v in dict(value).items()}
        if key in ("night_start", "night_end", "night_dim", "night_warm"):
            value = float(value)
        if key in ("macro_keys", "counters"):
            return False                  # learned / counted by the app itself
        if key == "chatter_ms":
            value = max(0, min(100, int(value)))
        if key == "osd_pos":
            value = "top" if value == "top" else "bottom"
        if key == "onair_style":
            value = "solid" if value == "solid" else "pulse"
        if key == "onair_color":
            value = str(value) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)) else "#ff1a1a"
        sets[key] = value
        if key in ("gamma", "fps"):
            self.engine.configure(**{key: value})
        self._save()
        self.call(self._sync)
        return True

    def _set_startup(self, on):
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}" --tray'
        else:
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            cmd = f'"{pyw}" "{os.path.join(BASE, "app.py")}" --tray'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass

    def rpc_close_synapse(self):
        subprocess.run(["taskkill", "/IM", "RzSynapse.exe", "/F"], capture_output=True, creationflags=0x08000000)
        time.sleep(0.8)
        self._syn = (0, False)
        self.engine.resync()
        return not self._synapse()


def send(msg, timeout=1.5):
    """One-shot request (used by a second launch to open the existing window)."""
    from multiprocessing.connection import Client
    try:
        c = Client(PIPE)
    except OSError:
        return None
    try:
        c.send_bytes(json.dumps(msg).encode())
        if c.poll(timeout):
            return json.loads(c.recv_bytes())
    except (OSError, EOFError, ValueError):
        pass
    finally:
        c.close()
    return None


def main(open_ui=True):
    kernel32.CreateMutexW(None, False, "Local\\AnansiReloaded.Service")
    if ctypes.get_last_error() == 183:            # already running: just open its window
        for _ in range(20):
            if send({"m": "open" if open_ui else "device_info"}) is not None:
                return
            time.sleep(0.25)
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AnansiReloaded")
    except Exception:
        pass
    Service().run(open_ui)
    os._exit(0)
