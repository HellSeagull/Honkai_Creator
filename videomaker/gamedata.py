"""Game data that changes with the patches, one shared file per game, with your own additions laid over it.

    Template_Generator/games/<GAME>/gamedata.json   tracked, updated from the repo (git pull): never your settings
    user_settings.json "game_data": {"<GAME>": {…}}  local: what you add or change in the app (same shape)

What a gamedata.json holds (every part optional):
    "versions"  : [{"name": "4.7", "start": "2026-11-11"}, …]  the patches and the day each one came out
    "days"      : 42          how long a patch lasts: past the last known one, the next is guessed (4.7 -> 4.8)
    "at"        : "04:00"     server time a patch starts (default 04:00)
    "check"     : true        the dates are a guess nobody confirmed yet (This week shows "check the dates")
    "counters"  : {"week": {"resets": "Mon 04:00", "first": 1}}  a number counted from the patch start: first, + 1
                  at each reset (server time). "first": 0 = the first round opens at the first reset after the patch.
    "values"    : {"king": [{"from": "2026-11-11", "value": "IronTomb"}]}  a value that changes on a date: the last
                  one whose "from" is passed (a list value, like this rotation's "knights", reads "a, b, c")
    "tag_names" : {"Acheron": "Acheron, Raiden Mei"}  YouTube tags of a character / boss (by its descriptions.json key
                  or label); was "tag_names" in rules.json (still read as a fallback)
    "aliases"   : {"Acheron": ["Raiden Mei"]}  other names a character / boss is written with (card texts, titles):
                  they find the entry and its tags. Library entries' "aliases" count too.

Layering: gamedata.json, then rules.json's old "tag_names", then user_settings.json "game_data". Dicts are merged key by
key; "versions" by name and "values" lists by date (yours win on the same one); anything else is replaced.

suggest(game) gives {version, week, round, king…} for now (or a given time): what the app proposes where these values are
typed. It never writes them: the user accepts a suggestion (one click), the stored value stays until then.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "Template_Generator" / "games"
RULES = ROOT / "rules.json"
CALENDAR = ROOT / "calendar.json"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
KEY = "game_data"                       # in user_settings.json

_cache: dict = {}


def file(game: str) -> Path:
    return GAMES / game / "gamedata.json"


def _read(p: Path):
    try:
        st = p.stat()
    except OSError:
        return None
    got = _cache.get(p)
    if got and got[0] == (st.st_mtime_ns, st.st_size):
        return got[1]
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = None
    _cache[p] = ((st.st_mtime_ns, st.st_size), data)
    return data


def shared(game: str) -> dict:
    """The tracked gamedata.json of a game ({} if none)."""
    d = _read(file(game))
    return d if isinstance(d, dict) else {}


def _user_settings() -> dict:
    try:
        from .rules import user_settings
        return user_settings()
    except Exception:
        return {}


def user(game: str) -> dict:
    """Your own layer of a game (user_settings.json "game_data")."""
    d = (_user_settings().get(KEY) or {}).get(game)
    return d if isinstance(d, dict) else {}


def _legacy_tag_names(game: str) -> dict:
    d = _read(RULES)
    got = ((d or {}).get("tag_names") or {}).get(game) if isinstance(d, dict) else None
    return got if isinstance(got, dict) else {}


def _merge_dated(a: list, b: list, key: str) -> list:
    out = {str(x.get(key)): x for x in a if isinstance(x, dict)}
    out.update({str(x.get(key)): x for x in b if isinstance(x, dict)})
    return list(out.values())


def merged(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k.startswith("_"):
            continue
        if k == "versions" and isinstance(v, list):
            out[k] = _merge_dated(out.get(k) or [], v, "name")
        elif k == "values" and isinstance(v, dict):
            vals = out.setdefault(k, {})
            for vk, lst in v.items():
                vals[vk] = _merge_dated(vals.get(vk) or [], lst, "from") if isinstance(lst, list) else lst
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merged(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load(game: str) -> dict:
    """Everything known of a game: the shared file, rules.json's old tag_names, your layer."""
    d = merged(shared(game), {"tag_names": _legacy_tag_names(game)})
    return merged(d, user(game))


def games() -> list[str]:
    return sorted(p.parent.name for p in GAMES.glob("*/gamedata.json")) if GAMES.exists() else []


def tag_names(game: str) -> dict:
    return dict(load(game).get("tag_names") or {})


def all_tag_names() -> dict:
    """{game: {key: "tags"}} for every game with data (rules.json's own included)."""
    d = _read(RULES)
    names = set(games()) | set(((d or {}).get("tag_names") or {}) if isinstance(d, dict) else ())
    names |= set(_user_settings().get(KEY) or {})
    return {g: tag_names(g) for g in sorted(names)}


def aliases(game: str) -> dict:
    """{other name: [the names it stands for]}: gamedata "aliases" and the Library entries' "aliases"."""
    out: dict = {}
    for key, names in (load(game).get("aliases") or {}).items():
        for n in ([names] if isinstance(names, str) else names or []):
            if str(n).strip():
                out.setdefault(str(n).strip(), []).append(key)
    lib = _read(GAMES / game / "library.json")
    for it in (lib or {}).get("items", []) if isinstance(lib, dict) else ():
        own = [x for x in (it.get("short"), it.get("name"), it.get("id")) if x]
        for n in it.get("aliases") or []:
            if str(n).strip():
                out.setdefault(str(n).strip(), []).extend(own)
    return out


# ------------------------------------------------------------ editing your layer
def set_user(game: str, path: tuple, value):
    """Your layer: game_data[game][path…] = value (None removes it). Saved in user_settings.json."""
    from .musicpicker import UserConfig
    cfg = UserConfig()
    node = cfg.data.setdefault(KEY, {}).setdefault(game, {})
    trail = [(cfg.data[KEY], game)]
    for k in path[:-1]:
        trail.append((node, k))
        node = node.setdefault(k, {})
    if value is None:
        node.pop(path[-1], None)
        for parent, k in reversed(trail):           # no empty dicts left behind
            if isinstance(parent.get(k), dict) and not parent[k]:
                parent.pop(k)
        if not cfg.data.get(KEY):
            cfg.data.pop(KEY, None)
    else:
        node[path[-1]] = value
    cfg.save()


def set_youtube_tags(game: str, key: str, text: str):
    """A character's YouTube tags typed in the app: your layer, only when it differs from the shared ones."""
    text = ", ".join(t.strip() for t in re.split(r"[,\n]", text or "") if t.strip())
    base = merged(shared(game), {"tag_names": _legacy_tag_names(game)}).get("tag_names") or {}
    mine = dict(user(game).get("tag_names") or {})
    if not text or text == base.get(key, ""):
        mine.pop(key, None)
    else:
        mine[key] = text
    set_user(game, ("tag_names",), mine or None)


# ------------------------------------------------------------ suggestions
def utc_offset(game: str) -> float:
    """The game's server time zone (calendar.json utc_offset), 0 if unknown."""
    d = _read(CALENDAR)
    try:
        return float(((d or {}).get("games") or {}).get(game, {}).get("utc_offset") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def server_now(game: str, when: dt.datetime | None = None) -> dt.datetime:
    """A time as the game's server writes it (naive)."""
    when = when or dt.datetime.now(dt.timezone.utc)
    if when.tzinfo is None:
        when = when.astimezone()
    return when.astimezone(dt.timezone(dt.timedelta(hours=utc_offset(game)))).replace(tzinfo=None)


def _hm(s: str) -> tuple[int, int]:
    h, _, m = str(s or "04:00").strip().partition(":")
    return int(h), int(m or 0)


def _start(v: dict, at: str) -> dt.datetime | None:
    try:
        d = dt.date.fromisoformat(str(v.get("start", "")).strip()[:10])
    except ValueError:
        return None
    h, m = _hm(v.get("at") or at)
    return dt.datetime(d.year, d.month, d.day, h, m)


def bump(name: str) -> str:
    """The next patch's name: 4.7 -> 4.8, 9.1 -> 9.2 (the last number + 1)."""
    m = re.search(r"(\d+)(?!.*\d)", name or "")
    return f"{name[:m.start()]}{int(m[1]) + 1}{name[m.end():]}" if m else name


def patch(game: str, when: dt.datetime | None = None, data: dict | None = None) -> dict | None:
    """The patch on at a time: {name, start, end, next (its name), guessed (past the last known one), check}.
    None without a known patch started before that time. Times are server times."""
    d = load(game) if data is None else data
    at = d.get("at", "04:00")
    try:
        days = max(1, int(float(d.get("days") or 42)))
    except (TypeError, ValueError):
        days = 42
    now = d.get("_now") or server_now(game, when)       # _now: a server time already (the patch before)
    vs = sorted(((s, str(v.get("name", "")).strip()) for v in d.get("versions") or [] if isinstance(v, dict)
                 for s in [_start(v, at)] if s and str(v.get("name", "")).strip()), key=lambda x: x[0])
    past = [v for v in vs if v[0] <= now]
    if not past:
        return None
    start, name = past[-1]
    later = [v for v in vs if v[0] > start]
    end = later[0][0] if later else start + dt.timedelta(days=days)
    nxt = later[0][1] if later else bump(name)
    guessed = False
    while end <= now:                                  # past the last known patch: one every `days`
        start, name, guessed = end, nxt, True
        end, nxt = start + dt.timedelta(days=days), bump(nxt)
    return {"name": name, "start": start, "end": end, "next": nxt, "guessed": guessed,
            "check": bool(d.get("check")) or guessed}


def _resets(start: dt.datetime, now: dt.datetime, spec: str) -> int:
    """How many times 'Mon 04:00' came between start (excluded) and now (included)."""
    day, _, hm = str(spec).strip().partition(" ")
    wd = WEEKDAYS.index(day[:3].lower())
    h, m = _hm(hm or "0:00")
    first = dt.datetime(start.year, start.month, start.day, h, m) + dt.timedelta(days=(wd - start.weekday()) % 7)
    if first <= start:
        first += dt.timedelta(days=7)
    return 0 if now < first else int((now - first) // dt.timedelta(days=7)) + 1


def suggest(game: str, when: dt.datetime | None = None) -> dict:
    """{key: value} the app proposes for a game's description values at a time (now by default): "version" (the patch
    on), each counter ("week", "round"…: counted from the patch start) and each dated value ("king"…). Only what the
    data can say: an empty dict for a game without gamedata."""
    d = load(game)
    out: dict = {}
    p = patch(game, when, d)
    now = server_now(game, when)
    if p:
        out["version"] = p["name"]
        for key, c in (d.get("counters") or {}).items():
            try:
                n = int(c.get("first", 1)) + _resets(p["start"], now, c.get("resets", "Mon 04:00"))
                if n < 1:                       # before its first reset: the last round of the patch before goes on
                    prev = patch(game, None, {**d, "_now": p["start"] - dt.timedelta(minutes=1)})
                    if prev:
                        n = int(c.get("first", 1)) + _resets(prev["start"], now, c.get("resets", "Mon 04:00"))
                if n >= 1:
                    out[key] = str(n)
            except (ValueError, TypeError, AttributeError):
                pass
    for key, lst in (d.get("values") or {}).items():
        best = None
        for e in lst if isinstance(lst, list) else ():
            try:
                since = dt.datetime.combine(dt.date.fromisoformat(str(e.get("from", ""))[:10]),
                                            dt.time(*_hm(e.get("at") or d.get("at", "04:00"))))
            except (ValueError, TypeError, AttributeError):
                continue
            if since <= now and e.get("value") and (best is None or since >= best[0]):
                v = e["value"]
                best = (since, ", ".join(map(str, v)) if isinstance(v, list) else str(v))
        if best:
            out[key] = best[1]
    return out


def newer(stored, suggested) -> bool:
    """True when the suggestion is a later one than the stored value (9.2 after 9.1, week 7 after 6)."""
    def nums(s):
        got = re.findall(r"\d+", str(s or ""))
        return tuple(int(x) for x in got) if got else None
    a, b = nums(stored), nums(suggested)
    return a is not None and b is not None and b > a


def offer(stored, suggested) -> str:
    """What to say next to a value: "" (nothing to offer, or yours is already a later one), "new" (a later round /
    patch than the stored one) or "suggested" (the stored one is empty or a different name)."""
    stored, suggested = str(stored or "").strip(), str(suggested or "").strip()
    if not suggested or stored == suggested:
        return ""
    if newer(suggested, stored):                    # yours is already later (typed ahead): nothing to say
        return ""
    return "new" if newer(stored, suggested) else "suggested"
