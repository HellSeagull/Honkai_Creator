"""Template kits: each GIMP template exported once, so cards render with Pillow (pilrender.py), without GIMP.

    .venv\\Scripts\\python -m Template_Generator.kit              export every template whose kit is missing or older
    .venv\\Scripts\\python -m Template_Generator.kit Anomaly      only templates whose name contains it (always)

A kit is Template_Generator/kits/<stem>/:
  kit.json     the layer tree: name, visible, mode, opacity, blend/composite space, offsets, group or not, text settings
               (font, size, colour, markup, box...), filter settings (drop shadows...), and the .xcf's time stamp
  px/<n>.png   each layer as GIMP draws it (its filters merged in, NOT its mask), cut to what it holds
  mask/<n>.png its mask (grey, the layer's own box), if it has one
  raw/<n>.png  for a layer whose filters only change colours: its pixels without them, and
  lut/<n>.png  the colour table of those filters (so a hue shift can go before them, as in GIMP)
  mirror/<n>.png  for a layer whose drop shadows are thrown sideways: the same with them thrown the other way
               (mirrored, it is what GIMP draws for a mirrored layer)
  glyph/<n>.png  for a text layer: its letters alone (no filters), to place re-drawn text and to mask with it
The .xcf is only read, never saved. A kit is a cache (rebuilt from the .xcf any time, replaced when the .xcf changes);
kits hold the templates' art, so they stay out of git (.gitignore).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KITS = HERE / "kits"
STEMS = ["Template_Abyss_HD", "Template_MA_HD", "Template_Thumbnail", "Template_Thumbnail_MA",
         "Template_HSR_Starward", "HSR_Anomaly"]
VERSION = 5
MIN_VERSION = 4        # kits from this version on still render right (5 added the mirror pictures)


def kit_dir(stem: str) -> Path:
    return KITS / stem


def xcf_of(stem: str) -> Path:
    """The template the renders use (template_engine.template_path: the GIMP source folder, else the copy here)."""
    sys.path.insert(0, str(HERE))
    import template_engine as eng
    return Path(eng.template_path(stem))


def kit_fresh(stem: str) -> bool:
    """The kit exists and was made from the .xcf as it is now."""
    try:
        meta = json.loads((kit_dir(stem) / "kit.json").read_text(encoding="utf-8"))
        return (meta.get("version", 0) >= MIN_VERSION
                and abs(meta.get("xcf_mtime", 0) - xcf_of(stem).stat().st_mtime) < 1)
    except (OSError, ValueError):
        return False


def export(stem: str, progress=lambda m: None) -> dict:
    """Export the kit of one template in GIMP (~1-3 min). {"ok", "error", "layers"}."""
    sys.path.insert(0, str(HERE))
    import template_engine as eng
    gimp = eng.find_gimp()
    if not gimp:
        return {"ok": False, "error": "gimp-console-3.exe not found (is GIMP 3 installed?)"}
    xcf = xcf_of(stem)
    if not xcf.exists():
        return {"ok": False, "error": f"{xcf.name} not found"}
    out = kit_dir(stem)
    tmp = out.with_name(stem + ".new")
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp)
    (tmp / "px").mkdir(parents=True)
    (tmp / "mask").mkdir()
    from PIL import Image
    Image.fromarray(lut_input(), "RGBA").save(tmp / "lut_in.png")
    job = {"xcf": str(xcf), "out": str(tmp), "result": str(HERE / ".kit_result.json")}
    job_file = HERE / ".kit_job.json"
    job_file.write_text(json.dumps(job), encoding="utf-8")
    Path(job["result"]).unlink(missing_ok=True)
    progress(f"{stem}: exporting the layers in GIMP…")
    cmd = (f"import sys; sys.path.insert(0, {str(HERE.parent)!r}); "
           f"from Template_Generator import kit; kit.gimp_main({str(job_file)!r})")
    proc = subprocess.run([gimp, "-i", "--quit", "--batch-interpreter", "python-fu-eval", "-b", cmd],
                          capture_output=True, text=True, errors="replace", timeout=3600,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        res = json.loads(Path(job["result"]).read_text(encoding="utf-8"))
    except OSError:
        res = {"ok": False, "error": "GIMP gave no result.\n" + proc.stderr[-2000:]}
    if not res.get("ok"):
        return res
    meta = json.loads((tmp / "kit.json").read_text(encoding="utf-8"))
    meta.update(version=VERSION, xcf_mtime=xcf.stat().st_mtime, stem=stem)
    progress(f"{stem}: checking the colour tables…")
    check_luts(tmp, meta)
    (tmp / "kit.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    if out.exists():   # the old kit: a cache made from the .xcf (rebuilt any time), so simply replaced
        import shutil
        shutil.rmtree(out)
    tmp.rename(out)
    return {"ok": True, "layers": res.get("layers")}


def check_luts(folder: Path, meta: dict) -> list:
    """Keep a layer's colour table only if raw + table gives GIMP's own picture of it. A filter made while a
    selection was active works on part of the layer only: then no single table can stand for the filters, and
    that layer's hue shift goes on its finished picture instead. Returns the names of the layers dropped."""
    import numpy as np
    from PIL import Image
    from .pilrender import apply_lut
    dropped = []

    def load(sub, n):
        return np.asarray(Image.open(folder / sub / f"{n}.png").convert("RGBA"), np.float32) / 255

    def walk(recs):
        for r in recs:
            walk(r.get("children", []))
            if not r.get("raw"):
                continue
            ok = False
            try:
                if r["raw"] == r["px"]:
                    raw, px = load("raw", r["id"]), load("px", r["id"])
                    got = apply_lut(raw, load("lut", r["id"]), LUT_N)
                    seen = px[..., 3] > 0.5
                    err = np.abs(got[..., :3] - px[..., :3]).max(-1)[seen] * 255
                    ok = not seen.any() or float(np.percentile(err, 95)) <= 6
            except Exception:
                ok = False
            if not ok:
                r["lut_bad"] = True
                del r["raw"]
                dropped.append(r["name"])
    walk(meta["layers"])
    meta["lut_dropped"] = dropped
    return dropped


# ------------------------------------------------------------------------------------------- GIMP side
def gimp_main(job_file):
    import traceback
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    try:
        res = {"ok": True, "layers": _gimp_kit(job["xcf"], Path(job["out"]))}
    except Exception:
        res = {"ok": False, "error": traceback.format_exc()}
    Path(job["result"]).write_text(json.dumps(res), encoding="utf-8")


def _jsonable(v):
    from gi.repository import Gegl
    if isinstance(v, (bool, int, float, str)) or v is None:
        return v
    if isinstance(v, Gegl.Color):
        return list(v.get_rgba())
    if hasattr(v, "value_nick"):
        return v.value_nick
    return None


def _filters(layer):
    out = []
    for f in layer.get_filters() or []:
        rec = {"op": f.get_operation_name(), "on": f.get_visible(), "opacity": f.get_opacity(),
               "mode": f.get_blend_mode().value_nick}
        try:
            c = f.get_config()
            rec["props"] = {p.name: _jsonable(c.get_property(p.name)) for p in c.list_properties()}
        except Exception:
            pass
        out.append(rec)
    return out


def _png(img, path):
    """Save as PNG, fast (compression 1: the kit is a cache, size matters less than time)."""
    from gi.repository import Gimp, Gio
    try:
        proc = Gimp.get_pdb().lookup_procedure("file-png-export")
        cfg = proc.create_config()
        cfg.set_property("image", img)
        cfg.set_property("file", Gio.File.new_for_path(str(path)))
        cfg.set_property("compression", 1)
        r = proc.run(cfg)
        if r.index(0) == Gimp.PDBStatusType.SUCCESS:
            return
    except Exception:
        pass
    Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img, Gio.File.new_for_path(str(path)), None)


def _offset_shadows(layer):
    return [f for f in (layer.get_filters() or []) if f.get_operation_name() == "gegl:dropshadow"
            and abs(f.get_config().get_property("x")) > 0.01]


def _export_px_mirror(img, src, path):
    """For a layer with drop shadows thrown sideways: its picture with those shadows thrown the other way. Mirrored
    (a place in the other side's block), it is what GIMP draws: GIMP mirrors the pixels, then draws the shadows."""
    from gi.repository import Gimp
    new = Gimp.Image.new(img.get_width(), img.get_height(), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        ok, x, y = src.get_offsets()
        c.set_offsets(x, y)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        for f in _offset_shadows(c):
            cfg = f.get_config()
            cfg.set_property("x", -cfg.get_property("x"))
            f.update()
        flat = new.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
        if not flat.has_alpha():
            flat.add_alpha()
        new.select_item(Gimp.ChannelOps.REPLACE, flat)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:
            return None
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        _png(new, path)
        return [x1, y1, x2 - x1, y2 - y1]
    finally:
        new.delete()


def _export_px(img, src, path):
    """The layer as GIMP draws it alone (filters in, mask out, normal mode, full opacity), cut to its pixels.
    Returns [x, y, w, h] on the canvas, or None (empty)."""
    from gi.repository import Gimp
    new = Gimp.Image.new(img.get_width(), img.get_height(), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        ok, x, y = src.get_offsets()
        c.set_offsets(x, y)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        flat = new.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)   # filters drawn as in the template
        if not flat.has_alpha():
            flat.add_alpha()
        new.select_item(Gimp.ChannelOps.REPLACE, flat)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:
            return None
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        _png(new, path)
        return [x1, y1, x2 - x1, y2 - y1]
    finally:
        new.delete()


# Filters that only change colours, pixel by pixel: a chain of them is a colour table (a "LUT")
POINTWISE = {"gimp:hue-saturation", "gimp:curves", "gimp:levels", "gimp:brightness-contrast", "gimp:color-balance",
             "gimp:colorize", "gimp:desaturate", "gimp:threshold", "gimp:posterize", "gegl:saturation",
             "gegl:color-temperature", "gegl:color-exchange", "gegl:color-to-alpha", "gegl:invert-gamma",
             "gegl:invert-linear", "gegl:mono-mixer", "gegl:channel-mixer", "gegl:hue-chroma", "gegl:exposure",
             "gegl:color-overlay", "gegl:sepia", "gegl:rgb-clip", "gegl:value-invert"}
LUT_N = 129                        # 129 x 129 x 129 colours, in a 16641 x 129 picture (r across in blocks of g, b down)


def lut_input():
    """The picture of every LUT colour: x = g * N + r, y = b (perceptual RGB 0..255)."""
    import numpy as np
    v = np.round(np.linspace(0, 255, LUT_N)).astype(np.uint8)
    r = np.tile(v, LUT_N)[None, :].repeat(LUT_N, 0)
    g = np.repeat(v, LUT_N)[None, :].repeat(LUT_N, 0)
    b = v[:, None].repeat(LUT_N * LUT_N, 1)
    return np.dstack([r, g, b, np.full_like(r, 255)])


def _colour_only(layer):
    fs = [f for f in (layer.get_filters() or []) if f.get_visible()]
    return bool(fs) and all(f.get_operation_name() in POINTWISE for f in fs)


def _export_raw_and_lut(img, src, raw_path, lut_path, lut_in):
    """For a layer whose filters only change colours: its pixels without them (raw/<n>.png) and the colour table of
    its filter chain (lut/<n>.png: lut_in run through the same filters, by GIMP itself)."""
    from gi.repository import Gimp, Gio
    # raw pixels: a copy with its filters taken off
    new = Gimp.Image.new(img.get_width(), img.get_height(), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        ok, x, y = src.get_offsets()
        c.set_offsets(x, y)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        for f in list(c.get_filters() or []):
            f.delete()
        if not c.has_alpha():
            c.add_alpha()
        c.resize_to_image_size()
        new.select_item(Gimp.ChannelOps.REPLACE, c)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:
            return None
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        _png(new, raw_path)
        raw_box = [x1, y1, x2 - x1, y2 - y1]
    finally:
        new.delete()
    # the colour table: the LUT picture pasted into a copy of the layer (its filters stay on), then drawn
    w, h = LUT_N * LUT_N, LUT_N
    new = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        if not c.has_alpha():
            c.add_alpha()
        c.resize(w, h, 0, 0)
        c.set_offsets(0, 0)
        lut = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, new, Gio.File.new_for_path(lut_in))
        new.insert_layer(lut, None, 1)
        Gimp.edit_copy([lut])
        fl = Gimp.edit_paste(c, False)[0]
        fl.set_offsets(0, 0)
        Gimp.floating_sel_anchor(fl)
        new.remove_layer(lut)
        flat = new.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
        if not flat.has_alpha():
            flat.add_alpha()
        flat.resize_to_image_size()
        _png(new, lut_path)
    finally:
        new.delete()
    return raw_box


def _export_glyph(img, src, path):
    from gi.repository import Gimp
    new = Gimp.Image.new(img.get_width(), img.get_height(), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        ok, x, y = src.get_offsets()
        c.set_offsets(x, y)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        for f in list(c.get_filters() or []):
            f.delete()
        flat = new.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
        if not flat.has_alpha():
            flat.add_alpha()
        new.select_item(Gimp.ChannelOps.REPLACE, flat)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:
            return None
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        _png(new, path)
        return [x1, y1, x2 - x1, y2 - y1]
    finally:
        new.delete()


def _export_mask(src, path):
    from gi.repository import Gimp
    m = src.get_mask()
    new = Gimp.Image.new(src.get_width(), src.get_height(), Gimp.ImageBaseType.GRAY)
    try:
        c = Gimp.Layer.new_from_drawable(m, new)
        new.insert_layer(c, None, 0)
        c.set_offsets(0, 0)
        _png(new, path)
    finally:
        new.delete()


def _gimp_kit(xcf, out: Path) -> int:
    from gi.repository import Gimp, Gio
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
    count = [0]
    for sub in ("raw", "lut", "glyph", "mirror"):
        (out / sub).mkdir(exist_ok=True)

    def rec_of(l):
        n = count[0]
        count[0] += 1
        ok, x, y = l.get_offsets()
        r = {"id": n, "name": l.get_name(), "visible": l.get_visible(), "mode": l.get_mode().value_nick,
             "opacity": l.get_opacity(), "blend_space": l.get_blend_space().value_nick,
             "composite_space": l.get_composite_space().value_nick,
             "composite_mode": l.get_composite_mode().value_nick,
             "box": [x, y, l.get_width(), l.get_height()], "filters": _filters(l)}
        if l.get_mask() is not None:
            _export_mask(l, out / "mask" / f"{n}.png")
            r["mask"] = True
        if l.is_group():
            r["group"] = True
            r["children"] = [rec_of(c) for c in l.get_children()]
            return r
        if l.is_text_layer():
            size, unit = l.get_font_size()
            r["text"] = {"text": l.get_text(), "markup": l.get_markup(),
                         "font": l.get_font().get_name() if l.get_font() else None,
                         "size": size, "unit": unit.get_name() if hasattr(unit, "get_name") else str(unit),
                         "color": list(l.get_color().get_rgba()), "justify": l.get_justification().value_nick,
                         "letter_spacing": l.get_letter_spacing(), "line_spacing": l.get_line_spacing(),
                         "indent": l.get_indent(), "antialias": l.get_antialias()}
        r["px"] = _export_px(img, l, out / "px" / f"{n}.png")
        if r["px"] and not l.is_text_layer() and _offset_shadows(l):
            r["px_mirror"] = _export_px_mirror(img, l, out / "mirror" / f"{n}.png")
        if l.is_text_layer():        # the letters alone (no filters): the text's own shape, to measure and to mask
            r["glyph"] = _export_glyph(img, l, out / "glyph" / f"{n}.png")
        if r["px"] and not l.is_text_layer() and _colour_only(l):
            try:
                r["raw"] = _export_raw_and_lut(img, l, out / "raw" / f"{n}.png", out / "lut" / f"{n}.png",
                                               str(out / "lut_in.png"))
            except Exception as e:
                r["lut_error"] = str(e)[:300]
        return r

    try:
        res = img.get_resolution()
        meta = {"width": img.get_width(), "height": img.get_height(), "resolution": [res[1], res[2]],
                "precision": img.get_precision().value_nick,
                "layers": [rec_of(l) for l in img.get_layers()]}
        # GIMP writes fonts in text markup as aliases (font="gimpfont296"): their real names
        meta["fonts"] = {}
        for f in Gimp.fonts_get_list(""):
            try:
                alias = f.get_pango_font_description().to_string().split(" ")[0]
            except Exception:
                continue
            if alias.startswith("gimpfont"):
                meta["fonts"][alias] = f.get_name()
    finally:
        img.delete()
    (out / "kit.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return count[0]


if __name__ == "__main__":
    import time
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    for stem in STEMS:
        if args and not any(a.lower() in stem.lower() for a in args):
            continue
        if not args and kit_fresh(stem):
            print(f"{stem}: up to date")
            continue
        t = time.time()
        r = export(stem, print)
        print(f"{stem}: {'%d layers' % r['layers'] if r.get('ok') else 'FAILED ' + r.get('error', '')} "
              f"({time.time() - t:.0f} s)", flush=True)
