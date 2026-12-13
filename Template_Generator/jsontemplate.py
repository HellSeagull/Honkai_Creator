"""Templates without GIMP: Template_Generator/templates/<Name>/template.json (+ its pictures), rendered with Pillow.

The format is described in docs/template-format.md. This module reads a template, gives the Card page what it needs
(a profile for profiles.profile_for, the slot columns as a mode spec, small catalog / model stand-ins) and renders
the card:

    stems()                      the templates found
    load(stem)                   its template.json (cached, read again when the file changes)
    profile(stem)                a profiles.py-like profile (title, output name, description)
    spec(stem)                   the Card page columns (like modes/<MODE>/mode.json)
    render(stem, cfg, out, size) the card → {"ok", "output"} / {"ok": False, "error"}
"""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "templates"
GAMES = HERE / "games"
FILE = "template.json"
_cache: dict = {}


# ------------------------------------------------------------------------------------------- reading
def stems() -> list[str]:
    try:
        return sorted((d.name for d in FOLDER.iterdir() if (d / FILE).is_file()), key=str.lower)
    except OSError:
        return []


def is_json(stem: str) -> bool:
    return bool(stem) and (FOLDER / stem / FILE).is_file()


def folder(stem: str) -> Path:
    return FOLDER / stem


def load(stem: str) -> dict:
    f = FOLDER / stem / FILE
    try:
        mt = f.stat().st_mtime
    except OSError:
        return {}
    got = _cache.get(stem)
    if not got or got[0] != mt:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        got = _cache[stem] = (mt, data)
    return got[1]


def layers(t: dict, kind: str | None = None) -> list:
    return [l for l in t.get("layers", []) if kind is None or l.get("type") == kind]


def mtime(stem: str) -> float:
    """The newest change of the template (its file or a picture of it)."""
    try:
        return max(p.stat().st_mtime for p in (FOLDER / stem).iterdir())
    except (OSError, ValueError):
        return 0.0


# ------------------------------------------------------------------------------------------- values
def _txt(v) -> str:
    if isinstance(v, dict):
        return str(v.get("text", "")) if v.get("show", True) else ""
    return "" if v is None else str(v)


def text_value(t: dict, cfg: dict, lid: str) -> str:
    got = (cfg.get("text") or {}).get(lid)
    if got is None:
        lay = next((l for l in layers(t, "text") if l.get("id") == lid), {})
        return lay.get("text", "")
    return _txt(got)


def entry_name(game: str, rel: str) -> str:
    """The Library entry's name of a picture (rel path under games/<game>/pictures)."""
    try:
        data = json.loads((GAMES / game / "library.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    for it in data.get("items", []):
        for rels in (it.get("pictures") or {}).values():
            if rel in rels:
                return it.get("name", "")
    return ""


def slot_pic(t: dict, cfg: dict, sid: str) -> tuple[Path | None, dict]:
    up = (cfg.get("_upload") or {}).get(sid) or {}
    if not up.get("pic"):
        return None, up
    path = GAMES / (up.get("game") or t.get("game", "")) / "pictures" / up["pic"]
    return (path if path.is_file() else None), up


def values(stem: str, cfg: dict) -> dict:
    """{text id: its text, slot id: the picked entry's name, title, date} (output name, description)."""
    t = load(stem)
    out = {"title": t.get("title", stem), "date": datetime.date.today().isoformat()}
    for l in layers(t, "text"):
        out[l["id"]] = text_value(t, cfg, l["id"])
    for l in layers(t, "slot"):
        path, up = slot_pic(t, cfg, l["id"])
        out[l["id"]] = (up.get("name") or entry_name(up.get("game") or t.get("game", ""), up["pic"])) if path else ""
    return out


# ------------------------------------------------------------------------------------------- profile + spec
def _clean(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", s).strip()


def output_parts(stem: str, cfg: dict) -> list[str]:
    t = load(stem)
    v = values(stem, cfg)
    pattern = (t.get("output") or {}).get("name") or "{title}"
    parts = []
    for piece in re.split(r"_(?![^{]*\})", pattern):          # "_" between parts, not inside {text_id}
        s = re.sub(r"\{(\w+)\}", lambda m: v.get(m.group(1), ""), piece).replace("\n", " ")
        s = _clean(s)
        if s:
            parts.append(s)
    return parts or [stem]


def profile(stem: str) -> dict:
    """What profiles.profile_for gives for this template."""
    t = load(stem)
    out = t.get("output") or {}
    prof = {"title": t.get("title", stem), "fields": {}, "sections": [], "json": True,
            "output_name": lambda cfg, s=stem: output_parts(s, cfg),
            "numbered": bool(out.get("numbered")), "also_jpg": bool(out.get("jpg_copy")),
            "format": out.get("format", "png")}
    if t.get("description") and t.get("game"):
        def chosen(cfg, s=stem):
            tt = load(s)
            v = values(s, cfg)
            slots = layers(tt, "slot")
            bosses = [v[l["id"]] for l in slots if l.get("kind") == "boss" and v.get(l["id"])]
            team = [(v[l["id"]], "") for l in slots if l.get("kind") in ("character", "splash", "valkyrie")
                    and v.get(l["id"])]
            return {"bosses": bosses, "teams": [team] if team else []}
        prof["description"] = {"game": t["game"], "chosen": chosen,
                               "vars": lambda cfg, s=stem: {k: x for k, x in values(s, cfg).items()
                                                            if k not in ("title", "date")},
                               "groups": {"Bosses": ["Boss"], "Characters": ["Characters"]}}
    return prof


ZOOMS = ["85%", "100%", "115%", "130%"]


def spec(stem: str) -> dict:
    """The Card page's columns (same shape as a modes/<MODE>/mode.json)."""
    t = load(stem)
    rows: list[dict] = []
    by_row: dict = {}
    texts = layers(t, "text")
    for l in layers(t, "slot"):
        if l.get("hidden"):
            continue
        sid = l["id"]
        col = {"id": sid, "label": l.get("label", sid), "kind": l.get("kind", "character"), "set": f"_slot.{sid}",
               "required": bool(l.get("required")), "allow_new": True,
               "upload": {"look": l.get("look", ""), "defaults": {"zoom": "100%", "h": "Center", "v": "Middle",
                                                                 "flip": "No"}},
               "fields": [{"key": f"text.{x['id']}", "label": x.get("label", x["id"]),
                           "required": bool(x.get("required"))} | ({"lines": True} if x.get("lines", 1) > 1 else {})
                          for x in texts if x.get("column") == sid and not x.get("hidden")]
               + [{"key": f"_upload.{sid}.zoom", "label": "Size", "pills": ZOOMS, "when": f"_upload.{sid}.pic"},
                  {"key": f"_upload.{sid}.h", "label": "Across", "pills": ["Left", "Center", "Right"],
                   "when": f"_upload.{sid}.pic"},
                  {"key": f"_upload.{sid}.v", "label": "Down", "pills": ["Top", "Middle", "Bottom"],
                   "when": f"_upload.{sid}.pic"},
                  {"key": f"_upload.{sid}.flip", "label": "Flip", "pills": ["No", "Yes"],
                   "when": f"_upload.{sid}.pic"}]}
        if l.get("name_to"):
            col["name"] = f"text.{l['name_to']}"
        key = l.get("row") or f"_{sid}"
        if key not in by_row:
            by_row[key] = {"label": "" if key.startswith("_") else key, "columns": []}
            rows.append(by_row[key])
        by_row[key]["columns"].append(col)
    if len(rows) > 1 and all(len(r["columns"]) == 1 and not r["label"] for r in rows):
        rows = [{"label": "", "columns": [c for r in rows for c in r["columns"]]}]
    for r in rows:
        r["min_columns"] = 3
    card = [{"key": f"text.{x['id']}", "label": x.get("label", x["id"]), "width": "rest",
             "required": bool(x.get("required"))} | ({"lines": True} if x.get("lines", 1) > 1 else {})
            for x in texts if not x.get("column") and not x.get("hidden")]
    return {"template": stem, "game": t.get("game", ""), "style": "", "any_style": True, "json": True,
            "rows": rows, "card": card, "replaces": []}


def config(stem: str, saved: dict | None) -> dict:
    """The settings of a card: the saved ones over the template's defaults."""
    t = load(stem)
    cfg = {"text": {l["id"]: l.get("text", "") for l in layers(t, "text")}, "_upload": {}}
    for k, v in (saved or {}).items():
        if k == "text" and isinstance(v, dict):
            cfg["text"].update({i: x for i, x in v.items() if i in cfg["text"]})
        else:
            cfg[k] = v
    return cfg


class Catalog:
    """Stand-in for template_engine.Catalog: a template.json has no layers to read."""

    def __init__(self, stem: str):
        t = load(stem)
        w, h = t.get("size", [1920, 1080])
        self.data = {"width": w, "height": h, "samples": {}, "thumbs": {}}
        self.by_name: dict = {}

    def names(self, *_a, **_k) -> list:
        return []

    def text(self, _name) -> str:
        return ""


class Model:
    """Stand-in for template_engine.Model: no form sections, nothing to check but required values."""

    def __init__(self, stem: str):
        self.stem = stem
        self.fields: dict = {}
        self.sections: list = []

    def config_from_catalog(self) -> dict:
        return config(self.stem, None)

    def merge(self, saved) -> dict:
        return config(self.stem, saved)

    def validate(self, cfg) -> list[str]:
        t = load(self.stem)
        errs = []
        for l in layers(t, "slot"):
            if l.get("required") and slot_pic(t, cfg, l["id"])[0] is None:
                errs.append(f"{l.get('label', l['id'])}: no picture chosen.")
        for l in layers(t, "text"):
            if l.get("required") and not text_value(t, cfg, l["id"]).strip():
                errs.append(f"{l.get('label', l['id'])}: empty.")
        return errs

    def build_plan(self, cfg):
        return [], []

    def hue_target(self, *_a, **_k):
        return None


# ------------------------------------------------------------------------------------------- rendering
def _rgba(c, opacity=1.0) -> tuple:
    r, g, b, *a = ImageColor.getrgb(c) if isinstance(c, str) else tuple(c)
    return r, g, b, round((a[0] if a else 255) * opacity)


def _fit(im: Image.Image, w: int, h: int, fit: str, zoom=1.0) -> Image.Image:
    if fit == "stretch":
        return im.resize((max(1, round(w * zoom)), max(1, round(h * zoom))), Image.LANCZOS)
    s = (max if fit == "cover" else min)(w / im.width, h / im.height) * zoom
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)


def _with_opacity(im: Image.Image, op: float) -> Image.Image:
    if op >= 1:
        return im
    a = im.getchannel("A").point(lambda v: round(v * op))
    im = im.copy()
    im.putalpha(a)
    return im


def _shadowed(im: Image.Image, shadows: list) -> tuple[Image.Image, int, int]:
    """The picture over its shadows (drop shadow values, in order); and where its (0, 0) moved to."""
    if not shadows:
        return im, 0, 0
    from Template_Generator import piltext
    arr = np.asarray(im.convert("RGBA"), np.float32) / 255
    ox = oy = 0
    for sh in shadows:
        sh = dict(sh)
        sh["grow-radius"] = sh.pop("grow_radius", 0)
        arr, dx, dy = piltext.drop_shadow(arr, sh)
        ox, oy = ox + dx, oy + dy
    return Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA"), ox, oy


ALIGN = {"Left": 0.0, "Top": 0.0, "Center": 0.5, "Middle": 0.5, "Right": 1.0, "Bottom": 1.0}
PIC_MAX = 3000                       # pictures are kept at most this big: a slot never needs more
_pics: dict = {}


def picture(path) -> Image.Image:
    """A picture as RGBA, at most PIC_MAX px on its long side; the last few are kept (Library pictures can be
    4K+ renders that take seconds to open)."""
    import warnings
    path = Path(path)
    st = path.stat()
    key = (str(path), st.st_mtime, st.st_size)
    got = _pics.get(key)
    if got is None:
        with warnings.catch_warnings():             # they're the user's own pictures
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as src:
                im = src.convert("RGBA")
        if max(im.size) > PIC_MAX:
            im.thumbnail((PIC_MAX, PIC_MAX), Image.LANCZOS)
        if len(_pics) >= 12:
            _pics.pop(next(iter(_pics)))
        got = _pics[key] = im
    return got.copy()


def _draw_slot(card: Image.Image, stem: str, t: dict, l: dict, cfg: dict):
    from Template_Generator import filters
    path, up = slot_pic(t, cfg, l["id"])
    if path is None:
        return
    chosen = up.get("look") or ""
    look = {} if chosen == "None" else filters.look(chosen or l.get("look", ""))
    im = picture(path)
    if up.get("flip") == "Yes":
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    x, y, w, h = [round(v) for v in l["box"]]
    try:
        zoom = float(str(up.get("zoom", "100%")).rstrip("%")) / 100
    except ValueError:
        zoom = 1.0
    im = _fit(im, w, h, l.get("fit", "cover"), zoom)      # sized first: the look is worked at card size
    if look.get("curves"):
        im = filters.apply(im, look["curves"])
    ax, ay = l.get("align", [0.5, 0.5])
    ax = ALIGN.get(up.get("h"), ax) if up.get("h") not in (None, "", "Center") else ax
    ay = ALIGN.get(up.get("v"), ay) if up.get("v") not in (None, "", "Middle") else ay
    px, py = x + round((w - im.width) * ax), y + round((h - im.height) * ay)
    im, dx, dy = _shadowed(im, filters.shadow(look.get("shadows", [])) or [])
    layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
    layer.alpha_composite(im, dest=(max(0, px + dx), max(0, py + dy)),
                          source=(max(0, -(px + dx)), max(0, -(py + dy))))
    if l.get("clip", True) or l.get("mask"):
        m = Image.new("L", card.size, 0)
        if l.get("mask") and (folder(stem) / l["mask"]).is_file():
            with Image.open(folder(stem) / l["mask"]) as mk:
                mk = mk.convert("RGBA").getchannel("A").resize((w, h), Image.LANCZOS)
            m.paste(mk, (x, y))
        else:
            ImageDraw.Draw(m).rectangle((x, y, x + w - 1, y + h - 1), fill=255)
        a = np.asarray(layer.getchannel("A"), np.float32) * (np.asarray(m, np.float32) / 255)
        layer.putalpha(Image.fromarray(a.round().astype(np.uint8), "L"))
    card.alpha_composite(_with_opacity(layer, float(l.get("opacity", 1))))


def find_font(name: str) -> tuple[str | None, str]:
    """(file, style) of an installed font: "Impact", "Arial Bold"; a variable font's named style too ("Bahnschrift
    SemiBold" = bahnschrift.ttf, style SemiBold)."""
    from Template_Generator import piltext
    if not name:
        return None, ""
    f = piltext.font_file(name)
    if f:
        return f, ""
    words = name.split()
    for i in range(len(words) - 1, 0, -1):
        f = piltext.font_file(" ".join(words[:i]))
        if f:
            style = " ".join(words[i:])
            try:
                names = [n.decode() if isinstance(n, bytes) else n
                         for n in ImageFont.truetype(f, 20).get_variation_names()]
            except (OSError, ValueError):
                names = []
            got = next((n for n in names if n.replace(" ", "").lower() == style.replace(" ", "").lower()), None)
            if got:
                return f, got
    return None, ""


def font_path(stem: str, l: dict) -> tuple[str | None, str]:
    """(file, variable style) of a text layer's font; Bahnschrift (or a usual one) when it isn't installed."""
    if l.get("font_file") and (folder(stem) / l["font_file"]).is_file():
        return str(folder(stem) / l["font_file"]), ""
    for name in (l.get("font"), "Bahnschrift Bold", "Bahnschrift", "Segoe UI Bold", "Arial Bold",
                 "DejaVu Sans Bold"):
        f, style = find_font(name) if name else (None, "")
        if f:
            return f, style
    return None, ""


def _load_font(fp, style: str, size: int):
    if not fp:
        return ImageFont.load_default(size)
    font = ImageFont.truetype(fp, size)
    if style:
        try:
            font.set_variation_by_name(style)
        except (OSError, ValueError):
            pass
    return font


def _wrap(text: str, font, width: int) -> list[str]:
    out = []
    for para in text.split("\n"):
        words, line = para.split(" "), ""
        for wd in words:
            test = f"{line} {wd}".strip()
            if not line or font.getlength(test) <= width:
                line = test
            else:
                out.append(line)
                line = wd
        out.append(line)
    return out


def layout_text(stem: str, l: dict, text: str):
    """(font, lines, line height) of a text layer: the largest size up to l["size"] that fits its box."""
    x, y, w, h = l["box"]
    fp, style = font_path(stem, l)
    most = max(1, int(l.get("lines", 1)))
    pad = int((l.get("stroke") or {}).get("width", 0))
    size = int(l.get("size", 48))
    while True:
        font = _load_font(fp, style, size)
        lines = _wrap(text, font, w - 2 * pad) if most > 1 else [text.replace("\n", " ")]
        asc, desc = font.getmetrics()
        lh = round((asc + desc) * float(l.get("line_height", 1.0)))
        wide = max((font.getlength(s) for s in lines), default=0) + 2 * pad
        if (len(lines) <= most and wide <= w and lh * len(lines) <= h) or size <= 6:
            return font, lines[:most], lh
        size = max(6, int(size * 0.94))


def _draw_text(card: Image.Image, stem: str, t: dict, l: dict, cfg: dict):
    text = text_value(t, cfg, l["id"])
    if l.get("upper"):
        text = text.upper()
    if not text.strip():
        return
    x, y, w, h = [round(v) for v in l["box"]]
    font, lines, lh = layout_text(stem, l, text)
    st = l.get("stroke") or {}
    sw = int(st.get("width", 0))
    layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    total = lh * len(lines)
    va = l.get("valign", "middle")
    ty = y + (0 if va == "top" else h - total if va == "bottom" else (h - total) / 2)
    ha = l.get("align", "center")
    for s in lines:
        lw = font.getlength(s)
        tx = x + sw + (0 if ha == "left" else w - 2 * sw - lw if ha == "right" else (w - 2 * sw - lw) / 2)
        d.text((tx, ty), s, font=font, fill=_rgba(l.get("color", "#ffffff")),
               stroke_width=sw, stroke_fill=_rgba(st.get("color", "#000000")) if sw else None)
        ty += lh
    if l.get("shadow"):
        bbox = layer.getbbox()
        if bbox:
            piece = layer.crop(bbox)
            from Template_Generator import filters
            piece, dx, dy = _shadowed(piece, filters.shadow(l["shadow"]) if isinstance(l["shadow"], (str, list))
                                      else [l["shadow"]])
            layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
            px, py = bbox[0] + dx, bbox[1] + dy
            layer.alpha_composite(piece, dest=(max(0, px), max(0, py)), source=(max(0, -px), max(0, -py)))
    card.alpha_composite(_with_opacity(layer, float(l.get("opacity", 1))))


def _draw_image(card: Image.Image, stem: str, l: dict):
    f = folder(stem) / l.get("file", "")
    if not f.is_file():
        return
    x, y, w, h = [round(v) for v in l.get("box", [0, 0, *card.size])]
    with Image.open(f) as src:
        im = _fit(src.convert("RGBA"), w, h, l.get("fit", "cover"))
    px, py = x + (w - im.width) // 2, y + (h - im.height) // 2
    piece = Image.new("RGBA", card.size, (0, 0, 0, 0))
    piece.alpha_composite(im, dest=(max(0, px), max(0, py)), source=(max(0, -px), max(0, -py)))
    if l.get("fit", "cover") == "cover":            # cut to its box
        m = Image.new("L", card.size, 0)
        ImageDraw.Draw(m).rectangle((x, y, x + w - 1, y + h - 1), fill=255)
        a = np.minimum(np.asarray(piece.getchannel("A")), np.asarray(m))
        piece.putalpha(Image.fromarray(a, "L"))
    card.alpha_composite(_with_opacity(piece, float(l.get("opacity", 1))))


def compose(stem: str, cfg: dict) -> Image.Image:
    t = load(stem)
    w, h = t.get("size", [1920, 1080])
    card = Image.new("RGBA", (int(w), int(h)), _rgba(t.get("background", "#000000"), 1.0))
    for l in t.get("layers", []):
        if l.get("hidden"):
            continue
        kind = l.get("type")
        if kind == "image":
            _draw_image(card, stem, l)
        elif kind == "slot":
            _draw_slot(card, stem, t, l, cfg)
        elif kind == "text":
            _draw_text(card, stem, t, l, cfg)
    return card


def render(stem: str, cfg: dict, out: str, size=None) -> dict:
    """The card written to out (.png / .jpg); size (w, h): scaled to it."""
    try:
        card = compose(stem, cfg)
        if size and tuple(size[:2]) != card.size:
            card = card.resize((int(size[0]), int(size[1])), Image.LANCZOS)
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        if out.lower().endswith((".jpg", ".jpeg")):
            card.convert("RGB").save(out, quality=95)
        else:
            card.save(out)
        return {"ok": True, "output": out}
    except Exception as e:
        import traceback
        return {"ok": False, "error": f"{e}\n{traceback.format_exc()}"}
