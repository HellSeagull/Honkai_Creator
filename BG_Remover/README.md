# Background Remover 4K

Cuts a character (or any subject) out of its background and saves a **transparent PNG** enlarged to
**1080p, 2K or 4K**. Same look as the rest of Honkai Creator.

## Use
- It is a mode of **Honkai Creator**: click the icon at the top left of the window and pick **BG Remover**. Or
  double-click **BG Remover.bat** here (or drop pictures on it): it opens Honkai Creator on this page. The libraries
  live in Honkai Creator's `.venv` (installed by `..\Honkai Creator.bat` on its first run).
- Add pictures: drop them on the window, click **+** (Ctrl+O), or paste one with **Ctrl+V**. Folders work too.
- Check the **Preview**: drag across it to move the divider (left = original, right = cut-out). The dots at the top
  right show the cut-out over a checkerboard, black, white or green, which helps you spot edge problems. The dashed gold
  frame is the crop.
- **Make N cut-outs** (Enter) makes every picture in the list with the current settings. Output: `output\<name>_cutout_4K.png`
  (the 📁 button at the top right picks another folder; the round button next to the yellow one opens it).
- **Results** (left bar) shows what was made: click one to open it.

## Settings
- **Background**
  - **AI** (BEN3 + BiRefNet HRSOD): BEN3's clean outline, and the scenery it sometimes keeps (a wooden frame,
    branches, a smeared patch) taken out where BiRefNet sees background: only large areas that reach the picture's
    edge, so accessories, a fan or thin details stay as BEN3 cut them. Runs on the processor (both models stay
    loaded: ~25 s for the first picture, ~11 s for the next ones).
  - **AI alt** (BiRefNet HRSOD): a second opinion when AI misses a part; slower (~50 s on the processor), can
    leave a light haze.
  - **AI fast** (ISNet anime): fastest, but can leave bits of a busy background.
  - **Colour** (plain colour): green screen, white, or any flat colour. The colour is read from the picture's border; **Pick**
    then click the background in the preview to choose it yourself (per picture), **Auto** goes back.
    **Tolerance** = how far from that colour still counts as background, **Softness** = how soft the edge is,
    **Also inside** removes the colour in gaps enclosed by the character too (turn it off if the character has that colour,
    e.g. green eyes on a green screen).
  - A picture that already has transparency keeps it (only cropped and enlarged).
- **Edges**: **Shrink** eats 1-8 px into the edge (removes a halo), **Feather** softens it.
  Whatever the mode, the background colour mixed into soft edges is taken out, so the cut-out has no fringe on a new background.
- **Size**: Original / 1080p (1920×1080) / 2K (2560×1440) / 4K (3840×2160).
  **Fit inside**: the cut-out is made as big as fits inside that frame (a standing character becomes 2160 px tall in 4K).
  **Full frame**: a PNG of exactly that size with the cut-out centred on transparency.
  **Crop to the character** first cuts the empty space away.
- **Upscaler**: the AI upscalers already on this PC, run on the GPU: Upscayl's models (`C:\Program Files\Upscayl`:
  Anime art, UltraSharp, Remacri…) and the Template Generator's Real-ESRGAN. Colours and the transparency are both enlarged
  by the AI (4x, Lanczos to the exact size). **Lanczos (no AI)** is the fast fallback. To use your own copy, put
  `realesrgan-ncnn-vulkan.exe` and its `models\` in `tools\realesrgan\`.

## Speed
- On the GPU (DirectML): a cut-out takes ~1 s, an AI 4x upscale a few seconds.
- If another app holds the video memory (e.g. the image generator UI), the AI cut-out switches to the processor
  (~15 s per picture, the first one also loads the model) and Notices says so. Results are the same.
- The AI models are in `models\` (BEN3 434 MB, BiRefNet HRSOD 970 MB, ISNet 170 MB), downloaded once from the
  rembg project.

## Without the window
```
.venv\Scripts\python main.py --cli PICTURES_OR_FOLDERS [--mode ai|fast|color] [--target orig|1080p|2k|4k]
    [--frame fit|full] [--no-crop] [--tolerance N] [--softness N] [--shrink N] [--feather N]
    [--upscaler digital-art-4x|ultrasharp-4x|…|lanczos] [-o FOLDER]
```

## Files
- `bgremover\engine.py`: mask (AI / colour key), edge clean-up, colour decontamination, crop, size, PNG.
- `bgremover\upscale.py`: finds and runs the ncnn upscalers.
- `bgremover\app.py`, `look.py`: the window (look taken from Video Maker's `launcher.py`).
- `user_settings.json`: the last settings. `icons\background.*`: put a picture there to change the backdrop (otherwise
  Video Maker's is used).
