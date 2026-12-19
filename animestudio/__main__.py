"""python -m animestudio install | help | path | run -- ARGS | update GAME [--game-folder DIR] [--cache DIR]

update HI3 | HSR: extract the game's pictures, name them and rebuild the staging library (animestudio/work/library;
the other game's pictures stay). The folders default to Settings › Folders (user_settings.json), else the detected
ones. --cache is only for HI3 (Star Rail's names are read from its install folder)."""
import json
import sys

from . import cli, install


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "help"
    if cmd == "install":
        return install.main()
    try:
        if cmd == "path":
            print(install.ensure_installed())
            return 0
        if cmd == "help":
            print(cli.help_text())
            return 0
        if cmd == "update":
            return update(argv[1:])
        if cmd == "run":
            args = argv[1:]
            if args[:1] == ["--"]:
                args = args[1:]
            result = cli.run(args, check=False, on_line=print)
            return result.returncode or (1 if result.failure else 0)
    except (install.InstallError, cli.CliError, cli.Cancelled) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


def update(argv: list[str]) -> int:
    import argparse
    from . import gamelib
    ap = argparse.ArgumentParser(prog="python -m animestudio update")
    ap.add_argument("game", choices=gamelib.supported())
    ap.add_argument("--game-folder", help="game install folder (or its bundle folder)")
    ap.add_argument("--cache", help="the game's data cache folder (HI3)")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):    # game names may not fit the console's code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        summary = gamelib.update_from_game(a.game, a.game_folder, a.cache, status=print)
    except gamelib.GameLibError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
