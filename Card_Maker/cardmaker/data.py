"""Game data and stat calculation, from the local copy of StarRailRes in data/StarRailRes (no website needed).

Ported from the web app's calc.js; the build format is the same (saves/builds/*.json stay compatible):
  {charId, level, promotion, eidolon, enhanced, traces: {pointId: level},
   lightCone: {id, level, promotion, rank} | None,
   relics: [6 x {id, level, mainAffixId, subs: [{affixId, cnt, step, value}]} | None],
   official / officialSplit (HoYoLAB's own final stats, dropped as soon as the build is edited)}
"""
from __future__ import annotations

import json
import math
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent           # Card_Maker
RES = APP_DIR / "data" / "StarRailRes"
FILES = ["characters", "character_promotions", "character_skill_trees", "character_ranks", "character_skills",
         "light_cones", "light_cone_promotions", "light_cone_ranks",
         "relics", "relic_sets", "relic_main_affixes", "relic_sub_affixes", "properties", "elements", "paths"]
LANGS = {"en": "English", "fr": "Français"}
TRAILBLAZER = {"en": "Trailblazer", "fr": "Pionnier·e"}

SLOTS = ["HEAD", "HAND", "BODY", "FOOT", "NECK", "OBJECT"]
SLOT_NAMES = {"HEAD": "Head", "HAND": "Hands", "BODY": "Body", "FOOT": "Feet", "NECK": "Planar Sphere",
              "OBJECT": "Link Rope"}
ROW_TYPES = {"hp": "MaxHP", "atk": "Attack", "def": "Defence", "spd": "Speed",
             "crit_rate": "CriticalChanceBase", "crit_dmg": "CriticalDamageBase",
             "break_dmg": "BreakDamageAddedRatioBase", "heal_rate": "HealRatioBase", "sp_rate": "SPRatioBase",
             "effect_hit": "StatusProbabilityBase", "effect_res": "StatusResistanceBase"}
ALWAYS = ["hp", "atk", "def", "spd", "crit_rate", "crit_dmg", "break_dmg", "sp_rate", "effect_hit", "effect_res"]
SCALED = ["hp", "atk", "def", "spd"]
LEVEL_CAPS = [20, 30, 40, 50, 60, 70, 80]

# HoYoLAB's numeric stat codes -> StarRailRes property types (relic stats)
HOYO_PROP = {27: "HPDelta", 29: "AttackDelta", 31: "DefenceDelta", 32: "HPAddedRatio", 33: "AttackAddedRatio",
             34: "DefenceAddedRatio", 51: "SpeedDelta", 52: "CriticalChanceBase", 53: "CriticalDamageBase",
             54: "SPRatioBase", 55: "HealRatioBase", 56: "StatusProbabilityBase", 57: "StatusResistanceBase",
             59: "BreakDamageAddedRatioBase", 12: "PhysicalAddedRatio", 14: "FireAddedRatio", 16: "IceAddedRatio",
             18: "ThunderAddedRatio", 20: "WindAddedRatio", 22: "QuantumAddedRatio", 24: "ImaginaryAddedRatio"}
# HoYoLAB's codes for the character's final stats -> stat fields
HOYO_FINAL = {1: "hp", 2: "atk", 3: "def", 4: "spd", 5: "crit_rate", 6: "crit_dmg", 7: "heal_rate", 9: "sp_rate",
              10: "effect_hit", 11: "effect_res", 12: "physical_dmg", 14: "fire_dmg", 16: "ice_dmg", 18: "thunder_dmg",
              20: "wind_dmg", 22: "quantum_dmg", 24: "imaginary_dmg", 58: "break_dmg", 71: "elation_dmg"}


class DB:
    """One language of the game data. Attribute access: db.characters, db.relics…"""

    def __init__(self, lang: str = "en"):
        self.lang = lang if (RES / "index_new" / lang).is_dir() else "en"
        for f in FILES:
            p = RES / "index_new" / self.lang / f"{f}.json"
            if not p.exists():
                raise FileNotFoundError(f"Missing game data file {self.lang}/{f}.json (is data/StarRailRes there?)")
            setattr(self, f, json.loads(p.read_text(encoding="utf-8")))
        # The game names the Trailblazer "{NICKNAME}": show "Trailblazer ♀ (Path)" instead.
        for ch in self.characters.values():
            if "{NICKNAME}" in ch["name"]:
                sex = "♂" if int(ch["id"]) % 2 else "♀"
                path = self.paths.get(ch["path"], {}).get("name", ch["path"])
                ch["name"] = f"{ch['name'].replace('{NICKNAME}', TRAILBLAZER.get(self.lang, 'Trailblazer'))} {sex} ({path})"

    def prop(self, t: str) -> dict:
        return self.properties.get(t) or {}

    def sorted(self, table: str) -> list[dict]:
        return sorted(getattr(self, table).values(), key=lambda x: str(x.get("name", "")).lower())


def res_path(rel: str | None) -> Path | None:
    return RES / rel if rel else None


def lvl_value(v: dict, level: int) -> float:
    return v["base"] + v["step"] * (level - 1)


def promotion_for(level: int) -> int:
    """Ascension a level needs by default (a level-20 unit is assumed not ascended yet)."""
    return sum(1 for cap in (20, 30, 40, 50, 60, 70) if level > cap)


def max_level(promotion: int) -> int:
    return LEVEL_CAPS[promotion] if 0 <= promotion < len(LEVEL_CAPS) else 80


def relic_id(db: DB, set_id, slot: str) -> str | None:
    for r in db.relics.values():
        if r["set_id"] == str(set_id) and r["type"] == slot and r["rarity"] == 5:
            return r["id"]
    return None


def main_affix_value(db: DB, relic: dict) -> dict | None:
    info = db.relics.get(relic["id"])
    a = info and db.relic_main_affixes.get(info["main_affix_id"], {}).get("affixes", {}).get(str(relic.get("mainAffixId")))
    return {"type": a["property"], "value": a["base"] + a["step"] * relic["level"]} if a else None


def sub_affix_info(db: DB, relic: dict, sub: dict) -> dict | None:
    info = db.relics.get(relic["id"])
    return info and db.relic_sub_affixes.get(info["sub_affix_id"], {}).get("affixes", {}).get(str(sub.get("affixId")))


def sub_value_from_steps(a: dict, cnt: int, step: int = 0) -> float:
    return a["base"] * cnt + a["step"] * step


def typical_sub_value(a: dict, cnt: int) -> tuple[int, float]:
    """`cnt` rolls, each at its middle value: (step, value)."""
    return cnt, cnt * (a["base"] + a["step"])


def is_enhanced(b: dict) -> bool:
    if b.get("enhanced") is not None:
        return bool(b["enhanced"])
    return any(len(i) == 8 for i in (b.get("traces") or {}))


def tree_ids(db: DB, b: dict) -> list[str]:
    enh = is_enhanced(b)
    return [i for i in db.characters[b["charId"]]["skill_trees"] if (len(i) == 8) == enh]


def has_enhanced(db: DB, char_id: str) -> bool:
    return any(len(i) == 8 for i in db.characters[char_id]["skill_trees"])


def build_from_enka(db: DB, av: dict) -> dict:
    relics = [None] * 6
    for r in av.get("relicList") or []:
        relic = {"id": str(r["tid"]), "level": r.get("level", 0), "mainAffixId": str(r.get("mainAffixId")), "subs": []}
        for s in r.get("subAffixList") or []:
            a = sub_affix_info(db, relic, {"affixId": str(s["affixId"])})
            relic["subs"].append({"affixId": str(s["affixId"]), "cnt": s.get("cnt", 1), "step": s.get("step", 0),
                                  "value": sub_value_from_steps(a, s.get("cnt", 1), s.get("step", 0)) if a else 0})
        relics[(r.get("type") or 1) - 1] = relic
    traces = {str(t["pointId"]): t["level"] for t in av.get("skillTreeList") or []}
    eq = av.get("equipment")
    lvl = av.get("level", 1)
    return {"charId": str(av["avatarId"]), "level": lvl, "promotion": av.get("promotion", promotion_for(lvl)),
            "eidolon": av.get("rank", 0), "traces": traces,
            "lightCone": {"id": str(eq["tid"]), "level": eq.get("level", 1),
                          "promotion": eq.get("promotion", promotion_for(eq.get("level", 1))), "rank": eq.get("rank", 1)}
            if eq else None,
            "relics": relics}


def _parse_shown(s) -> float:
    try:
        return float(str(s).replace("%", ""))
    except ValueError:
        return 0.0


def _eidolon_bonus(db: DB, char_id: str, eidolon: int, point_id: str) -> int:
    ch = db.characters.get(char_id)
    t = db.character_skill_trees.get(str(point_id))
    if not ch or not t or not t.get("level_up_skills"):
        return 0
    best = 0
    for s in t["level_up_skills"]:
        n = 0
        for rid in ch["ranks"][:eidolon]:
            for u in db.character_ranks.get(rid, {}).get("level_up_skills", []):
                if u["id"] == s["id"]:
                    n += u["num"]
        best = max(best, n)
    return best


def _sub_from_shown(a: dict, percent: bool, cnt: int, shown) -> int:
    """HoYoLAB shows rounded text ("7.7%") and the roll count: the extra steps that give that text
    (the game truncates; of the matching steps take the middle one)."""
    target = _parse_shown(shown)
    decimals = len((str(shown).split(".")[1] if "." in str(shown) else "").replace("%", ""))
    f = 10 ** decimals
    cands = [(step, sub_value_from_steps(a, cnt, step) * (100 if percent else 1)) for step in range(0, cnt * 2 + 1)]
    exact = [c for c in cands if abs(math.floor(c[1] * f + 1e-6) / f - target) < 1e-9]
    if exact:
        return exact[(len(exact) - 1) // 2][0]
    return min(cands, key=lambda c: abs(c[1] - target))[0]


def build_from_hoyolab(db: DB, av: dict) -> dict:
    char_id = str(av["id"])
    eidolon = av.get("rank", 0)
    traces = {}
    for s in (av.get("skills") or []) + ((av.get("servant_detail") or {}).get("servant_skills") or []):
        if not s.get("is_activated"):
            continue                                   # locked traces are listed too, at level 1
        # HoYoLAB's skill levels include the eidolon bonus: store the base level
        traces[str(s["point_id"])] = max(1, s["level"] - _eidolon_bonus(db, char_id, eidolon, s["point_id"]))
    relics = [None] * 6
    for r in (av.get("relics") or []) + (av.get("ornaments") or []):
        info = db.relics.get(str(r["id"]))
        if not info:
            continue
        relic = {"id": str(r["id"]), "level": r.get("level", 0), "mainAffixId": None, "subs": []}
        main_type = HOYO_PROP.get((r.get("main_property") or {}).get("property_type"))
        mains = db.relic_main_affixes.get(info["main_affix_id"], {}).get("affixes", {})
        relic["mainAffixId"] = next((m["affix_id"] for m in mains.values() if m["property"] == main_type),
                                    next(iter(mains), None))
        avail = list(db.relic_sub_affixes.get(info["sub_affix_id"], {}).get("affixes", {}).values())
        for p in r.get("properties") or []:
            a = next((x for x in avail if x["property"] == HOYO_PROP.get(p.get("property_type"))), None)
            if not a:
                continue
            cnt = p.get("times") or 1
            step = _sub_from_shown(a, db.prop(a["property"]).get("percent", False), cnt, p.get("value"))
            relic["subs"].append({"affixId": a["affix_id"], "cnt": cnt, "step": step,
                                  "value": sub_value_from_steps(a, cnt, step)})
        relics[(r.get("pos") or 1) - 1] = relic
    eq = av.get("equip")
    lvl = av.get("level", 1)
    b = {"charId": char_id, "level": lvl, "promotion": promotion_for(lvl), "eidolon": eidolon, "traces": traces,
         "enhanced": any(len(i) == 8 for i in traces),
         "lightCone": {"id": str(eq["id"]), "level": eq.get("level", 1), "promotion": promotion_for(eq.get("level", 1)),
                       "rank": eq.get("rank", 1)} if eq else None,
         "relics": relics}
    # HoYoLAB doesn't give the ascension. At a level cap (20, 30…) it can be either: pick the one whose
    # base HP/ATK matches the base stats HoYoLAB shows.
    want = {}
    for p in av.get("properties") or []:
        f = HOYO_FINAL.get(p.get("property_type"))
        if f in ("hp", "atk"):
            want[f] = _parse_shown(p.get("base"))
    if want.get("hp") and char_id in db.characters:
        def opts(lvl_):
            o = [promotion_for(lvl_)]
            if promotion_for(lvl_ + 1) > promotion_for(lvl_):
                o.append(promotion_for(lvl_ + 1))
            return o
        best = math.inf
        for cp in opts(b["level"]):
            for lp in (opts(b["lightCone"]["level"]) if b["lightCone"] else [0]):
                t = {**b, "promotion": cp, "lightCone": b["lightCone"] and {**b["lightCone"], "promotion": lp}}
                s = compute_stats(db, t)
                d = abs(math.floor(s["base"]["hp"]) - want["hp"]) + abs(math.floor(s["base"]["atk"]) - want.get("atk", 0))
                if d < best:
                    best = d
                    b["promotion"] = cp
                    if b["lightCone"]:
                        b["lightCone"]["promotion"] = lp
    # the game's own final stats: exact, shown until the build is edited
    b["official"], b["officialSplit"] = {}, {}
    for p in av.get("properties") or []:
        f = HOYO_FINAL.get(p.get("property_type"))
        if not f:
            continue
        pct = "%" in str(p.get("final"))
        b["official"][f] = _parse_shown(p.get("final")) / (100 if pct else 1)
        if not pct and p.get("base") is not None:
            b["officialSplit"][f] = [_parse_shown(p.get("base")), _parse_shown(p.get("add"))]
    return b


def blank_build(db: DB, char_id: str) -> dict:
    """A new build with every trace unlocked and skills at max, for manual entry."""
    b = {"charId": char_id, "level": 80, "promotion": 6, "eidolon": 0, "enhanced": False, "traces": {},
         "lightCone": None, "relics": [None] * 6}
    for i in tree_ids(db, b):
        b["traces"][i] = db.character_skill_trees.get(i, {}).get("max_level", 1)
    return b


def compute_stats(db: DB, b: dict) -> dict:
    ch = db.characters.get(b["charId"])
    if not ch:
        raise KeyError(f"Unknown character {b['charId']}")
    flat, pct = {}, {}
    sources = []
    base = {"hp": 0.0, "atk": 0.0, "def": 0.0, "spd": 0.0}

    def add(t, value):
        p = db.prop(t)
        if not p or not p.get("field") or not value:
            return
        f = p["field"]
        bag = base if (t.startswith("Base") and f in base) else pct if p.get("ratio") else flat
        bag[f] = bag.get(f, 0) + value
        sources.append((t, value))

    cps = db.character_promotions.get(b["charId"], {}).get("values", [])
    cp = cps[b["promotion"]] if 0 <= b["promotion"] < len(cps) else None
    if cp:
        for k in ("hp", "atk", "def"):
            base[k] += lvl_value(cp[k], b["level"])
        base["spd"] += cp["spd"]["base"]
        flat["crit_rate"] = cp["crit_rate"]["base"]
        flat["crit_dmg"] = cp["crit_dmg"]["base"]
    flat["sp_rate"] = 1
    lcb = b.get("lightCone")
    lc = lcb and db.light_cones.get(lcb["id"])
    if lc:
        lps = db.light_cone_promotions.get(lc["id"], {}).get("values", [])
        lp = lps[lcb["promotion"]] if 0 <= lcb["promotion"] < len(lps) else None
        if lp:
            for k in ("hp", "atk", "def"):
                base[k] += lvl_value(lp[k], lcb["level"])
    shown_base = dict(base)
    if lc and lc["path"] == ch["path"]:                # the passive only applies on the matching path
        props = db.light_cone_ranks.get(lc["id"], {}).get("properties", [])
        for p in (props[lcb["rank"] - 1] if 0 < lcb["rank"] <= len(props) else []):
            add(p["type"], p["value"])
    for pid, level in (b.get("traces") or {}).items():
        t = db.character_skill_trees.get(pid)
        if not t or not level:
            continue
        lv = t["levels"][level - 1] if 0 < level <= len(t["levels"]) else None
        for p in (lv or {}).get("properties", []):
            add(p["type"], p["value"])
    set_count = {}
    for r in b.get("relics") or []:
        if not r:
            continue
        m = main_affix_value(db, r)
        if m:
            add(m["type"], m["value"])
        for s in r.get("subs", []):
            a = sub_affix_info(db, r, s)
            if a:
                add(a["property"], s["value"])
        sid = db.relics.get(r["id"], {}).get("set_id")
        if sid:
            set_count[sid] = set_count.get(sid, 0) + 1
    sets = []
    for sid, n in set_count.items():
        s = db.relic_sets.get(sid)
        if not s or n < 2:
            continue
        pieces = 4 if n >= 4 and len(s["desc"]) > 1 else 2
        sets.append({"id": sid, "name": s["name"], "icon": s["icon"], "pieces": pieces})
        for p in (s["properties"][0] if s["properties"] else []):
            add(p["type"], p["value"])
        if pieces == 4 and len(s["properties"]) > 1:
            for p in s["properties"][1]:
                add(p["type"], p["value"])
    final = {}
    for k in SCALED:
        final[k] = base[k] * (1 + pct.get(k, 0)) + flat.get(k, 0)
    for k, v in flat.items():
        if k not in SCALED:
            final[k] = v
    official = bool(b.get("official"))
    if official:
        final.update(b["official"])
    elem_field = f"{ch['element'].lower()}_dmg"
    rows = []

    def push_row(field, t):
        p = db.prop(t)
        rows.append({"field": field, "name": p.get("name", field), "icon": p.get("icon"), "percent": field not in SCALED,
                     "value": final.get(field, 0) or 0,
                     "base": shown_base[field] if field in SCALED else None,
                     "bonus": final[field] - shown_base[field] if field in SCALED else None})
    optional = [("break_dmg", ROW_TYPES["break_dmg"]), ("heal_rate", ROW_TYPES["heal_rate"]),
                ("effect_hit", ROW_TYPES["effect_hit"]), ("effect_res", ROW_TYPES["effect_res"]),
                (elem_field, f"{ch['element']}AddedRatio"), ("all_dmg", "AllDamageTypeAddedRatio"),
                ("elation_dmg", "ElationDamageAddedRatioBase")]
    opt_fields = [o[0] for o in optional]
    for f in ALWAYS:
        if f not in opt_fields:
            push_row(f, ROW_TYPES[f])
    for f, t in optional:
        if final.get(f, 0) > 1e-9:
            push_row(f, t)
    order = ["hp", "atk", "def", "spd", "crit_rate", "crit_dmg", "break_dmg", "heal_rate", "sp_rate", "effect_hit",
             "effect_res"]
    rows.sort(key=lambda r: order.index(r["field"]) if r["field"] in order else len(order))
    crit_base = {"crit_rate": cp["crit_rate"]["base"] if cp else 0.05, "crit_dmg": cp["crit_dmg"]["base"] if cp else 0.5}
    return {"base": base, "final": final, "rows": rows, "sets": sets, "sources": sources, "official": official,
            "critBase": crit_base}


def fmt_stat(value: float, percent: bool, decimals: int = 1) -> str:
    """Truncated like the game does."""
    if percent:
        f = 10 ** decimals
        return f"{math.floor(value * 100 * f + 1e-6) / f:.{decimals}f}%"
    return str(math.floor(value + 1e-6))


def fmt_prop(db: DB, t: str, value: float) -> str:
    if t == "SpeedDelta":
        v = math.floor(value * 10 + 1e-6) / 10
        return str(int(v)) if v == int(v) else str(v)
    return fmt_stat(value, db.prop(t).get("percent", False))


def fmt_row_value(r: dict, st: dict) -> str:
    if r["field"] == "spd":
        return str(math.floor(r["value"])) if st["official"] else f"{math.floor(r['value'] * 100 + 1e-6) / 100:.2f}"
    return fmt_stat(r["value"], r["percent"])


def skill_levels(db: DB, b: dict) -> list[dict]:
    """Skill levels including the bonus levels given by eidolons."""
    ch = db.characters[b["charId"]]
    bonus = {}
    for rid in ch["ranks"][:b.get("eidolon", 0)]:
        for s in db.character_ranks.get(rid, {}).get("level_up_skills", []):
            bonus[s["id"]] = bonus.get(s["id"], 0) + s["num"]
    out = []
    for i in tree_ids(db, b):
        t = db.character_skill_trees.get(i)
        lvl = (b.get("traces") or {}).get(i, 0)
        if not t or t["max_level"] <= 1 or not t["level_up_skills"] or lvl <= 0:
            continue
        extra = max([0] + [bonus.get(s["id"], 0) for s in t["level_up_skills"]])
        out.append({"id": t["id"], "icon": t.get("icon"), "level": lvl, "extra": extra, "anchor": t["anchor"],
                    "max": t["max_level"], "name": t.get("name", "")})
    return sorted(out, key=lambda s: s["anchor"])


def skill_trees(db: DB, b: dict) -> list[dict]:
    """Every levelable skill of the build's tree (for the editor), in anchor order."""
    out = [db.character_skill_trees[i] for i in tree_ids(db, b) if i in db.character_skill_trees]
    return sorted((t for t in out if t["max_level"] > 1 and t["level_up_skills"]), key=lambda t: t["anchor"])


def trace_nodes(db: DB, b: dict) -> list[dict]:
    """Major traces (the three named passives) and minor stat nodes, in tree order."""
    return [db.character_skill_trees[i] for i in tree_ids(db, b)
            if i in db.character_skill_trees and db.character_skill_trees[i]["max_level"] == 1]


def is_stat_node(t: dict) -> bool:
    return bool(t["levels"] and t["levels"][0].get("properties"))


def trace_rows(db: DB, b: dict):
    """Skill rows with their trace chains (Showcase card): row 1 = basic ATK + the free stat nodes,
    rows 2-4 = skill / ultimate / talent + one major trace and the nodes that follow it."""
    nodes = trace_nodes(db, b)
    children = {}
    for t in nodes:
        for p in t.get("pre_points") or []:
            children.setdefault(p, []).append(t)

    def chain(t):
        out = [t]
        for c in children.get(t["id"], []):
            out += chain(c)
        return out
    roots = [t for t in nodes if not t.get("pre_points") and t["anchor"] != "Point05"]
    majors = [t for t in roots if not is_stat_node(t)]
    minor = [x for t in roots if is_stat_node(t) for x in chain(t)]
    skills = skill_levels(db, b)
    rows = []
    for i, s in enumerate(skills[:4]):
        rows.append((s, minor if i == 0 else chain(majors[i - 1]) if i - 1 < len(majors) else []))
    return rows, skills[4:]
