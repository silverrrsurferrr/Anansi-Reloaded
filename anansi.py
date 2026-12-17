"""USB HID driver for the Razer Anansi (1532:010F).

The Anansi speaks Razer's classic 90-byte feature-report protocol on its third
HID interface (MI_02). Findings from probing the real keyboard:

  * class 0x03 controls LEDs:  0x00 state, 0x01 rgb, 0x02 effect, 0x03 brightness
    (0x80..0x83 read them back).  Args: [store, led, ...]
  * store 0x01 = VARSTORE (persisted on the keyboard), 0x00 = NOSTORE (RAM only).
    NOSTORE writes change the live LEDs without touching flash, so software
    effects can stream at 60 fps forever without wearing the keyboard out.
  * LEDs: 0x05 backlight (all keys, RGB), 0x07 macro-record LED, 0x08 gaming-mode LED.
  * Effect codes 0..6 are all accepted; 0 static, 1 blink, 2 pulsate, 4 spectrum.
  * The keyboard accepts >1500 commands/second, far beyond what effects need.
  * DANGER: class 0x00 command 0x04 sets the device mode, and mode 0x01 reboots the
    keyboard into its firmware-update bootloader (USB 1532:110D). It then stops
    working as a keyboard, lights off, even after unplugging, until Razer's firmware
    updater reinstalls the firmware. The firmware also replies "ok" to commands it
    does not have, so unknown commands cannot be explored safely.
    That is why every report is checked against ALLOWED in _write(): the only writes
    that can ever reach the keyboard are the LED commands this app uses.
"""
import ctypes
import threading
import time
import winreg

import hid

VID, PID = 0x1532, 0x010F
BOOTLOADER_PID = 0x110D
UPDATER_URL = "https://dl.razerzone.com/drivers/Anansi/win/Razer_Anansi_FirmwareUpdater_v1.02.exe"
NOSTORE, VARSTORE = 0x00, 0x01
LED_BACKLIGHT, LED_MACRO, LED_GAME = 0x05, 0x07, 0x08
EFFECT_STATIC, EFFECT_BLINK, EFFECT_PULSATE, EFFECT_SPECTRUM = 0, 1, 2, 4
STATUS = {0: "new", 1: "busy", 2: "ok", 3: "failure", 4: "timeout", 5: "not supported",
          "blocked": "blocked"}

LEDS = (LED_BACKLIGHT, LED_MACRO, LED_GAME)


def is_allowed(cls, cmd, args=b""):
    """The allowlist. Writes: only LED state/colour/effect/brightness (class 0x03,
    commands 0x00-0x03) on the three known LEDs, with a valid store byte.
    Reads (command 0x80 and up, which only report state): classes 0x00 and 0x03."""
    args = bytes(args)
    if cmd >= 0x80:
        return cls in (0x00, 0x03)
    return (cls == 0x03 and cmd <= 0x03 and len(args) >= 2
            and args[0] in (NOSTORE, VARSTORE) and args[1] in LEDS)


class Blocked(OSError):
    """A command outside the allowlist. Raised before anything is sent."""


_cfg = ctypes.WinDLL("cfgmgr32")


def usb_present(pid):
    """True if a Razer USB device with this product id is plugged in right now.
    Asks the Windows device manager, so it takes microseconds and also sees devices
    with no HID interface, such as the bootloader."""
    base = "SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_%04X&PID_%04X" % (VID, pid)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            insts = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return False
    dn = ctypes.c_uint32()
    for i in insts:
        if _cfg.CM_Locate_DevNodeW(ctypes.byref(dn), "USB\\VID_%04X&PID_%04X\\%s" % (VID, pid, i), 0) == 0:
            return True
    return False


def in_bootloader():
    """The keyboard is stuck in firmware-update mode and needs Razer's updater."""
    return usb_present(BOOTLOADER_PID)


class NotFound(Exception):
    pass


def build_report(cls, cmd, args=b"", size=None, tid=0xFF):
    r = bytearray(90)
    r[1] = tid
    r[5] = len(args) if size is None else size
    r[6], r[7] = cls, cmd
    r[8:8 + len(args)] = bytes(args)
    crc = 0
    for b in r[2:88]:
        crc ^= b
    r[88] = crc
    return bytes(r)


class Anansi:
    def __init__(self):
        self._h = None
        self._lock = threading.Lock()
        self.path = None
        self.writes = 0
        self.errors = 0
        self.firmware = None
        self.serial = None
        self.log = []

    # ------------------------------------------------------------ connection
    @property
    def connected(self):
        return self._h is not None

    def open(self):
        with self._lock:
            if self._h:
                return True
            devs = [d for d in hid.enumerate(VID, PID) if d["interface_number"] == 2]
            if not devs:
                raise NotFound("Razer Anansi not found")
            h = hid.device()
            h.open_path(devs[0]["path"])
            self._h, self.path = h, devs[0]["path"]
        try:
            fw = self.query(0x00, 0x81, size=2)
            self.firmware = f"v{fw[0]}.{fw[1]:02d}" if fw else None
            sn = self.query(0x00, 0x82, size=0x16)
            self.serial = "".join(chr(c) for c in sn if 32 < c < 127) if sn else None
        except OSError:
            pass
        self._note("Connected to Razer Anansi")
        return True

    def close(self):
        with self._lock:
            if self._h:
                try:
                    self._h.close()
                except Exception:
                    pass
            self._h = None

    def _note(self, t):
        self.log.append({"t": time.time(), "text": t})
        self.log = self.log[-60:]

    # ------------------------------------------------------------ transport
    def _write(self, report):
        """The single place a report leaves this process. Checks the allowlist on the
        final bytes, so no caller (effects, settings, the protocol console, future
        code) can send anything else. Caller holds self._lock."""
        cls, cmd, size = report[6], report[7], report[5]
        if not is_allowed(cls, cmd, report[8:8 + max(size, 2)]):
            raise Blocked(f"command {cls:02X} {cmd:02X} is not allowed")
        n = self._h.send_feature_report(b"\x00" + report)
        if n is not None and n < 0:
            # hidapi returns -1 instead of raising when the keyboard has gone away
            raise OSError("the keyboard did not take the command (unplugged?)")
        self.writes += 1

    def _drop(self):
        # Close the hidapi handle before forgetting it, or every unplug leaks one.
        h, self._h = self._h, None
        if h:
            try:
                h.close()
            except Exception:
                pass

    def _fail(self, e):
        self.errors += 1
        self._drop()
        self._note(f"Lost the keyboard: {e}")
        raise OSError(str(e))

    def send(self, cls, cmd, args=b"", size=None):
        """Fire-and-forget command (used for streaming)."""
        with self._lock:
            if not self._h:
                raise OSError("not connected")
            try:
                self._write(build_report(cls, cmd, args, size))
            except Blocked:
                raise
            except (OSError, ValueError) as e:
                self._fail(e)

    def query(self, cls, cmd, args=b"", size=None):
        """Send a command and return the reply's argument bytes (None if the keyboard refused)."""
        with self._lock:
            if not self._h:
                raise OSError("not connected")
            try:
                self._write(build_report(cls, cmd, args, size))
                time.sleep(0.002)
                r = bytes(self._h.get_feature_report(0, 91))[1:]
            except Blocked:
                raise
            except (OSError, ValueError) as e:
                self._fail(e)
        if r[0] != 2:
            return None
        return list(r[8:8 + max(r[5], 1)])

    def raw(self, cls, cmd, args, size=None):
        """Power-user console: returns status name and reply bytes. Anything outside
        the allowlist comes back as 'blocked' without being sent."""
        if not is_allowed(cls, cmd, args):
            return {"status": "blocked", "class": cls, "cmd": cmd, "size": 0, "data": [],
                    "error": "Blocked for safety. The console can send reads (80-FF, classes 00 and 03) "
                             "and LED commands (class 03, 00-03). Other commands can lock the keyboard "
                             "in firmware-update mode."}
        with self._lock:
            if not self._h:
                raise OSError("not connected")
            try:
                self._write(build_report(cls, cmd, args, size))
                time.sleep(0.005)
                r = bytes(self._h.get_feature_report(0, 91))[1:]
            except (OSError, ValueError) as e:
                self._fail(e)
        return {"status": STATUS.get(r[0], hex(r[0])), "class": r[6], "cmd": r[7],
                "size": r[5], "data": list(r[8:8 + r[5]])}

    def still_there(self):
        """Cheap presence check (microseconds) for idle periods when nothing is sent."""
        if self._h and not usb_present(PID):
            with self._lock:
                self._drop()
            self._note("Keyboard unplugged")
            return False
        return self._h is not None

    # ------------------------------------------------------------ lighting
    def set_rgb(self, rgb, led=LED_BACKLIGHT, store=NOSTORE):
        r, g, b = (max(0, min(255, int(v))) for v in rgb)
        self.send(0x03, 0x01, [store, led, r, g, b])

    def set_effect(self, effect, led=LED_BACKLIGHT, store=VARSTORE):
        self.send(0x03, 0x02, [store, led, effect])

    def set_brightness(self, v, led=LED_BACKLIGHT, store=NOSTORE):
        self.send(0x03, 0x03, [store, led, max(0, min(255, int(v)))])

    def set_led(self, on, led, store=NOSTORE):
        self.send(0x03, 0x00, [store, led, 1 if on else 0])

    def read_state(self, led=LED_BACKLIGHT, store=VARSTORE):
        out = {}
        for key, cmd, size in (("on", 0x80, 3), ("rgb", 0x81, 5), ("effect", 0x82, 3), ("brightness", 0x83, 3)):
            r = self.query(0x03, cmd, [store, led], size)
            if r:
                out[key] = r[2:5] if key == "rgb" else r[2]
        return out

    def write_onboard(self, mode, rgb, brightness):
        """Persist a hardware mode so the keyboard keeps it without this app."""
        effect = {"static": EFFECT_STATIC, "spectrum": EFFECT_SPECTRUM,
                  "breathing": EFFECT_PULSATE, "blink": EFFECT_BLINK}.get(mode, EFFECT_STATIC)
        for store in (VARSTORE, NOSTORE):
            self.set_led(True, LED_BACKLIGHT, store)
            self.set_rgb(rgb, LED_BACKLIGHT, store)
            self.set_brightness(brightness, LED_BACKLIGHT, store)
            self.send(0x03, 0x02, [store, LED_BACKLIGHT, effect])
        self._note(f"Saved onboard lighting: {mode}")
