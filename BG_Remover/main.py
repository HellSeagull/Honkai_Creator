"""Background Remover 4K (a mode of Honkai Creator; its Python environment is Honkai Creator's .venv).

  python main.py [PICTURES or FOLDERS…]          open Honkai Creator in BG Remover mode (with these pictures)
  python main.py --cli PICTURES… [options]       make the cut-outs without the window
      --mode ai|alt|fast|color   --target orig|1080p|2k|4k   --frame fit|full   --no-crop
      --tolerance N --softness N --shrink N --feather N   --upscaler NAME   -o FOLDER
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # Honkai Creator: creator, videomaker


def cli(argv):
    from bgremover import engine as E, upscale as up
    ap = argparse.ArgumentParser(description="Cut characters out of their background and upscale them.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--mode", choices=[*E.AI_MODELS, "color"], default="ai")
    ap.add_argument("--target", choices=list(E.TARGETS), default="4k")
    ap.add_argument("--frame", choices=["fit", "full"], default="fit")
    ap.add_argument("--no-crop", action="store_true")
    ap.add_argument("--tolerance", type=int, default=24)
    ap.add_argument("--softness", type=int, default=12)
    ap.add_argument("--shrink", type=int, default=0)
    ap.add_argument("--feather", type=int, default=0)
    ap.add_argument("--upscaler", default="", help="model name, e.g. digital-art-4x, ultrasharp-4x, lanczos")
    ap.add_argument("-o", "--out", default="")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    models = up.find_models()
    print("Upscalers:", ", ".join(m.key for m in models))
    s = E.Settings(mode=a.mode, target=a.target, frame=a.frame, crop=not a.no_crop, tolerance=a.tolerance,
                   softness=a.softness, shrink=a.shrink, feather=a.feather, upscaler=a.upscaler or models[0].key,
                   out_dir=a.out)
    masker = E.Masker()
    files = []
    for f in map(Path, a.files):
        files += sorted(x for x in f.iterdir() if x.suffix.lower() in E.IMAGE_EXT) if f.is_dir() else [f]
    for f in files:
        r = E.process(str(f), s, masker, models, say=lambda m: print(f"\r  {f.name}: {m:40}", end="", flush=True))
        print(f"\r  {f.name} -> {r.path}  {r.size[0]}x{r.size[1]}  ({r.note}, {r.seconds:.1f} s)")
        if masker.cpu_note:
            print("  " + masker.cpu_note)
            masker.cpu_note = ""


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        cli(sys.argv[2:])
    else:
        from bgremover.app import main
        main(sys.argv[1:])
