"""What the app remembers between sessions (user_settings.json): music library, playlists, card folder."""
from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "user_settings.json"
DEFAULT_CARD_FOLDER = str(Path(__file__).resolve().parent.parent / "Template_Generator" / "output")
_SHARED: dict[str, dict] = {}       # one settings dict per file, shared by every UserConfig of the app


class UserConfig:
    """Things remembered between sessions: music library folder and the last playlist of each preset.
    Every UserConfig of one file shares the same data, so a change made in one mode is seen (and saved)
    by all the others."""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        key = os.path.normcase(str(path))
        if key not in _SHARED:
            try:
                _SHARED[key] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _SHARED[key] = {}
        self.data = _SHARED[key]
        self.data.setdefault("music_library", "")
        self.data.setdefault("playlists", {})
        self.data.setdefault("repeats", {})
        # where cards and thumbnails are saved (Generate) and read (Recordings, Card "Add…")
        self.data.setdefault("card_folder", DEFAULT_CARD_FOLDER)

    @property
    def card_folder(self) -> str:
        return self.data["card_folder"] or DEFAULT_CARD_FOLDER

    @card_folder.setter
    def card_folder(self, v: str):
        self.data["card_folder"] = str(Path(v)) if v else DEFAULT_CARD_FOLDER
        self.save()

    @property
    def library(self) -> str:
        return self.data["music_library"]

    @library.setter
    def library(self, v: str):
        self.data["music_library"] = v
        self.save()

    def playlist(self, preset: str) -> list[str]:
        return [f for f in self.data["playlists"].get(preset, []) if Path(f).exists()]

    def repeats(self, preset: str) -> dict:
        return dict(self.data["repeats"].get(preset, {}))

    def set_playlist(self, preset: str, files: list[str], repeats: dict | None = None):
        self.data["playlists"][preset] = list(files)
        if repeats is not None:
            self.data["repeats"][preset] = {f: v for f, v in repeats.items() if f in files and v != "1"}
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        try:
            from creator.watch import touch_seen
            touch_seen(self.path)               # our own write: not a change from outside
        except Exception:
            pass

    def reload(self):
        """Read the file again (changed outside the app); every UserConfig of it sees the new values."""
        try:
            new = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self.data.clear()
        self.data.update(new)
        self.data.setdefault("music_library", "")
        self.data.setdefault("playlists", {})
        self.data.setdefault("repeats", {})
        self.data.setdefault("card_folder", DEFAULT_CARD_FOLDER)
        return True

