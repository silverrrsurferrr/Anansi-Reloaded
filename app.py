"""Anansi Reloaded - next-generation lighting software for the Razer Anansi.

  (no args)   start the tray service (if needed) and open the window
  --tray      start only the tray service (used at Windows sign-in)
  --ui        the control window itself (started by the service; exits when closed)

The service (service.py) owns the keyboard and keeps every effect running. The
window is a separate process with the web engine in it: closing it to the tray
ends that process, so nothing heavy stays in memory while you are not looking.
"""
import json
import os
import sys
import threading


def run_ui():
    import webview
    import winframe
    from multiprocessing.connection import Client
    import service as SV

    class Link:
        """One persistent pipe connection to the service (calls are serialised)."""

        def __init__(self):
            self.lock = threading.Lock()
            self.c = None

        def call(self, name, *args):
            with self.lock:
                for attempt in (0, 1):
                    try:
                        if self.c is None:
                            self.c = Client(SV.PIPE)
                        self.c.send_bytes(json.dumps({"m": name, "a": list(args)}).encode())
                        r = json.loads(self.c.recv_bytes())
                        if "e" in r:
                            raise RuntimeError(r["e"])
                        return r["r"]
                    except (OSError, EOFError):
                        self.c = None
                        if attempt:
                            raise

    link = Link()
    REMOTE = ["get_state", "device_info", "frame", "heat", "reset_heat", "wants", "set_effect", "set_params",
              "set_brightness", "set_indicator", "set_gaming", "save_onboard", "identify", "raw_command", "open_updater", "macro_state", "learn_macro_key", "cancel_learn",
              "forget_macro_key", "set_macro", "test_macro", "stop_macros", "set_layer_key", "record_toggle", "chatter", "reset_chatter", "test_osd",
              "profile_launches", "update_state", "check_update", "install_update", "open_release",
              "read_onboard", "select_profile", "new_profile", "rename_profile", "delete_profile", "set_apps",
              "set_auto_switch", "set_setting", "close_synapse", "test_notify", "running_apps"]

    class Api:
        def __init__(self):
            self._window = None
            self._frame = winframe.Frame(SV.APP_NAME)
            self._lost = 0

        # ---- dialogs run here, file work in the service
        def pick_exe(self):
            r = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Programs (*.exe)",))
            return os.path.basename(r[0]).lower() if r else None

        def pick_program(self):
            r = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Programs and shortcuts (*.exe;*.lnk;*.bat;*.cmd)", "All files (*.*)"))
            return r[0] if r else None

        def export_profile(self):
            name = link.call("get_state")["active"]
            r = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=f"{name}.anansi.json")
            if not r:
                return False
            return link.call("export_profile_to", r if isinstance(r, str) else r[0])

        def import_profile(self):
            r = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Anansi profile (*.json)",))
            if not r:
                return None
            targets = link.call("profile_launches", r[0])
            if targets:
                shown = "\n".join("  " + t for t in targets[:8]) + ("\n  ..." if len(targets) > 8 else "")
                if not self._window.create_confirmation_dialog(
                        "Import profile",
                        f"This profile has keys that start programs:\n\n{shown}\n\nImport it anyway?"):
                    return None
            return link.call("import_profile_from", r[0])

        def import_synapse(self):
            r = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Razer Synapse 2 export (*.RazerSynapse)",))
            return link.call("import_synapse_from", r[0]) if r else None

        # ---- window
        def win_min(self):
            self._frame.minimize()

        def win_drag(self):
            from System import Action
            self._window.native.BeginInvoke(Action(self._frame.drag_now))

        def win_max(self):
            self._frame.toggle_max()

        def win_is_max(self):
            return self._frame.is_max()

        def win_close(self):
            """Close to tray = end this window process; the service keeps the lights running."""
            try:
                if not link.call("get_state")["settings"].get("close_to_tray"):
                    link.call("quit")
            except Exception:
                pass
            self._window.destroy()

        def quit(self):
            try:
                link.call("quit")
            except Exception:
                pass
            self._window.destroy()

    def remote(name):
        def fn(self, *args):
            try:
                r = link.call(name, *args)
                self._lost = 0
                return r
            except (OSError, EOFError):
                self._lost += 1
                if self._lost > 20:              # service gone: nothing to control
                    self._window.destroy()
                return None
        fn.__name__ = name
        return fn

    for n in REMOTE:
        setattr(Api, n, remote(n))

    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AnansiReloaded")
    except Exception:
        pass
    api = Api()
    win = webview.create_window(SV.APP_NAME, os.path.join(SV.BASE, "ui", "index.html"), js_api=api,
                                width=1320, height=860, min_size=(1120, 720), frameless=True,
                                easy_drag=False, background_color="#060709")
    api._window = win
    win.events.shown += lambda: api._frame.attach()
    webview.start(debug="--debug" in sys.argv)
    os._exit(0)


def main():
    import updater
    updated = updater.startup(sys.argv)        # after a self-update: wait for the old version, tidy up
    if "--ui" in sys.argv:
        run_ui()
    else:
        import service
        service.JUST_UPDATED = updated
        service.main(open_ui="--tray" not in sys.argv)


if __name__ == "__main__":
    main()
