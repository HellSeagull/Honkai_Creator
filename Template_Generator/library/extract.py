"""Copy the pictures inside the GIMP templates into the per-game picture library (once).

    .venv\\Scripts\\python -m Template_Generator.library.extract            all templates of extract.json
    .venv\\Scripts\\python -m Template_Generator.library.extract MA_HD      only templates whose name contains it
    ... --index-only                                                        rebuild library.json from the PNGs
    ... --full                                                              the groups marked "full" again, uncut

--full: each picture already in the library whose group is marked "full" in extract.json is exported again into
<style>/_full/, whole: not cut to the canvas, no mask (the picture as the layer holds it, its filters applied). The
automatic placement (autoplace.py) uses it when it is there, so a boss cut for one block can fill another.

What to take from each template is data (extract.json next to this file): the template, its game, and per layer
group the kind of picture it holds (character, boss, weapon...) and the style (how it looks in that template:
card portrait, Memorial tile, thumbnail art...). The .xcf files are only read, never saved.

Pictures go to Template_Generator/games/<GAME>/pictures/<kind>/<style>/<layer name>.png, as they look in the
template (layer filters applied, mask applied unless the group's "mask" is false), cropped to what they hold.
Then library.json is written: layers whose names differ only by " #2", " copy", "SSS", a side suffix...
become one entry, with all their pictures. Entries already in library.json keep the names, types and defaults
you set; only new pictures are added. A report (extract_report.txt) lists the groups that weren't found.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TG = HERE.parent
GAMES = TG / "games"
SPEC = HERE / "extract.json"


# ------------------------------------------------------------------ names -> entries
def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "-", name).strip(" .") or "layer"


def key_of(layer: str, aliases: dict) -> str:
    """The entry a layer name belongs to: 'HoTi #2', 'SSS Kalpas', 'Aha_R', 'Elf Kiana T', 'LV 2' -> one key."""
    n = re.sub(r"\.(png|jpg)$", "", layer.strip(), flags=re.I)
    n = re.sub(r"^(copie de|copy of)\s+", "", n, flags=re.I)
    n = re.sub(r"\s+(copy|copie)$", "", n, flags=re.I)
    n = re.sub(r"\s*#\d+$", "", n)
    n = re.sub(r"[_ ](SSS?|SS)$|^SSS?[_ ]", "", n)
    n = re.sub(r"_[LMR]$", "", n)                       # HSR side suffix
    n = re.sub(r"\s[TMB]$", "", n)                      # Memorial row suffix
    n = re.sub(r"(?<![\d\s])\s*\d$", "", n)             # 'LV 2', 'HoFin3', 'SIM1' (not 'SW999')
    n = n.replace("_", " ").strip()
    k = re.sub(r"[^a-z0-9]+", "", n.lower())
    return aliases.get(k, k), n


def build_index(game: str, spec: dict):
    """Write games/<game>/library.json from the PNGs on disk, keeping what's already there."""
    gdir = GAMES / game
    lib_path = gdir / "library.json"
    old = json.loads(lib_path.read_text(encoding="utf-8")) if lib_path.exists() else {}
    aliases = {k.lower(): v for k, v in spec.get("aliases", {}).get(game, {}).items()}
    names = spec.get("names", {}).get(game, {})
    kinds = {}
    for k, v in spec["kinds"].items():                   # per game: the kinds' links ("defaults") of this game
        v = dict(v)
        if isinstance(v.get("defaults"), dict):
            v["defaults"] = v["defaults"].get(game, [])
        if not v.get("defaults"):
            v.pop("defaults", None)
        kinds[k] = v
    kinds.update(old.get("kinds", {}))
    items = {(it["kind"], it["id"]): it for it in old.get("items", [])}
    known = {p for it in items.values() for ps in it.get("pictures", {}).values() for p in ps}
    added = 0
    for kind_dir in sorted((gdir / "pictures").glob("*")):
        kind = kind_dir.name
        for style_dir in sorted(p for p in kind_dir.iterdir() if p.is_dir()):
            for png in sorted(style_dir.glob("*.png")):
                rel = png.relative_to(gdir / "pictures").as_posix()
                if rel in known:
                    continue
                key, label = key_of(png.stem, aliases)
                it = items.get((kind, key))
                if it is None:
                    info = names.get(kind, {}).get(key, {})
                    it = items[(kind, key)] = {"id": key, "kind": kind, "name": info.get("name", label),
                                               "short": label, "pictures": {}}
                    for k in ("type", "weapon", "stigmata", "tags"):
                        if info.get(k):
                            it[k] = info[k]
                it["pictures"].setdefault(style_dir.name, []).append(rel)
                known.add(rel)
                added += 1
    out = {"_help": "One entry per character / boss / weapon... 'pictures': one list per style (first = "
                    "default). Edit names, types and defaults in the app's Library page or here.",
           "types": old.get("types") or spec.get("types", {}).get(game, []),
           "kinds": kinds,
           "items": sorted(items.values(), key=lambda it: (list(kinds).index(it["kind"]) if it["kind"] in kinds
                                                         else 99, it["name"].lower()))}
    lib_path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return added, len(out["items"])


def names_from_descriptions(spec: dict) -> dict:
    """Full names and YouTube tags from the Template Generator's descriptions.json."""
    p = TG / "descriptions.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for game in ("HI3", "HSR"):
        aliases = {k.lower(): v for k, v in spec.get("aliases", {}).get(game, {}).items()}
        g = out.setdefault(game, {})
        for section, kind in (("Characters", "character"), ("Bosses", "boss")):
            for short, info in (d.get(game, {}).get(section) or {}).items():
                key, _ = key_of(short, aliases)
                e = g.setdefault(kind, {}).setdefault(key, {})
                full = info.get("name") or info.get("label")
                if full and full != short:
                    e.setdefault("name", full)
                if info.get("tags"):
                    e.setdefault("tags", info["tags"])
    return out


# ------------------------------------------------------------------ host side
def template_file(stem: str) -> str | None:
    sys.path.insert(0, str(TG))
    import template_engine as eng
    p = eng.template_path(stem)
    return p if p and os.path.isfile(p) else None


def run(only: str = "", index_only: bool = False, full: bool = False):
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    for game, d in names_from_descriptions(spec).items():
        g = spec.setdefault("names", {}).setdefault(game, {})
        for kind, entries in d.items():
            for k, v in entries.items():
                g.setdefault(kind, {}).setdefault(k, v)
    report = []
    if not index_only:
        sys.path.insert(0, str(TG))
        import template_engine as eng
        gimp = eng.find_gimp()
        if not gimp:
            sys.exit("gimp-console-3.exe not found (is GIMP 3 installed?)")
        for t in spec["templates"]:
            if only and only.lower() not in t["template"].lower():
                continue
            xcf = template_file(t["template"])
            if not xcf:
                report.append(f"{t['template']}: template not found, skipped")
                continue
            jobs = [{"group": g["group"], "mask": g.get("mask", True), "skip": g.get("skip", []),
                     "out": str(GAMES / t["game"] / "pictures" / g["kind"] / g["style"]), "full": full}
                    for g in t["groups"] if not full or g.get("full")]
            if not jobs:
                continue
            job = {"xcf": xcf, "jobs": jobs, "result": str(HERE / ".extract_result.json")}
            job_file = HERE / ".extract_job.json"
            job_file.write_text(json.dumps(job), encoding="utf-8")
            Path(job["result"]).unlink(missing_ok=True)
            print(f"{t['template']}: exporting in GIMP...", flush=True)
            cmd = (f"import sys; sys.path.insert(0, {str(TG.parent)!r}); "
                   f"from Template_Generator.library import extract; extract.gimp_main({str(job_file)!r})")
            proc = subprocess.run([gimp, "-i", "--quit", "--batch-interpreter", "python-fu-eval", "-b", cmd],
                                  capture_output=True, text=True, errors="replace", timeout=3600,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                res = json.loads(Path(job["result"]).read_text(encoding="utf-8"))
            except OSError:
                res = {"ok": False, "error": "GIMP gave no result.\n" + proc.stderr[-2000:]}
            if not res.get("ok"):
                report.append(f"{t['template']}: FAILED\n{res.get('error')}")
                print(report[-1], flush=True)
                continue
            for g, n in res["counts"].items():
                line = f"{t['template']}: {g}: {n} pictures" if n is not None else f"{t['template']}: {g}: group not found"
                report.append(line)
                print("  " + line, flush=True)
        job_file = HERE / ".extract_job.json"
        job_file.unlink(missing_ok=True)
        Path(HERE / ".extract_result.json").unlink(missing_ok=True)
    for game in sorted({t["game"] for t in spec["templates"]}) if not full else ():
        if (GAMES / game / "pictures").exists():
            added, total = build_index(game, spec)
            report.append(f"{game}: library.json: {added} new pictures, {total} entries")
            print(report[-1])
    (HERE / "extract_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ inside GIMP
def gimp_main(job_file):
    import traceback
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    try:
        res = {"ok": True, "counts": _gimp_export(job)}
    except Exception:
        res = {"ok": False, "error": traceback.format_exc()}
    Path(job["result"]).write_text(json.dumps(res), encoding="utf-8")


def _gimp_export(job):
    from gi.repository import Gimp, Gio
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(job["xcf"]))
    counts = {}
    try:
        def find_group(items, name):
            for it in items:
                if it.is_group():
                    if it.get_name() == name:
                        return it
                    got = find_group(it.get_children(), name)
                    if got:
                        return got
            return None

        def leaves(group):
            for it in group.get_children():
                if it.is_group():
                    yield from leaves(it)
                elif not it.is_text_layer():
                    yield it

        for j in job["jobs"]:
            group = find_group(img.get_layers(), j["group"])
            if group is None:
                counts[j["group"]] = None
                continue
            os.makedirs(j["out"], exist_ok=True)
            n = 0
            written = set()
            for layer in leaves(group):
                if layer.get_name() in j["skip"]:
                    continue
                dst = os.path.join(j["out"], safe(re.sub(r"\.(png|jpg)$", "", layer.get_name(), flags=re.I)) + ".png")
                if j.get("full"):                             # whole, next to the library's picture of it
                    if not os.path.exists(dst):
                        continue
                    dst = os.path.join(j["out"], "_full", os.path.basename(dst))
                    if dst in written or os.path.exists(dst):
                        continue
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    written.add(dst)
                    if _export_whole(img, layer, dst):
                        n += 1
                    continue
                while dst in written:                         # two layers with one name: "MPS", "MPS (2)"
                    stem = os.path.splitext(dst)[0]
                    m = re.match(r"^(.*) \((\d+)\)$", stem)
                    dst = (f"{m.group(1)} ({int(m.group(2)) + 1})" if m else f"{stem} (2)") + ".png"
                written.add(dst)
                if os.path.exists(dst):                       # already extracted: keep it (and any edit to it)
                    n += 1
                    continue
                if _export_layer(img, layer, dst, j["mask"]):
                    n += 1
            counts[j["group"]] = n
    finally:
        img.delete()
    return counts


def _export_whole(img, src, dst):
    """The layer as it holds it (filters applied, no mask), not cut to the canvas, cropped to what it shows."""
    from gi.repository import Gimp, Gio
    new = Gimp.Image.new(max(1, src.get_width()), max(1, src.get_height()), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        c.set_offsets(0, 0)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        try:
            c.merge_filters()
        except Exception:
            pass
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.DISCARD)
        if not c.has_alpha():
            c.add_alpha()
        new.resize_to_layers()
        new.select_item(Gimp.ChannelOps.REPLACE, c)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:
            return False
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, new, Gio.File.new_for_path(dst), None)
        return True
    finally:
        new.delete()


def _export_layer(img, src, dst, use_mask):
    from gi.repository import Gimp, Gio
    new = Gimp.Image.new(img.get_width(), img.get_height(), Gimp.ImageBaseType.RGB)
    try:
        c = Gimp.Layer.new_from_drawable(src, new)
        new.insert_layer(c, None, 0)
        ok, x, y = src.get_offsets()
        c.set_offsets(x, y)
        c.set_visible(True)
        c.set_mode(Gimp.LayerMode.NORMAL)
        c.set_opacity(100.0)
        try:
            c.merge_filters()
        except Exception:
            pass
        if c.get_mask() is not None:
            c.remove_mask(Gimp.MaskApplyMode.APPLY if use_mask else Gimp.MaskApplyMode.DISCARD)
        if not c.has_alpha():
            c.add_alpha()
        c.resize_to_image_size()
        new.select_item(Gimp.ChannelOps.REPLACE, c)
        sel = Gimp.Selection.bounds(new)
        Gimp.Selection.none(new)
        if not sel[1]:                                         # empty layer
            return False
        x1, y1, x2, y2 = sel[2], sel[3], sel[4], sel[5]
        new.crop(x2 - x1, y2 - y1, x1, y1)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, new, Gio.File.new_for_path(dst), None)
        return True
    finally:
        new.delete()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    run(args[0] if args else "", index_only="--index-only" in sys.argv, full="--full" in sys.argv)
