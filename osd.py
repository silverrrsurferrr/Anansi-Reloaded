"""On-screen popup: a small rounded message that fades in at the bottom (or top) of the
screen, never takes focus and lets every click through. Used for profile changes,
gaming mode, recording, timers and the on-air light.

show(text, sub="", secs=1.6, accent=(68, 214, 44), hold=False)   hold keeps it up until hide()
hide()
Everything runs on its own thread; a failure here can never touch lighting or macros.
"""
import ctypes
import queue
import threading
import time
from ctypes import wintypes as W

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_void_p, W.UINT, W.WPARAM, W.LPARAM)
P = ctypes.c_void_p

WM_PAINT, WM_TIMER, WM_APP = 0x000F, 0x0113, 0x8000
WS_POPUP = 0x80000000
EX = 0x08000000 | 0x80 | 0x8 | 0x80000 | 0x20      # NOACTIVATE | TOOLWINDOW | TOPMOST | LAYERED | TRANSPARENT
SW_SHOWNOACTIVATE, SW_HIDE = 4, 0
SWP = 0x0001 | 0x0010 | 0x0040                     # NOSIZE | NOACTIVATE | SHOWWINDOW
HWND_TOPMOST = P(-1)
ALPHA_MAX = 238


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", P), ("hIcon", P), ("hCursor", P),
                ("hbrBackground", P), ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", P), ("fErase", W.BOOL), ("rcPaint", W.RECT), ("fRestore", W.BOOL),
                ("fIncUpdate", W.BOOL), ("rgb", ctypes.c_byte * 32)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, list(args)


_sig(user32.DefWindowProcW, LRESULT, P, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.CreateWindowExW, P, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, P, P, P, P)
_sig(user32.RegisterClassW, W.ATOM, ctypes.POINTER(WNDCLASSW))
_sig(user32.SetLayeredWindowAttributes, W.BOOL, P, W.DWORD, ctypes.c_ubyte, W.DWORD)
_sig(user32.SetWindowPos, W.BOOL, P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT)
_sig(user32.MoveWindow, W.BOOL, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.BOOL)
_sig(user32.ShowWindow, W.BOOL, P, ctypes.c_int)
_sig(user32.InvalidateRect, W.BOOL, P, P, W.BOOL)
_sig(user32.SetTimer, P, P, P, W.UINT, P)
_sig(user32.PostMessageW, W.BOOL, P, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.BeginPaint, P, P, ctypes.POINTER(PAINTSTRUCT))
_sig(user32.EndPaint, W.BOOL, P, ctypes.POINTER(PAINTSTRUCT))
_sig(user32.GetClientRect, W.BOOL, P, ctypes.POINTER(W.RECT))
_sig(user32.FillRect, ctypes.c_int, P, ctypes.POINTER(W.RECT), P)
_sig(user32.DrawTextW, ctypes.c_int, P, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT)
_sig(user32.GetDC, P, P)
_sig(user32.ReleaseDC, ctypes.c_int, P, P)
_sig(user32.SystemParametersInfoW, W.BOOL, W.UINT, W.UINT, P, W.UINT)
_sig(user32.GetSystemMetrics, ctypes.c_int, ctypes.c_int)
_sig(user32.GetDpiForSystem, W.UINT)
_sig(user32.SetWindowRgn, ctypes.c_int, P, P, W.BOOL)
_sig(gdi32.CreateSolidBrush, P, W.COLORREF)
_sig(gdi32.DeleteObject, W.BOOL, P)
_sig(gdi32.CreateFontW, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.DWORD,
     W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR)
_sig(gdi32.SelectObject, P, P, P)
_sig(gdi32.SetBkMode, ctypes.c_int, P, ctypes.c_int)
_sig(gdi32.SetTextColor, W.COLORREF, P, W.COLORREF)
_sig(gdi32.GetTextExtentPoint32W, W.BOOL, P, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.SIZE))
_sig(gdi32.CreateRoundRectRgn, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
_sig(kernel32.GetModuleHandleW, P, W.LPCWSTR)


def _rgb(c):
    return c[0] | (c[1] << 8) | (c[2] << 16)


class Osd:
    def __init__(self):
        self.enabled = True
        self.pos = "bottom"            # "bottom" or "top"
        self._q = queue.Queue()
        self._thread = None
        self._hwnd = None
        self._start = threading.Lock()  # only one popup thread, however many callers
        self._proc = WNDPROC(self._wndproc)
        self._msg = None               # what is on screen: dict(text, sub, accent)
        self._until = 0.0
        self._hold = False
        self._alpha = 0
        self._fonts = None
        self.shown = 0                 # how many popups were shown (for tests)

    # ---------------------------------------------------------------- public
    def show(self, text, sub="", secs=1.6, accent=(68, 214, 44), hold=False):
        if not self.enabled or not text:
            return
        self._q.put(("show", {"text": str(text), "sub": str(sub or ""), "accent": tuple(accent)}, secs, hold))
        self._poke()

    def hide(self):
        self._q.put(("hide", None, 0, False))
        self._poke()

    def _poke(self):
        """Wake the popup thread, starting it the first time. Never waits: show() is
        called from inside the keyboard hook, which Windows removes if it is slow. A
        thread that is still starting reads the queue as soon as its window exists."""
        with self._start:
            if not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._run, daemon=True, name="osd")
                self._thread.start()
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_APP + 1, 0, 0)

    # ---------------------------------------------------------------- window thread
    def _run(self):
        try:
            inst = kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW()
            wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self._proc, inst, "AnansiReloaded.Osd"
            user32.RegisterClassW(ctypes.byref(wc))
            self._hwnd = user32.CreateWindowExW(EX, "AnansiReloaded.Osd", "", WS_POPUP, 0, 0, 10, 10,
                                                None, None, inst, None)
            user32.SetLayeredWindowAttributes(self._hwnd, 0, 0, 2)
            user32.SetTimer(self._hwnd, 1, 25, None)
            user32.PostMessageW(self._hwnd, WM_APP + 1, 0, 0)   # show what was queued while starting
        except Exception:
            self._hwnd = None
            return
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _scale(self):
        try:
            return max(1.0, user32.GetDpiForSystem() / 96)
        except Exception:
            return 1.0

    def _make_fonts(self, k):
        def font(px, weight):
            return gdi32.CreateFontW(-int(px * k), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
        self._fonts = (font(21, 600), font(14, 400))

    def _layout(self, m):
        k = self._scale()
        if not self._fonts:
            self._make_fonts(k)
        dc = user32.GetDC(self._hwnd)
        try:
            size = W.SIZE()
            gdi32.SelectObject(dc, self._fonts[0])
            gdi32.GetTextExtentPoint32W(dc, m["text"], len(m["text"]), ctypes.byref(size))
            w1, h1 = size.cx, size.cy
            w2 = h2 = 0
            if m["sub"]:
                gdi32.SelectObject(dc, self._fonts[1])
                gdi32.GetTextExtentPoint32W(dc, m["sub"], len(m["sub"]), ctypes.byref(size))
                w2, h2 = size.cx, size.cy
        finally:
            user32.ReleaseDC(self._hwnd, dc)
        pad = int(22 * k)
        w = max(w1, w2) + pad * 2 + int(10 * k)
        h = h1 + (h2 + int(4 * k) if m["sub"] else 0) + int(26 * k)
        work = W.RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.cast(ctypes.byref(work), P), 0)     # SPI_GETWORKAREA
        x = work.left + (work.right - work.left - w) // 2
        y = work.bottom - h - int(70 * k) if self.pos != "top" else work.top + int(60 * k)
        user32.MoveWindow(self._hwnd, x, y, w, h, True)
        user32.SetWindowRgn(self._hwnd, gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, int(20 * k), int(20 * k)), True)
        self.size = (w, h, x, y)

    def _drain(self):
        while True:
            try:
                kind, m, secs, hold = self._q.get_nowait()
            except queue.Empty:
                return
            if kind == "hide":
                self._hold, self._until = False, 0
            else:
                same = self._msg and m == self._msg and self._alpha > 0
                self._msg, self._hold = m, hold
                self._until = time.time() + secs
                if not same:
                    self._layout(m)
                    self.shown += 1
                user32.InvalidateRect(self._hwnd, None, True)
                user32.SetWindowPos(self._hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP)

    def _tick(self):
        a, target = self._alpha, 0
        if self._msg and (self._hold or time.time() < self._until):
            target = ALPHA_MAX
        a = min(target, a + 48) if a < target else max(target, a - 18)
        if a != self._alpha:
            self._alpha = a
            user32.SetLayeredWindowAttributes(self._hwnd, 0, a, 2)
            if a == 0:
                user32.ShowWindow(self._hwnd, SW_HIDE)
                self._msg = None

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_APP + 1:
                self._drain()
                return 0
            if msg == WM_TIMER:
                self._tick()
                return 0
            if msg == WM_PAINT:
                self._paint(hwnd)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _paint(self, hwnd):
        ps = PAINTSTRUCT()
        dc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        m = self._msg
        if m and self._fonts:
            k = self._scale()
            r = W.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(r))
            bg = gdi32.CreateSolidBrush(_rgb((17, 19, 24)))
            user32.FillRect(dc, ctypes.byref(r), bg)
            gdi32.DeleteObject(bg)
            bar = gdi32.CreateSolidBrush(_rgb(m["accent"]))
            user32.FillRect(dc, ctypes.byref(W.RECT(0, 0, int(7 * k), r.bottom)), bar)
            gdi32.DeleteObject(bar)
            gdi32.SetBkMode(dc, 1)
            left, top = int(30 * k), int(13 * k)
            gdi32.SelectObject(dc, self._fonts[0])
            gdi32.SetTextColor(dc, _rgb((240, 243, 248)))
            line = W.RECT(left, top, r.right, r.bottom)
            user32.DrawTextW(dc, m["text"], -1, ctypes.byref(line), 0x20 | 0x100)         # SINGLELINE | NOCLIP
            if m["sub"]:
                size = W.SIZE()
                gdi32.GetTextExtentPoint32W(dc, m["text"], len(m["text"]), ctypes.byref(size))
                gdi32.SelectObject(dc, self._fonts[1])
                gdi32.SetTextColor(dc, _rgb((150, 158, 172)))
                line = W.RECT(left, top + size.cy + int(4 * k), r.right, r.bottom)
                user32.DrawTextW(dc, m["sub"], -1, ctypes.byref(line), 0x20 | 0x100)
        user32.EndPaint(hwnd, ctypes.byref(ps))
