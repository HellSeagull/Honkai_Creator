"""Game pictures → staging library: the AnimeStudio CLI export, the names script, then build_library.py.

    update_from_game("HI3", install="...", cache="...", status=print)

Per-game data (CLI game name, bundle sub-folder, cache folder, launcher keys) is in games.json. Everything is
written under WORK (animestudio/work, gitignored, app-owned):
    work/extract/<bh3|sr>_target/   CLI output (the layout build_library.py reads)
    work/names/bh3_names.json       bh3_names.py output (game data: never commit)
    work/library/                   build_library.py output (deleted and rebuilt each run) + index.json
    work/index.prev.json            the library's index.json before the last rebuild (to tell what is new)
This staging library is not Template_Generator/library/: pictures are added from it to library entries later.
Standard library only; the tools/ scripts run in their own `python -I` process.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from . import cli
from .install import ensure_installed, is_installed

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
GAMES_FILE = PACKAGE / "games.json"
TOOLS = PACKAGE / "tools"
WORK = PACKAGE / "work"
EXTRACT = WORK / "extract"
NAMES = WORK / "names"
LIBRARY = WORK / "library"
PREV_INDEX = WORK / "index.prev.json"
USER_SETTINGS = ROOT / "user_settings.json"     # where Settings › Folders keeps the game folders
NAMES_SCRIPTS = {"HI3": TOOLS / "bh3_names" / "bh3_names.py"}
SPRITES = Path("assets/asbres/spriteoutput")     # inside a <game>_target folder

Status = Callable[[str], None]


class GameLibError(RuntimeError):
    """A step of update_from_game failed (message says which and why)."""


def games() -> dict:
    return json.loads(GAMES_FILE.read_text(encoding="utf-8"))


def game_info(game: str) -> dict:
    g = games().get(game)
    if not g:
        raise GameLibError(f"Unknown game {game!r} (known: {', '.join(games())})")
    return g


# ------------------------------------------------------------------ folders: detection and settings
def settings_key(game: str, kind: str) -> str:
    """user_settings.json key of a game folder: kind "game" (install folder) or "cache" (data cache)."""
    return f"{game.lower()}_{kind}_folder"


def _hoyoplay_installs(keys: list[str]) -> list[Path]:
    """GameInstallPath values HoYoPlay keeps in the registry for these game ids (any region / channel)."""
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for vendor in ("Cognosphere", "miHoYo"):
        try:
            base = winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\{vendor}\HYP\1_0")
        except OSError:
            continue
        with base:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(base, i)
                except OSError:
                    break
                i += 1
                if not any(sub.startswith(k) for k in keys):
                    continue
                try:
                    with winreg.OpenKey(base, sub) as k:
                        v, _ = winreg.QueryValueEx(k, "GameInstallPath")
                    if v:
                        out.append(Path(v))
                except OSError:
                    pass
    return out


def detect_install(game: str) -> str:
    """The game's install folder (the one holding its exe), or "" if none is found."""
    g = game_info(game)
    cands = _hoyoplay_installs(g.get("hoyoplay_keys", []))
    for env in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        pf = os.environ.get(env)
        if pf:
            cands += [Path(pf) / "HoYoPlay" / "games" / n for n in g.get("install_names", [])]
            cands += [Path(pf) / n for n in g.get("install_names", [])]
    for c in cands:
        if (c / g["exe"]).is_file():
            return str(c)
    return ""


def detect_cache(game: str) -> str:
    """The game's data cache (read by the names script), or "" if it isn't there."""
    rel = game_info(game).get("cache")
    if not rel:
        return ""
    p = Path.home() / rel
    return str(p) if p.is_dir() else ""


def _saved() -> dict:
    try:
        return json.loads(USER_SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def folder(game: str, kind: str) -> str:
    """The folder Settings › Folders shows: the saved one, else the detected one ("" if neither)."""
    saved = _saved().get(settings_key(game, kind))
    if saved:
        return saved
    return detect_install(game) if kind == "game" else detect_cache(game)


def bundle_dir(game: str, install: str) -> Path:
    """The bundle folder the CLI reads: <install>/<bundles> when install is the game folder, else install itself
    (the user may point Settings straight at the bundle folder)."""
    g = game_info(game)
    p = Path(install)
    sub = p / g["bundles"]
    return sub if (p / g["exe"]).is_file() or sub.is_dir() else p


# ------------------------------------------------------------------ staging folders (app-owned only)
def _inside_work(path: Path) -> bool:
    w, p = WORK.resolve(), path.resolve()
    return p != w and w in p.parents


def _clear(path: Path) -> None:
    """Empty an app-owned staging folder (regenerated data, never a user folder)."""
    if not _inside_work(path):
        raise GameLibError(f"Refusing to clear {path}: not inside {WORK}")
    if path.exists():
        shutil.rmtree(path)


# ------------------------------------------------------------------ steps
def _python() -> str:
    """python.exe for the tool scripts (the app itself runs under pythonw.exe)."""
    exe = Path(sys.executable)
    con = exe.with_name("python.exe")
    return str(con if con.is_file() else exe)


def _run_tool(script: Path, args: list, status: Status, stop: Callable[[], bool] | None, what: str) -> list[str]:
    """Run a tools/ script in isolated mode (it reads game files), stream its lines; return them."""
    cmd = [_python(), "-I", str(script), *map(str, args)]
    lines: list[str] = []
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace", creationflags=flags, cwd=str(WORK)) as p:
        for line in p.stdout:
            if stop is not None and stop():
                p.kill()
                raise cli.Cancelled(f"{what} stopped")
            line = line.rstrip("\r\n")
            lines.append(line)
            status(f"{what}: {line}")
        code = p.wait()
    if code:
        tail = "\n".join(lines[-15:])
        raise GameLibError(f"{what} failed (exit code {code}):\n{tail}")
    return lines


def _count_png(folder: Path) -> int:
    return sum(1 for _ in folder.rglob("*.png")) if folder.is_dir() else 0


def update_from_game(game: str, install: str | None = None, cache: str | None = None, *,
                     status: Status | None = None, progress: Callable[[int, int], None] | None = None,
                     stop: Callable[[], bool] | None = None) -> dict:
    """Extract the game's pictures, name them and rebuild the staging library. Returns a summary dict.

    install / cache default to the Settings › Folders values (or the detected ones). status(text) gets each
    step and the tools' output lines; progress(done, total) the CLI download, then the bundles opened by the export;
    stop() cancels (cli.Cancelled).
    """
    status = status or (lambda s: None)
    g = game_info(game)
    script = NAMES_SCRIPTS.get(game)
    if script is None:
        raise GameLibError(f"No names script for {game} yet (only {', '.join(NAMES_SCRIPTS)}).")
    install = install or folder(game, "game")
    cache = cache or folder(game, "cache")
    if not install:
        raise GameLibError(f"{g['title']} folder not found: set it in Settings › Folders.")
    if not cache:
        raise GameLibError(f"{g['title']} data cache not found: set it in Settings › Folders "
                           "(start the game once so it fills it).")
    bundles = bundle_dir(game, install)
    if not bundles.is_dir():
        raise GameLibError(f"{g['title']} bundle folder not found: {bundles}")
    if not Path(cache).is_dir():
        raise GameLibError(f"{g['title']} data cache not found: {cache}")
    t0 = time.time()
    WORK.mkdir(parents=True, exist_ok=True)

    # 1. the CLI (downloaded once)
    if not is_installed():
        status("Downloading AnimeStudio…")

        def dl(done, total):
            if progress:
                progress(done, total)
            if total:
                status(f"Downloading AnimeStudio… {done * 100 // total} %  ({done >> 20} / {total >> 20} MB)")
        ensure_installed(dl)

    # 2. export the pictures (only this game's target is replaced)
    target = EXTRACT / cli.LIBRARY_TARGETS[g["cli_game"]]
    _clear(target)
    status(f"Extracting {g['title']} pictures from {bundles}…")
    total = sum(1 for f in bundles.rglob("*") if f.is_file() and f.suffix.lower() != ".meta")
    loaded = 0

    def line(l: str):
        nonlocal loaded
        if l.startswith("[Info] Loading "):      # one per bundle opened
            loaded += 1
            if progress:
                progress(min(loaded, total), total)
        status(f"AnimeStudio ({loaded}/{total}): {l}")
    cli.export_for_library(g["cli_game"], bundles, EXTRACT, None, on_line=line, stop=stop)
    pictures = _count_png(target)
    if not pictures:
        raise GameLibError(f"AnimeStudio exported no pictures from {bundles}: is it the right folder?")
    t_export = time.time() - t0

    # 3. names (from the data cache)
    if stop is not None and stop():
        raise cli.Cancelled("stopped")
    NAMES.mkdir(parents=True, exist_ok=True)
    status("Naming pictures from the game's data cache…")
    _run_tool(script, [cache, target / SPRITES, NAMES], status, stop, "Names")
    names = NAMES / "bh3_names.json"
    if not names.is_file():
        raise GameLibError(f"The names script wrote no {names.name}.")

    # 4. the staging library (deleted and rebuilt by build_library.py: only ever our own folder)
    if stop is not None and stop():
        raise cli.Cancelled("stopped")
    if LIBRARY.resolve() != (WORK / "library").resolve() or not _inside_work(LIBRARY):
        raise GameLibError(f"Refusing to rebuild {LIBRARY}: not the app's staging library.")
    index = LIBRARY / "index.json"
    if index.is_file():
        shutil.copy2(index, PREV_INDEX)
    args = ["--bh3-names", names]
    sr_names = NAMES / "sr_names.txt"
    if sr_names.is_file():
        args += ["--sr-names", sr_names]
    status("Sorting the library…")
    _run_tool(TOOLS / "library" / "build_library.py", [*args, EXTRACT, LIBRARY], status, stop, "Library")
    try:
        entries = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GameLibError(f"The library has no readable index.json: {e}") from e
    prefix = {"BH3": "bh3/", "SR": "sr/"}[g["cli_game"]]
    in_game = sum(1 for e in entries if e.get("library", "").startswith(prefix))
    summary = {"game": game, "bundles": str(bundles), "cache": str(cache), "pictures": pictures,
               "library": str(LIBRARY), "library_files": len(entries), "game_files": in_game,
               "seconds": round(time.time() - t0, 1), "export_seconds": round(t_export, 1)}
    status(f"{g['title']}: {pictures} pictures extracted, {in_game} in the library "
           f"({summary['seconds']:.0f} s).")
    return summary
