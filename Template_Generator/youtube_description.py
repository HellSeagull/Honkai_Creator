"""YouTube description: shown in each tab's "YouTube" page and written next to each
generated image (same name, .txt). Templates with "fights" also get <name>.card.json
(the values used and each fight's rank / short boss name / score) for the video's title.

Everything comes from descriptions.json (in this folder), which you can edit in the app
(YouTube page) or by hand:

  "Templates": {"<template>": "<layout with placeholders>"}
  "Values": {"<game>": {"version": "9.1", "round": "6"}}
  "<game>": {"Bosses":     {"<name>": {"label": "...", "tags": "#..."}},
             "Characters": {"<name>": {"label": "...", "tags": "#...", "name": "..."}}}

<game> is set per template in profiles.py ("description" -> "game": HI3 / HSR), so
templates of the same game share their names and tags. <name> is the picture's layer
name, cleaned: no GIMP copy number (" #2", "1"), no side (_L / _M / _R, " T"), and for
bosses no "SSS" - so "HLE #2", "HLE 3" and "HLE" are one entry. Every boss and character
of a template is added when the template is read, and any other when it is first used.
"label" is the text shown in the team line (blank: the name); "tags" its hashtags
(blank: "#" + the label, lower case, without spaces); "name" (characters) the
character's own name, for {chapters}: "HLE" -> "Elysia" (blank: the label).

Placeholders in a layout:
  {teams}       one line per team: "FoV SSS+3 | FDD S2+2 | WoP SS+2 | SENADINA SSS"
  {bosses}      the bosses' labels, separated by ", "
  {characters}  the characters' labels, separated by ", "
  {tags}        every hashtag of the bosses and characters (each once)
  {name}        the image's file name (without .png)
  {date}        today, as 2026-12-08
  {week}        week of the year (ISO, Monday to Sunday), or the game's own "week" in
                "Values" when it has one (HI3)
  {version} {round} {king} {cycle}  from "Values" (edited at the top of the YouTube page; one never set:
                                     the game's suggestion, from games/<GAME>/gamedata.json patch dates)
  {channel}     your channel's link: "channel_url" in Honkai Studio's user_settings.json
                (kept out of this file so it can be shared); a line holding it is left out
                when it is not set
  {chapters}    (templates with "fights" in profiles.py) YouTube chapters, e.g.
                Memorial Arena:            HSR Starward / Anomaly:
                  0:00 - Intro               0:00 - Intro
                  ?:?? - Team 1: Fu Hua,...  ?:?? - Summary
                  ?:?? - FoV ► Shadow of...  ?:?? - Gepard ► Acheron - 40000 pts
                  ...                        ?:?? - King : Asat Pramad ► ... - 0 Cycle
                  ?:?? - Outro               ?:?? - All Builds & Eidolons
                                             ?:?? - Outro
                (the times are to fill in; the lines come from the profile's
                "chapters", see DEFAULT_CHAPTERS)
and those the template's profile gives ("vars" in profiles.py), e.g. for HSR Starward
  {mode}         the game mode (Pure Fiction, Memory of Chaos, ...)
  {mode_tags}    its hashtags (#purefiction #pf ..., #memoryofchaos #moc ..., ...)
  {version}      the version in the title text ("HSR 4.7 WEEK 6" -> 4.7)
  {week}         the week in the title text (-> 6)
A {version} / {week} read from the form is kept in "Values", so a template without one
(HSR Anomaly) uses it too, and the YouTube page shows a box for it only when the form
has none.
"""
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(HERE, "descriptions.json")
GROUPS = ("Bosses", "Characters")
GAME_TAGS = {"HI3": "#honkaiimpact3rd #hi3", "HSR": "#honkaistarrail #hsr"}
NONE = "(none)"
HELP = ("Edit in the app (YouTube page of a template) or here. label: text in the team "
        "line (blank = the name). tags: hashtags (blank = #label). name: the "
        "character's own name, for {chapters} (blank = the label). Templates: layout "
        "of each template's description; placeholders {teams} {bosses} {characters} "
        "{tags} {name} {date} {week} {version} {round} {king} {cycle} {channel} (your "
        "link: channel_url in user_settings.json), for Memorial "
        "Arena / HSR Starward / HSR Anomaly {chapters}, for HSR Starward {mode} "
        "{mode_tags}. Values: {version} {round} {week} {king} {cycle} of each game "
        "({week} without one: the ISO week).")
TOP = ("_help", "Templates", "Values")
# placeholders kept in "Values", edited in the app
VALUE_KEYS = ("version", "round", "week", "king", "cycle")
OWN_DEFAULT = ("week",)  # without a kept value these keep their own ({week}: ISO week)
TIME = "?:??"  # chapter times, to fill in


# ------------------------------------------------------------------ names
def key_for(layer, group):
    """Entry name of a layer: 'HLE #2' / 'HLE 3' -> 'HLE', 'Himeko_Nova_R' ->
    'Himeko_Nova', 'Elf Kiana T' -> 'Elf Kiana', boss 'Rimestar SSS' -> 'Rimestar'."""
    n = re.sub(r"[⁠​]", "", str(layer)).strip()
    n = re.sub(r"(?i)^(copie de |copy of )+", "", n)
    n = re.sub(r"(?i)\s+(copy|copié)$", "", n)
    n = re.sub(r"\s+#\d+$", "", n)
    n = re.sub(r"_[LMR]$", "", n)
    n = re.sub(r"\s[TMB]$", "", n)
    n = re.sub(r"(?<=[A-Za-z])\s?\d$", "", n)
    if group == "Bosses":
        n = re.sub(r"^SSS\s+|[\s_]S{2,3}$", "", n)
    return n.strip()


def default_tags(label):
    t = re.sub(r"[^0-9a-z]", "", label.lower())
    return f"#{t}" if t else ""


def _skip(layer):
    return not layer or layer == NONE or str(layer).lower().startswith("calque")


# ------------------------------------------------------------------ the JSON file
def load():
    try:
        with open(JSON_FILE, encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    data.setdefault("Templates", {})
    return data


def save(data):
    """One entry per line, so the file is easy to edit by hand."""
    dumps = lambda v: json.dumps(v, ensure_ascii=False)
    out = ["{", f'  "_help": {dumps(HELP)},', '  "Templates": {']
    tpl = data.get("Templates", {})
    out += [f"    {dumps(k)}: {dumps(v)}," for k, v in tpl.items()]
    if tpl:
        out[-1] = out[-1].rstrip(",")
    out.append("  },")
    if data.get("Values"):
        out.append(f'  "Values": {dumps(data["Values"])},')
    games = [g for g in data if g not in TOP]
    for gi, game in enumerate(games):
        out.append(f"  {dumps(game)}: {{")
        groups = data[game]
        for ki, group in enumerate(groups):
            out.append(f"    {dumps(group)}: {{")
            items = sorted(groups[group].items(), key=lambda kv: kv[0].lower())
            for ii, (name, e) in enumerate(items):
                comma = "," if ii < len(items) - 1 else ""
                out.append(f"      {dumps(name)}: {dumps(e)}{comma}")
            out.append("    }" + ("," if ki < len(groups) - 1 else ""))
        out.append("  }" + ("," if gi < len(games) - 1 else ""))
    out[-1] = out[-1].rstrip(",")
    out.append("}")
    tmp = JSON_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, JSON_FILE)


def fold(key):
    """Spellings that are one entry: 'KASUMI' = 'Kasumi', 'DA:FL' = 'DAFL',
    'Frost_Emperor' = 'Frost Emperor'."""
    return re.sub(r"[^0-9a-z]", "", key.lower())


def find(data, game, group, key):
    """Name of the entry for key (maybe spelled differently), or None."""
    g = data.get(game, {}).get(group, {})
    if key in g:
        return key
    return next((k for k in g if fold(k) == fold(key)), None)


def _entry(data, game, group, key):
    """The entry, added (blank) when missing. Returns (entry, added)."""
    g = data.setdefault(game, {}).setdefault(group, {})
    found = find(data, game, group, key)
    if found:
        return g[found], False
    g[key] = {"label": "", "tags": ""}
    return g[key], True


def set_entry(game, group, key, label, tags, name=None):
    data = load()  # read again: the file may have been edited by hand meanwhile
    e, _ = _entry(data, game, group, key)
    e.update(label=label.strip(), tags=" ".join(tags.split()))
    if name is not None:
        e["name"] = name.strip()
    save(data)


def set_value(game, key, value):
    data = load()
    data.setdefault("Values", {}).setdefault(game, {})[key] = value.strip()
    save(data)


def free_values(stem, profile, cfg):
    """[(key, value)] of the "Values" placeholders the template's layout uses and its
    form does not give (the app shows them to edit)."""
    spec = profile.get("description")
    if not spec:
        return []
    data = load()
    layout = data["Templates"].get(stem) or default_layout(profile)
    if spec.get("fights") and "{chapters}" in layout:  # and the chapter lines' values
        layout += json.dumps([spec.get("chapters") or DEFAULT_CHAPTERS,
                              spec["fights"](cfg)], ensure_ascii=False)
    given = {k for k, v in ((spec.get("vars") or (lambda c: {}))(cfg) or {}).items() if v}
    kept = data.get("Values", {}).get(spec["game"], {})
    return [(k, kept.get(k, "")) for k in VALUE_KEYS
            if "{" + k + "}" in layout and k not in given]


def add_names(profile, names):
    """Add the entries of {"Bosses": [layers], "Characters": [layers]} not there yet."""
    spec = profile.get("description")
    if not spec:
        return
    data = load()
    added = False
    for group, layers in names.items():
        for layer in layers:
            if not _skip(layer):
                key = key_for(layer, group)
                if key:
                    added |= _entry(data, spec["game"], group, key)[1]
    if added:
        save(data)


def catalog_names(profile, cat):
    """Every boss / character layer of a template (its profile's "groups")."""
    spec = profile.get("description") or {}
    return {grp: [c["name"] for g in spec.get("groups", {}).get(grp, [])
                  for c in cat.children(g)] for grp in GROUPS}


# ------------------------------------------------------------------ building
def chosen(profile, cfg):
    """[(group, key)] of the bosses and characters chosen, each once, and the teams
    [[(key, rank), ...]]."""
    spec = profile.get("description")
    if not spec:
        return [], []
    picks = spec["chosen"](cfg)
    items, teams = [], []
    for layer in picks.get("bosses", []):
        if not _skip(layer) and key_for(layer, "Bosses")                 and ("Bosses", key_for(layer, "Bosses")) not in items:
            items.append(("Bosses", key_for(layer, "Bosses")))
    for team in picks.get("teams", []):
        t = [(key_for(l, "Characters"), re.sub(r"\s+#\d+$", "", (r or "").strip()))
             for l, r in team if not _skip(l)]
        t = [(k, r) for k, r in t if k]
        if t:
            teams.append(t)
        for k, _ in t:
            if ("Characters", k) not in items:
                items.append(("Characters", k))
    return items, teams


def label_tags(data, game, group, key):
    e = data.get(game, {}).get(group, {}).get(find(data, game, group, key) or key, {})
    label = (e.get("label") or "").strip() or key.replace("_", " ")
    return label, (e.get("tags") or "").strip() or default_tags(label)


def default_layout(profile):
    spec = profile.get("description") or {}
    return spec.get("layout") or ("{teams}\n\n{tags} " + GAME_TAGS.get(spec.get("game"), ""))


def _vars(data, spec, cfg):
    """The profile's own placeholders ("vars"). A {version} / {week}... read from the
    form is kept per game in "Values"; without one, the kept one is used."""
    v = {k: str(x) for k, x in ((spec.get("vars") or (lambda c: {}))(cfg) or {}).items()
         if x}
    kept = data.setdefault("Values", {}).setdefault(spec["game"], {})
    found = {k: v[k] for k in VALUE_KEYS if v.get(k) and kept.get(k) != v[k]}
    if found:
        kept.update(found)
        save(data)
    sug = suggested(spec["game"]) if any(not kept.get(k) for k in VALUE_KEYS) else {}
    for k in VALUE_KEYS:
        if kept.get(k) or sug.get(k) or k not in OWN_DEFAULT:
            v.setdefault(k, kept.get(k) or sug.get(k, ""))
    return v


def suggested(game):
    """The game's suggested values (Honkai Studio's videomaker/gamedata.py: patch dates in games/<GAME>/gamedata.json)
    for the ones never typed; {} when it can't be read (this program alone)."""
    try:
        import sys
        root = os.path.dirname(HERE)
        if root not in sys.path:
            sys.path.append(root)
        from videomaker import gamedata
        return gamedata.suggest(game)
    except Exception:
        return {}


def char_name(data, game, key):
    """The character's own name ("HLE" -> "Elysia"); blank: its label."""
    e = data.get(game, {}).get("Characters", {}).get(
        find(data, game, "Characters", key) or key, {})
    return (e.get("name") or "").strip() or label_tags(data, game, "Characters", key)[0]


_SMALL = {"of", "the", "and", "a", "an", "in", "on", "to", "for"}


def nice_name(s):
    """A typed boss name all in lower case -> 'Shadow of Rimestar'; else as typed."""
    s = " ".join(str(s).split())
    if s != s.lower():
        return s
    return " ".join(w if i and w in _SMALL else w[:1].upper() + w[1:]
                    for i, w in enumerate(s.split(" ")))


# {chapters} of a template without its own "chapters" (profiles.py): Memorial Arena
DEFAULT_CHAPTERS = {"before": ["Intro"], "team": "Team {n}: {names}",
                    "fight": "{first} ► {boss} ► {score}", "after": ["Outro"]}


def channel_url():
    """Your channel's link ("channel_url" in Honkai Studio's user_settings.json, "" if unset)."""
    try:
        with open(os.path.join(os.path.dirname(HERE), "user_settings.json"), encoding="utf-8-sig") as f:
            return str(json.load(f).get("channel_url") or "").strip()
    except (OSError, ValueError):
        return ""


def fill(text, values):
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def _tidy(line):
    """No empty part around ► and no dangling ' - ' when a value is blank."""
    line = " ► ".join(p.strip() for p in line.split("►") if p.strip())
    return re.sub(r"\s+-\s*$", "", line.strip())


def chapters(data, game, fights, fmt, values):
    """{chapters}: the "before" lines (the first at 0:00), per fight an optional "team"
    line and a "fight" line, then the "after" lines. In them: {n} (fight number),
    {names} (its characters' names, '...' if none), {first} (label of the first one),
    {boss} (typed boss name, else its label), {score}, and any other value ({king}...)."""
    fmt = {**DEFAULT_CHAPTERS, **(fmt or {})}
    lines = []

    def add(text):
        lines.append(f"{TIME if lines else '0:00'} - {_tidy(text)}")

    for t in fmt["before"]:
        add(fill(t, values))
    n = 0
    for f in fights:
        keys = [key_for(l, "Characters") for l in f.get("chars", []) if not _skip(l)]
        keys = [k for k in keys if k]
        boss = key_for(f["boss"], "Bosses") if not _skip(f.get("boss")) else ""
        if not keys and not boss and not f.get("boss_name"):
            continue
        n += 1
        v = {**values, "n": n,
             "names": ", ".join(char_name(data, game, k) for k in keys) or "...",
             "first": label_tags(data, game, "Characters", keys[0])[0] if keys else "",
             "boss": fill(nice_name(f.get("boss_name") or ""), values)
             or (label_tags(data, game, "Bosses", boss)[0] if boss else ""),
             "score": str(f.get("score") or "").strip()}
        if fmt["team"]:
            add(fill(fmt["team"], v))
        add(fill(fmt["fight"], v))
    for t in fmt["after"]:
        add(fill(t, values))
    return "\n".join(lines)


def build(stem, profile, cfg, out_path):
    """The description text (None for a template without "description")."""
    spec = profile.get("description")
    if not spec:
        return None
    game = spec["game"]
    items, teams = chosen(profile, cfg)
    data = load()
    if stem not in data["Templates"]:
        data["Templates"][stem] = default_layout(profile)
        save(data)
    layout = data["Templates"][stem]
    lt = {it: label_tags(data, game, *it) for it in items}
    tags = []
    for _, t in lt.values():
        tags += [x for x in t.split() if x not in tags]
    today = datetime.date.today()
    values = {
        "teams": "\n".join(" | ".join(f"{lt['Characters', k][0]} {r}".strip()
                                      for k, r in team) for team in teams),
        "bosses": ", ".join(lt[it][0] for it in items if it[0] == "Bosses"),
        "characters": ", ".join(lt[it][0] for it in items if it[0] == "Characters"),
        "tags": " ".join(tags),
        "name": os.path.splitext(os.path.basename(out_path))[0],
        "date": today.isoformat(), "week": str(today.isocalendar()[1]),
    }
    values.update(_vars(data, spec, cfg))
    values["channel"] = channel_url()
    if not values["channel"]:       # no link set: its line goes
        layout = "\n".join(l for l in layout.split("\n") if "{channel}" not in l)
    if spec.get("fights"):
        values["chapters"] = chapters(data, game, spec["fights"](cfg),
                                      spec.get("chapters"), values)
    layout = fill(layout, values)
    lines = [l.rstrip() for l in layout.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def write(stem, profile, cfg, out_path):
    """Write <image name>.txt next to the image; returns its path (or None)."""
    text = build(stem, profile, cfg, out_path)
    if text is None:
        return None
    add_names(profile, {g: [k for gg, k in chosen(profile, cfg)[0] if gg == g]
                        for g in GROUPS})
    txt = os.path.splitext(out_path)[0] + ".txt"
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text)
    write_card_data(profile, cfg, out_path)
    return txt


CARD_DATA = ".card.json"   # <image name>.card.json: what the video's title needs from the card


def short_boss(data, game, f):
    """A fight's boss as the video title names it: the typed name when it is a boss entry
    itself ("Yae Kasumi"), else the picture's entry label ("SSS Kalpas" -> "Kalpas"; a typed
    "Flame-Chasers: Kalpas" is the game's long title), else the typed name."""
    typed = nice_name(f.get("boss_name") or "")
    if typed and find(data, game, "Bosses", typed):
        return label_tags(data, game, "Bosses", find(data, game, "Bosses", typed))[0]
    boss = key_for(f["boss"], "Bosses") if not _skip(f.get("boss")) else ""
    return label_tags(data, game, "Bosses", boss)[0] if boss else typed


def card_data(profile, cfg):
    """{"game", "values": {version, round, week…}, "fights": [{"rank", "boss", "name", "score"}]}
    for a template with "fights" (None otherwise). The values are the ones the card's .txt used
    (the Card page's Version / Round boxes), so the video's title says the same."""
    spec = profile.get("description")
    if not spec or not spec.get("fights"):
        return None
    game, data = spec["game"], load()
    values = {k: v for k, v in _vars(data, spec, cfg).items() if k in VALUE_KEYS and v}
    fights = []
    for f in spec["fights"](cfg):
        boss = short_boss(data, game, f)
        if not boss and not f.get("score"):
            continue
        fights.append({"rank": re.sub(r"\s+#\d+$", "", str(f.get("rank") or "").strip()),
                       "boss": fill(boss, values),
                       "name": fill(nice_name(f.get("boss_name") or ""), values) or boss,
                       "score": fill(str(f.get("score") or "").strip(), values)})
    return {"game": game, "values": values, "fights": fights}


def write_card_data(profile, cfg, out_path):
    """Write <image name>.card.json next to the image (templates with "fights"); its path or None."""
    got = card_data(profile, cfg)
    if got is None:
        return None
    path = os.path.splitext(out_path)[0] + CARD_DATA
    with open(path, "w", encoding="utf-8") as f:
        json.dump(got, f, ensure_ascii=False, indent=1)
    return path
