"""Done step: once the user says the video is OK, tidy up.

Nothing is ever deleted for good: takes go to the Windows Recycle Bin (restore them from there), the
finished video is moved (not copied, not deleted) to the finished folder under its YouTube title.
Folders themselves are never removed (the preset's Output folder stays).
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
from ctypes import wintypes
from pathlib import Path


def title_of(video: str | Path) -> str:
    """The YouTube title: first line of <video>.txt (Video Maker's description), else the file name."""
    txt = Path(video).with_suffix(".txt")
    try:
        first = next((l.strip() for l in txt.read_text(encoding="utf-8").splitlines() if l.strip()), "")
    except OSError:
        first = ""
    from .description import tidy_title   # a {placeholder} an older description left in is dropped, never shown
    return tidy_title(first) or Path(video).stem


def file_name(title: str) -> str:
    """A title as a Windows file name, the way the finished videos are named: | and : become their
    full-width look-alikes (｜ ：), other forbidden characters are dropped."""
    t = title.replace("|", "｜").replace(":", "：").replace("?", "？").replace('"', "”")
    t = re.sub(r'[<>/\\*\x00-\x1f]+', " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t[:180] or "video"


def free_path(p: Path) -> Path:
    n = 2
    out = p
    while out.exists():
        out = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    return out


def move_final(video: str | Path, dest_dir: str | Path) -> list[Path]:
    """Move the video and its .txt to dest_dir as "<title>.mp4/.txt". Returns the new paths."""
    video = Path(video)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = free_path(dest_dir / (file_name(title_of(video)) + video.suffix))
    moved = [Path(shutil.move(str(video), str(target)))]
    for ext in (".txt", ".youtube.json", ".shorts.json"):   # its description, its upload, its Shorts' edits
        side = video.with_suffix(ext)
        if side.exists():
            moved.append(Path(shutil.move(str(side), str(target.with_suffix(ext)))))
    # its Shorts (videomaker/shorts.py): same name + _short, or one per fight + _short_<n>
    head = f"{video.stem}_short_"                         # no glob: titles may hold [ ]
    tails = ["_short"] + [p.stem[len(video.stem):] for p in video.parent.iterdir()
                          if p.suffix.lower() == ".mp4" and p.stem.startswith(head) and p.stem[len(head):].isdigit()]
    for tail in tails:
        short = video.with_name(f"{video.stem}{tail}.mp4")
        if not short.exists():
            continue
        to = target.with_name(f"{target.stem}{tail}.mp4")
        moved.append(Path(shutil.move(str(short), str(to))))
        for ext in (".txt", ".youtube.json"):
            if short.with_suffix(ext).exists():
                moved.append(Path(shutil.move(str(short.with_suffix(ext)), str(to.with_suffix(ext)))))
    return moved


# ------------------------------------------------------------------ Recycle Bin
class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


FO_DELETE = 3
FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400


CHECKS = Path(__file__).resolve().parent.parent / "checks.json"


def protected() -> set[str]:
    """Test files that are never recycled: the recordings listed in checks.json (tools/check.py), each
    folder there meaning every file in it, plus the recorder's .json next to each."""
    import json
    try:
        entries = json.loads(CHECKS.read_text(encoding="utf-8-sig")).get("identify", [])
    except (OSError, ValueError):
        return set()
    out = set()
    for e in entries:
        q = Path(e)
        files = [f for f in q.iterdir() if f.is_file()] if q.is_dir() else [q]
        for f in files:
            out |= {os.path.normcase(str(f.resolve())), os.path.normcase(str(f.with_suffix(".json").resolve()))}
    return out


def recycle(paths: list[str | Path]) -> tuple[list[Path], list[Path]]:
    """Send files to the Recycle Bin (never a permanent delete). Returns (recycled, failed).
    Test files (checks.json, see protected()) are skipped: they are in neither list."""
    done, failed = [], []
    keep = protected()
    for p in (Path(x) for x in paths):
        if not p.is_file() or os.path.normcase(str(p.resolve())) in keep:
            continue
        op = _SHFILEOPSTRUCTW(None, FO_DELETE, str(p.resolve()) + "\0\0", None,
                              FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI, False, None, None)
        ok = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted
        (done if ok and not p.exists() else failed).append(p)
    return done, failed


def with_sidecars(videos: list[str | Path]) -> list[Path]:
    """Each take plus the recorder's <take>.json next to it."""
    out = []
    for v in (Path(x) for x in videos):
        out.append(v)
        if v.with_suffix(".json").exists():
            out.append(v.with_suffix(".json"))
    return out


def size_of(paths) -> int:
    total = 0
    for p in paths:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    return total


def fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"
