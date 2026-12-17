"""Self-update from the app's own GitHub releases.

check()    one small HTTPS request to GitHub for the latest release.
install()  downloads the new exe next to the running one, checks it against the
           SHA-256 digest GitHub publishes for the release asset, swaps the files
           and starts the new version as soon as this one has exited.

Only the repository's own release download is ever fetched, and a file that fails
the check is deleted before anything is replaced. The running exe is renamed to
<name>.old (Windows allows renaming a running program) and tidied up next start.
"""
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

API = "https://api.github.com/repos/{repo}/releases/latest"
UA = "app-self-updater"
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)


def vtuple(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def frozen():
    return bool(getattr(sys, "frozen", False))


class UpdateError(Exception):
    pass


class Updater:
    def __init__(self, repo, asset, version):
        self.repo, self.asset, self.version = repo, asset, version
        self.latest = None        # {"version", "url", "digest", "size", "notes", "page"}
        self.status = "idle"      # idle checking uptodate available downloading installing error
        self.error = None
        self.progress = 0.0
        self.checked = 0.0
        self._lock = threading.Lock()

    @property
    def page(self):
        return (self.latest or {}).get("page") or f"https://github.com/{self.repo}/releases/latest"

    def state(self):
        return {"current": self.version, "latest": self.latest and self.latest["version"],
                "notes": self.latest and self.latest["notes"], "status": self.status, "error": self.error,
                "progress": round(self.progress, 3), "checked": self.checked, "can_install": frozen(),
                "page": self.page}

    # ------------------------------------------------------------------ check
    def check(self):
        with self._lock:
            if self.status in ("downloading", "installing", "checking"):
                return self.state()
            self.status, self.error = "checking", None
        try:
            req = urllib.request.Request(API.format(repo=self.repo),
                                         headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                rel = json.load(r)
            asset = next((a for a in rel.get("assets", []) if a.get("name") == self.asset), None)
            if not asset:
                raise UpdateError("The latest release has no download for this app yet.")
            tag = rel.get("tag_name", "")
            self.latest = {"version": tag.lstrip("vV"), "url": asset.get("browser_download_url", ""),
                           "digest": asset.get("digest") or "", "size": int(asset.get("size") or 0),
                           "notes": (rel.get("body") or "")[:4000], "page": rel.get("html_url") or ""}
            self.status = "available" if vtuple(tag) > vtuple(self.version) else "uptodate"
        except UpdateError as e:
            self.status, self.error = "error", str(e)
        except Exception:
            self.status, self.error = "error", "Couldn't reach GitHub. Check your internet connection."
        self.checked = time.time()
        return self.state()

    def available(self):
        return self.status == "available"

    # ---------------------------------------------------------------- install
    def install(self, relaunch_args=()):
        """Download, verify and swap in the new version, then start it.
        Returns True when the caller must quit right away so the new one can take over."""
        try:
            return self._install(list(relaunch_args))
        except UpdateError as e:
            self.status, self.error = "error", str(e)
        except Exception as e:
            self.status, self.error = "error", f"Update failed: {e}"
        return False

    def _install(self, relaunch_args):
        if not frozen():
            raise UpdateError("Updates install only in the .exe version of the app.")
        if not self.available():
            self.check()
            if not self.available():
                return False
        lt = self.latest
        if not lt["url"].startswith(f"https://github.com/{self.repo}/releases/download/"):
            raise UpdateError("The download isn't from this app's own GitHub releases, so it was not used.")
        m = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", lt["digest"])
        if not m:
            raise UpdateError("GitHub didn't publish a checksum for this download, so it was not used.")
        want = m.group(1).lower()
        exe = sys.executable
        new = exe + ".new"
        with self._lock:
            self.status, self.error, self.progress = "downloading", None, 0.0
        h, got = hashlib.sha256(), 0
        try:
            req = urllib.request.Request(lt["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r, open(new, "wb") as f:
                total = int(r.headers.get("Content-Length") or lt["size"] or 0)
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if total:
                        self.progress = min(1.0, got / total)
        except PermissionError:
            _remove(new)
            raise UpdateError("This folder can't be written to. Move the app to a folder of your own "
                              "(for example Documents) or download the update from GitHub.")
        except Exception:
            _remove(new)
            raise UpdateError("The download was interrupted. Try again in a moment.")
        if h.hexdigest() != want or (lt["size"] and got != lt["size"]):
            _remove(new)
            raise UpdateError("The download didn't match GitHub's checksum, so it was thrown away.")
        self.status = "installing"
        swap_and_launch(new, relaunch_args)
        return True


def swap_and_launch(new, relaunch_args):
    """Put the verified file `new` in place of the running exe and start it."""
    exe = sys.executable
    old = exe + ".old"
    _remove(old)
    try:
        os.replace(exe, old)
    except OSError:
        _remove(new)
        raise UpdateError("Windows wouldn't let the app replace itself. Download the update from GitHub.")
    try:
        os.replace(new, exe)
    except OSError:
        os.replace(old, exe)
        _remove(new)
        raise UpdateError("Windows wouldn't let the app replace itself. Download the update from GitHub.")
    # A fresh environment, so the new exe unpacks itself instead of borrowing this one's files.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([exe, *relaunch_args, "--after-update", str(os.getpid())], env=env, close_fds=True,
                     cwd=os.path.dirname(exe), creationflags=0x00000008 | 0x00000200)  # detached, own group


def _remove(p):
    try:
        os.remove(p)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def startup(argv):
    """Call first in main(). After an update: waits for the old version to exit and
    returns True. Always tidies the files an earlier update left behind."""
    updated = False
    if "--after-update" in argv:
        i = argv.index("--after-update")
        try:
            pid = int(argv[i + 1])
            del argv[i:i + 2]
        except (IndexError, ValueError):
            del argv[i:i + 1]
            pid = 0
        if pid:
            hp = kernel32.OpenProcess(0x00100000, False, pid)       # SYNCHRONIZE
            if hp:
                kernel32.WaitForSingleObject(hp, 20000)
                kernel32.CloseHandle(hp)
        updated = True
    if frozen():
        def tidy():
            for _ in range(10):
                _remove(sys.executable + ".old")
                _remove(sys.executable + ".new")
                if not os.path.exists(sys.executable + ".old"):
                    return
                time.sleep(1)
        threading.Thread(target=tidy, daemon=True).start()
    return updated


def auto_loop(upd, wanted, can_install_now, do_install, on_available, first=45, every=6 * 3600):
    """Background checks: soon after start, then every few hours. When an update is
    found it installs on its own if wanted() and can_install_now(), otherwise
    on_available() tells the user once per version."""
    def run():
        time.sleep(first)
        told = None
        while True:
            upd.check()
            if upd.available():
                if wanted() and frozen():
                    for _ in range(60):                  # wait up to an hour for a quiet moment
                        if can_install_now():
                            do_install()
                            break
                        time.sleep(60)
                if upd.available() and told != upd.latest["version"]:
                    told = upd.latest["version"]
                    on_available(upd.latest["version"])
            time.sleep(every)
    threading.Thread(target=run, daemon=True, name="updater").start()
