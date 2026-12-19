"""Name-based cutting rules."""
from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass
from pathlib import Path

# in the order they appear in the video; "characters" = character card images after the content, before the outro
SECTIONS = ("intro", "card", "content", "characters", "outro")
RULE_SECTIONS = SECTIONS + ("music",)
# common choices for music "during"; any "+" combination of sections works (e.g. "intro+card")
MUSIC_DURING = ("all", "content", "card+content", "intro+card", "intro+card+content", "content+outro",
                "intro", "card", "outro", "intro+content", "characters", "content+characters",
                "characters+outro")


def during_sections(during: str) -> set[str]:
    """'all' or a '+' list of sections -> set of sections. Raises ValueError if unknown."""
    if during == "all":
        return set(SECTIONS)
    parts = {p.strip() for p in str(during).lower().split("+")}
    bad = parts - set(SECTIONS)
    if bad or not parts:
        raise ValueError(f"'during' must be 'all' or sections joined by '+' ({', '.join(SECTIONS)}); "
                         f"got {during!r}")
    return parts


def parse_time(value) -> float | None:
    """Accept 12, 12.5, '12.5', '1:05', '-0:02', '1:02:03'."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    neg = s.startswith("-")
    s = s.lstrip("+-")
    total = 0.0
    for part in s.split(":"):
        total = total * 60 + float(part)
    return -total if neg else total


def parse_repeat(v) -> int | str | None:
    """1, 2, "3", "3x", "fill" -> 1, 2, 3, 3, "fill"."""
    if v is None or v == "":
        return None
    s = str(v).strip().lower().rstrip("x×")
    if s in ("fill", "loop", "∞"):
        return "fill"
    n = int(float(s))
    if n < 1:
        raise ValueError(f"repeat must be 1 or more, or 'fill' (got {v!r})")
    return n


@dataclass
class Cut:
    rule_name: str
    start: float = 0.0
    end: float | None = None        # timestamp; negative = from clip end
    duration: float | None = None
    mute: bool = False
    speed: float = 1.0
    volume: float = 1.0
    during: str | None = None       # music only: part of the video this track plays over
    repeat: int | str | None = None  # music only: 1, 2, 3... or "fill" (repeat to fill the time left)

    def window(self, clip_len: float | None) -> tuple[float, float | None]:
        """Return (start, kept_length_in_source_seconds) for a clip of clip_len seconds."""
        start = max(0.0, self.start)
        end = self.end
        if end is not None and end <= 0:
            end = (clip_len + end) if clip_len is not None else None
        elif end is None:
            end = clip_len
        if clip_len is not None:
            start = min(start, max(0.0, clip_len - 0.1))
            if end is not None:
                end = min(end, clip_len)
        length = None if end is None else max(0.1, end - start)
        if self.duration is not None:
            src_max = self.duration * self.speed  # duration is measured in output time
            length = src_max if length is None else min(length, src_max)
        return start, length

    def output_length(self, clip_len: float | None) -> float | None:
        _, length = self.window(clip_len)
        if length is None:
            return None
        return length / self.speed

    def describe(self, clip_len: float | None) -> str:
        start, length = self.window(clip_len)
        if length is None:
            txt = f"{start:.1f}s → end"
        else:
            txt = f"{start:.1f}s → {start + length:.1f}s"
        out = self.output_length(clip_len)
        if out is not None:
            txt += f"  ({out:.1f}s)"
        extras = []
        if self.speed != 1:
            extras.append(f"x{self.speed:g}")
        if self.mute:
            extras.append("muted")
        elif self.volume != 1:
            extras.append(f"vol {self.volume:g}")
        if self.during:
            extras.append(f"plays during {self.during}")
        if self.repeat == "fill":
            extras.append("loops to fill")
        elif self.repeat and int(self.repeat) > 1:
            extras.append(f"plays {int(self.repeat)}×")
        if extras:
            txt += "  " + " ".join(extras)
        return txt


class RuleSet:
    def __init__(self, rules: list[dict], path: Path | None = None):
        self.path = path
        self.rules = rules
        for i, r in enumerate(rules):
            if "match" not in r and "regex" not in r:
                raise ValueError(f"Rule #{i + 1} needs 'match' or 'regex'")
            if "regex" in r:
                re.compile(r["regex"], re.IGNORECASE)
            if r.get("section") and r["section"] not in RULE_SECTIONS:
                raise ValueError(f"Rule #{i + 1}: section must be one of {RULE_SECTIONS}")
            if float(r.get("volume", 1)) < 0:
                raise ValueError(f"Rule #{i + 1}: volume cannot be negative")
            for u in [r] + list(r.get("play") or []):
                if u.get("during"):
                    try:
                        during_sections(u["during"])
                    except ValueError as e:
                        raise ValueError(f"Rule #{i + 1}: {e}") from None
            sp = float(r.get("speed", 1))
            if not 0.5 <= sp <= 4:
                raise ValueError(f"Rule #{i + 1}: speed must be between 0.5 and 4")

    @classmethod
    def load(cls, path: str | Path) -> "RuleSet":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        rules = data["rules"] if isinstance(data, dict) else data
        return cls(rules, path)

    def cut_for(self, filename: str, section: str) -> Cut:
        return self._cuts_for(filename, section)[0]

    def section_cuts(self, files: list[str], section: str) -> list[Cut]:
        """One Cut per clip of a section, in list order. Rules that repeat the same pattern are used in
        turn: the 1st clip matching that pattern gets the 1st of those rules, the 2nd clip the 2nd rule...
        (the last one is reused when there are more clips than rules). A lone rule applies to every clip."""
        used: dict = {}
        out = []
        for f in files:
            name = Path(f).name
            hits = [(i, r, g) for i, r in enumerate(self.rules)
                    if (g := self._match(r, name, section)) is not None]
            if not hits:
                out.append(Cut(rule_name="(no rule: full clip)"))
                continue
            key = self._pattern(hits[0][1])
            same = [h for h in hits if self._pattern(h[1]) == key]
            n = used[key] = used.get(key, -1) + 1
            i, r, g = same[min(n, len(same) - 1)]
            out.append(self._make(i, r, g, {}))
        return out

    @staticmethod
    def _pattern(r: dict) -> tuple:
        return r.get("section"), r.get("match"), r.get("regex")

    @staticmethod
    def _match(r: dict, name: str, section: str) -> dict | None:
        """The rule's named regex groups if it applies to this file in this section, else None."""
        if r.get("section") and r["section"] != section:
            return None
        if "regex" in r:
            m = re.search(r["regex"], name, re.IGNORECASE)
            return {k: v for k, v in m.groupdict().items() if v is not None} if m else None
        return {} if fnmatch.fnmatch(name.lower(), str(r["match"]).lower()) else None

    @staticmethod
    def _make(i: int, r: dict, groups: dict, u: dict) -> Cut:
        pick = lambda k: u.get(k, groups.get(k, r.get(k)))  # noqa: E731
        return Cut(
            rule_name=r.get("name", f"Rule #{i + 1}"),
            start=parse_time(pick("start")) or 0.0,
            end=parse_time(pick("end")),
            duration=parse_time(pick("duration")) or None,   # 0 = no limit
            mute=bool(pick("mute") or False),
            speed=float(pick("speed") or 1),
            volume=float(1 if pick("volume") is None else pick("volume")),
            during=pick("during"),
            repeat=parse_repeat(pick("repeat")),
        )

    def music_cuts(self, filename: str) -> list[Cut]:
        """Every use of a music file: one, or one per entry of the rule's "play" list."""
        cuts = self._cuts_for(filename, "music")
        for cut in cuts:
            if cut.during is None:
                # name flag: outro_theme.mp3 plays over the outro, intro_jingle.wav over the intro
                low = Path(filename).name.lower()
                cut.during = "outro" if low.startswith("outro") else "intro" if low.startswith("intro") else None
        return cuts

    def _cuts_for(self, filename: str, section: str) -> list[Cut]:
        name = Path(filename).name
        for i, r in enumerate(self.rules):
            groups = self._match(r, name, section)
            if groups is None:
                continue
            # "play": [{...}, {...}] uses the file several times; each entry overrides the rule's values
            uses = r.get("play") if section == "music" and r.get("play") else [{}]
            return [self._make(i, r, groups, u) for u in uses]
        return [Cut(rule_name="(no rule: full clip)")]


MUSIC_KEYS = {"volume": "music_volume", "clip_volume": "clip_volume", "fade_in": "music_fade_in",
              "fade_out": "music_fade_out", "during": "music_during", "loop": "music_loop", "per_clip": "music_per_clip",
              "loudness_lufs": "loudness_lufs"}


# ------------------------------------------------------------ the user's own preset texts and server tag
# rules.json holds the shipped defaults (tracked, updated by a git pull). What a user changes in Settings › Presets
# is kept in user_settings.json (local, never committed), layered over them when a preset is read:
#   "preset_texts": {"SUPERSTRING": {"description": {"title": "…"}, "short": {"title": "…"}}}
#   "server": "EU"      -> {server_tag} = "[EU]" in titles ("" = no tag, and no double space where it was)
# No "preset_texts" = rules.json exactly as it is.
TEXT_KEYS = {"description": ("title", "subtitle", "tags", "intro", "content", "characters", "outro"),
             "short": ("title",)}
# (setting, what it is): generic server names of HoYoverse's Global servers; the tag is "[<setting>]"
SERVERS = [("", "No tag"), ("EU", "Europe"), ("NA", "America"), ("Asia", "Asia"), ("SEA", "Southeast Asia"),
           ("JP", "Japan"), ("KR", "Korea"), ("TW/HK/MO", "TW / HK / MO")]


def user_settings() -> dict:
    """user_settings.json as every mode shares it (videomaker.musicpicker.UserConfig); {} if it can't be read."""
    try:
        from .musicpicker import UserConfig
        return UserConfig().data
    except Exception:
        return {}


def server_tag(server: str | None = None) -> str:
    """{server_tag}: "[EU]" for the "server" setting EU, "" when none is set."""
    s = (user_settings().get("server", "") if server is None else server) or ""
    return f"[{s.strip()}]" if s.strip() else ""


def text_overrides(preset: str) -> dict:
    """The user's own texts for a preset (user_settings.json "preset_texts"), only the keys Settings › Presets edits."""
    got = (user_settings().get("preset_texts") or {}).get(preset) or {}
    return {blk: {k: v for k, v in (got.get(blk) or {}).items() if k in keys and v not in (None, "")}
            for blk, keys in TEXT_KEYS.items() if isinstance(got.get(blk), dict)}


def layered(base: dict, over: dict) -> dict:
    """A copy of a preset block with the user's texts over it. A per-mode title ({"Memory of Chaos": …, "*": …})
    is merged mode by mode; anything else is replaced."""
    out = dict(base)
    for k, v in over.items():
        out[k] = {**out[k], **v} if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class PresetBook:
    """rules.json with one preset per subfolder (SUPERSTRING, MEMORIAL, ...)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.name_rules = data.get("name_rules", [])
        self.fallback_rules = data.get("fallback_rules", [])
        self.presets: dict[str, dict] = data.get("presets", {})
        self.description_vars: dict = data.get("description_vars", {})
        self.tag_names: dict = data.get("tag_names", {})     # old place: now games/<GAME>/gamedata.json
        self.data_descriptions_json: str = data.get("descriptions_json",
                                                    "Template_Generator/descriptions.json")
        if not self.presets:
            raise ValueError("rules.json has no 'presets'")
        for name in self.presets:   # validate everything up front
            self.ruleset(name)

    @property
    def names(self) -> list[str]:
        return list(self.presets)

    def ruleset(self, preset: str) -> RuleSet:
        p = self.presets[preset]
        return RuleSet(self.name_rules + p.get("rules", []) + self.fallback_rules, self.path)

    def settings(self, preset: str) -> dict:
        """Preset settings, with its "music" block translated to setting keys."""
        p = self.presets[preset]
        out = dict(p.get("settings", {}))
        m = p.get("music", {})
        for src, dst in MUSIC_KEYS.items():
            if src in m:
                out[dst] = m[src]
        if "duck" in m:
            d = m["duck"]
            out["duck"] = bool(d)
            if isinstance(d, dict):
                for k in ("threshold_db", "ratio", "attack_ms", "release_ms"):
                    if k in d:
                        out[f"duck_{k}"] = d[k]
        return out

    def description(self, preset: str, own: bool = True) -> tuple[dict, dict]:
        """(the preset's "description" block, the shared "description_vars" like version/week, plus {server_tag}).
        The block's "descriptions_json" (Template Generator's names and tags) is made absolute.
        own: the user's texts (Settings › Presets) over rules.json's; False = rules.json's only."""
        cfg = dict(self.presets[preset].get("description", {}))
        if own:
            cfg = layered(cfg, text_overrides(preset).get("description", {}))
        dj = Path(self.data_descriptions_json)
        cfg["descriptions_json"] = str(dj if dj.is_absolute() else self.path.parent / dj)
        from . import gamedata          # each game's gamedata.json, rules.json's old tag_names, then yours
        cfg["tag_names"] = gamedata.all_tag_names()
        return cfg, {**self.description_vars, "server_tag": server_tag()}

    def short(self, preset: str, own: bool = True) -> dict:
        """The preset's "short" block (per-fight Shorts: seconds, title), with the user's title over it."""
        cfg = dict(self.presets.get(preset, {}).get("short") or {})
        return layered(cfg, text_overrides(preset).get("short", {})) if own and cfg else cfg

    def card_image(self, preset: str) -> str | None:
        """The preset's fixed card image ("card_image", relative to rules.json), if it exists."""
        img = self.presets[preset].get("card_image")
        if not img:
            return None
        p = Path(img)
        if not p.is_absolute():
            p = self.path.parent / p
        return str(p) if p.exists() else None

    def detect(self, folder: str | Path) -> str | None:
        """Preset whose name appears in the folder path (deepest folder first)."""
        for part in reversed(Path(folder).resolve().parts):
            for name in self.presets:
                if name.lower() in part.lower():
                    return name
        return None
