"""Real-time lighting engine.

Synapse can only give the Anansi a static colour or spectrum cycling. This
engine renders effects in software at up to 120 fps and streams each frame to
the keyboard's RAM (NOSTORE) register, so the flash is never written while an
effect runs. Only changed frames are sent, so a static scene costs nothing.
"""
import colorsys
import ctypes
import functools
import math
import random
import re
import threading
import time

import anansi as A
import sources as S

kernel32 = ctypes.windll.kernel32


class _THROTTLE(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def _thread_eco(on):
    """EcoQoS for the calling thread: efficient cores/low clocks when idle, full speed when animating."""
    try:
        st = _THROTTLE(1, 1, 1 if on else 0)
        kernel32.SetThreadInformation(kernel32.GetCurrentThread(), 3, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass

# Effects that never change on their own: the engine sleeps until something changes.
STILL = {"static", "off", "hw_static", "hw_spectrum", "hw_breathing", "hw_blink"}

# ------------------------------------------------------------------ schema
def C(k, label, default):            return {"k": k, "type": "color", "label": label, "default": default}
def P(k, label, default, n=(2, 8)):  return {"k": k, "type": "palette", "label": label, "default": default, "min": n[0], "max": n[1]}
def R(k, label, default, lo, hi, step=1, unit=""):
    return {"k": k, "type": "range", "label": label, "default": default, "min": lo, "max": hi, "step": step, "unit": unit}
def SEL(k, label, default, opts):    return {"k": k, "type": "select", "label": label, "default": default, "options": opts}
def T(k, label, default):            return {"k": k, "type": "text", "label": label, "default": default}

RAZER = "#44d62c"
EFFECTS = {
    # ---- classic
    "static":   {"name": "Static", "group": "Classic", "icon": "static", "desc": "One solid colour.",
                 "params": [C("color", "Colour", RAZER)]},
    "breathe":  {"name": "Breathing", "group": "Classic", "icon": "breathe",
                 "desc": "A slow, smooth fade between two colours, with any speed you like.",
                 "params": [C("a", "Colour", RAZER), C("b", "Fade to", "#000000"),
                            R("period", "Breath length", 4, 0.4, 12, 0.1, "s"),
                            SEL("curve", "Curve", "sine", [["sine", "Sine"], ["ease", "Ease in-out"], ["sharp", "Sharp inhale"]])]},
    "spectrum": {"name": "Spectrum", "group": "Classic", "icon": "spectrum",
                 "desc": "Every hue in a loop. Unlike Synapse, you choose the speed and saturation.",
                 "params": [R("period", "Loop length", 12, 1, 120, 1, "s"), R("sat", "Saturation", 100, 0, 100, 1, "%"),
                            SEL("dir", "Direction", "fwd", [["fwd", "Forward"], ["rev", "Reverse"], ["pingpong", "Ping-pong"]])]},
    "cycle":    {"name": "Colour Cycle", "group": "Classic", "icon": "cycle",
                 "desc": "Steps through your own palette, holding and cross-fading each colour.",
                 "params": [P("colors", "Palette", ["#ff2a6d", "#05d9e8", "#44d62c", "#ffb300"]),
                            R("hold", "Hold", 1.2, 0, 10, 0.1, "s"), R("fade", "Cross-fade", 0.8, 0, 10, 0.1, "s"),
                            SEL("order", "Order", "seq", [["seq", "In order"], ["random", "Shuffle"]])]},
    # ---- dynamic
    "strobe":   {"name": "Strobe", "group": "Dynamic", "icon": "strobe",
                 "desc": "Hard flashes up to 30 per second. Single colour, alternating palette or random.",
                 "warn": "Fast flashing lights can trigger seizures in people with photosensitive epilepsy.",
                 "params": [P("colors", "Flash colours", ["#ffffff"], (1, 8)), R("hz", "Rate", 8, 0.5, 30, 0.5, "Hz"),
                            R("duty", "Flash length", 30, 5, 90, 1, "%"),
                            SEL("mode", "Colour mode", "cycle", [["cycle", "Alternate palette"], ["random", "Random from palette"], ["rainbow", "Random rainbow"]]),
                            C("bg", "Between flashes", "#000000")]},
    "police":   {"name": "Emergency", "group": "Dynamic", "icon": "police",
                 "desc": "Two-colour emergency-light patterns.",
                 "warn": "Flashing lights.",
                 "params": [C("a", "Colour A", "#ff0022"), C("b", "Colour B", "#0044ff"),
                            R("speed", "Speed", 1.5, 0.3, 5, 0.1, "x"),
                            SEL("style", "Pattern", "double", [["alt", "Alternate"], ["double", "Double flash"], ["quad", "Quad burst"]])]},
    "fire":     {"name": "Fire", "group": "Dynamic", "icon": "fire",
                 "desc": "Flickering embers with organic, never-repeating noise.",
                 "params": [C("hot", "Flame", "#ff7a00"), C("ember", "Embers", "#7a0800"),
                            R("intensity", "Flicker", 60, 0, 100, 1, "%"), R("speed", "Speed", 1, 0.2, 4, 0.1, "x")]},
    "storm":    {"name": "Thunderstorm", "group": "Dynamic", "icon": "storm",
                 "desc": "A dark sky lit by random, multi-stroke lightning strikes.",
                 "warn": "Bright flashes.",
                 "params": [C("sky", "Sky", "#0a0f3c"), C("flash", "Lightning", "#d9e6ff"),
                            R("rate", "Strikes per minute", 14, 1, 80, 1, "")]},
    "heartbeat": {"name": "Heartbeat", "group": "Dynamic", "icon": "heart",
                  "desc": "A lub-dub double pulse at any BPM.",
                  "params": [C("color", "Colour", "#ff1744"), R("bpm", "Heart rate", 70, 30, 200, 1, "BPM"),
                             R("floor", "Resting glow", 8, 0, 60, 1, "%")]},
    "aurora":   {"name": "Aurora", "group": "Dynamic", "icon": "aurora",
                 "desc": "Slow, drifting blends through a palette, like the northern lights.",
                 "params": [P("colors", "Palette", ["#00ffa3", "#00b3ff", "#7a2cff", "#00ff6a"]),
                            R("speed", "Drift speed", 1, 0.1, 5, 0.1, "x")]},
    "morse":    {"name": "Morse Beacon", "group": "Dynamic", "icon": "morse",
                 "desc": "Blinks any message in Morse code, on loop.",
                 "params": [T("text", "Message", "GG"), C("color", "Colour", RAZER), C("bg", "Background", "#000000"),
                            R("wpm", "Speed", 12, 4, 30, 1, "WPM")]},
    # ---- reactive
    "reactive": {"name": "Reactive", "group": "Reactive", "icon": "reactive", "needs": ["keys"],
                 "desc": "The keyboard flashes every time you press a key, then fades back.",
                 "params": [C("base", "Resting colour", "#001a05"), C("flash", "Flash colour", "#ffffff"),
                            R("decay", "Fade time", 350, 50, 2000, 10, "ms"),
                            SEL("mode", "Flash colour mode", "fixed", [["fixed", "Fixed"], ["rainbow", "Next hue each key"], ["random", "Random"]])]},
    "typing":   {"name": "Typing Heat", "group": "Reactive", "icon": "typing", "needs": ["keys"],
                 "desc": "Colour follows your live typing speed: cool when idle, blazing at full speed.",
                 "params": [C("cold", "Idle", "#0040ff"), C("warm", "Cruising", "#44d62c"), C("hot", "Blazing", "#ff1a1a"),
                            R("max", "Blazing at", 110, 30, 200, 5, "WPM")]},
    "audio":    {"name": "Audio Visualizer", "group": "Reactive", "icon": "audio", "needs": ["audio"],
                 "desc": "Listens to whatever your PC is playing and lights up to the music. No microphone.",
                 "params": [SEL("mode", "Style", "pulse", [["pulse", "Bass pulse"], ["level", "Volume meter"], ["spectrum", "Frequency colour"], ["beat", "Beat colour-change"], ["strobe", "Beat strobe"]]),
                            C("low", "Quiet colour", "#04001a"), C("high", "Loud colour", "#00e5ff"),
                            P("colors", "Beat palette", ["#ff2a6d", "#05d9e8", "#44d62c", "#f9f871"], (2, 8)),
                            R("gain", "Sensitivity", 100, 20, 300, 5, "%")]},
    "ambient":  {"name": "Screen Ambience", "group": "Reactive", "icon": "ambient", "needs": ["screen"],
                 "desc": "Matches the keyboard to the colours on your screen, like ambilight for your desk.",
                 "params": [R("boost", "Colour boost", 140, 50, 300, 5, "%"), R("smooth", "Smoothing", 60, 0, 95, 1, "%"),
                            R("floor", "Minimum brightness", 10, 0, 60, 1, "%")]},
    "cpu":      {"name": "System Load", "group": "Reactive", "icon": "cpu", "needs": ["cpu"],
                 "desc": "A live CPU meter: colour moves from calm to critical as load rises.",
                 "params": [C("low", "Idle", "#44d62c"), C("mid", "Busy", "#ffb300"), C("high", "Maxed", "#ff1a1a"),
                            R("pulse", "Pulse when maxed", 1, 0, 1, 1, "")]},
    # ---- nature
    "lava":     {"name": "Lava Lamp", "group": "Nature", "icon": "lava",
                 "desc": "Slow molten blobs that swell, merge and sink, glowing through the glass.",
                 "params": [P("colors", "Wax", ["#ff3d00", "#ff006e", "#ffbe0b"], (1, 6)), C("bg", "Glass", "#14000c"),
                            R("size", "Blob size", 55, 10, 100, 1, "%"), R("speed", "Speed", 1, 0.1, 4, 0.1, "x")]},
    "ocean":    {"name": "Ocean Swell", "group": "Nature", "icon": "ocean",
                 "desc": "Layered swells rolling between deep water and shallows, with whitecaps on the biggest crests.",
                 "params": [C("deep", "Deep water", "#001433"), C("shallow", "Shallows", "#00a6c7"), C("foam", "Foam", "#e8fbff"),
                            R("foam_amt", "Whitecaps", 50, 0, 100, 1, "%"), R("speed", "Swell speed", 1, 0.2, 4, 0.1, "x")]},
    "candle":   {"name": "Candlelight", "group": "Nature", "icon": "candle",
                 "desc": "A calm real-temperature flame (in Kelvin) that breathes, wavers, and gutters in the odd draught.",
                 "params": [R("kelvin", "Flame temperature", 1850, 1000, 4000, 50, "K"), R("flicker", "Flicker", 45, 0, 100, 1, "%"),
                            R("gusts", "Draughts per minute", 4, 0, 30, 1, "")]},
    "fireflies": {"name": "Fireflies", "group": "Nature", "icon": "fireflies",
                  "desc": "A summer night: fireflies glow up and fade at random, sometimes several at once.",
                  "params": [C("color", "Firefly", "#c8ff3a"), C("bg", "Night", "#000a04"),
                             R("rate", "Glows per minute", 30, 4, 120, 1, "")]},
    "nebula":   {"name": "Nebula", "group": "Nature", "icon": "nebula",
                 "desc": "Drifting through deep-space gas clouds while distant stars twinkle past.",
                 "params": [P("colors", "Gas clouds", ["#2a0845", "#6441a5", "#ff2a8a", "#0a1f5c"]), C("star", "Stars", "#fff6e0"),
                            R("twinkle", "Twinkles per minute", 24, 0, 120, 1, ""), R("speed", "Drift speed", 1, 0.1, 4, 0.1, "x")]},
    # ---- more dynamic
    "synthwave": {"name": "Synthwave", "group": "Dynamic", "icon": "synth",
                  "desc": "Retro neon sunset that pumps on every beat, with a grid-colour hit to close each bar.",
                  "params": [C("sun", "Sun", "#ff2a6d"), C("horizon", "Horizon", "#7b2cff"), C("grid", "Grid", "#05d9e8"),
                             R("bpm", "Tempo", 100, 60, 180, 1, "BPM")]},
    "glitch":   {"name": "Cyber Glitch", "group": "Dynamic", "icon": "glitch",
                 "desc": "A steady signal that randomly corrupts: colour-channel swaps, dropouts and data bursts. The LEDs glitch too (set them to Effect).",
                 "warn": "Short bursts of flashing.",
                 "params": [C("base", "Signal", "#00ff9c"), P("colors", "Corruption", ["#ff003c", "#00e5ff", "#ffffff", "#000000"], (1, 8)),
                            R("rate", "Glitches per minute", 10, 1, 60, 1, ""), R("intensity", "Intensity", 70, 10, 100, 1, "%")]},
    "chroma":   {"name": "Chromesthesia", "group": "Reactive", "icon": "chroma", "needs": ["audio"],
                 "desc": "Hear in colour: the pitch of whatever is playing sets the hue (bass red to treble violet), loudness the brightness, beats a spark.",
                 "params": [C("rest", "Silence", "#05010f"), R("sat", "Saturation", 100, 30, 100, 1, "%"),
                            R("smooth", "Smoothing", 55, 0, 95, 1, "%"), R("gain", "Sensitivity", 100, 20, 300, 5, "%")]},
    # ---- wellbeing
    "zen":      {"name": "Breathing Coach", "group": "Wellbeing", "icon": "zen",
                 "desc": "Guided breathing: breathe in as it brightens, hold, breathe out as it fades. Set the LEDs to Effect and green means in, red means out.",
                 "params": [SEL("pattern", "Pattern", "box", [["box", "Box 4-4-4-4"], ["478", "Relax 4-7-8"], ["coherent", "Coherent 5.5"], ["calm", "Calm 4-6"]]),
                            C("inhale", "Inhale", "#00d1ff"), C("exhale", "Exhale", "#3a0ca3"), R("depth", "Fade down to", 8, 0, 60, 1, "%")]},
    "focus":    {"name": "Focus Timer", "group": "Wellbeing", "icon": "focus", "rate": 10,
                 "desc": "A Pomodoro timer on your keyboard: the light slowly drains as focus time runs out, celebrates, then breathes softly through the break.",
                 "params": [R("work", "Focus", 25, 1, 90, 1, "min"), R("rest", "Break", 5, 1, 30, 1, "min"),
                            C("focus", "Focus colour", "#ff9e3d"), C("brk", "Break colour", "#2ec4ff"), R("dim", "Drains down to", 15, 0, 80, 1, "%")]},
    # ---- onboard (hardware; persists without the app)
    "hw_static":   {"name": "Onboard Static", "group": "Onboard", "icon": "chip", "hw": "static",
                    "desc": "Runs on the keyboard itself. Keeps working with this app closed or on another PC.",
                    "params": [C("color", "Colour", RAZER)]},
    "hw_spectrum": {"name": "Onboard Spectrum", "group": "Onboard", "icon": "chip", "hw": "spectrum",
                    "desc": "The keyboard's built-in spectrum cycle. Runs without this app.", "params": []},
    "hw_breathing": {"name": "Onboard Breathing", "group": "Onboard", "icon": "chip", "hw": "breathing",
                     "desc": "Hidden firmware mode Synapse never exposed: hardware pulsing. Runs without this app.",
                     "params": [C("color", "Colour", RAZER)]},
    "hw_blink":    {"name": "Onboard Blink", "group": "Onboard", "icon": "chip", "hw": "blink",
                    "desc": "Hidden firmware blink mode. Runs without this app.",
                    "params": [C("color", "Colour", RAZER)]},
    "off":      {"name": "Lights Off", "group": "Classic", "icon": "off", "desc": "Backlight off.", "params": []},
}
GROUPS = ["Classic", "Dynamic", "Nature", "Reactive", "Wellbeing", "Onboard"]

INDICATOR_MODES = [
    ["off", "Off"], ["on", "Always on"], ["blink", "Slow blink"], ["caps", "Caps Lock"],
    ["num", "Num Lock"], ["scroll", "Scroll Lock"], ["keys", "Flash on keypress"],
    ["beat", "Music beat"], ["cpu", "CPU over 80%"], ["sync", "Follow backlight"],
    ["typing", "Typing fast (60+ WPM)"], ["fx", "Effect controls it"],
]


def defaults(eid):
    return {p["k"]: p["default"] for p in EFFECTS[eid]["params"]}


HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _number(v):
    """v as a finite float, or None. Booleans count (toggles are stored as 0/1)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def clean_params(eid, params):
    """The valid settings in params for effect eid, checked against its schema.

    Unknown keys and values of the wrong kind are dropped (the default then applies):
    colours must be #rrggbb, palettes lists of such colours within the allowed length,
    ranges numbers (clamped to min..max), selects one of their options and text a short
    string. Everything that reaches the engine or the window goes through here, so a
    profile file can't smuggle HTML or a wrong type into either."""
    out = {}
    if eid not in EFFECTS or not isinstance(params, dict):
        return out
    for x in EFFECTS[eid]["params"]:
        k, t = x["k"], x["type"]
        if k not in params:
            continue
        v = params[k]
        if t == "color":
            if isinstance(v, str) and HEX_COLOR.fullmatch(v):
                out[k] = v
        elif t == "palette":
            if isinstance(v, list):
                cols = [c for c in v if isinstance(c, str) and HEX_COLOR.fullmatch(c)][:x["max"]]
                if len(cols) >= x["min"]:
                    out[k] = cols
        elif t == "range":
            f = _number(v)
            if f is not None:
                f = max(x["min"], min(x["max"], f))
                out[k] = int(f) if float(f).is_integer() and isinstance(x["step"], int) else f
        elif t == "select":
            if v in [o[0] for o in x["options"]]:
                out[k] = v
        elif t == "text":
            if isinstance(v, str):
                out[k] = v[:40]
    return out


# ------------------------------------------------------------------ colour helpers
@functools.lru_cache(maxsize=512)
def hex2rgb(h):
    """'#rrggbb' (or '#rgb') -> (r, g, b). Cached: effects look their colours up on
    every frame, and there are only ever a handful of distinct ones."""
    h = (h or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (0, 0, 0)


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def scale(c, k):
    return tuple(v * k for v in c)


def hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (r * 255, g * 255, b * 255)


def palette_at(cols, x):
    """Smoothly sample a looping palette at position x (in palette entries)."""
    n = len(cols)
    i = int(math.floor(x)) % n
    f = x - math.floor(x)
    f = f * f * (3 - 2 * f)
    return mix(cols[i], cols[(i + 1) % n], f)


def kelvin(k):
    """Colour of a black-body light source (Tanner Helland's fit)."""
    t = max(1000, min(40000, k)) / 100
    r = 255 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    return tuple(max(0.0, min(255.0, v)) for v in (r, g, b))


def _sparks(st, key, t, per_min, dur=(0.5, 1.4), amp=(0.4, 1.0)):
    """Random events (stars, fireflies...): returns the summed envelope at time t."""
    lst = st.setdefault(key, [])
    nxt = st.get(key + "_n")
    if nxt is None or nxt < t - 5:
        nxt = t + random.expovariate(max(per_min, 0.01) / 60)
    while per_min > 0 and t >= nxt:
        lst.append((nxt, random.uniform(*dur), random.uniform(*amp)))
        nxt += random.expovariate(per_min / 60)
    st[key + "_n"] = nxt
    k = 0.0
    keep = []
    for s0, d, a in lst:
        u = (t - s0) / d
        if u < 1:
            keep.append((s0, d, a))
            k += a * ((u / 0.35) ** 2 if u < 0.35 else ((1 - u) / 0.65) ** 1.6)
    st[key] = keep
    return min(1.0, k)


BREATH = {"box": [("in", 4), ("hold", 4), ("out", 4), ("rest", 4)], "478": [("in", 4), ("hold", 7), ("out", 8)],
          "coherent": [("in", 5.5), ("out", 5.5)], "calm": [("in", 4), ("out", 6)]}


class Noise1D:
    def __init__(self, seed=None):
        rnd = random.Random(seed)
        self.v = [rnd.random() for _ in range(256)]

    def __call__(self, x):
        i = int(math.floor(x))
        f = x - i
        f = f * f * (3 - 2 * f)
        a, b = self.v[i & 255], self.v[(i + 1) & 255]
        return a + (b - a) * f


MORSE = {"A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....",
         "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.",
         "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
         "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
         "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----."}


def morse_timeline(text):
    """List of (on, units)."""
    out = []
    for w, word in enumerate(text.upper().split()):
        if w:
            out.append((False, 7))
        for li, ch in enumerate(word):
            code = MORSE.get(ch)
            if not code:
                continue
            if li:
                out.append((False, 3))
            for si, s in enumerate(code):
                if si:
                    out.append((False, 1))
                out.append((True, 1 if s == "." else 3))
    out.append((False, 10))
    return out or [(False, 1)]


# ------------------------------------------------------------------ engine
class Engine:
    def __init__(self, dev: A.Anansi, keys: S.KeyHook):
        self.dev = dev
        self.bootloader = False
        self.on_bootloader = None          # called once when the keyboard turns up in its bootloader
        self.keys = keys
        self.audio = S.Audio()
        self.screen = S.Screen()
        self.cpu = S.Cpu()
        self.effect = "static"
        self.params = defaults("static")
        self.brightness = 100
        self.gamma = True
        self.fps = 60
        self.indicators = {"macro": "off", "game": "off"}
        self.gaming = False           # gaming mode lights the green LED, as Synapse did
        self.onboard = {"mode": "static", "color": RAZER, "brightness": 100}
        self.paused_reason = None
        self.override = None          # (rgb, until, style) e.g. a "find my keyboard" flash
        self.onair = None             # (rgb, style): the on-air light, while the microphone is in use
        self.timer_led = None         # perf_counter time until which the macro LED blinks for a running timer
        self._fx_led = {}             # LEDs an effect wants lit (indicator mode "fx")
        self._fx_fast = False         # a slow-paced effect asking for full frame rate right now
        self.fx_status = None         # short live status line (timers, breathing phase)
        self.night = None             # {"start": h, "end": h, "dim": %, "warm": %} or None
        self.current = (0, 0, 0)      # last colour sent (after brightness)
        self.raw = (0, 0, 0)
        self.led_state = {"macro": False, "game": False}
        self.fps_real = 0.0
        self._sent = None
        self._sent_led = {}
        self._hw_applied = None
        self._t0 = time.perf_counter()
        self._st = {}                 # per-effect state
        self._reactive = 0.0
        self._react_color = (255, 255, 255)
        self._hue = random.random()
        self._key_flash = 0.0
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self.animating = False
        self._stop = False
        self._dirty_init = True
        keys.listeners.append(self._on_key)
        threading.Thread(target=self._run, daemon=True, name="engine").start()

    # ---------------------------------------------------------------- control
    def configure(self, effect=None, params=None, brightness=None, indicators=None, gamma=None, fps=None):
        with self._lock:
            if effect and effect in EFFECTS and effect != self.effect:
                self.effect = effect
                self._st = {}
                self._fx_led = {}
                self.fx_status = None
                self._hw_applied = None
            if params is not None:
                base = defaults(self.effect)
                base.update(clean_params(self.effect, params))
                if base != self.params:
                    self._hw_applied = None
                self.params = base
            if brightness is not None:
                self.brightness = max(0, min(100, float(brightness)))
                self._hw_applied = None
            if indicators is not None:
                self.indicators.update(indicators)
            if gamma is not None:
                self.gamma = bool(gamma)
            if fps:
                self.fps = int(fps)
        self._wake.set()

    def flash(self, rgb=(255, 255, 255), secs=1.2, style="strobe"):
        self.override = (rgb, time.perf_counter() + secs, style, secs)
        self._wake.set()

    def wake(self):
        self._wake.set()

    def resync(self):
        self._sent = None
        self._sent_led = {}
        self._hw_applied = None
        self._dirty_init = True
        self._wake.set()

    def _on_key(self, kid):
        self._reactive = 1.0
        self._key_flash = 1.0
        if not self.needs_keys():
            # Nothing on screen reacts to keys (a still effect, no keypress indicator):
            # don't spend 0.6 s at full frame rate on every keystroke for nothing.
            return
        self._busy_until = time.perf_counter() + 0.6
        self._wake.set()
        m = self.params.get("mode")
        if self.effect == "reactive":
            if m == "rainbow":
                self._hue = (self._hue + 0.083) % 1
                self._react_color = hsv(self._hue)
            elif m == "random":
                self._react_color = hsv(random.random())
            else:
                self._react_color = hex2rgb(self.params.get("flash"))

    # ---------------------------------------------------------------- render
    def render(self, t, dt):
        e, p = self.effect, self.params
        st = self._st
        if e == "off":
            return (0, 0, 0)
        if e in ("static", "hw_static", "hw_breathing", "hw_blink"):
            c = hex2rgb(p.get("color", RAZER))
            if e == "hw_breathing":
                return scale(c, 0.5 - 0.5 * math.cos(t * 2 * math.pi / 3.5))
            if e == "hw_blink":
                return c if (t % 1.0) < 0.5 else (0, 0, 0)
            return c
        if e == "hw_spectrum":
            return hsv(t / 8)
        if e == "breathe":
            ph = (t / p["period"]) % 1.0
            if p["curve"] == "ease":
                x = ph * 2 if ph < .5 else 2 - ph * 2
                k = x * x * (3 - 2 * x)
            elif p["curve"] == "sharp":
                k = min(1, ph / 0.2) if ph < 0.2 else (1 - (ph - 0.2) / 0.8) ** 2
            else:
                k = 0.5 - 0.5 * math.cos(ph * 2 * math.pi)
            return mix(hex2rgb(p["b"]), hex2rgb(p["a"]), k)
        if e == "spectrum":
            x = t / p["period"]
            if p["dir"] == "rev":
                x = -x
            elif p["dir"] == "pingpong":
                x = abs(((x / 2) % 1.0) * 2 - 1)
            return hsv(x, p["sat"] / 100)
        if e == "cycle":
            cols = [hex2rgb(c) for c in p["colors"]] or [(0, 0, 0)]
            seg = max(0.05, p["hold"] + p["fade"])
            n = int(t // seg)
            if p["order"] == "random":
                if st.get("n") != n:
                    st["n"] = n
                    st["a"] = st.get("b", random.randrange(len(cols)))
                    choices = [i for i in range(len(cols)) if i != st["a"]] or [0]
                    st["b"] = random.choice(choices)
                ia, ib = st["a"], st["b"]
            else:
                ia, ib = n % len(cols), (n + 1) % len(cols)
            f = t - n * seg
            k = 0 if f < p["hold"] else (f - p["hold"]) / max(p["fade"], 1e-3)
            k = k * k * (3 - 2 * k)
            return mix(cols[ia], cols[ib], k)
        if e == "strobe":
            cols = [hex2rgb(c) for c in p["colors"]] or [(255, 255, 255)]
            per = 1 / p["hz"]
            n = int(t // per)
            on = (t % per) < per * p["duty"] / 100
            if not on:
                return hex2rgb(p["bg"])
            if st.get("n") != n:
                st["n"] = n
                if p["mode"] == "random":
                    st["c"] = random.choice(cols)
                elif p["mode"] == "rainbow":
                    st["c"] = hsv(random.random())
                else:
                    st["c"] = cols[n % len(cols)]
            return st["c"]
        if e == "police":
            a, b = hex2rgb(p["a"]), hex2rgb(p["b"])
            sp = p["speed"]
            if p["style"] == "alt":
                return a if (t * sp * 2) % 2 < 1 else b
            seq = {"double": [a, 0, a, 0, 0, b, 0, b, 0, 0], "quad": [a, 0, a, 0, a, 0, a, 0, 0, b, 0, b, 0, b, 0, b, 0, 0]}[p["style"]]
            step = int(t * sp * 12) % len(seq)
            return seq[step] or (0, 0, 0)
        if e == "fire":
            if "n" not in st:
                st["n"], st["m"] = Noise1D(), Noise1D()
            x = t * 6 * p["speed"]
            fl = 0.65 * st["n"](x) + 0.35 * st["m"](x * 3.7)
            k = 1 - (p["intensity"] / 100) * (1 - fl)
            heat = max(0, min(1, fl * 1.25 - 0.1))
            return scale(mix(hex2rgb(p["ember"]), hex2rgb(p["hot"]), heat), 0.35 + 0.65 * k)
        if e == "storm":
            sky = hex2rgb(p["sky"])
            if "next" not in st:
                st["next"], st["strokes"] = t + 1, []
            if t >= st["next"]:
                st["strokes"] = []
                s = t
                for _ in range(random.randint(1, 4)):
                    st["strokes"].append((s, random.uniform(0.04, 0.12), random.uniform(0.5, 1)))
                    s += random.uniform(0.06, 0.25)
                st["next"] = t + random.expovariate(p["rate"] / 60)
            k = 0.0
            for s, d, amp in st["strokes"]:
                if s <= t < s + d * 3:
                    k = max(k, amp * math.exp(-(t - s) / d))
            amb = 0.85 + 0.15 * math.sin(t * 0.4)
            return mix(scale(sky, amb), hex2rgb(p["flash"]), k)
        if e == "heartbeat":
            ph = (t * p["bpm"] / 60) % 1.0
            def bump(c, w):
                return math.exp(-((ph - c) / w) ** 2)
            k = max(bump(0.08, 0.05), 0.65 * bump(0.28, 0.06))
            f = p["floor"] / 100
            return scale(hex2rgb(p["color"]), f + (1 - f) * k)
        if e == "aurora":
            if "n" not in st:
                st["n"], st["m"] = Noise1D(), Noise1D()
            cols = [hex2rgb(c) for c in p["colors"]] or [(0, 0, 0)]
            x = t * 0.12 * p["speed"]
            pos = st["n"](x) * len(cols) * 2 + x
            v = 0.55 + 0.45 * st["m"](x * 1.7 + 30)
            return scale(palette_at(cols, pos), v)
        if e == "morse":
            key = (p["text"], p["wpm"])
            if st.get("key") != key:
                st["key"], st["tl"] = key, morse_timeline(p["text"])
                st["total"] = sum(u for _, u in st["tl"])
            unit = 1.2 / p["wpm"]
            pos = (t / unit) % st["total"]
            acc = 0
            for on, u in st["tl"]:
                acc += u
                if pos < acc:
                    return hex2rgb(p["color"]) if on else hex2rgb(p["bg"])
            return hex2rgb(p["bg"])
        if e == "reactive":
            k = self._reactive
            k = k * k
            return mix(hex2rgb(p["base"]), self._react_color, k)
        if e == "typing":
            w = self.keys.wpm()
            target = min(1.0, w / p["max"])
            st["v"] = st.get("v", 0) + (target - st.get("v", 0)) * min(1, dt * 2.5)
            v = st["v"]
            c = mix(hex2rgb(p["cold"]), hex2rgb(p["warm"]), v * 2) if v < .5 else mix(hex2rgb(p["warm"]), hex2rgb(p["hot"]), v * 2 - 1)
            return c
        if e == "audio":
            a = self.audio
            a.want()
            g = p["gain"] / 100
            lo, hi = hex2rgb(p["low"]), hex2rgb(p["high"])
            m = p["mode"]
            if m == "pulse":
                return mix(lo, hi, min(1, (a.bass ** 1.6) * g * 1.2))
            if m == "level":
                return mix(lo, hi, min(1, a.level * g))
            if m == "spectrum":
                tot = a.bass + a.mid + a.treble + 1e-6
                hue = (0.0 * a.bass + 0.33 * a.mid + 0.66 * a.treble) / tot
                return hsv(hue, 1, min(1, (0.15 + a.level) * g))
            cols = [hex2rgb(c) for c in p["colors"]]
            if a.beat > 0.95 and t - st.get("lb", 0) > 0.12:
                st["lb"] = t
                st["i"] = (st.get("i", 0) + 1) % len(cols)
            c = cols[st.get("i", 0) % len(cols)]
            if m == "beat":
                return scale(c, 0.35 + 0.65 * min(1, a.level * g))
            return scale(c, min(1, a.beat ** 2 * g))          # strobe
        if e == "ambient":
            r = self.screen.sample()
            mx = max(r) or 1
            mean = sum(r) / 3
            b = p["boost"] / 100
            c = tuple(max(0, mean + (v - mean) * b) for v in r)
            if max(c) > 0:
                c = scale(c, min(255 / max(c), 1.0 + (b - 1) * 0.5) if mx > 10 else 1)
            fl = p["floor"] / 100 * 255
            if max(c) < fl:
                c = scale(c, fl / max(max(c), 1)) if max(c) > 1 else (fl, fl, fl)
            prev = st.get("c", c)
            s = p["smooth"] / 100
            k = 1 - s ** (dt * 30)
            c = mix(prev, c, k)
            st["c"] = c
            return c
        if e == "cpu":
            l = self.cpu.sample()
            c = mix(hex2rgb(p["low"]), hex2rgb(p["mid"]), l * 2) if l < .5 else mix(hex2rgb(p["mid"]), hex2rgb(p["high"]), l * 2 - 1)
            if p["pulse"] and l > 0.85:
                c = scale(c, 0.6 + 0.4 * math.sin(t * 9))
            return c
        if e == "lava":
            if "n" not in st:
                st["n"] = [Noise1D() for _ in range(6)]
            cols = [hex2rgb(c) for c in p["colors"]] or [(255, 60, 0)]
            x = t * 0.09 * p["speed"]
            g = p["size"] / 100
            acc = list(hex2rgb(p["bg"]))
            for i, c in enumerate(cols):
                v = st["n"][i % 6](x * (1 + i * 0.27) + i * 41.3)
                k = max(0.0, (v - (1 - g)) / max(g, 0.05)) ** 1.6
                for j in range(3):
                    acc[j] += c[j] * k
            m = max(acc)
            return tuple(a * 255 / m for a in acc) if m > 255 else tuple(acc)
        if e == "ocean":
            sp = p["speed"]
            sw = 0.5 * math.sin(t * 0.9 * sp) + 0.3 * math.sin(t * 0.53 * sp + 1.3) + 0.2 * math.sin(t * 1.71 * sp + 0.7)
            s01 = 0.5 + 0.5 * sw
            c = mix(hex2rgb(p["deep"]), hex2rgb(p["shallow"]), s01 ** 1.3)
            if s01 > 0.84 and p["foam_amt"]:
                if "n" not in st:
                    st["n"] = Noise1D()
                f = ((s01 - 0.84) / 0.16) ** 2 * p["foam_amt"] / 100 * (0.55 + 0.45 * st["n"](t * 9))
                c = mix(c, hex2rgb(p["foam"]), f)
            return c
        if e == "candle":
            if "n" not in st:
                st["n"], st["m"], st["f"] = Noise1D(), Noise1D(), Noise1D()
            fl = 0.6 * st["n"](t * 2.1) + 0.4 * st["m"](t * 6.8)
            k = 1 - p["flicker"] / 100 * (1 - fl) * 0.9
            gust = 0.0
            g0 = st.get("g0")
            if g0 is None or t > g0 + 6 or t < g0 - 600:
                st["g0"] = g0 = t + (random.expovariate(p["gusts"] / 60) if p["gusts"] else 1e9)
            if g0 <= t < g0 + 1.4:
                u = (t - g0) / 1.4
                gust = math.sin(math.pi * u) * (0.45 + 0.35 * st["f"](t * 22))
            elif t >= g0 + 1.4:
                st["g0"] = t + (random.expovariate(p["gusts"] / 60) if p["gusts"] else 1e9)
            k = max(0.05, k * (1 - gust))
            return scale(kelvin(p["kelvin"] - (1 - k) * 500), k)
        if e == "fireflies":
            k = _sparks(st, "fly", t, p["rate"], (0.7, 1.8), (0.35, 1.0))
            return mix(hex2rgb(p["bg"]), hex2rgb(p["color"]), k)
        if e == "nebula":
            if "n" not in st:
                st["n"], st["m"] = Noise1D(), Noise1D()
            cols = [hex2rgb(c) for c in p["colors"]] or [(40, 0, 80)]
            x = t * 0.07 * p["speed"]
            base = scale(palette_at(cols, st["n"](x) * len(cols) * 1.6 + x * 0.4), 0.5 + 0.5 * st["m"](x * 2.3 + 9))
            k = _sparks(st, "star", t, p["twinkle"], (0.25, 0.9), (0.3, 0.9))
            return mix(base, hex2rgb(p["star"]), k * 0.85)
        if e == "synthwave":
            beat = t * p["bpm"] / 60
            ph = beat % 1.0
            kick = math.exp(-ph * 5.5)
            sun, hor = hex2rgb(p["sun"]), hex2rgb(p["horizon"])
            sweep = 0.5 + 0.5 * math.sin(t * 0.31)
            base = mix(hor, sun, sweep * 0.6)
            if int(beat) % 4 == 3:
                return mix(scale(base, 0.5), hex2rgb(p["grid"]), kick)
            return scale(mix(base, sun, kick * 0.7), 0.42 + 0.58 * kick)
        if e == "glitch":
            base = hex2rgb(p["base"])
            cols = [hex2rgb(c) for c in p["colors"]] or [(255, 255, 255)]
            b0 = st.get("b0")
            if b0 is None or t < b0 - 600:
                st["b0"] = b0 = t + random.expovariate(p["rate"] / 60)
            blen = st.setdefault("blen", 0.3)
            if b0 <= t < b0 + blen:
                self._fx_fast = True
                fr = int(t * random.choice((12, 20, 30)))
                if st.get("fr") != fr:
                    st["fr"] = fr
                    if random.random() < p["intensity"] / 100:
                        kind = random.random()
                        if kind < 0.35:
                            st["c"] = random.choice(cols)
                        elif kind < 0.6:
                            st["c"] = (base[1], base[2], base[0]) if random.random() < .5 else (base[2], base[0], base[1])
                        elif kind < 0.8:
                            st["c"] = (0, 0, 0)
                        else:
                            st["c"] = tuple(min(255, v * 1.8 + 40) for v in base)
                    else:
                        st["c"] = base
                    self._fx_led = {"macro": random.random() < .5, "game": random.random() < .5}
                return st["c"]
            if t >= b0 + blen:
                st["b0"] = t + random.expovariate(p["rate"] / 60)
                st["blen"] = random.uniform(0.08, 0.6)
                self._fx_led = {"macro": False, "game": True}
            return scale(base, 0.94 + 0.06 * math.sin(t * 50))
        if e == "chroma":
            a = self.audio
            a.want()
            bands = a.bands or [0.0] * 16
            tot = sum(bands) + 1e-6
            cen = sum(i * b for i, b in enumerate(bands)) / tot / max(1, len(bands) - 1)
            target = min(0.8, max(0.0, (cen - 0.08) * 1.25)) * 0.82
            h = st.get("h", target)
            k = 1 - (p["smooth"] / 100) ** (dt * 30 + 1e-6) if p["smooth"] else 1
            h += (target - h) * k
            st["h"] = h
            v = min(1.0, (a.level * p["gain"] / 100) ** 0.8)
            vv = st.get("v", 0.0)
            vv += (v - vv) * min(1.0, dt * (14 if v > vv else 5))
            st["v"] = vv
            c = mix(hex2rgb(p["rest"]), hsv(h, p["sat"] / 100), vv)
            return mix(c, (255, 255, 255), min(0.4, a.beat ** 2 * 0.4))
        if e == "zen":
            seq = BREATH.get(p["pattern"], BREATH["box"])
            total = sum(d for _, d in seq)
            u = t % total
            ease = lambda x: x * x * (3 - 2 * x)
            lo = p["depth"] / 100
            ci, ce = hex2rgb(p["inhale"]), hex2rgb(p["exhale"])
            for name, d in seq:
                if u < d:
                    f = u / d
                    left = math.ceil(d - u)
                    break
                u -= d
            else:
                name, f, left = seq[0][0], 0.0, seq[0][1]
            if name == "in":
                k = ease(f)
                self.fx_status = f"Breathe in · {left}"
            elif name == "hold":
                k = 1.0
                self.fx_status = f"Hold · {left}"
            elif name == "out":
                k = 1 - ease(f)
                self.fx_status = f"Breathe out · {left}"
            else:
                k = 0.0
                self.fx_status = f"Rest · {left}"
            self._fx_led = {"game": name in ("in", "hold"), "macro": name == "out"}
            c = mix(ce, ci, k)
            shimmer = 0.96 + 0.04 * math.sin(t * 2.6) if name == "hold" else 1
            return scale(c, (lo + (1 - lo) * k) * shimmer)
        if e == "focus":
            W, Rm = p["work"] * 60, p["rest"] * 60
            if "t0" not in st:
                st["t0"] = t
            u = (t - st["t0"]) % (W + Rm)
            mmss = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
            if u < W:
                left = W - u
                self.fx_status = f"Focus · {mmss(left)} left"
                self._fx_led = {"game": True, "macro": False}
                lo = p["dim"] / 100
                k = lo + (1 - lo) * (1 - u / W)
                if left < 60:
                    self._fx_fast = True
                    k *= 0.75 + 0.25 * math.cos(t * math.pi)
                return scale(hex2rgb(p["focus"]), k)
            u -= W
            if u < 3:
                self._fx_fast = True
                self.fx_status = "Focus done!"
                self._fx_led = {"game": int(t * 8) % 2 == 0, "macro": int(t * 8) % 2 == 1}
                return hsv(t * 1.5, 1, 1 - u / 3 * 0.4)
            self.fx_status = f"Break · {mmss(Rm - u)} left"
            self._fx_led = {"game": False, "macro": True}
            return scale(hex2rgb(p["brk"]), 0.45 + 0.4 * (0.5 - 0.5 * math.cos(u * 2 * math.pi / 6)))
        return (0, 0, 0)

    def night_shift(self, c):
        """Dim and warm the light late at night (smooth 30-minute ramps at each end)."""
        n = self.night
        if not n:
            return c
        lt = time.localtime()
        h = lt.tm_hour + lt.tm_min / 60 + lt.tm_sec / 3600
        a, b = n["start"], n["end"]
        if a == b:
            return c
        dur = (b - a) % 24
        x = (h - a) % 24                    # hours since night began
        if x >= dur + 0.5 and x < 23.5:
            return c
        if x >= 23.5:
            f = (x - 23.5) / 0.5            # ramping in before the start time
        elif x > dur:
            f = 1 - (x - dur) / 0.5         # ramping out after the end time
        else:
            f = 1.0
        f = f * f * (3 - 2 * f)
        w = n["warm"] / 100 * f
        k = 1 - (1 - n["dim"] / 100) * f
        return (c[0] * k, c[1] * (1 - 0.38 * w) * k, c[2] * (1 - 0.85 * w) * k)

    def _cooldown_led(self):
        """A running timer key blinks the macro LED, faster for its last five seconds."""
        end = self.timer_led
        if not end:
            return None
        now = time.perf_counter()
        if now >= end:
            self.timer_led = None
            return None
        period = 0.5 if end - now > 5 else 0.15
        return (now % (2 * period)) < period

    def render_indicator(self, mode, t, lit, name=None):
        if mode == "fx":
            return bool(self._fx_led.get(name))
        if mode == "on":
            return True
        if mode == "blink":
            return (t % 1.6) < 0.8
        if mode in ("caps", "num", "scroll"):
            return S.lock_states()[mode]
        if mode == "keys":
            return self._key_flash > 0.5
        if mode == "beat":
            self.audio.want()
            return self.audio.beat > 0.5
        if mode == "cpu":
            return self.cpu.sample() > 0.8
        if mode == "sync":
            return lit
        if mode == "typing":
            return self.keys.wpm() >= 60
        return False

    # ---------------------------------------------------------------- loop
    def needs_keys(self):
        return self.effect in ("reactive", "typing") or any(m in ("keys", "typing") for m in self.indicators.values())

    def _pace(self):
        """How long the loop may sleep: None = animate at full frame rate,
        otherwise seconds to sleep (woken early by any change or keypress)."""
        if self.override or time.perf_counter() < getattr(self, "_busy_until", 0):
            return None
        if self.onair and self.onair[1] != "solid" and not self.paused_reason:
            return None
        e = self.effect
        rate = EFFECTS[e].get("rate")
        if rate and not self.paused_reason:
            return None if self._fx_fast else 1 / rate
        if not self.paused_reason and e not in STILL:
            if e == "reactive" and self._reactive <= 0:
                pass
            elif e == "typing" and self.keys.wpm() == 0 and self._st.get("v", 0) < 0.002:
                pass
            else:
                return None
        wait = 2.0
        if self.timer_led and not self.paused_reason:
            wait = 0.07
        for m in (() if self.paused_reason else self.indicators.values()):
            if m == "beat" or (m == "sync" and e not in STILL):
                return None
            if m in ("cpu", "blink", "typing"):
                wait = min(wait, 0.1)          # slow lane: 10 Hz is plenty for these
            elif m in ("caps", "num", "scroll"):
                wait = min(wait, 0.2)
        return wait

    def _run(self):
        last = time.perf_counter()
        frames, fps_t = 0, last
        fast = False
        check = 0.0
        _thread_eco(True)
        while not self._stop:
            frame_dt = 1 / max(10, self.fps)
            now = time.perf_counter()
            if now - check >= 2:
                # Notice an unplug even when nothing is being sent, and whether the
                # keyboard is sitting in its firmware-update bootloader instead.
                check = now
                self.dev.still_there()
                was, self.bootloader = self.bootloader, not self.dev.connected and A.in_bootloader()
                if self.bootloader and not was and self.on_bootloader:
                    self.on_bootloader()
            dt, last = min(now - last, 0.25), now
            try:
                self._tick(now - self._t0, dt)
            except OSError:
                self.dev.close()
                self.resync()
                time.sleep(1)
                try:
                    self.dev.open()
                except Exception:
                    pass
            except Exception as ex:          # an effect bug must never kill the loop
                self.dev._note(f"Engine: {type(ex).__name__}: {ex}")
                time.sleep(0.2)
            frames += 1
            if now - fps_t >= 1:
                self.fps_real, frames, fps_t = frames / (now - fps_t), 0, now
            self._reactive = max(0.0, self._reactive - dt * 1000 / max(30, self.params.get("decay", 350)))
            self._key_flash = max(0.0, self._key_flash - dt * 6)
            pace = self._pace()
            if pace is not None:
                # Nothing animates: back to efficiency mode, then sleep until something
                # changes (settings, a keypress, the window) or a slow indicator is due.
                if fast:
                    fast = False
                    _thread_eco(True)
                self.animating = False
                self._wake.wait(min(pace, 2.0))
                self._wake.clear()
                last = time.perf_counter()
                continue
            if not fast:
                fast = True
                _thread_eco(False)
            self.animating = True
            # time.sleep uses a high-resolution waitable timer, so frames stay exact
            # without raising the system-wide timer rate (timeBeginPeriod).
            rest = frame_dt - (time.perf_counter() - now)
            if rest > 0:
                time.sleep(rest)

    def _tick(self, t, dt):
        if not self.dev.connected:
            # Reconnect outside self._lock: configure() needs that lock, and holding it
            # through a one-second wait froze the window while the keyboard was unplugged.
            try:
                self.dev.open()
            except Exception:
                self._wake.wait(1)
                self._wake.clear()
                return
            self.resync()
        with self._lock:
            if self._dirty_init:
                self._dirty_init = False
                self.dev.set_led(True, A.LED_BACKLIGHT, A.NOSTORE)
                self.dev.set_brightness(255, A.LED_BACKLIGHT, A.NOSTORE)
                self.dev.set_effect(A.EFFECT_STATIC, A.LED_BACKLIGHT, A.NOSTORE)
                for led in (A.LED_MACRO, A.LED_GAME):
                    self.dev.set_brightness(255, led, A.NOSTORE)
            self._fx_fast = False
            raw = self.night_shift(self.render(t, dt))
            if self.onair:
                rgb, style = self.onair
                raw = rgb if style == "solid" else scale(rgb, 0.3 + 0.7 * (0.5 - 0.5 * math.cos(t * 2 * math.pi / 2.4)))
            if self.override:
                now = time.perf_counter()
                rgb, until, style, secs = self.override
                if now < until:
                    if style == "pulse":          # three soft pulses over whatever is playing
                        ph = 1 - (until - now) / secs
                        raw = mix(raw, rgb, math.sin(math.pi * ph * 3) ** 2)
                    else:
                        raw = rgb if (now * 6) % 2 < 1 else (0, 0, 0)
                else:
                    self.override = None
            if self.paused_reason:
                raw = (0, 0, 0)
            self.raw = raw
            k = self.brightness / 100
            out = []
            for v in raw:
                x = max(0.0, min(1.0, v / 255 * k))
                if self.gamma:
                    x = x ** 1.8
                out.append(int(round(x * 255)))
            out = tuple(out)
            self.current = out
            eff = EFFECTS[self.effect]
            if eff.get("hw") and not self.paused_reason and not self.override:
                key = (self.effect, tuple(sorted(self.params.items())), self.brightness)
                if self._hw_applied != key:
                    self._hw_applied = key
                    effect = {"static": 0, "spectrum": 4, "breathing": 2, "blink": 1}[eff["hw"]]
                    c = hex2rgb(self.params.get("color", RAZER))
                    self.dev.set_rgb(c, A.LED_BACKLIGHT, A.NOSTORE)
                    self.dev.set_brightness(self.brightness * 2.55, A.LED_BACKLIGHT, A.NOSTORE)
                    self.dev.send(0x03, 0x02, [A.NOSTORE, A.LED_BACKLIGHT, effect])
                    self._sent = None
            else:
                if self._hw_applied is not None:
                    self._hw_applied = None
                    self.dev.set_effect(A.EFFECT_STATIC, A.LED_BACKLIGHT, A.NOSTORE)
                    self.dev.set_brightness(255, A.LED_BACKLIGHT, A.NOSTORE)
                    self._sent = None
                if out != self._sent:
                    self.dev.set_rgb(out)
                    self._sent = out
            lit = max(out) > 60
            for name, led in (("macro", A.LED_MACRO), ("game", A.LED_GAME)):
                cd = self._cooldown_led() if name == "macro" else None
                on = False if self.paused_reason else cd if cd is not None else (name == "game" and self.gaming) or \
                    self.render_indicator(self.indicators.get(name, "off"), t, lit, name)
                self.led_state[name] = on
                if self._sent_led.get(name) != on:
                    self.dev.set_led(on, led, A.NOSTORE)
                    self._sent_led[name] = on

    def restore_onboard(self):
        """Hand the keyboard back to its saved (VARSTORE) lighting, e.g. on exit."""
        try:
            st = self.dev.read_state(A.LED_BACKLIGHT, A.VARSTORE)
            self.dev.set_rgb(st.get("rgb", hex2rgb(RAZER)), A.LED_BACKLIGHT, A.NOSTORE)
            self.dev.set_brightness(st.get("brightness", 255), A.LED_BACKLIGHT, A.NOSTORE)
            self.dev.send(0x03, 0x02, [A.NOSTORE, A.LED_BACKLIGHT, st.get("effect", 0)])
            for led in (A.LED_MACRO, A.LED_GAME):
                self.dev.set_led(False, led, A.NOSTORE)
        except Exception:
            pass

    def stop(self):
        self._stop = True
