"""Tests for the parts of Anansi Reloaded that run without the keyboard.

Run from the repository root (Windows, Python 3.10+):

    python -m unittest discover tests

The hidapi module is replaced by a stub, so no keyboard or driver is needed.
"""
import os
import sys
import types
import unittest

sys.modules.setdefault("hid", types.ModuleType("hid"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine as E          # noqa: E402
import service as SV        # noqa: E402

HTML = 'red"></i><img src=x onerror=alert(1)><i x="'


class CleanParams(unittest.TestCase):
    """Issue #1: effect settings are checked against the effect's schema."""

    def test_rejects_html_in_colours_and_palettes(self):
        self.assertEqual(E.clean_params("static", {"color": HTML}), {})
        self.assertEqual(E.clean_params("cycle", {"colors": [HTML, "#ff0000", "#00ff00"]}),
                         {"colors": ["#ff0000", "#00ff00"]})

    def test_every_default_is_valid(self):
        for eid in E.EFFECTS:
            with self.subTest(effect=eid):
                self.assertEqual(E.clean_params(eid, E.defaults(eid)), E.defaults(eid))

    def test_keeps_valid_values(self):
        p = {"color": "#44D62C"}
        self.assertEqual(E.clean_params("static", p), p)
        good = {"period": 4.5, "curve": "ease", "a": "#000000", "b": "#ffffff"}
        self.assertEqual(E.clean_params("breathe", good), good)

    def test_palette_length_limits(self):
        self.assertEqual(E.clean_params("cycle", {"colors": ["#ffffff"]}), {})      # min 2
        many = ["#000000"] * 20
        self.assertEqual(len(E.clean_params("cycle", {"colors": many})["colors"]), 8)

    def test_ranges_are_clamped_and_typed(self):
        self.assertEqual(E.clean_params("breathe", {"period": 999}), {"period": 12})
        self.assertEqual(E.clean_params("breathe", {"period": "x"}), {})
        self.assertEqual(E.clean_params("breathe", {"period": float("nan")}), {})
        self.assertEqual(E.clean_params("reactive", {"decay": "500"}), {"decay": 500})

    def test_selects_text_and_unknown_keys(self):
        self.assertEqual(E.clean_params("breathe", {"curve": "<b>"}), {})
        self.assertEqual(E.clean_params("morse", {"text": "x" * 100})["text"], "x" * 40)
        self.assertEqual(E.clean_params("static", {"evil": 1}), {})
        self.assertEqual(E.clean_params("no-such-effect", {"color": "#ffffff"}), {})
        self.assertEqual(E.clean_params("static", "not a dict"), {})

    def test_imported_profile_is_cleaned(self):
        q = SV.imported_profile("X", {"effect": "static", "params": {"static": {"color": HTML},
                                                                     "cycle": {"colors": [HTML]}}})
        self.assertEqual(q["params"], {"static": {}, "cycle": {}})


class ImportedLaunchMacros(unittest.TestCase):
    """Importing a profile that starts programs is flagged so the window can ask first."""

    def test_lists_launch_targets(self):
        p = {"macros": {"M1": {"type": "launch", "target": "calc.exe"}},
             "macros2": {"M2": {"type": "launch", "target": "notepad.exe"}}}
        self.assertEqual(SV.launch_targets(p), ["calc.exe", "notepad.exe"])

    def test_plain_profile_has_none(self):
        self.assertEqual(SV.launch_targets({"effect": "static"}), [])


class UnpluggedDevice:
    """Stands in for anansi.Anansi with the keyboard unplugged."""
    connected = False

    def open(self):
        raise OSError("Razer Anansi not found")

    def still_there(self):
        return False

    def close(self):
        pass

    def _note(self, text):
        pass


class EngineWhileUnplugged(unittest.TestCase):
    """Issue #4: configure() must not wait for the reconnect attempt."""

    def test_configure_stays_fast(self):
        import sources as S
        eng = E.Engine(UnpluggedDevice(), S.KeyHook())
        try:
            eng.configure(effect="spectrum")           # an animated effect keeps the loop busy
            import time
            worst = 0.0
            for _ in range(15):
                t0 = time.perf_counter()
                eng.configure(brightness=50)
                worst = max(worst, time.perf_counter() - t0)
                time.sleep(0.1)
            self.assertLess(worst, 0.2)
        finally:
            eng.stop()
            eng.wake()


class StoreSaving(unittest.TestCase):
    """Issue #5: saving while other threads change the settings."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = SV.DATA_DIR, SV.DATA_FILE
        SV.DATA_DIR = self.tmp.name
        SV.DATA_FILE = os.path.join(self.tmp.name, "settings.json")
        self.store = SV.Store()

    def tearDown(self):
        SV.DATA_DIR, SV.DATA_FILE = self._saved
        self.tmp.cleanup()

    def test_concurrent_saves_and_changes(self):
        import json
        import threading
        stop = threading.Event()
        errors = []

        def change():                       # like the macro thread bumping {counter}s
            i = 0
            while not stop.is_set():
                c = self.store.data["settings"]["counters"]
                c[f"k{i % 500}"] = i
                if i % 3 == 0:
                    c.pop(f"k{(i * 7) % 500}", None)
                i += 1

        def save():
            try:
                for _ in range(12):
                    self.store.save()
            except Exception as e:          # the old save() died with RuntimeError here
                errors.append(e)

        changer = threading.Thread(target=change)
        changer.start()
        savers = [threading.Thread(target=save) for _ in range(3)]
        for t in savers:
            t.start()
        for t in savers:
            t.join()
        stop.set()
        changer.join()
        self.assertEqual(errors, [])
        with open(SV.DATA_FILE, encoding="utf-8") as f:
            self.assertIn("profiles", json.load(f))

    def test_newest_snapshot_wins(self):
        self.store.data["active"] = "Gaming"
        self.store.save()
        self.store._written = self.store._gen + 5      # pretend a newer save already landed
        self.store.data["active"] = "Movie"
        self.store.save()                               # older generation: must not overwrite
        import json
        with open(SV.DATA_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["active"], "Gaming")


class CallQueue(unittest.TestCase):
    """Issue #6: a failing queued call neither stalls the others nor disappears."""

    def test_failure_is_noted_and_the_rest_still_run(self):
        import collections
        import threading
        ran, noted = [], []

        def boom():
            raise ValueError("bad")
        svc = types.SimpleNamespace(store=types.SimpleNamespace(lock=threading.RLock()),
                                    _calls=collections.deque([(boom, ()), (ran.append, (1,)), (ran.append, (2,))]))
        svc._internal_error = lambda where, e: noted.append((where, type(e).__name__))
        SV.Service._run_calls(svc)
        self.assertEqual(ran, [1, 2])
        self.assertEqual(noted, [("boom", "ValueError")])


class FakeHandle:
    def __init__(self):
        self.closed = False

    def send_feature_report(self, data):
        raise OSError("device disconnected")

    def close(self):
        self.closed = True


class DeviceHandles(unittest.TestCase):
    """Issue #7: a lost keyboard's handle is closed, not just forgotten."""

    def test_closed_after_a_usb_error(self):
        import anansi as A
        dev, h = A.Anansi(), FakeHandle()
        dev._h = h
        with self.assertRaises(OSError):
            dev.set_rgb((1, 2, 3))
        self.assertTrue(h.closed)
        self.assertFalse(dev.connected)

    def test_closed_after_unplug(self):
        import anansi as A
        dev, h = A.Anansi(), FakeHandle()
        dev._h = h
        real, A.usb_present = A.usb_present, lambda pid: False
        try:
            self.assertFalse(dev.still_there())
        finally:
            A.usb_present = real
        self.assertTrue(h.closed)


class PopupStart(unittest.TestCase):
    """Issue #8: the first popup must not wait for the popup thread to start."""

    def test_show_returns_at_once(self):
        import time
        import osd as OSD

        class SlowStart(OSD.Osd):
            def _run(self):
                time.sleep(1.5)         # a popup thread that is slow to create its window
        o = SlowStart()
        t0 = time.perf_counter()
        o.show("Recording macro")
        self.assertLess(time.perf_counter() - t0, 0.1)
        self.assertEqual(o._q.qsize(), 1)       # still queued for when the window exists


class KeypressPacing(unittest.TestCase):
    """Issue #9: keystrokes only speed the engine up when something reacts to them."""

    def setUp(self):
        import sources as S
        self.eng = E.Engine(UnpluggedDevice(), S.KeyHook())

    def tearDown(self):
        self.eng.stop()
        self.eng.wake()

    def test_still_effect_stays_asleep(self):
        self.eng.configure(effect="static", indicators={"macro": "off", "game": "off"})
        self.eng._on_key("65:0")
        self.assertIsNotNone(self.eng._pace())          # None would mean "render at full FPS"

    def test_reactive_effect_wakes(self):
        self.eng.configure(effect="reactive")
        self.eng._on_key("65:0")
        self.assertIsNone(self.eng._pace())

    def test_keypress_indicator_wakes(self):
        self.eng.configure(effect="static", indicators={"macro": "keys"})
        self.eng._on_key("65:0")
        self.assertIsNone(self.eng._pace())

    def test_hex2rgb_still_parses(self):
        self.assertEqual(E.hex2rgb("#44d62c"), (68, 214, 44))
        self.assertEqual(E.hex2rgb("#fff"), (255, 255, 255))
        self.assertEqual(E.hex2rgb(None), (0, 0, 0))
        self.assertEqual(E.hex2rgb("nonsense"), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
