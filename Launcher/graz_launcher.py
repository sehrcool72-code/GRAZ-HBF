#!/usr/bin/env python3
"""GRAZ HBF launcher (beta).

Installs, updates and starts the game from GitHub Releases of the configured repository
(launcher_config.json -> "github_repo": "owner/name", or the Settings panel).
Release assets (see README.md): GrazHbf-<version>-Win64.zip, GrazHbf-<version>-Linux.tar.gz (or .zip),
and SHA256SUMS.txt. Without a repository it can start a local developer build (repo checkout).
Talks to api.github.com / github.com only, sends no data about the player.
"""
import hashlib
import json
import os
import re
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from pathlib import Path

from PySide6.QtCore import (Property, QObject, QSettings, QStandardPaths, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401  (typed root window for --screenshot)

LAUNCHER_VERSION = "0.1.0-beta"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
IS_WIN = sys.platform.startswith("win")
PLATFORM_TAG = "Win64" if IS_WIN else "Linux"
UA = b"GrazHbf-Launcher/" + LAUNCHER_VERSION.encode()


def _load_config():
    try:
        return json.loads((HERE / "launcher_config.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _default_install_dir():
    base = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation) if IS_WIN else \
        str(Path.home() / "Games")
    return str(Path(base) / "GrazHbf")


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0


def _safe_extract(archive: Path, dest: Path):
    """Extract zip/tar into dest, refusing paths that escape it."""
    dest = dest.resolve()

    def check(name):
        target = (dest / name).resolve()
        if dest != target and dest not in target.parents:
            raise RuntimeError(f"unsafe path in archive: {name}")

    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as z:
            for n in z.namelist():
                check(n)
            z.extractall(dest)
            if not IS_WIN:  # keep executable bits
                for info in z.infolist():
                    mode = (info.external_attr >> 16) & 0o777
                    if mode:
                        os.chmod(dest / info.filename, mode)
    else:
        with tarfile.open(archive, "r:*") as t:
            for m in t.getmembers():
                check(m.name)
                if m.issym() or m.islnk():
                    check(os.path.join(os.path.dirname(m.name), m.linkname))
            t.extractall(dest, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(dest)


class _Worker(QObject):
    """Bridges a Python thread back to the Qt thread."""
    done = Signal(bool, str)


class Launcher(QObject):
    changed = Signal()
    newsChanged = Signal()

    def __init__(self):
        super().__init__()
        self.cfg = _load_config()
        self.settings = QSettings("GrazHbf", "Launcher")
        self.net = QNetworkAccessManager(self)
        self._state = "checking"
        self._status = ""
        self._progress = 0.0
        self._speed = ""
        self._latest = None          # dict: version, notes, asset{name,url,size}, sums_url
        self._news = list(self.cfg.get("news", []))
        self._reply = None
        self._file = None
        self._t0 = 0.0
        self._worker = _Worker()
        self._worker.done.connect(self._on_worker_done)
        self._running_timer = QTimer(self, singleShot=True, interval=6000, timeout=self._refresh_state)
        QTimer.singleShot(200, self.checkUpdates)

    # ---------------------------------------------------------------- properties
    def _get(self, key, default):
        v = self.settings.value(key, default)
        if isinstance(default, bool):
            return v in (True, "true", "1", 1)
        return v

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def statusText(self):
        return self._status

    @Property(float, notify=changed)
    def progress(self):
        return self._progress

    @Property(str, notify=changed)
    def speedText(self):
        return self._speed

    @Property(str, constant=True)
    def launcherVersion(self):
        return LAUNCHER_VERSION

    @Property(str, constant=True)
    def platformName(self):
        return "Windows" if IS_WIN else "Linux"

    @Property(str, notify=changed)
    def installedVersion(self):
        return self._installed().get("version", "")

    @Property(str, notify=changed)
    def latestVersion(self):
        return (self._latest or {}).get("version", "")

    @Property(str, notify=changed)
    def repo(self):
        return self._get("repo", self.cfg.get("github_repo", "")) or ""

    @Property(str, notify=changed)
    def installDir(self):
        return self._get("installDir", _default_install_dir())

    @Property(str, notify=changed)
    def lang(self):
        return self._get("lang", "de")

    @Property(bool, notify=changed)
    def musicOn(self):
        return self._get("musicOn", True)

    @Property(bool, notify=changed)
    def windowed(self):
        return self._get("windowed", False)

    @Property(str, notify=changed)
    def extraArgs(self):
        return self._get("extraArgs", "")

    @Property(bool, constant=True)
    def devAvailable(self):
        return self._dev_script() is not None

    @Property("QVariantList", notify=newsChanged)
    def news(self):
        return self._news

    # ---------------------------------------------------------------- helpers
    def _set(self, state=None, status=None, progress=None, speed=None):
        if state is not None:
            self._state = state
        if status is not None:
            self._status = status
        if progress is not None:
            self._progress = progress
        if speed is not None:
            self._speed = speed
        self.changed.emit()

    def _t(self, de, en):
        return de if self.lang == "de" else en

    def _game_dir(self):
        return Path(self.installDir) / "game"

    def _installed(self):
        try:
            return json.loads((Path(self.installDir) / "installed.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _dev_script(self):
        root = Path(__file__).resolve().parent.parent
        s = root / "Tools" / "play_menu.sh"
        return s if (not IS_WIN and s.exists() and (root / "GrazHbf" / "GrazHbf.uproject").exists()) else None

    def _game_exe(self):
        g = self._game_dir()
        cands = [g / "GrazHbf.exe"] if IS_WIN else [g / "GrazHbf.sh", g / "GrazHbf" / "Binaries" / "Linux" / "GrazHbf"]
        if not IS_WIN:
            cands += sorted((g / "GrazHbf" / "Binaries" / "Linux").glob("GrazHbf-Linux-*")) if (g / "GrazHbf").exists() else []
        return next((c for c in cands if c.exists()), None)

    def _refresh_state(self):
        inst = self._installed().get("version")
        exe = self._game_exe()
        if exe and inst:
            if self._latest and self._latest.get("version") and self._latest["version"] != inst:
                self._set("update", self._t(f"Update verfügbar: {self._latest['version']}",
                                            f"Update available: {self._latest['version']}"))
            else:
                self._set("installed", self._t("Bereit.", "Ready."))
        elif self._latest:
            size = _human(self._latest["asset"]["size"])
            self._set("notinstalled", self._t(f"Beta {self._latest['version']} · {size}",
                                              f"Beta {self._latest['version']} · {size}"))
        elif self._dev_script():
            self._set("dev", self._t("Entwickler-Build aus dem Projektordner.", "Developer build from the project folder."))
        elif not self.repo:
            self._set("norepo", self._t("Noch kein Update-Server eingerichtet (Einstellungen → GitHub-Repo).",
                                        "No update server set up yet (Settings → GitHub repo)."))
        else:
            self._set("offline", self._t("Keine Beta-Version gefunden.", "No beta build found."))

    # ---------------------------------------------------------------- updates
    def _request(self, url):
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", UA)
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
        return req

    @Slot()
    def checkUpdates(self):
        repo = self.repo.strip().strip("/")
        if not repo or repo.count("/") != 1:
            self._latest = None
            self._refresh_state()
            return
        self._set("checking", self._t("Suche nach Updates…", "Checking for updates…"))
        reply = self.net.get(self._request(f"https://api.github.com/repos/{repo}/releases?per_page=10"))
        reply.finished.connect(lambda r=reply: self._on_releases(r))

    def _on_releases(self, reply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            self._latest = None
            self._refresh_state()
            if self._state in ("norepo", "offline"):
                self._set(status=self._t("Update-Server nicht erreichbar.", "Update server unreachable."))
            return
        try:
            releases = json.loads(bytes(reply.readAll()).decode("utf-8"))
        except Exception:
            releases = []
        news, latest = [], None
        for r in releases:
            if r.get("draft"):
                continue
            ver = r.get("tag_name") or r.get("name") or "?"
            news.append({"title": r.get("name") or ver, "date": (r.get("published_at") or "")[:10],
                         "body": (r.get("body") or "").strip()[:1200], "url": r.get("html_url", "")})
            if latest is None:
                assets = r.get("assets", [])
                exts = (".zip", ".tar.gz", ".tgz", ".tar.xz", ".tar.zst")
                mine = [a for a in assets if a["name"].lower().startswith("grazhbf-") and PLATFORM_TAG.lower() in a["name"].lower()]
                whole = next((a for a in mine if a["name"].lower().endswith(exts)), None)
                parts = sorted((a for a in mine if re.search(r"\.(zip|tar\.gz|tgz|tar\.xz|tar\.zst)\.\d{3}$", a["name"].lower())),
                               key=lambda a: a["name"])
                sums = next((a for a in assets if a["name"].upper().startswith("SHA256SUMS")), None)
                pick = [whole] if whole else parts
                if pick:
                    base = pick[0]["name"] if whole else pick[0]["name"].rsplit(".", 1)[0]
                    latest = {"version": ver, "asset": {"name": base, "urls": [a["browser_download_url"] for a in pick],
                                                        "size": sum(a.get("size", 0) for a in pick)},
                              "sums_url": sums["browser_download_url"] if sums else ""}
        self._latest = latest
        if news:
            self._news = news[:6] + [n for n in self.cfg.get("news", []) if n.get("pinned")]
            self.newsChanged.emit()
        self._refresh_state()

    # ---------------------------------------------------------------- actions
    @Slot()
    def primaryAction(self):
        if self._state in ("installed", "dev"):
            self._launch()
        elif self._state in ("notinstalled", "update"):
            self._start_download()
        elif self._state == "downloading":
            self.cancelDownload()
        elif self._state in ("norepo", "offline", "error"):
            self.checkUpdates()

    def _launch(self):
        args = (["-windowed", "-ResX=1600", "-ResY=900"] if self.windowed else []) + self.extraArgs.split()
        try:
            if self._state == "dev":
                cmd = ["bash", str(self._dev_script())] + (["--windowed"] if self.windowed else [])
                subprocess.Popen(cmd, cwd=str(self._dev_script().parent.parent), start_new_session=True)
            else:
                exe = self._game_exe()
                flags = {"creationflags": 0x00000008 | 0x00000200} if IS_WIN else {"start_new_session": True}
                if not IS_WIN:
                    os.chmod(exe, os.stat(exe).st_mode | 0o111)
                subprocess.Popen([str(exe)] + args, cwd=str(exe.parent), **flags)
            self._set("running", self._t("GRAZ HBF startet… Viel Glück.", "GRAZ HBF is starting… Good luck."))
            self._running_timer.start()
        except Exception as e:
            self._set("error", self._t(f"Start fehlgeschlagen: {e}", f"Launch failed: {e}"))

    def _start_download(self):
        a = self._latest["asset"]
        tmp = Path(self.installDir) / ".download"
        tmp.mkdir(parents=True, exist_ok=True)
        self._part = tmp / (a["name"] + ".part")
        self._file = open(self._part, "wb")
        self._t0 = time.time()
        self._urls, self._done_bytes = list(a["urls"]), 0
        self._set("downloading", self._t("Lade herunter…", "Downloading…"), 0.0, "")
        self._next_part()

    def _next_part(self):
        self._reply = self.net.get(self._request(self._urls.pop(0)))
        self._reply.readyRead.connect(self._on_ready_read)
        self._reply.downloadProgress.connect(self._on_progress)
        self._reply.finished.connect(self._on_download_finished)

    def _on_ready_read(self):
        if self._reply and self._file:
            self._file.write(bytes(self._reply.readAll()))

    def _on_progress(self, got, total):
        got += self._done_bytes
        total = self._latest["asset"]["size"] or (total + self._done_bytes)
        dt = max(time.time() - self._t0, 0.001)
        rate = got / dt
        eta = (total - got) / rate if rate > 0 and total > 0 else 0
        self._set(progress=(got / total) if total else 0.0,
                  speed=f"{_human(got)} / {_human(total)}  ·  {_human(rate)}/s  ·  {int(eta // 60)}:{int(eta % 60):02d}")

    @Slot()
    def cancelDownload(self):
        if self._reply:
            self._reply.abort()

    def _on_download_finished(self):
        reply, self._reply = self._reply, None
        self._on_ready_read_final(reply)
        ok = reply.error() == QNetworkReply.NoError
        reply.deleteLater()
        if ok and self._urls:
            self._done_bytes = self._file.tell()
            self._next_part()
            return
        self._file.close()
        self._file = None
        if not ok:
            self._part.unlink(missing_ok=True)
            self._set("error", self._t("Download abgebrochen.", "Download cancelled."), 0.0, "")
            QTimer.singleShot(2500, self._refresh_state)
            return
        self._set("verifying", self._t("Prüfe Datei…", "Verifying…"), 1.0, "")
        sums_url = self._latest.get("sums_url")
        if sums_url:
            r = self.net.get(self._request(sums_url))
            r.finished.connect(lambda r=r: self._on_sums(r))
        else:
            self._install(None)

    def _on_ready_read_final(self, reply):
        if self._file:
            self._file.write(bytes(reply.readAll()))

    def _on_sums(self, reply):
        reply.deleteLater()
        expected = None
        if reply.error() == QNetworkReply.NoError:
            for line in bytes(reply.readAll()).decode("utf-8", "replace").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[-1].lstrip("*") == self._latest["asset"]["name"]:
                    expected = parts[0].lower()
        self._install(expected)

    def _install(self, expected_sha):
        part, asset, version = self._part, self._latest["asset"], self._latest["version"]
        install = Path(self.installDir)

        def work():
            try:
                h = hashlib.sha256()
                with open(part, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                if expected_sha and h.hexdigest() != expected_sha:
                    raise RuntimeError("SHA-256 mismatch")
                archive = part.with_suffix("")
                part.replace(archive)
                staging = install / "game_new"
                shutil.rmtree(staging, ignore_errors=True)
                staging.mkdir(parents=True)
                _safe_extract(archive, staging)
                kids = [p for p in staging.iterdir()]
                src = kids[0] if len(kids) == 1 and kids[0].is_dir() else staging
                shutil.rmtree(install / "game", ignore_errors=True)
                shutil.move(str(src), str(install / "game"))
                shutil.rmtree(staging, ignore_errors=True)
                archive.unlink(missing_ok=True)
                (install / "installed.json").write_text(json.dumps(
                    {"version": version, "asset": asset["name"], "sha256": h.hexdigest(),
                     "installed": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
                self._worker.done.emit(True, "")
            except Exception as e:
                self._worker.done.emit(False, str(e))

        self._set("installing", self._t("Installiere…", "Installing…"))
        threading.Thread(target=work, daemon=True).start()

    def _on_worker_done(self, ok, err):
        if ok:
            self._set(progress=0.0, speed="")
            self._refresh_state()
        else:
            self._set("error", self._t(f"Installation fehlgeschlagen: {err}", f"Install failed: {err}"), 0.0, "")

    # ---------------------------------------------------------------- settings
    @Slot(str)
    def setRepo(self, v):
        self.settings.setValue("repo", v.strip())
        self.changed.emit()
        self.checkUpdates()

    @Slot(str)
    def setInstallDir(self, v):
        v = v.replace("file://", "") if v.startswith("file://") else v
        if v:
            self.settings.setValue("installDir", v)
            self.changed.emit()
            self._refresh_state()

    @Slot(str)
    def setLang(self, v):
        self.settings.setValue("lang", v)
        self.changed.emit()
        self._refresh_state()

    @Slot(bool)
    def setMusicOn(self, v):
        self.settings.setValue("musicOn", v)
        self.changed.emit()

    @Slot(bool)
    def setWindowed(self, v):
        self.settings.setValue("windowed", v)
        self.changed.emit()

    @Slot(str)
    def setExtraArgs(self, v):
        self.settings.setValue("extraArgs", v)
        self.changed.emit()

    @Slot()
    def openInstallDir(self):
        Path(self.installDir).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.installDir))

    @Slot(str)
    def openUrl(self, url):
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def openRepo(self):
        if self.repo:
            self.openUrl(f"https://github.com/{self.repo}")


def main():
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("GRAZ HBF Launcher")
    app.setOrganizationName("GrazHbf")
    app.setWindowIcon(QIcon(str(HERE / "assets" / "icon.png")))
    for f in (HERE / "assets" / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    launcher = Launcher()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("L", launcher)
    engine.rootContext().setContextProperty("assetsUrl", QUrl.fromLocalFile(str(HERE / "assets") + "/").toString())
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    if "--screenshot" in sys.argv:  # CI/review: save a screenshot and quit
        out = sys.argv[sys.argv.index("--screenshot") + 1]
        win = engine.rootObjects()[0]

        def shot():
            try:
                win.grabWindow().save(out)
            finally:
                app.quit()
        QTimer.singleShot(3000, shot)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
