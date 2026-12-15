"""Programmable keys: remapping for the Anansi's M1-M5 macro keys and T1-T7 thumb keys.

The macro keys have no codes of their own. The keyboard sends whatever key is stored
for each of them in its own memory (Synapse wrote = - 0 9 8 to the keyboard this was
built on; another keyboard may send something else). So each macro key is learned:
press it once and the app remembers which code it sends. From then on that code is
intercepted in the keyboard hook and runs the action bound to it in the active profile.

What a key sends is learned as one of three triggers:
  "187:0"            a single key: swallowed and replaced by the action
  "162:0+187:0"      modifiers plus a key: the key is swallowed while exactly those
                     modifiers are held
  "162:0+160:0"      modifiers only (how the thumb keys usually come set up): the
                     modifiers pass through untouched and the action runs when they are
                     tapped on their own, released quickly with no other key or click

Learning only ever listens; nothing is written to the keyboard.

Every keystroke the app types carries sources.SELF_TAG, so macro output passes
straight through the hook and can never trigger another macro.
"""
import ctypes
import os
import queue
import random
import re
import threading
import time
from ctypes import wintypes as W

from sources import SELF_TAG

user32 = ctypes.WinDLL("user32", use_last_error=True)

MACRO_KEYS = ("M1", "M2", "M3", "M4", "M5", "T1", "T2", "T3", "T4", "T5", "T6", "T7")
MOD_VK = {160, 161, 162, 163, 164, 165, 91, 92}
MASK_VK = {164, 165, 91, 92}       # Alt and Win open menus when tapped alone
VK_MASK = 0xE8                     # unassigned key, sent to stop that happening
TAP_MAX = 0.6                      # seconds: a modifier-only trigger must be a quick tap
HOLD_AFTER = 0.25                  # seconds alone before a "takeover" trigger is held down


def parse_code(code):
    """'162:0+187:0' -> (frozenset of modifier codes, key code or None)."""
    mods, key = set(), None
    for part in str(code).split("+"):
        if not part:
            continue
        if int(part.split(":")[0]) in MOD_VK:
            mods.add(part)
        elif key is None:
            key = part
    return frozenset(mods), key


def same_as_trigger(action, code):
    """True if a shortcut would only send what the key already sends."""
    if not action or action.get("type") != "keys":
        return False

    def norm(vk, ext):
        return (vk, False if vk in MOD_VK else bool(ext))
    sent = {norm(int(p.split(":")[0]), p.endswith(":1")) for p in code.split("+") if p}
    return {norm(k["vk"], k["ext"]) for k in action["keys"]} == sent


def _mouse_clicked(mask=0x8001):
    """True if a mouse button was pressed since the last call (Ctrl+click is not a tap),
    or, unless mask says otherwise, is down now."""
    return any(user32.GetAsyncKeyState(vk) & mask for vk in (1, 2, 4, 5, 6))
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x4, 0x8
MEDIA = {"play": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2, "volup": 0xAF, "voldown": 0xAE, "mute": 0xAD}
# mouse buttons: name -> (down flag, up flag, which X button); wheel: name -> (flag, amount)
BUTTONS = {"left": (0x0002, 0x0004, 0), "right": (0x0008, 0x0010, 0), "middle": (0x0020, 0x0040, 0),
           "back": (0x0080, 0x0100, 1), "forward": (0x0080, 0x0100, 2)}
WHEEL = {"wheelup": (0x0800, 120), "wheeldown": (0x0800, -120),
         "wheelleft": (0x1000, -120), "wheelright": (0x1000, 120)}
# keys that only exist as virtual keys (no scan code that games understand)
VK_ONLY = set(MEDIA.values()) | set(range(0xA6, 0xB8))
# keys that sit on the extended (E0) scan-code page: navigation block, arrows, right-hand
# modifiers, Win/Menu, keypad divide. Without the flag they would come out as keypad keys.
EXT_VK = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0xA3, 0xA5}
MAX_STEPS, MAX_DELAY_MS, MAX_TEXT = 400, 10000, 2000
MAX_TIMER, MAX_TYPED = 3600, 6000
LAYER_ACT = {"type": "layer", "takeover": True}   # what a layer key "does": hold the second layer
CHORD_VK = {17, 162, 163, 18, 164, 165, 45}       # Ctrl, Alt and Insert: the stop chord for recording


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD),
                ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


user32.SendInput.argtypes = (W.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = W.UINT
user32.MapVirtualKeyW.argtypes = (W.UINT, W.UINT)
user32.MapVirtualKeyW.restype = W.UINT


def _key_input(vk, up=False, ext=False):
    i = INPUT(type=INPUT_KEYBOARD)
    scan = 0 if vk in VK_ONLY else user32.MapVirtualKeyW(vk, 4)     # MAPVK_VK_TO_VSC_EX
    if (scan & 0xFF00) in (0xE000, 0xE100) or vk in EXT_VK:
        ext = True
    scan &= 0xFF
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if ext or vk in VK_ONLY else 0)
    if scan:
        # Scan codes too, so games that read raw scan codes (DirectInput) see the key.
        flags |= KEYEVENTF_SCANCODE
    i.u.ki = KEYBDINPUT(vk if not scan else 0, scan, flags, 0, SELF_TAG)
    return i


def _mouse_input(name, up):
    i = INPUT(type=0)                          # INPUT_MOUSE
    if name in WHEEL:
        flag, amount = WHEEL[name]
        i.u.mi = MOUSEINPUT(0, 0, amount & 0xFFFFFFFF, flag, 0, SELF_TAG)
    else:
        down_flag, up_flag, data = BUTTONS[name]
        i.u.mi = MOUSEINPUT(0, 0, data, up_flag if up else down_flag, 0, SELF_TAG)
    return i


def send_keys(events):
    """events: [(vk or mouse name, up, ext)]. Sent in one batch so nothing can slip in between."""
    if not events:
        return
    arr = (INPUT * len(events))(*[_mouse_input(c, up) if isinstance(c, str) else _key_input(c, up, ext)
                                  for c, up, ext in events])
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


TOKEN = re.compile(r"\{(date|time|datetime|weekday|clipboard|counter(?::([^{}|:]{1,24}))?|random:([^{}]{1,600}))\}",
                   re.I)


def clipboard_text():
    """The text on the clipboard, or ''."""
    cf = 13                                                        # CF_UNICODETEXT
    user32.OpenClipboard.argtypes = (ctypes.c_void_p,)
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.GetClipboardData.argtypes = (W.UINT,)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = (ctypes.c_void_p,)
    k32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    for _ in range(8):                                             # another program may hold it briefly
        if user32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return ""
    try:
        h = user32.GetClipboardData(cf)
        p = h and k32.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)[:MAX_TYPED]
        finally:
            k32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def expand_text(text, counters=None, changed=None):
    """Fill in the {tokens} of a text action just before it is typed:
    {date} {time} {datetime} {weekday} {clipboard} {counter} {counter:name} {random:a|b|c}."""
    counters = counters if counters is not None else {}

    def sub(m):
        t = m.group(1).lower()
        if t == "date":
            return time.strftime("%Y-%m-%d")
        if t == "time":
            return time.strftime("%H:%M")
        if t == "datetime":
            return time.strftime("%Y-%m-%d %H:%M")
        if t == "weekday":
            return time.strftime("%A")
        if t == "clipboard":
            return clipboard_text()
        if t.startswith("counter"):
            name = (m.group(2) or "counter").strip().lower()
            counters[name] = int(counters.get(name, 0)) + 1
            if changed:
                changed()
            return str(counters[name])
        opts = [o for o in m.group(3).split("|") if o != ""]
        return random.choice(opts) if opts else ""
    return TOKEN.sub(sub, text)[:MAX_TYPED]


def type_text(text):
    out = []
    for ch in text:
        if ch == "\n":
            out += [_key_input(0x0D), _key_input(0x0D, True)]
            continue
        b = ch.encode("utf-16-le")
        for j in range(0, len(b), 2):
            unit = int.from_bytes(b[j:j + 2], "little")
            for up in (False, True):
                i = INPUT(type=INPUT_KEYBOARD)
                i.u.ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, SELF_TAG)
                out.append(i)
    for k in range(0, len(out), 64):          # small batches so slow apps keep up
        part = out[k:k + 64]
        user32.SendInput(len(part), (INPUT * len(part))(*part), ctypes.sizeof(INPUT))
        time.sleep(0.004)


# ------------------------------------------------------------------ actions
def _takeover(a):
    """Set only by the person: hold a modifier-only key's action while the key is held."""
    return {"takeover": True} if a.get("takeover") else {}


def clean_action(a):
    """Validate an action from the UI; returns a safe copy or None for 'do nothing'."""
    if not isinstance(a, dict):
        return None
    t = a.get("type")

    def key(k):
        return {"vk": max(1, min(254, int(k["vk"]))), "ext": bool(k.get("ext"))}
    if t == "disable":
        return {"type": "disable"}
    if t == "keys":
        keys = [key(k) for k in a.get("keys", [])][:6]
        return {"type": "keys", "keys": keys, "hold": bool(a.get("hold")), **_takeover(a)} if keys else None
    if t == "mouse":
        what = a.get("what")
        if what not in BUTTONS and what not in WHEEL and what != "double":
            return None
        return {"type": "mouse", "what": what, "hold": bool(a.get("hold")) and what in BUTTONS,
                **(_takeover(a) if what in BUTTONS else {})}
    if t == "text":
        txt = str(a.get("text", ""))[:MAX_TEXT]
        return {"type": "text", "text": txt} if txt else None
    if t == "macro":
        steps = []
        for s in a.get("steps", [])[:MAX_STEPS]:
            ms = max(0, min(MAX_DELAY_MS, int(s.get("ms", 0))))
            if s.get("wait"):
                steps.append({"wait": True, "ms": ms})
            elif "mouse" in s:
                if s["mouse"] in BUTTONS:
                    steps.append({"mouse": s["mouse"], "up": bool(s.get("up")), "ms": ms})
                elif s["mouse"] in WHEEL:
                    steps.append({"mouse": s["mouse"], "up": False, "ms": ms})
            else:
                steps.append({**key(s), "up": bool(s.get("up")), "ms": ms})
        if not steps:
            return None
        return {"type": "macro", "steps": steps,
                "repeat": a.get("repeat") if a.get("repeat") in ("once", "held", "toggle") else "once",
                "count": max(1, min(99, int(a.get("count", 1)))),
                "timing": a.get("timing") if a.get("timing") in ("recorded", "fixed", "none") else "recorded",
                "delay": max(0, min(MAX_DELAY_MS, int(a.get("delay", 30))))}
    if t == "timer":
        try:
            secs = int(a.get("seconds", 30))
        except (TypeError, ValueError):
            secs = 30
        return {"type": "timer", "seconds": max(1, min(MAX_TIMER, secs)), "label": str(a.get("label", ""))[:30].strip(),
                "popup": bool(a.get("popup", True)), "sound": bool(a.get("sound", False)),
                "again": "cancel" if a.get("again") == "cancel" else "restart"}
    if t == "launch":
        tgt = str(a.get("target", "")).strip()[:1000]
        return {"type": "launch", "target": tgt} if tgt else None
    if t == "media" and a.get("what") in MEDIA:
        return {"type": "media", "what": a["what"]}
    if t == "profile" and isinstance(a.get("what"), str) and a["what"]:
        return {"type": "profile", "what": a["what"][:60]}
    if t == "lights" and a.get("what") in ("toggle", "next_effect", "prev_effect", "bright_up", "bright_down"):
        return {"type": "lights", "what": a["what"]}
    return None


class Macros:
    """Owned by the tray service. intercept() runs inside the keyboard hook, so it only
    does dictionary lookups and hands work to a worker thread."""

    def __init__(self, on_app_action):
        self.on_app_action = on_app_action     # fn(kind, what) for profile and lighting actions
        self.learned = {}          # trigger code -> "M1"
        self.note = None           # fn(name, down, t): show a fired key in the live views
        self._keytrig = {}         # key code -> {frozenset(mods): name}
        self._chords = {}          # frozenset(mods) -> name (modifier-only triggers)
        self._mods = set()         # modifier codes held right now
        self._tap = None           # modifier-only tap in progress: {"peak", "t", "clean"}
        self._keyname = {}         # key code -> name it fired as, so its release matches
        self._learn_mods = []
        self.binds = {}            # "M1" -> action
        self.enabled = True
        self.learning = None       # macro key waiting to be learned
        self.learned_event = None  # (name, code, t) after a successful learn, for the UI
        self.fired = None          # (name, t): last macro key pressed, for the UI
        self._swallow_up = set()
        self._held = set()
        self._through = set()      # real keys whose press was passed on to Windows
        self._loops = {}           # name -> threading.Event that stops a running macro
        self._threads = []         # macro playback threads
        self._pressed = {}         # name -> the action its current press started
        self._holding = {}         # name -> keys a "hold" shortcut has down right now
        self._epoch = {}           # name -> bumped by stop(), so queued presses are dropped
        self._lock = threading.RLock()
        self._chord_lock = threading.RLock()  # never held while sending input
        self._timer = None         # waits to see whether a takeover trigger is being held
        self._engaged = None       # {"name", "mods", "act"} while one is held down
        self._loopheld = {}        # name -> keys a running macro has down
        self._lost = {}            # keys let go while locked, to let go again at unlock
        self.binds2 = {}           # the second layer: what each key does while the layer key is held
        self.layer_key = None      # "T7": the key that holds the second layer
        self.layer_down = False
        self.on_layer = None       # fn(bool)
        self.on_timer = None       # fn(name, action): a timer key was pressed
        self.on_rec = None         # fn(event, data): recording progress, for the popups
        self.on_recorded = None    # fn(name, action, layer2): a recorded macro is ready to store
        self.counters = {}         # {counter} values in text actions
        self.on_counter = None
        self._rec = None           # macro being recorded on the fly
        self._await = None         # a finished recording waiting for a key to be saved to
        self._q = queue.Queue()
        threading.Thread(target=self._worker, daemon=True, name="macros").start()

    # -------------------------------------------------------------- config
    def configure(self, learned_by_name, binds, enabled=True, binds2=None, layer_key=None):
        old, old2 = self.binds, self.binds2
        self.learned = {code: name for name, code in (learned_by_name or {}).items() if name in MACRO_KEYS and code}
        # A shortcut that only repeats what the key sends is left alone: the real keystroke
        # works everywhere, a simulated one doesn't.
        codes = {name: code for code, name in self.learned.items()}
        layer_key = layer_key if layer_key in codes else None

        def keep(src):
            return {n: a for n, a in (src or {}).items()
                    if n in MACRO_KEYS and a and n != layer_key and not (n in codes and same_as_trigger(a, codes[n]))}
        self.binds, self.binds2 = keep(binds), keep(binds2)
        if layer_key != self.layer_key or not enabled:
            self.layer_key = layer_key
            self._set_layer(False)
        keytrig, chords = {}, {}
        for code, name in self.learned.items():
            mods, key = parse_code(code)
            if key:
                keytrig.setdefault(key, {})[mods] = name
            elif mods:
                chords[mods] = name
        self._keytrig, self._chords = keytrig, chords
        self.enabled = enabled
        # Anything started by an action that changed, or by any action once macro keys are
        # off, is stopped and its keys released.
        for name in MACRO_KEYS:
            if not enabled or old.get(name) != self.binds.get(name) or old2.get(name) != self.binds2.get(name):
                if name in self._loops or name in self._holding or name in self._pressed:
                    self.stop(name)

    def reset(self, locked=False):
        """Stop everything and forget which keys are down, for locking and unlocking the
        PC: releases made or sent on the lock screen don't arrive, so what was let go on
        locking is let go again on unlocking."""
        for ks in list(self._holding.values()):
            self._lost.update(ks)
        for held in list(self._loopheld.values()):
            self._lost.update(dict(held))
        self._cancel_hold()
        with self._chord_lock:
            self._engaged, self._tap = None, None
            self._mods.clear()
        self._set_layer(False)
        if self._rec is not None or self._await:
            self._rec, self._await = None, None
            self._rec_event("cancel")
        self.stop()
        self._held.clear()
        self._through.clear()
        self._pressed.clear()
        self._keyname.clear()
        self._swallow_up.clear()
        if not locked and self._lost:
            send_keys([(vk, True, ext) for vk, ext in self._lost.items()])
            self._lost.clear()

    def active(self):
        """Whether the keyboard hook is needed for macros right now."""
        if self.learning or self._rec is not None or self._await:
            return True
        return self.enabled and (bool(self.layer_key) or
                                 any(self.binds.get(n) or self.binds2.get(n) for n in self.learned.values()))

    def _bind(self, name):
        """What a key does right now: its second-layer action while the layer key is held."""
        return (self.binds2 if self.layer_down else self.binds).get(name)

    def _chord_act(self, name):
        return LAYER_ACT if name == self.layer_key else self._bind(name)

    def _set_layer(self, on):
        if self.layer_down != on:
            self.layer_down = on
            if self.on_layer:
                try:
                    self.on_layer(on)
                except Exception:
                    pass

    def _rec_event(self, ev, data=None):
        if self.on_rec:
            try:
                self.on_rec(ev, data)
            except Exception:
                pass

    # ---- recording on the fly: a hotkey starts it, the same chord stops it, then the
    # next press of a macro key stores it there
    def rec_start(self, armed=True):
        if self._rec is not None:
            return
        self._await = None
        self._rec = {"steps": [], "down": set(), "mods": set(), "last": None, "armed": armed}
        self._rec_event("start")

    def rec_stop(self, trim=False):
        r, self._rec = self._rec, None
        if r is None:
            return 0
        steps = r["steps"]
        while trim and steps and steps[-1]["vk"] in CHORD_VK:     # the stop chord's own keys
            steps.pop()
        open_ = {}
        for s in steps:
            if s["up"]:
                open_.pop((s["vk"], s["ext"]), None)
            else:
                open_[(s["vk"], s["ext"])] = s
        for (vk, ext) in reversed(list(open_)):                    # never leave a key down in the macro
            steps.append({"vk": vk, "ext": ext, "up": True, "ms": 0})
        with self._chord_lock:
            self._mods.clear()
            self._tap = None
        n = sum(1 for s in steps if not s["up"])
        if n:
            self._await = {"steps": steps, "until": time.time() + 20}
            self._rec_event("stop", n)
        else:
            self._rec_event("empty")
        return n

    def rec_cancel(self):
        had = self._rec is not None or bool(self._await)
        self._rec, self._await = None, None
        if had:
            self._rec_event("cancel")

    def _record(self, kid, vk, down, now):
        """One keystroke while recording. Returns a name to swallow it, or None to let it pass."""
        r = self._rec
        if vk in (17, 162, 163):
            r["mods"].add("c") if down else r["mods"].discard("c")
        if vk in (18, 164, 165):
            r["mods"].add("a") if down else r["mods"].discard("a")
        if vk == 45 and not down:
            r["armed"] = True                       # the start chord's Insert key has come up
        if down:
            if kid in r["down"]:
                return "REC"                        # auto-repeat
            if vk == 27:
                self.rec_cancel()
                return "REC"
            if vk == 45 and r["armed"] and {"c", "a"} <= r["mods"]:
                self.rec_stop(trim=True)
                return "REC"
            if len(r["steps"]) >= MAX_STEPS:
                self.rec_stop()
                return "REC"
            r["down"].add(kid)
        elif kid in r["down"]:
            r["down"].discard(kid)
        else:
            return None                             # the release of a key pressed before recording began
        ms = 0 if r["last"] is None else max(0, min(MAX_DELAY_MS, int((now - r["last"]) * 1000)))
        r["last"] = now
        r["steps"].append({"vk": vk, "ext": kid.endswith(":1"), "up": not down, "ms": ms})
        return "REC"

    def _save_recorded(self, name):
        steps, self._await = self._await["steps"], None
        act = clean_action({"type": "macro", "steps": steps, "repeat": "once", "count": 1,
                            "timing": "recorded", "delay": 30})
        if act and self.on_recorded:
            self.on_recorded(name, act, self.layer_down)
            self._rec_event("saved", name)

    def learn(self, name):
        self.learning = name if name in MACRO_KEYS else None
        self._learn_t = time.time()
        self._learn_mods = []

    # -------------------------------------------------------------- hook side
    def intercept(self, kid, down):
        vk = int(kid.split(":")[0])
        is_mod = vk in MOD_VK
        now = time.time()
        if self._rec is not None:
            return self._record(kid, vk, down, now)
        if self._await:
            if now > self._await["until"]:
                self._await = None
                self._rec_event("timeout")
            elif down and vk == 27:
                self._await = None
                self._rec_event("cancel")
        if is_mod:
            r = self._track_mods(kid, down, now)
        elif down:
            self._mods_used()
        if self.learning:
            if now - self._learn_t > 20:
                self.learning = None
            elif self._learn(kid, down, is_mod, now):
                return None if is_mod else self.learning_done
        if is_mod:
            return r
        if down and kid in self._through:
            return None                     # auto-repeat of a key that was let through
        name = self._claim(kid, down, now)
        if name is None:
            if down:
                self._through.add(kid)
            else:
                self._through.discard(kid)
        return name

    def _claim(self, kid, down, now):
        """The macro key this event belongs to, or None to leave the key alone."""
        held = self._keyname.get(kid)
        if held in self._held:
            # A key that already fired is followed through to its release, even if the
            # profile or the bindings changed while it was down.
            if not down:
                self._held.discard(held)
                self._keyname.pop(kid, None)
                self._queue(held, False, self._pressed.pop(held, None))
                if held == self.layer_key:
                    self._set_layer(False)
            return held
        if not down and kid in self._swallow_up:
            self._swallow_up.discard(kid)
            return self._keyname.pop(kid, None) or self.learned.get(kid, "M?")
        if down:
            trig = self._keytrig.get(kid)
            if not trig:
                return None
            mods = frozenset(self._mods)
            name = trig.get(mods) or trig.get(frozenset())
            if not name and down:
                return None
            self._keyname[kid] = name
        else:
            name = self._keyname.get(kid)
            if not name:
                return None
        if not self.enabled:
            return None
        if down and self._await and name != self.layer_key:
            self._swallow_up.add(kid)               # this press stores the recording here
            self._save_recorded(name)
            return name
        if name == self.layer_key:
            if not down:
                return None
            self._set_layer(True)
            self._held.add(name)
            self._pressed[name] = LAYER_ACT
            self.fired = (name, now)
            return name
        act = self._bind(name)
        if not act:
            if not down:
                self._keyname.pop(kid, None)
            return None                         # unbound: the key works as it always did
        if not down:                            # a release with no press of ours behind it
            self._keyname.pop(kid, None)
            return None
        self._held.add(name)
        self._pressed[name] = act
        self.fired = (name, now)
        self._queue(name, True, act)
        return name

    def _queue(self, name, down, act):
        if act:
            self._q.put((name, down, act, self._epoch.get(name, 0)))

    # learning ------------------------------------------------------------
    def _learn(self, kid, down, is_mod, now):
        """Collect what a programmable key sends. True once learned."""
        if down and is_mod:
            if kid not in self._learn_mods:
                self._learn_mods.append(kid)
            return False
        if down:                                 # a real key: modifiers so far + this key
            code = "+".join(sorted(self._learn_mods) + [kid])
        elif is_mod and self._learn_mods:        # modifiers only, now being released
            code = "+".join(sorted(self._learn_mods))
        else:
            return False
        name, self.learning = self.learning, None
        self.learning_done = name
        self.learned = {c: n for c, n in self.learned.items() if n != name and c != code}
        self.learned[code] = name
        self.configure({n: c for c, n in self.learned.items()}, self.binds, self.enabled, self.binds2, self.layer_key)
        self.learned_event = (name, code, now)
        if not is_mod:
            self._swallow_up.add(kid)
            self._keyname[kid] = name
        self._tap = None                         # the learning press itself never fires
        return True

    # modifier-only triggers ----------------------------------------------
    def _mods_used(self):
        self._cancel_hold()
        if self._tap:
            self._tap["clean"] = False

    def _cancel_hold(self):
        t, self._timer = self._timer, None
        if t:
            t.cancel()

    def _arm_hold(self):
        """(Re)start the wait after a modifier goes down, if this combination takes over."""
        self._cancel_hold()
        if not self._tap or not self._tap["clean"] or not self.enabled or self.learning:
            return
        mods = frozenset(self._mods)
        name = self._chords.get(mods)
        act = name and self._chord_act(name)
        if act and act.get("takeover"):
            self._timer = threading.Timer(HOLD_AFTER, self._engage, (name, mods, act, self._tap))
            self._timer.daemon = True
            self._timer.start()

    def _engage(self, name, mods, act, tap):
        """The trigger has been held alone: let its modifiers go and hold the action down."""
        with self._chord_lock:
            if (self._tap is not tap or not tap["clean"] or frozenset(self._mods) != mods
                    or self._chord_act(name) is not act
                    or _mouse_clicked(0x0001)):        # clicked since; held from before is fine
                return
            if act is LAYER_ACT:
                self._set_layer(True)
            act = {**act, "hold": True}
            self._engaged = {"name": name, "mods": set(mods), "act": act}
            self._tap = None
            self.fired = (name, time.time())
            self._queue(name, True, {"type": "modsup", "mods": sorted(mods)})
            self._queue(name, True, act)
        if self.note:
            self.note(name, True, time.time())

    def _track_mods(self, kid, down, now):
        """Follow Ctrl/Shift/Alt/Win. Returns a name only to swallow an event: an Alt/Win
        release (replayed with a mask key so it doesn't open a menu), or anything from a
        modifier that a held "takeover" trigger has already let go of."""
        with self._chord_lock:
            e = self._engaged
            if e and kid in e["mods"]:
                if not down:
                    e["mods"].discard(kid)
                    self._mods.discard(kid)
                    if e["act"]:
                        self._queue(e["name"], False, e["act"])
                        e["act"] = None
                    if e["name"] == self.layer_key:
                        self._set_layer(False)
                    if not e["mods"]:
                        self._engaged = None
                return e["name"]
            if not down:
                # same lock block as the check above, so the hold timer can't slip between
                self._cancel_hold()
                self._mods.discard(kid)
        if down:
            if kid in self._mods:
                return None                     # auto-repeat
            if not self._mods:
                _mouse_clicked()                # reset the "clicked since" bits
                self._tap = {"peak": set(), "t": now, "clean": bool(self._chords)}
            self._mods.add(kid)
            if self._tap:
                self._tap["peak"] |= self._mods
            self._arm_hold()
            return None
        tap = self._tap
        if not tap or not tap["clean"]:
            if not self._mods:
                self._tap = None
            return None
        peak = frozenset(tap["peak"])
        name = self._chords.get(peak)
        act = name and self.enabled and name != self.layer_key and self._bind(name)
        saving = bool(name and self.enabled and self._await and name != self.layer_key)
        swallow = None
        if (act or saving) and int(kid.split(":")[0]) in MASK_VK:
            vk, ext = int(kid.split(":")[0]), kid.endswith(":1")
            send_keys([(VK_MASK, False, False), (VK_MASK, True, False), (vk, True, ext)])
            swallow = name
        if not self._mods:
            self._tap = None
            if saving and now - tap["t"] <= TAP_MAX and not _mouse_clicked():
                self._save_recorded(name)
            elif act and now - tap["t"] <= TAP_MAX and not _mouse_clicked():
                self.fired = (name, now)
                if self.note:
                    self.note(name, True, now)
                    self.note(name, False, now)
                self._queue(name, True, act)
                self._queue(name, False, act)
        return swallow

    # -------------------------------------------------------------- running
    def test(self, name):
        act = self._bind(name)
        if act:
            self._queue(name, True, act)
            self._queue(name, False, act)
            self.fired = (name, time.time())

    def stop(self, name=None, wait=False):
        """Stop running macros and let go of any key a macro key is holding down."""
        with self._lock:
            for n in ([name] if name else MACRO_KEYS):
                self._epoch[n] = self._epoch.get(n, 0) + 1
                ev = self._loops.pop(n, None)
                if ev:
                    ev.set()
                self._release(n)
        if wait:                                # quitting: let playback release its keys
            for t in list(self._threads):
                t.join(0.5)

    def _release(self, name):
        ks = self._holding.pop(name, None)
        if ks:
            send_keys([(vk, True, ext) for vk, ext in reversed(ks)])

    def _worker(self):
        while True:
            name, down, act, epoch = self._q.get()
            try:
                with self._lock:
                    if down and act["type"] != "modsup" and epoch != self._epoch.get(name, 0):
                        continue                # stopped before it got to run
                    if act["type"] != "launch":
                        self._run(name, down, act)
                        continue
                self._run(name, down, act)      # outside the lock: launching can take a while
            except Exception:
                pass

    def _run(self, name, down, act):
        t = act["type"]
        if t == "modsup":
            vks = [(int(m.split(":")[0]), m.endswith(":1")) for m in act["mods"]]
            if any(vk in MASK_VK for vk, _ in vks):     # so Alt/Win don't open a menu
                send_keys([(VK_MASK, False, False), (VK_MASK, True, False)])
            send_keys([(vk, True, ext) for vk, ext in vks])
            return
        if t == "layer":
            return
        if t in ("keys", "mouse"):
            if t == "keys":
                ks = [(k["vk"], k["ext"]) for k in act["keys"]]
            else:
                ks = [("left" if act["what"] == "double" else act["what"], False)]
            if act.get("hold"):                 # mirror the macro key: held while it is held
                self._release(name)
                if down:
                    self._holding[name] = ks
                    send_keys([(vk, False, ext) for vk, ext in ks])
            elif down and t == "mouse" and act["what"] in WHEEL:
                send_keys([(act["what"], False, False)])
            elif down:
                tap = [(vk, False, ext) for vk, ext in ks] + [(vk, True, ext) for vk, ext in reversed(ks)]
                send_keys(tap * 2 if t == "mouse" and act["what"] == "double" else tap)
            return
        if t == "macro":
            rep = act["repeat"]
            if rep == "held" and not down:
                self.stop(name)
            elif down:
                if rep == "toggle" and name in self._loops:
                    self.stop(name)
                    return
                self.stop(name)
                ev = threading.Event()
                self._loops[name] = ev
                th = threading.Thread(target=self._play, args=(name, act, ev), daemon=True)
                self._threads = [x for x in self._threads if x.is_alive()] + [th]
                th.start()
            return
        if not down:
            return
        if t == "timer":
            if self.on_timer:
                self.on_timer(name, act)
        elif t == "text":
            type_text(expand_text(act["text"], self.counters, self.on_counter))
        elif t == "media":
            vk = MEDIA[act["what"]]
            send_keys([(vk, False, True), (vk, True, True)])
        elif t == "launch":
            os.startfile(act["target"])
        elif t in ("profile", "lights"):
            self.on_app_action(t, act["what"])

    def _play(self, name, act, ev):
        held = self._loopheld[name] = {}
        loops = act["count"] if act["repeat"] == "once" else 10 ** 9
        try:
            for _ in range(loops):
                for s in act["steps"]:
                    if act["timing"] == "none":
                        ms = 0
                    else:                       # an explicit pause keeps its own length
                        ms = s["ms"] if act["timing"] == "recorded" or s.get("wait") else act["delay"]
                    if ms and ev.wait(ms / 1000):
                        return
                    if ev.is_set():
                        return
                    if s.get("wait"):
                        continue
                    code, ext = s.get("mouse") or s["vk"], s.get("ext", False)
                    send_keys([(code, s["up"], ext)])
                    if s["up"]:
                        held.pop(code, None)
                    elif code not in WHEEL:
                        held[code] = ext
                if act["repeat"] != "once" and ev.wait(0.01):
                    return
        finally:
            # never leave a key stuck down, however the macro ended
            send_keys([(vk, True, ext) for vk, ext in held.items()])
            held.clear()
            if self._loops.get(name) is ev:
                self._loops.pop(name, None)

    def running(self):
        return sorted(self._loops)
