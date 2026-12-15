"""Import profiles exported from Razer Synapse 2 (.RazerSynapse) - Anansi profiles only.

The file is a zip with one XML document per profile in Profiles/. What carries over:
the profile name, linked program, backlight, gaming mode and what M1-M5 and T1-T7 were
set to (a key, a key combination or disabled). Remaps of ordinary keys and other kinds
of assignment have no equivalent here and are reported instead.
"""
import ntpath
import zipfile
import xml.etree.ElementTree as ET

VID, PID = 0x1532, 0x010F
MAX_PROFILES, MAX_BYTES = 100, 2_000_000
DKM = {**{f"DKMKBM{i}": f"M{i}" for i in range(1, 6)}, **{f"DKMKBT{i}": f"T{i}" for i in range(1, 8)}}
# <Modifiers> is the USB HID modifier byte (left-hand Ctrl, Shift, Alt, Win)
MODIFIERS = ((0x01, 162, False), (0x02, 160, False), (0x04, 164, False), (0x08, 91, True))


def _hid_table():
    """USB HID keyboard usage -> (Windows virtual key, extended)."""
    t = {0x04 + i: (0x41 + i, False) for i in range(26)}                     # A-Z
    t.update({0x1E + i: (0x31 + i, False) for i in range(9)})                # 1-9
    t.update({0x27: (0x30, False), 0x28: (13, False), 0x29: (27, False), 0x2A: (8, False),
              0x2B: (9, False), 0x2C: (32, False), 0x2D: (189, False), 0x2E: (187, False),
              0x2F: (219, False), 0x30: (221, False), 0x31: (220, False), 0x33: (186, False),
              0x34: (222, False), 0x35: (192, False), 0x36: (188, False), 0x37: (190, False),
              0x38: (191, False), 0x39: (20, False), 0x46: (44, True), 0x47: (145, False),
              0x48: (19, False), 0x49: (45, True), 0x4A: (36, True), 0x4B: (33, True),
              0x4C: (46, True), 0x4D: (35, True), 0x4E: (34, True), 0x4F: (39, True),
              0x50: (37, True), 0x51: (40, True), 0x52: (38, True), 0x53: (144, True),
              0x54: (111, True), 0x55: (106, False), 0x56: (109, False), 0x57: (107, False),
              0x58: (13, True), 0x62: (96, False), 0x63: (110, False), 0x64: (226, False),
              0x65: (93, True), 0xE0: (162, False), 0xE1: (160, False), 0xE2: (164, False),
              0xE3: (91, True), 0xE4: (163, True), 0xE5: (161, False), 0xE6: (165, True),
              0xE7: (92, True)})
    t.update({0x3A + i: (112 + i, False) for i in range(12)})                # F1-F12
    t.update({0x59 + i: (97 + i, False) for i in range(9)})                  # keypad 1-9
    t.update({0x68 + i: (124 + i, False) for i in range(12)})                # F13-F24
    return t


HID = _hid_table()


class SynapseError(ValueError):
    pass


def _rgb(led):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(led.findtext(c) or 0))) for c in ("Red", "Green", "Blue"))


def _keys(assignment):
    """[{vk, ext}] for a single-key assignment, or None if it can't be expressed."""
    usage = assignment.findtext("HID") or ""
    if len(usage) != 6 or not usage.startswith("07"):
        return None
    main = HID.get(int(usage[4:], 16))
    bits = int(assignment.findtext("Modifiers") or "0", 16)
    if not main or bits & ~0x0F:
        return None
    keys = [{"vk": vk, "ext": ext} for bit, vk, ext in MODIFIERS if bits & bit and vk != main[0]]
    return keys + [{"vk": main[0], "ext": main[1]}]


def _profile(root):
    notes = []
    name = (root.findtext("ProfileName") or "Synapse profile").strip()[:28]
    out = {"name": name, "params": {}, "macros": {}, "apps": [], "notes": notes}

    led = next((e for e in root.iter("LED") if e.get("id") == "BKLLED"), None)
    if led is not None:
        kind = (led.findtext("Effect") or "").upper()
        if led.findtext("EnableLED") == "0":
            out["effect"] = "off"
        elif kind == "STATIC":
            out["effect"], out["params"] = "static", {"static": {"color": _rgb(led)}}
        elif kind == "SPECTRUM":
            out["effect"] = "spectrum"
        else:
            notes.append(f"lighting effect '{kind}' has no match")
        out["brightness"] = max(0, min(100, int(led.findtext("LEDBrightness") or 100)))

    g = root.find("GameMode")
    if g is not None:
        out["gaming"] = {"on": g.findtext("GameModeEnabled") == "1", "win": True,
                         "alttab": g.findtext("AltTab") == "1", "altf4": g.findtext("AltF4") == "1"}

    program = ntpath.basename(root.findtext("Application/AppPath") or "").lower()
    if program.endswith(".exe"):
        out["apps"] = [program]

    page = root.find("DKMPages/Page")
    for dkm in root.iterfind("DKMPages/Page/DKMList/DKM") if page is not None else ():
        key, a = DKM.get(dkm.get("id")), dkm.find("Assignment")
        if not key or a is None:
            continue
        kind = a.get("id")
        if kind == "DISABLE":
            out["macros"][key] = {"type": "disable"}
        elif kind == "SINGLEKEY" and _keys(a):
            out["macros"][key] = {"type": "keys", "keys": _keys(a), "hold": True}
        else:
            notes.append(f"{key}: '{kind}' assignment not imported")
    if len(root.findall("DKMPages/Page")) > 1:
        notes.append("only the first key page was imported")

    remapped = 0
    for k in root.iterfind("KeyList/Key"):
        a = k.find("Assignment")
        if a is not None and (a.get("id") != "SINGLEKEY" or a.findtext("Modifiers") not in (None, "00")
                              or (a.findtext("HID") or "").upper() != (k.get("id") or "").upper()):
            remapped += 1
    if remapped:
        notes.append(f"{remapped} ordinary key(s) were remapped in Synapse; Anansi Reloaded can't remap them")
    return out


def read(path):
    """(profiles, skipped): the Anansi profiles in an export, and names of any others."""
    profiles, skipped = [], []
    try:
        with zipfile.ZipFile(path) as z:
            names = [i for i in z.infolist()
                     if i.filename.startswith("Profiles/") and i.filename.lower().endswith(".xml")]
            for info in names[:MAX_PROFILES]:
                if info.file_size > MAX_BYTES:
                    raise SynapseError("A profile in this file is far too large to be real.")
                root = ET.fromstring(z.read(info))
                vid, pid = root.findtext("Device/VID"), root.findtext("Device/PID")
                if (vid, pid) != (str(VID), str(PID)):
                    skipped.append(root.findtext("ProfileName") or info.filename)
                    continue
                profiles.append(_profile(root))
    except (SynapseError, OSError):
        raise
    except Exception:                   # damaged, encrypted or not an export at all
        raise SynapseError("That isn't a Razer Synapse 2 export (.RazerSynapse).")
    if not profiles:
        raise SynapseError("There are no Razer Anansi profiles in this file.")
    return profiles, skipped
