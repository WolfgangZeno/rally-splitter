"""Finds and installs new versions from GitHub. Sends nothing about the user or the videos."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
import urllib.request

from language import tr
from version import VERSION

API = "https://api.github.com/repos/WolfgangZeno/rally-splitter/releases/latest"
PAGE = "https://github.com/WolfgangZeno/rally-splitter/releases"
SETUP = "RallySplitter-Setup.exe"
FOLDER = "RallySplitter_update_"


def numbers(version):
    return tuple(int(part) for part in version.lstrip("v").split("."))


def fetch(url, timeout=10):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "RallySplitter"}), timeout=timeout)


def installed():
    """True for the installed app, False for the source code or the portable file."""
    return getattr(sys, "frozen", False) and (Path(sys.executable).parent / "unins000.exe").exists()


def newer():
    """{"version", "url", "sha256", "size"} of a newer release, or None."""
    with fetch(API) as reply:
        release = json.load(reply)
    if numbers(release["tag_name"]) <= numbers(VERSION):
        return None
    asset = next(a for a in release["assets"] if a["name"] == SETUP)
    kind, _, checksum = (asset.get("digest") or "").partition(":")
    if kind != "sha256" or not asset["browser_download_url"].startswith(PAGE + "/download/"):
        raise ValueError(tr("The new version cannot be verified."))
    return {"version": release["tag_name"].lstrip("v"), "url": asset["browser_download_url"],
            "sha256": checksum, "size": asset["size"]}


def download(update, progress=lambda share: None):
    """Fetch the setup program and check that it is complete and genuine."""
    folder = Path(tempfile.mkdtemp(prefix=FOLDER))
    target = folder / SETUP
    checksum, got = hashlib.sha256(), 0
    try:
        with fetch(update["url"], 30) as reply, target.open("wb") as file:
            while block := reply.read(1 << 17):
                file.write(block)
                checksum.update(block)
                got += len(block)
                progress(min(1, got / update["size"]))
        if checksum.hexdigest() != update["sha256"].lower():
            raise ValueError(tr("The download is damaged. Please try again."))
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return target


def clean():
    """Delete setup programs of earlier updates. A newer one may still be running."""
    for folder in Path(tempfile.gettempdir()).glob(FOLDER + "*"):
        try:
            if time.time() - folder.stat().st_mtime > 86400:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def install(setup):
    """Start setup. It removes the old version, installs the new one and starts it."""
    sp.Popen([str(setup), "/SILENT", "/SP-", "/NORESTART", "/RELAUNCH=1"])
