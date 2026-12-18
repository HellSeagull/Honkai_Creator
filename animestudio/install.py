"""Download, verify and unpack the pinned AnimeStudio CLI release (standard library only).

The zip goes to bin/<tag>/ next to this file (gitignored). Nothing is done when that version is
already installed; a new pinned tag installs into its own folder.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import version

BIN = Path(__file__).resolve().parent / "bin"
MARKER = ".installed"   # holds the sha256 of the zip the folder was unpacked from


class InstallError(RuntimeError):
    """The CLI could not be downloaded, verified or unpacked."""


def install_dir(tag: str = version.TAG) -> Path:
    return BIN / tag


def exe_path(tag: str = version.TAG) -> Path:
    return install_dir(tag) / version.EXE_NAME


def is_installed() -> bool:
    d = install_dir()
    marker = d / MARKER
    return (d / version.EXE_NAME).is_file() and marker.is_file() \
        and marker.read_text(encoding="ascii").strip() == version.SHA256


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _download(url: str, dest: Path, progress=None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "animestudio-installer"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while block := r.read(1 << 20):
                f.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
    except (urllib.error.URLError, OSError) as e:
        raise InstallError(f"Could not download the AnimeStudio CLI from {url}: {e}") from e


def _extract(zip_path: Path, dest: Path) -> None:
    root = dest.resolve()
    try:
        with zipfile.ZipFile(zip_path) as z:
            for name in z.namelist():
                target = (root / name).resolve()
                if target != root and root not in target.parents:
                    raise InstallError(f"Unsafe path in the AnimeStudio zip: {name}")
            z.extractall(root)
    except zipfile.BadZipFile as e:
        raise InstallError(f"The AnimeStudio zip is damaged: {e}") from e


def ensure_installed(progress=None) -> Path:
    """Return the path of AnimeStudio.CLI.exe, installing the pinned release first if needed.

    progress(done_bytes, total_bytes) is called while downloading, if given.
    """
    if is_installed():
        return exe_path()
    if not version.SHA256 or not version.TAG:
        raise InstallError("No AnimeStudio release is pinned: set TAG and SHA256 in animestudio/version.py.")
    BIN.mkdir(parents=True, exist_ok=True)
    zip_path = BIN / (version.ZIP_NAME + ".part")
    staging = BIN / (version.TAG + ".partial")
    try:
        _download(version.ZIP_URL, zip_path, progress)
        got = _sha256(zip_path)
        if got != version.SHA256.lower():
            raise InstallError(f"Checksum mismatch for {version.ZIP_NAME}: expected {version.SHA256}, got {got}. "
                               "The download is corrupt or the pin in animestudio/version.py is wrong.")
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir()
        _extract(zip_path, staging)
        if not (staging / version.EXE_NAME).is_file():
            raise InstallError(f"{version.EXE_NAME} is missing from {version.ZIP_NAME}.")
        (staging / MARKER).write_text(version.SHA256, encoding="ascii")
        final = install_dir()
        if final.exists():   # an incomplete or mismatched earlier install of the same tag
            shutil.rmtree(final)
        staging.rename(final)
    finally:
        zip_path.unlink(missing_ok=True)
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
    return exe_path()


def main() -> int:
    def show(done, total):
        if total:
            print(f"\r  {done * 100 // total:3d}%  {done >> 20} / {total >> 20} MB", end="", flush=True)
    try:
        already = is_installed()
        exe = ensure_installed(None if already else show)
    except InstallError as e:
        print(f"\nerror: {e}", file=sys.stderr)
        return 1
    print(("\n" if not already else "") + f"AnimeStudio {version.TAG}: {exe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
