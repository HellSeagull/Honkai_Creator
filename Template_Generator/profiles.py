"""Form layouts for the templates other than Template_Abyss_HD (which has its own form).

One entry per .xcf (by file name without extension). Edit here if a template changes.

fields: what can be chosen. Kinds:
  pick     - choose layers of a group. With "anchors" ({slot: (x, y)}) each slot gets one
             layer, moved from the slot it sits in to the chosen slot. Without: one layer.
  variant  - choose an option per slot among layers named by a regex
             (group 1 = option, group 2 = slot). "pair_next": also switch the layer right
             below when its name contains that word (e.g. its blur). "only_with": another
             field; in slots where that one is "(none)" this one shows nothing.
  one_of   - show one layer among "layers" (or those matching "regex").
  toggles  - tick which layers of a group (or "layers"/"regex") are shown.
  text     - text per slot; "layers": {slot: [layer, ...]} (all get the same text).
  fit_text - typed text per slot in "layers" {slot: layer} (other layers of "group" are
             hidden), sized to the biggest of "sizes" that fits "areas" {slot: (x, y, w, h)}
             (up to 2 lines, 3 at the smallest size) and centred there. "unit" converts a
             size to GIMP's markup size.
  texts    - list of text layers, each with a "show" tick box and its text.
  place    - each picture of "group" gets a side (or "(none)": hidden). "regions" is a
             reference layer of opaque blocks split by transparent gaps, or
             {side: layer} when each block is its own layer; "seeds"
             {side: (x, y)} is a point inside each block. The side a picture is made
             for is its name's suffix _L, _M or _R (without one: guessed from where its
             mask shows it). A _L picture put on the right (or _R on the left) is
             mirrored into that block and renamed with the other suffix; any other
             change of side moves it by the difference of the blocks' centres. Then its
             mask is replaced by the chosen block.
  hue_layers - a Hue control (with a preview of the layer) for each of "layers"; a list
             in "layers" ([a, b, c]) is several layers sharing one control.
  "hue": True on a text / texts field adds a Hue control (-180..180, like GIMP's
  Hue-Saturation tool) to each of its texts. The shift is applied to the text's colour
  layer (see overlays) or, without one, to the text itself; plain black / white text has
  no hue, so its control is greyed out.
sections: how the form is laid out; "slots" makes one column per slot.
overlays: {text layer: colour layer} for styled texts made of a text layer whose mask
  hides its letters and a colour layer masked to the letters' shape. When the text
  changes (or a layer has no mask yet), both masks are rebuilt from the new letters; the
  colour layer is shown and hidden with its text. Several texts may share a colour
  layer: when more than one of them is shown, the later ones get a copy of it.
recolor: paint areas of some layers with the colour of the option chosen in a field
  (e.g. the valkyrie type of each slot); see MA_HD.
always_hidden: layers that are only a reference (e.g. a palette) and never shown.
  "always_hidden_regex": the same for every top-level layer whose name matches.
Any layer not used by a field is still reachable under "Other layers" in the form.
output_name: function(form values) -> list of parts of the output file's name, joined
  with "_" (empty parts are skipped). Without it the template's name is used.
format: "jpg" to save the image as .jpg (default .png); also_jpg: True to save a .jpg
  copy next to the .png.
description: the YouTube description (.txt next to the image): "game", the "chosen"
  bosses / teams and the "groups" holding them, and optional "vars" (function(form
  values) -> {placeholder: text}, e.g. {version}), optional "fights" (function(form
  values) -> [{"chars", "boss", "boss_name", "score"}], for {chapters}) and "chapters"
  (the chapter lines: "before", "team", "fight", "after"; default: Memorial Arena's)
  (see youtube_description.py).
"""
import datetime
import re

TYPES = "QUA|MECH|BIO|SD|PSY|IMG"
ROWS = {"T": "top", "M": "middle", "B": "bottom"}
COLS = {"L": "Left", "M": "Middle", "R": "Right"}
NONE = "(none)"


def _txt(v):
    """Text of a form value: a text field ({"text", "show"}), a choice, or a plain string.
    A hidden text or "(none)" gives ""."""
    if isinstance(v, dict):
        return v.get("text", "") if v.get("show", True) else ""
    return "" if v in (None, NONE) else str(v)


def _slot(cfg, field, slot):
    return _txt((cfg.get(field) or {}).get(slot))


def _ma_name(cfg):
    # <Boss name 1>_<Score 1>_<Boss name 2>_<Score 2>_<Boss name 3>_<Score 3>
    # (a boss without a typed name: the name of its picture)
    return [x for s in "TMB"
            for x in (_slot(cfg, "boss_name", s) or _slot(cfg, "boss", s),
                      _slot(cfg, "score", s))]


# Game Mode layer -> name used in the output file
_STARWARD_MODES = {"MoC": "Memory of Chaos"}
# Game Mode layer -> hashtags of the mode ({mode_tags} in the description)
_STARWARD_MODE_TAGS = {
    "Pure Fiction": "#purefiction #pf #虚构叙事 #虚構叙事",
    "MoC": "#memoryofchaos #moc #混沌回忆 #混沌の記憶",
    "Apocalyptic Shadow": "#apocalypticshadow #aposha #末日幻影 #末日の幻影",
}


def _starward_name(cfg):
    # <Game Mode>_Starward
    mode = _slot(cfg, "mode", "")
    return [_STARWARD_MODES.get(mode, mode), "Starward"]


def _starward_vars(cfg):
    # description placeholders {mode} {mode_tags} {version} {week}: the game mode (full
    # name), its hashtags and what the title text says, e.g. "...\nHSR 4.7 WEEK 6" ->
    # 4.7 and 6 (kept in descriptions.json; without them in the title, the kept ones)
    mode = _slot(cfg, "mode", "")
    title = _slot(cfg, "title", "")
    ver = re.search(r"\b(\d+\.\d+)\b", title)
    week = re.search(r"(?i)\bweek\s*(\d+)", title)
    return {"mode": _STARWARD_MODES.get(mode, mode), "version": ver and ver.group(1),
            "week": week and week.group(1),
            "mode_tags": _STARWARD_MODE_TAGS.get(mode, "")}


# score texts of each side (the big one, or the small number shown instead)
_STARWARD_SCORES = {"L": ("40000 ...", "3833"), "M": ("40000 ... #1", "3877"),
                    "R": ("40000 ... #2", "3942")}


def _score_text(text):
    # only the first line: "40000" -> "40000 pts", "0 Cycle\n10+1 Cost" -> "0 Cycle"
    lines = [l.strip() for l in str(text).split("\n") if l.strip()]
    if lines and re.fullmatch(r"\d[\d ,.]*", lines[0]):
        return f"{lines[0]} pts"
    return lines[0] if lines else ""


def _starward_fights(cfg):
    # {chapters}: one fight per side (L, M, R): its boss, its character and its score
    scores = cfg.get("scores") or {}
    return [{"boss": next(iter(_placed(cfg, "boss", s)), ""),
             "chars": _placed(cfg, "chars", s),
             "score": _score_text(next((t for t in (_txt(scores.get(n))
                                                    for n in _STARWARD_SCORES[s]) if t), ""))}
            for s in "LMR"]


# chapter lines of HSR Starward / Anomaly (placeholders: see youtube_description.chapters)
_HSR_CHAPTERS = {"before": ["Intro", "Summary"], "team": None,
                 "fight": "{boss} ► {names} - {score}",
                 "after": ["All Builds & Eidolons", "Outro"]}


def _abyss_name(cfg):
    # <Boss info line 2>_<Boss name>_<Boss info line 1>_<Score>
    # (no typed boss name: the name of its picture)
    boss = cfg.get("boss", {})
    lines = (boss.get("info", "") + "\n").split("\n")
    return [" ".join(lines[1:]).strip(), _txt(boss.get("name")) or _txt(boss.get("image")),
            lines[0], _txt(cfg.get("score"))]


def _abyss_vars(cfg):
    # description placeholder {level}: the boss info's second line ("ICE\n592D" -> 592D)
    lines = (cfg.get("boss", {}).get("info", "") + "\n").split("\n")
    return {"level": " ".join(lines[1:]).strip()}


def _anomaly_name(cfg):
    # Anomaly Arbitration_<week of the year> (ISO week, Monday to Sunday)
    return ["Anomaly Arbitration", str(datetime.date.today().isocalendar()[1])]


# ------------------------------------------------- YouTube description (see
# youtube_description.py). "chosen": function(form values) -> {"bosses": [layer, ...],
# "teams": [[(character layer, rank), ...], ...]}; "groups": the layer groups holding
# the bosses / characters, added to descriptions.json when the template is read.
def _placed(cfg, field, order="LMR"):
    """Layers of a "place" field, by side. A side showing an uploaded picture instead (the Card page of
    Honkai Studio: cfg["_shown"][field][side] = its name, set when the description is written) gives that name."""
    v = cfg.get(field) or {}
    shown = (cfg.get("_shown") or {}).get(field) or {}
    out = []
    for side in order:
        layers = [n for n, s in v.items() if s == side]
        out += layers or ([shown[side]] if shown.get(side) else [])
    return out


def _picked(cfg, field, slots=None):
    v = cfg.get(field)
    if isinstance(v, dict):
        return [v.get(s) for s in (slots or v)]
    return list(v) if isinstance(v, list) else [v]


_SYNC_PLUS = {"I": "+1", "II": "+2", "III": "+3"}


def _abyss_chosen(cfg):
    # each valkyrie: "<rank>+<weapon sync>" (sync I / II / III -> +1 / +2 / +3)
    slots = cfg.get("slots", {})
    a = cfg.get("astral", {})
    return {"bosses": [cfg.get("boss", {}).get("image")],
            "teams": [[(sl.get("valk"), (sl.get("rank") or "")
                        + _SYNC_PLUS.get(sl.get("sync"), ""))
                       for sl in (slots.get(s, {}) for s in "LMR")]
                      + [(a.get("image"), a.get("rank"))]]}


def _ma_chosen(cfg):
    return {"bosses": _picked(cfg, "boss", "TMB"),
            "teams": [[(_slot(cfg, "valk", r + c), _slot(cfg, "valk_rank", r + c))
                       for c in "LMR"] + [(_slot(cfg, "astral", r), _slot(cfg, "astral_rank", r))]
                      for r in "TMB"]}


def _ma_fights(cfg):
    # {chapters}: one fight per row - its three valkyries, the boss (picture and typed
    # name), its rank (SSS / SS, the video title's "SSS Kalpas 47904") and the score
    return [{"chars": [_slot(cfg, "valk", r + c) for c in "LMR"],
             "boss": _slot(cfg, "boss", r), "boss_name": _slot(cfg, "boss_name", r),
             "rank": _slot(cfg, "boss_rank", r), "score": _slot(cfg, "score", r)} for r in "TMB"]


def _thumbnail_ma_chosen(cfg):
    return {"bosses": _picked(cfg, "boss", "LMR"),
            "teams": [[(_slot(cfg, "valk", s), _slot(cfg, "rank", s)) for s in "LMR"]]}


def _no_rank(layers):
    return [[(l, "") for l in layers]]


HI3 = "HI3"
HSR = "HSR"

# ------------------------------------------------------------- Memorial Arena HD
_ma_cols_x = {"L": 0, "M": 174, "R": 348}
_ma_rows_y = {"T": 181, "M": 451, "B": 721}
_ma_rank_layer = {"TL": "TL", "TM": "TM", "TR": "TR", "ML": "ML", "MM": "MM #1",
                  "MR": "MR", "BL": "BL", "BM": "BM", "BR": "BR #1"}

# Colours of the "Calque" layer (the palette), per valkyrie type, as shown in the
# template's "Type copy" / "Cadres" reference. Black is for a slot with no character.
# (Grey #a8a8a8 is in the palette but not used by a type.)
MA_TYPE_COLORS = {"BIO": "#ffab36", "SD": "#fd8f7d", "MECH": "#28e0db", "PSY": "#fc88e9",
                  "QUA": "#7f00e7", "IMG": "#f5dfb0"}
MA_EMPTY_COLOR = "#000000"
MA_PALETTE = ["#a8a8a8", "#ffab36", "#fc88e9", "#28e0db", "#fd8f7d", "#f5dfb0", "#7f00e7",
              MA_EMPTY_COLOR]

MA_HD = {
    "title": "MEMORIAL",
    "fields": {
        "boss": {"kind": "pick", "group": "Boss",
                 "anchors": {"T": (1665, 138), "M": (1665, 409), "B": (1665, 679)}},
        # typed boss name, sized 19/16/13 to fit, left-aligned (and centred vertically)
        # on the name bar of Boss_Cadres_Shadow, right of the boss type icon
        "boss_name": {"kind": "fit_text", "group": "Boss_Names",
                      "layers": {"T": "shadow of rimestar", "M": "pishacha", "B": "hellmaru"},
                      "areas": {"T": (1726, 347, 192, 46), "M": (1726, 617, 192, 47),
                                "B": (1726, 887, 192, 47)},
                      "sizes": [19, 16, 13], "unit": 4669 / 19, "align": "left"},
        "boss_type": {"kind": "variant", "regex": rf"^({TYPES})(?: Blur)? ([TMB])$"},
        "boss_rank": {"kind": "text", "layers": {"T": ["SSS", "SSS #1"],
                                                 "M": ["SSS #3", "SSS #4"], "B": ["SS #1"]}},
        "score": {"kind": "text", "layers": {"T": ["47904"], "M": ["39973"], "B": ["31946"]}},
        "astral": {"kind": "variant", "scope": "AstralOp", "regex": r"^(.+) ([TMB])$"},
        "astral_rank": {"kind": "text", "layers": {"T": ["SS #3"], "M": ["SS #5"],
                                                   "B": ["SS #4"]}},
        "valk": {"kind": "pick", "group": "Valkyrie",
                 "anchors": {r + c: (_ma_cols_x[c], _ma_rows_y[r])
                             for r in ROWS for c in COLS}},
        # the type icon is hidden in a slot with no valkyrie
        "valk_type": {"kind": "variant", "regex": rf"^({TYPES})_([TMB][LMR])\b",
                      "pair_next": "Blur", "only_with": "valk"},
        "valk_name": {"kind": "text", "layers": {r + c: [c + r] for r in ROWS for c in COLS}},
        "valk_rank": {"kind": "text", "layers": {k: [v] for k, v in _ma_rank_layer.items()}},
    },
    # The square behind each portrait ("Type copy") and its frame bar ("Cadres")
    # take the colour of the type chosen for that slot.
    "recolor": {
        "field": "valk_type",
        "colors": MA_TYPE_COLORS,
        # no valkyrie (or no type) chosen for a slot: black square and frame bar
        "empty": {"color": MA_EMPTY_COLOR, "fields": ["valk", "valk_type"]},
        "palette": MA_PALETTE,
        "rects": {r + c: (_ma_cols_x[c], _ma_rows_y[r], 174, 170) for r in ROWS for c in COLS},
        # fill: whole square; palette: only pixels already in a palette colour, with
        # the rectangle grown by (top, bottom) pixels to reach the frame bar
        "layers": {"Type copy": {"mode": "fill"},
                   "Cadres": {"mode": "palette", "grow": (8, 8)}},
        # The stripes ("pattern", Linear Burn at 10 % in the template) darken each
        # colour by a share of its brightness, so they barely show on the dark QUA
        # purple: there they are drawn at a higher opacity (in %).
        "pattern": {"layer": "pattern", "base": 10, "opacity": {"QUA": 30}},
    },
    # "Calque" only holds the colour palette
    "always_hidden": ["Calque"],
    "output_name": _ma_name,
    "description": {"game": HI3, "chosen": _ma_chosen, "fights": _ma_fights,
                    "groups": {"Bosses": ["Boss"], "Characters": ["Valkyrie", "AstralOp"]}},
    "sections": [
        {"title": "Bosses (one column per row of the image)", "slots": ["T", "M", "B"],
         "slot_labels": {"T": "Boss 1 (top)", "M": "Boss 2 (middle)", "B": "Boss 3 (bottom)"},
         "rows": [("boss", "Boss image"), ("boss_name", "Boss name"), ("boss_type", "Boss type"),
                  ("boss_rank", "Boss rank"), ("score", "Score"), ("astral", "Astral Op"),
                  ("astral_rank", "Astral Op rank")]},
    ] + [
        {"title": f"Team vs boss {i} ({ROWS[r]} row)", "slots": [r + c for c in COLS],
         "slot_labels": {r + c: lab for c, lab in COLS.items()},
         "rows": [("valk", "Valkyrie"), ("valk_name", "Name"), ("valk_type", "Type"),
                  ("valk_rank", "Rank")]}
        for i, r in enumerate(ROWS, start=1)
    ],
}

# --------------------------------------------------------- Memorial Arena thumbnail
THUMBNAIL_MA = {
    "title": "MA THUMBNAIL",
    "numbered": True,  # output\Template_Thumbnail_MA_<n>.jpg, a new n each time
    "format": "jpg",  # for YouTube: much smaller than a .png
    "description": {"game": HI3, "chosen": _thumbnail_ma_chosen,
                    "groups": {"Bosses": ["Boss"], "Characters": ["Valkyries"]}},
    "fields": {
        "valk": {"kind": "pick", "group": "Valkyries",
                 "anchors": {"L": (0, 0), "M": (640, 0), "R": (1280, 0)}},
        "boss": {"kind": "pick", "group": "Boss",
                 "anchors": {"L": (0, 830), "M": (640, 830), "R": (1280, 830)}},
        "rank": {"kind": "text", "layers": {"L": ["SSS+3 #2"], "M": ["S+1 #4"],
                                            "R": ["SSS+3 #1"]}},
        "score": {"kind": "text", "layers": {"L": ["47904"], "M": ["39973"],
                                             "R": ["31946 #1"]}, "hue": True},
        "props": {"kind": "toggles", "group": "Props"},
    },
    "overlays": {"47904": "Calque #5", "39973": "Calque #6", "31946 #1": "Calque #7"},
    "sections": [
        {"title": "Columns", "slots": ["L", "M", "R"], "slot_labels": COLS,
         "rows": [("valk", "Valkyrie"), ("boss", "Boss"), ("rank", "Rank text"),
                  ("score", "Score")]},
        {"title": "Props", "rows": [("props", "")]},
    ],
}

# ------------------------------------------------------------------ Abyss thumbnail
THUMBNAIL = {
    "title": "THUMBNAIL",
    "numbered": True,  # output\Template_Thumbnail_<n>.jpg, a new n each time
    "format": "jpg",  # for YouTube: much smaller than a .png
    "description": {"game": HI3,
                    "chosen": lambda cfg: {"bosses": _picked(cfg, "boss"),
                                           "teams": _no_rank(_picked(cfg, "chars"))},
                    "groups": {"Bosses": ["Boss"], "Characters": ["Characters"]}},
    "fields": {
        "boss": {"kind": "pick", "group": "Boss"},
        "frame": {"kind": "one_of", "layers": ["Cadre1", "Cadre2", "Copie de Cadre2",
                                               "Copie de Copie de Cadre2", "Cadre3",
                                               "Copie de Cadre3"]},
        "chars": {"kind": "toggles", "group": "Characters"},
        "support": {"kind": "toggles", "regex": r"^(SUP|DPS)\b"},
        "ranks": {"kind": "texts", "layers": ["SS1+3", "S3+2", "SS3+1", "S+1 #1", "S+1 #3",
                                              "SSS+3", "S+1 #2", "S+1"]},
        "scores": {"kind": "texts", "layers": ["1 guy 737 #1", "1 guy 737", "3 guy 737 #2",
                                               "3 guy 737 #3", "3 guy 737 #4", "565_2",
                                               "565_2 #1", "568_2", "(advanced tech.)"],
                   "hue": True},
        "weather": {"kind": "texts", "layers": ["FIRE ...", "ICE ..."], "hue": True},
    },
    # Each score / weather text gets its colour from the gradient layer at its place.
    # "Copie de color #1" and "#5" (both span the score band) and "STARDUST ... #3"
    # serve several texts: the first one listed uses the layer, the others a copy.
    # "(advanced tech.)" stays white: no colour layer is under it.
    "overlays": {"1 guy 737 #1": "Copie de color #1", "1 guy 737": "Copie de color #1",
                 "565_2 #1": "Copie de color #5", "565_2": "Copie de color #5",
                 "568_2": "Copie de color #5",
                 "3 guy 737 #3": "Copie de color #2", "3 guy 737 #2": "Copie de color #3",
                 "3 guy 737 #4": "Copie de color #4",
                 "FIRE ...": "STARDUST ... #3", "ICE ...": "STARDUST ... #3"},
    "sections": [
        {"title": "Boss", "rows": [("boss", "Boss"), ("frame", "Frame")]},
        {"title": "Characters (tick the ones to show)", "rows": [("chars", "")]},
        {"title": "Support / DPS banners", "rows": [("support", "")]},
        {"title": "Rank texts", "rows": [("ranks", "")]},
        {"title": "Score texts", "rows": [("scores", "")]},
        {"title": "Weather", "rows": [("weather", "")]},
    ],
}

# ---------------------------------------------------------------------- HSR Anomaly
# The splash pictures go in the three black blocks "Cut Left", "Cut Top" (middle) and
# "Cut Right" (one layer per block), with the same _L / _M / _R rules as HSR Starward.
# The middle triangle (where the boss was) stays empty: no boss art, no badge and no
# "Medaille" (the medal frame at the top left).
_ANOMALY = "⁠A⁠N⁠O⁠M⁠A⁠L⁠Y"  # name has word joiners
_ANOMALY_TEXT_COLOR = "Silverwolf_Render9_Hoyo-transparents.png copy #1"
HSR_ANOMALY = {
    "title": "HSR ANOMALY",
    "fields": {
        "splash": {"kind": "place", "group": "Splash",
                   "regions": {"L": "Cut Left", "M": "Cut Top", "R": "Cut Right"},
                   "seeds": {"L": (80, 540), "M": (960, 150), "R": (1840, 540)}},
        "logo": {"kind": "toggles", "layers": ["HSR"]},   # (the Card page: a "Logo" tick box)
        "text": {"kind": "texts", "group": "TEXT", "hue": True},
        "bg_hue": {"kind": "hue_layers",
                   "layers": ["Background #1", ["Border", "King Cadre copy", "King Cadre",
                                                "King Cadre OG", "Separation"],
                              "Light"]},          # the neon of the middle triangle
    },
    # the gradient layer under the letters: one for all the texts (each shown text gets
    # its own copy, masked to its letters, so each has its own hue)
    "overlays": {_ANOMALY + " #1": _ANOMALY_TEXT_COLOR, "ARBITRATION #1": _ANOMALY_TEXT_COLOR,
                 "0 Cycles": _ANOMALY_TEXT_COLOR, "MEDLEY": _ANOMALY_TEXT_COLOR},
    # no boss: the boss art, every badge and the medal stay hidden, and so do the full-screen
    # layers at the bottom (a black "Background", an old picture), so the middle
    # triangle stays transparent
    "always_hidden": ["King", "Medaille", "Background", "Silverwolf_Render9_Hoyo-transparents.png copy"],
    "always_hidden_regex": r"(?i)badge$",
    "output_name": _anomaly_name,
    "also_jpg": True,  # the .png and a .jpg copy (the transparent triangle: black)
    "description": {"game": HSR,
                    "chosen": lambda cfg: {"teams": _no_rank(_placed(cfg, "splash"))},
                    # {chapters}: Knight 1-3, then the King ({king} and {cycle}: boxes
                    # in the YouTube page); the teams are left to fill in ("...")
                    "fights": lambda cfg: [{"boss_name": f"Knight {i}", "score": "{cycle}"}
                                           for i in (1, 2, 3)]
                                          + [{"boss_name": "King : {king}",
                                              "score": "{cycle}"}],
                    "chapters": {**_HSR_CHAPTERS, "fight": "{boss} ► {names} - {cycle}"},
                    "groups": {"Characters": ["Splash"]}},
    "sections": [
        {"title": "Colours (Hue)", "rows": [("bg_hue", "")]},
        {"title": "Splash art (choose the side of each one to show)",
         "rows": [("splash", "")]},
        {"title": "Texts", "rows": [("text", "")]},
    ],
}

# --------------------------------------------------------------------- HSR Starward
# The three characters go in the three dark blocks of "Layer #2" (left, top middle,
# right); the three bosses in the three triangles of "Layer #1" (left, middle upside
# down, right). Seeds: a point inside each block.
HSR_STARWARD = {
    "title": "HSR STARWARD",
    "numbered": True,  # output\<Game Mode>_Starward_<n>.png, a new n each time
    "also_jpg": True,  # and a .jpg copy
    "fields": {
        "mode": {"kind": "pick", "group": "Game Mode"},
        "title": {"kind": "text", "layers": {"": ["PURE FICTION IV ..."]}},
        "boss": {"kind": "place", "group": "Boss", "regions": "Layer #1",
                 "seeds": {"L": (800, 1350), "M": (1280, 1000), "R": (1760, 1350)}},
        "chars": {"kind": "place", "group": "Characters", "regions": "Layer #2",
                  "seeds": {"L": (100, 700), "M": (1280, 300), "R": (2460, 700)}},
        "scores": {"kind": "texts", "layers": ["40000 ...", "3833", "40000 ... #1", "3877",
                                               "40000 ... #2", "3942"]},
        "logo": {"kind": "toggles", "layers": ["Logo"]},
        "bg_hue": {"kind": "hue_layers",
                   "layers": ["Background #1", ["Border", "Separator", "King Cadre"]]},
    },
    "output_name": _starward_name,
    "description": {"game": HSR,
                    "chosen": lambda cfg: {"bosses": _placed(cfg, "boss"),
                                           "teams": _no_rank(_placed(cfg, "chars"))},
                    "vars": _starward_vars,
                    "fights": _starward_fights, "chapters": _HSR_CHAPTERS,
                    "groups": {"Bosses": ["Boss"], "Characters": ["Characters"]}},
    "sections": [
        {"title": "Mode", "rows": [("mode", "Game mode"), ("title", "Title text"),
                                   ("logo", "")]},
        {"title": "Colours (Hue)", "rows": [("bg_hue", "")]},
        {"title": "Bosses (choose the side of each one to show)", "rows": [("boss", "")]},
        {"title": "Characters (choose the side of each one to show)",
         "rows": [("chars", "")]},
        {"title": "Scores", "rows": [("scores", "")]},
    ],
}

# Tab order. "Template_Abyss_HD" uses its own form (template_engine / AbyssTab).
PROFILES = {
    # its own form; only the Hue controls (one per layer) come from here
    "Template_Abyss_HD": {"title": "SUPERSTRING", "special": "abyss",
                          "fields": {"hue": {"kind": "hue_layers", "layers": ["SEAL", "BG"]}},
                          "output_name": _abyss_name,
                          "description": {"game": HI3, "chosen": _abyss_chosen,
                                          "vars": _abyss_vars,
                                          "groups": {"Bosses": ["Boss"],
                                                     "Characters": ["Valkyries", "AstralOps"]}}},
    "Template_Thumbnail": THUMBNAIL,
    "Template_MA_HD": MA_HD,
    "Template_Thumbnail_MA": THUMBNAIL_MA,
    "Template_HSR_Starward": HSR_STARWARD,
    "HSR_Anomaly": HSR_ANOMALY,
}


def profile_for(stem):
    """Profile for a template; a template.json one (templates/<stem>/) is made from its file; unknown templates
    get an automatic one."""
    if stem not in PROFILES:
        try:
            import jsontemplate
        except ImportError:
            from Template_Generator import jsontemplate
        if jsontemplate.is_json(stem):
            return jsontemplate.profile(stem)
    return PROFILES.get(stem) or {"title": stem, "fields": {}, "sections": [],
                                  "auto": True}
