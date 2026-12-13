"""The picture library of a game: Template_Generator/games/<GAME>/library.json + its pictures.

    lib = Library.load("HI3")
    lib.of_kind("character")              entries, in order
    lib.path(rel)                         the picture's file
    lib.thumb(rel, 256)                   a small copy (cached on disk in games/<GAME>/.thumbs)

Edits (merge, split, add, recycle, set) change lib.data; save() writes library.json. Pictures are never
deleted for good: recycle() sends them to the Windows Recycle Bin.
"""
from __future__ import annotations

import hashlib
import os
import json
import re
import threading
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
GAMES = HERE.parent / "games"


def games() -> list[str]:
    return sorted(p.name for p in GAMES.iterdir() if (p / "library.json").exists()) if GAMES.exists() else []


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower()) or "item"


def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "-", name).strip(" .") or "picture"


class Library:
    def __init__(self, game: str, data: dict):
        self.game, self.data = game, data
        self.dir = GAMES / game
        self.lock = threading.Lock()

    @classmethod
    def load(cls, game: str) -> "Library":
        p = GAMES / game / "library.json"
        return cls(game, json.loads(p.read_text(encoding="utf-8")))

    @property
    def file(self) -> Path:
        return self.dir / "library.json"

    def save(self):
        tmp = self.file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.file)
        try:
            from creator.watch import touch_seen
            touch_seen(self.file)
        except ImportError:
            pass

    # ------------------------------------------------------------ reading
    @property
    def items(self) -> list:
        return self.data.setdefault("items", [])

    @property
    def kinds(self) -> dict:
        return self.data.get("kinds", {})

    @property
    def types(self) -> list:
        return self.data.get("types", [])

    def kinds_used(self) -> list[str]:
        """Kinds with entries, and those the game's templates take (extract.json), even empty: a tab to add to."""
        used = {it["kind"] for it in self.items} | self.template_kinds()
        return [k for k in self.kinds if k in used] + sorted(used - set(self.kinds))

    def template_styles(self, kind: str | None) -> list[str]:
        try:
            ex = json.loads((HERE / "extract.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out = []
        for t in ex.get("templates", []):
            for g in t.get("groups", []) if t.get("game") == self.game else ():
                if (kind is None or g.get("kind") == kind) and g.get("style") and g["style"] not in out:
                    out.append(g["style"])
        return out

    def template_kinds(self) -> set:
        try:
            ex = json.loads((HERE / "extract.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        return {g["kind"] for t in ex.get("templates", []) if t.get("game") == self.game
                for g in t.get("groups", []) if g.get("kind")}

    def label(self, kind: str) -> str:
        return self.kinds.get(kind, {}).get("label", kind.title())

    def one(self, kind: str) -> str:
        """The name of one of them: "Weapon" for "Weapons" (kinds' "one", else the label without its s)."""
        k = self.kinds.get(kind, {})
        label = self.label(kind)          # "Bosses" → "Boss", "Matches" → "Match", "Weapons" → "Weapon"
        return k.get("one") or (label[:-2] if re.search(r"(ss|sh|ch|x)es$", label) else re.sub(r"s$", "", label))

    def of_kind(self, kind: str, search: str = "") -> list:
        q = search.strip().lower()
        out = [it for it in self.items if it["kind"] == kind]
        if q:
            out = [it for it in out if q in it.get("name", "").lower() or q in it.get("short", "").lower()
                   or q in it.get("tags", "").lower() or q in it["id"]]
        return out

    def get(self, kind: str, id_: str) -> dict | None:
        return next((it for it in self.items if it["kind"] == kind and it["id"] == id_), None)

    def styles(self, kind: str | None = None) -> list[str]:
        """Styles in use, after those the game's templates take for that kind (extract.json): "starward" is
        offered for a new Star Rail character even when the kind is empty."""
        seen: list[str] = self.template_styles(kind)
        for it in self.items:
            if kind is None or it["kind"] == kind:
                for s in it.get("pictures", {}):
                    if s not in seen:
                        seen.append(s)
        return seen

    @staticmethod
    def first_picture(it: dict, style: str | None = None) -> str | None:
        pics = it.get("pictures", {})
        if style and pics.get(style):
            return pics[style][0]
        return next((ps[0] for ps in pics.values() if ps), None)

    def path(self, rel: str) -> Path:
        return self.dir / "pictures" / rel

    def thumb(self, rel: str, size: int = 256) -> Image.Image | None:
        """A small RGBA copy (fits size × size), cached on disk; None if the picture can't be read."""
        src = self.path(rel)
        try:
            st = src.stat()
        except OSError:
            return None
        h = hashlib.md5(f"{rel}|{st.st_mtime_ns}|{st.st_size}|{size}".encode()).hexdigest()[:16]
        cache = self.dir / ".thumbs" / f"{h}.png"
        if cache.exists():
            try:
                im = Image.open(cache)
                im.load()
                return im.convert("RGBA")
            except (OSError, ValueError):     # half written by another window: made again below
                pass
        try:
            im = Image.open(src).convert("RGBA")
            im.thumbnail((size, size), Image.LANCZOS)
        except (OSError, ValueError):
            return None
        try:                                  # written whole or not at all (two windows may share the cache)
            cache.parent.mkdir(exist_ok=True)
            tmp = cache.with_name(f"{cache.stem}.{os.getpid()}.tmp.png")
            im.save(tmp)
            os.replace(tmp, cache)
        except OSError:
            pass
        return im

    # ------------------------------------------------------------ editing
    def new_id(self, kind: str, name: str) -> str:
        base = slug(name)
        n, i = base, 2
        while self.get(kind, n):
            n, i = f"{base}{i}", i + 1
        return n

    def new_item(self, kind: str, name: str = "New") -> dict:
        it = {"id": self.new_id(kind, name), "kind": kind, "name": name, "short": name, "pictures": {}}
        self.items.append(it)
        return it

    def merge(self, src: dict, dst: dict):
        """src's pictures go to dst (after dst's own); empty fields of dst are taken from src; src goes."""
        for style, pics in src.get("pictures", {}).items():
            have = dst.setdefault("pictures", {}).setdefault(style, [])
            have += [p for p in pics if p not in have]
        for k in ("type", "tags") + tuple(self.kinds.get(src["kind"], {}).get("defaults", [])):
            if src.get(k) and not dst.get(k):
                dst[k] = src[k]
        if src.get("tags") and dst.get("tags") and src["tags"] not in dst["tags"]:
            dst["tags"] = " ".join(dict.fromkeys((dst["tags"] + " " + src["tags"]).split()))
        self.items.remove(src)
        self._relink(src, dst["id"])

    def _relink(self, old: dict, new_id: str | None):
        """Entries whose default (weapon, stigmata...) was `old` now point to new_id (None: cleared)."""
        for it in self.items:
            for k in self.kinds.get(it["kind"], {}).get("defaults", []):
                if k == old["kind"] and it.get(k) == old["id"]:
                    if new_id:
                        it[k] = new_id
                    else:
                        it.pop(k, None)

    def split(self, it: dict, style: str, rel: str) -> dict:
        """One picture of it becomes an entry of its own (named after the file)."""
        it["pictures"][style].remove(rel)
        if not it["pictures"][style]:
            del it["pictures"][style]
        name = Path(rel).stem
        new = self.new_item(it["kind"], name)
        new["pictures"] = {style: [rel]}
        if it.get("type"):
            new["type"] = it["type"]
        self.items.remove(new)
        self.items.insert(self.items.index(it) + 1, new)
        return new

    def make_default(self, it: dict, style: str, rel: str):
        pics = it["pictures"][style]
        pics.remove(rel)
        pics.insert(0, rel)

    def add_picture(self, it: dict, style: str, image: Image.Image, name: str) -> str:
        """Save image into pictures/<kind>/<style>/ and add it to the entry. Returns its path in the library."""
        folder = self.dir / "pictures" / it["kind"] / safe(style)
        folder.mkdir(parents=True, exist_ok=True)
        stem, n = safe(name), 2
        dst = folder / f"{stem}.png"
        while dst.exists():
            dst, n = folder / f"{stem} ({n}).png", n + 1
        image.convert("RGBA").save(dst)
        rel = dst.relative_to(self.dir / "pictures").as_posix()
        it.setdefault("pictures", {}).setdefault(safe(style), []).append(rel)
        return rel

    def recycle_picture(self, it: dict, style: str, rel: str) -> bool:
        """The picture goes to the Recycle Bin (if no other entry uses it) and leaves the entry."""
        used_elsewhere = any(rel in ps for o in self.items if o is not it for ps in o.get("pictures", {}).values())
        if not used_elsewhere and not _recycle(self.path(rel)):
            return False
        full = self.path(rel).parent / "_full" / self.path(rel).name       # an upload's uncut original (Re-crop)
        if not used_elsewhere and full.exists():
            _recycle(full)
        it["pictures"][style].remove(rel)
        if not it["pictures"][style]:
            del it["pictures"][style]
        return True

    def recycle_item(self, it: dict) -> bool:
        for style, pics in list(it.get("pictures", {}).items()):
            for rel in list(pics):
                if not self.recycle_picture(it, style, rel):
                    return False
        self.items.remove(it)
        self._relink(it, None)
        return True


def _recycle(path: Path) -> bool:
    if not path.exists():
        return True
    from videomaker.cleanup import recycle
    done, failed = recycle([path])
    return not failed
