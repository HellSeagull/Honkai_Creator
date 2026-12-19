# Honkai Studio

One window for every Honkai tool. The icon at the **top left** opens the mode switcher:
- **Video Maker**: Recordings → Card → Clips → Music → Render → Done (this README).
- **BG Remover**: cuts a character out of its background, transparent PNG up to 4K (`BG_Remover\README.md`).
- **Card Maker**: Star Rail character cards from HoYoLAB or by hand (`Card_Maker\README.md`).
- **Template Generator**: the Card step's page with **every** template (cards and thumbnails), nothing pre-filled. Same settings,
  presets, `descriptions.json` and `output\` as the GIMP program in `Template_Generator\` (still there: `Template Generator.bat`).
- **Music Video**: a song + a list of videos → a video cut on the beat, with a circle visualizer around your logo and the
  song's lyrics. See Music Video below.
- **Library**: the pictures the cards use (characters, bosses, weapons, stigmata…), per game. See Library below.
- **Score History**: your score on each boss, video after video, per preset. See Score History below.
- **Settings** (gear, under a line): the backdrop of every mode (see Background below).
- **Also open**: the **Recorder** (`Recorder\`, tray app, Alt+F10 saves) stays its own program; the switcher starts it.

## What you need

| | Needed? | What for / what you lose without it |
|---|---|---|
| **Windows 10 or 11** | required | Windows OCR (reading recordings), the Recorder's screen capture, DirectML (BG Remover). |
| **Python 3.12** (python.org, with the `py` launcher) | required | `Honkai Studio.bat` makes the `.venv` and installs the libraries on its first run (internet needed once). |
| **ffmpeg** (`winget install Gyan.FFmpeg`) | for the **Recorder** | The Recorder needs a full build with `ddagrab` (found in `Recorder\config.json` `ffmpeg_path`, `Recorder\ffmpeg\bin`, PATH or winget's folder). Render and Music Video use the ffmpeg on PATH, else the copy bundled with `imageio-ffmpeg` (nothing to install). Animated lyric styles need libass (full builds have it), else lyrics are drawn plainly. |
| **NVIDIA GPU** | optional | Recorder: NVENC (H.264 by default); without it, CPU encoding (slower, a warning says so). AMD / Intel encoders aren't used. Render: the default **AV1 GPU** needs an RTX 40 or newer; otherwise it switches to x264 by itself (you can also pick x264 / x265). |
| **English game text + English Windows OCR** | for reading recordings | See [Game language, screens and servers](#game-language-screens-and-servers). Without it, takes aren't recognised and you sort them by hand. |
| **GIMP 3** | optional | Only for your own `.xcf` templates: reading their layers and preparing them once for the fast renderer. The starter templates (`template.json`) and prepared templates render without it. When it isn't found, the Card page says *GIMP not found: Fast renderer only* and hides the GIMP-only buttons. Installed somewhere else: **Settings › Folders › GIMP 3**. |
| **A DirectX 12 GPU** | optional | BG Remover runs on it (onnxruntime-directml), else on the CPU (slower). Its model is downloaded on first use. |
| **Real-ESRGAN** (`Template_Generator\tools\realesrgan`) | optional | The *AI anime* upscaler. Not included: without it the Standard upscaler is used. |
| **Internet** | optional parts | LRCLIB lyrics (Music Video), HoYoLAB (Card Maker), YouTube upload (Publish), the AnimeStudio CLI (Library › From game: a pinned release is downloaded once and checked by its SHA-256). |

### Game language, screens and servers
- **Game language: English only.** Recordings are read with the Windows OCR in English (`en-US`) and matched with the
  game's English words (`Score`, `Max Combo`, `Bonus Pts`, `Your Turn`, `Cycles Used`, `Points`…) and English boss
  names (`descriptions.json`). With the game in French, German, etc., those words aren't found and takes stay
  unrecognised; Chinese / Japanese / Korean text isn't read at all. Windows itself can be in any language, as long as
  **English (United States)** is added in Settings › Time & language › Language & region (that installs its OCR).
  Without it, Recordings says so.
- **Screens: recordings must be 16:9**, at any size (frames are read at 1280×720, the HUD places are fractions of the
  picture). A windowed game inside a black border is found and read inside its 16:9 picture. The Recorder turns other
  screens into 16:9: by default it records the game window whose inner size is 2560×1440 (`output_width` /
  `output_height` in `Recorder\config.json`), else it crops the screen to 16:9 (a 16:10 2560×1600 screen gives
  2560×1440) and scales to that size. On a 1920×1080 screen set the output to 1920×1080. Tested on a 2560×1600 screen;
  ultrawide screens are cropped at the sides, which can cut off HUD text.
- **Servers:** the OCR and the presets don't depend on the server (the English text is the same on Global servers).
  The This week mode's reset times come from `calendar.json`: one server time zone per game (shipped for Europe,
  UTC+1; times marked "check the time" are guesses). Other servers: This week › Edit calendar › Server time zone
  (America −5, Asia +8). The SUPERSTRING title template has `[EU]` in `rules.json`: change it there for now.

Start: **Honkai Studio** in the Start menu / taskbar, or double-click **Honkai Studio.bat** (the first run installs
the libraries). It opens the mode used last; `Honkai Studio.bat --video`, `--cutout [pictures…]`, `--cards` or `--musicvideo` picks one.

## Video Maker

Builds **intro + content clips + outro** with music, cutting each clip by rules picked from its file name and its preset (SUPERSTRING, MEMORIAL, STARWARD, ANOMALY).

## Use
- In the app: **Recordings** → **Make project** → **Clips** → **Music** → **Render** (the pages below).
- Folder import: `intro*` → Intro, `outro*` → Outro, other videos (MKV, MP4…) → Content in name order, WAV/MP3 → Music. The preset comes from the folder name. Output: `<preset>.mp4` in the Windows Videos folder (its `.txt` next to it), overwritten without asking.
- You can also add, remove and reorder files by hand on the Clips page; the project is saved as a `.vmproj`.
- Without the window: `.venv\Scripts\python main.py <folder> [--preset ANOMALY] [-o out.mp4] [--dry-run]`

## 🎬 Recordings (sorts the recorder's clips)
Open it from the recorder's tray (**Open Recordings**, or double-click its icon), or `.venv\Scripts\pythonw main.py --video`. It shows the recorder's folder of a game (`Videos\BH3` / `Videos\StarRail`, from `Recorder\config.json`): switch with the **Honkai Impact 3rd / Star Rail** pills at the top. 📁 picks another folder, F5 reads it again. The takes are on the left; Notices (what was picked, files not used) on the right.
- **+N more** (many takes of one fight) opens every take of that fight, best score first: click one to use it, double-click to
  watch it, Esc or a click outside closes it.
- **Uncheck a take** (a wrong reading or pick): click the checked one (✓) again. The fight or team is then left out of the
  project ("left out" on the ribbon) until you click one of its takes. A fight or team with no take at all still blocks Make project.
- Runs of **several presets in one folder** (e.g. Memorial Arena and Superstring takes in `Videos\BH3`): one pill per preset under
  the game pills, the newest run first; each shows only its own takes (recordings without a preset, like team clips, go with any).
- Memorial Arena **team clips before the card exists** ("no card yet"): Team 1, 2, 3 in recording order, each above the fight
  of the same rank. Once the card is made (its "Team N:" lines), they are matched with their team by the names read.
- The **results score** is voted frame by frame over the last seconds of the take (a frame caught while the score still counts
  up, 47895 on its way to 47904, loses to the settled frames). A short fight whose boss name was missed gets a second, denser
  look for it.
- Starward: a boss fought twice (fight 1 and fight 3) gets two columns (takes are grouped in recording order).
- Anomaly: the cycles are read two ways: the digit of the **Cycles Used** badge (compared with the digits it has learned in
  `study\cycles\`; teach it a new one with `main.py --cycle-template VIDEO SECONDS DIGIT`), and the purple **⧗6** marker of the action
  order (top left): still there at the end of the fight = 0 cycle. Memory of Chaos (Starward) has the same marker (⧗ | AV, no 6):
  a 0-cycle fight writes "0 Cycle" on its side of the Starward card (the Cost line stays). The Card page gets **King** (the last fight) and **Cycles** (their sum),
  written to the Template Generator's description values on Generate card.
- The folder is **watched**: a new take is read as soon as the recorder has finished saving it (its `<clip>.json` appears; a file copied by hand counts once its size stops changing), and joins its column. Deleted files disappear.
- Every recording is read with the Windows OCR (built into Windows, ~5 s per file the first time, then cached in `study/cache/identify.json`):
  - **Team clip** (Memorial Arena, ~20 s character screen): the names read at the top left are matched with the card's `Team N:` lines → Team 1/2/3.
  - **Fight**: the boss name above its life bar, and the final score from the results screen (`Memorial Arena / Max Combo / Time / Score`). Without a results screen it falls back to the HUD's `Score` counter and says "check".
  - A **windowed recording** (the game smaller than the capture, inside a black border) is found from a few frames, and every frame is read inside the game picture only. The render cuts that border off too: the game fills the video.
  - Starward's mode: `Grit Value` on screen = Pure Fiction, no `Points` at all = Memory of Chaos (the Card step then sets the Game mode, e.g. `MoC`); Points alone stay "Starward" (Pure Fiction or Apocalyptic Shadow, pick it on the card).
  - Starward: a fight whose boss can't be read still gets its own column ("Boss not read"), it is never left out.
  - The **card** is found by score in the Template Generator's output folder (its fight lines `WoP ► Alien Guard: Supplement ► 47904`). A score that matches the card is confirmed.
- Each team/fight gets its **best take**: highest score, then the newest. Other takes are the small pictures under it: click one to use it, double-click any picture to watch it.
- **Make project** writes `<PRESET>\<card name>.vmproj` (intro, outro, music and settings from that preset's `<PRESET>.vmproj`, the card picture, the clips in order Team 1, fight 1, Team 2…) and opens it in Video Maker. You only pick the music there.
- `main.py --identify FILE…` prints the same reading without the window.
- **SUPERSTRING**: recognised by its HUD (`Exalted: Nirvana`, `Bonus Pts`); its value is the **Bonus Pts** read just before the results screen (782), the results' Score (3782) is kept aside. Size check: Memorial Arena scores have 5 digits, SUPERSTRING Bonus Pts 3; a reading of another size is dropped as a misread.
- **Star Rail** (STARWARD / ANOMALY): recognised by its HUD (`Your Turn`, `TOTAL DAMAGE`, `Cycles Used`…). The boss/Knight name above its bar is read (`Banacademic`, `Asat Pramad`), and Pure Fiction's `Points`. Anomaly's cycle count isn't read (one stylised digit). Tested on clips cut from finished videos, not yet on raw recordings.

### 🖼 Card step (in the same window)
Click **Card** in the left bar (or **Next: Card** when the run has no card yet). It is the Template Generator, inside this window:
- **Tabs from the recordings**: the run's card (MEMORIAL → `Template_MA_HD`, SUPERSTRING → `Template_Abyss_HD`, STARWARD →
  `Template_HSR_Starward`, ANOMALY → `HSR_Anomaly`) and, for Hi3rd, its thumbnail (`Template_Thumbnail_MA` / `Template_Thumbnail`).
  Before the recordings say which mode it is, every template of the game picked at the top right. The starter
  templates made for the mode (see [Cards without GIMP](#-cards-without-gimp-starter-pack)) are tabs too; with no `.xcf`
  the starter one is pre-selected, and clicking another card tab makes it the run's card. With no template at all for
  the mode, the page says so, with **Open the Template Editor** / **Fill the Library**, and **Make project** goes on
  without a card.
- **Pictures from the Library, one column per slot**, in every template: Superstring (Boss, Left, Middle, Right, Astral Op),
  Memorial (one row per fight: boss, Astral Op, three valkyries), the two thumbnails, Starward (bosses and characters per
  side) and Anomaly (splash art per side). Click the picture (or +) and pick in the grid; for a character or boss you then
  click its type (pre-selected from the library; a type chosen for an entry that had none is remembered there). A Superstring
  character brings its weapon and stigmata (its defaults in the Library, else the matching ones). An entry with several pictures (outfits, crops) shows them next: click the one to use. ‹ › under a picture = another
  picture of the same one (outfit, crop). Then the typed fields under each column (ATK, weather, difficulty, score…);
  values for the whole card are in a row under the columns (Superstring's weapon tiles; Starward's **Game mode**, **Template logo** On / Off and **Title**, typed as `line 1 / line 2 / line 3`). **Generate** turns yellow when
  nothing required (*) is empty. Entries with no picture in this template are greyed. The columns scroll with the rest of the
  form. **Classic form** goes back to the old form for that template. What the columns hold:
  `Template_Generator\modes\<MODE>\mode.json`.
- **New pictures without GIMP** (Anomaly's King, the Starward / Anomaly logo): their columns' grid starts with **New picture…**
  (a file) and **Paste picture** (the clipboard). Then **whose is it?**: type a name and **Create** (a new entry, the name
  guessed from the file name: `Silverwolf_Render11_Hoyo-transparents` → Silverwolf), or click one of the Library's to add it
  to (the likely ones first, framed in gold). The picture is saved in the Library (empty margins cut off) and used at once;
  the newest picture of an entry is the one used. The render places it itself:
  - **King** (Anomaly): put under every layer, filling the middle triangle; Zoom, Across and Down move it inside, or
    **Adjust** places it by hand in the triangle (drag, size, turn, Flip, Keep this: kept per King picture in
    `framing.json`, like the splash art's Adjust below; **Automatic** goes back to Zoom / Across / Down). Picking a King
    also sets the description's `{king}`, and the King column starts on the King typed there (or read from the recordings).
    **Curve**: the "Courbe Honkai" GIMP Curves preset, the curve on every character picture of the templates (on by default,
    **None** = the picture as it is).
  - **Logo** (Starward, Anomaly): fitted in the template logo's place, centred at its bottom (Size makes it smaller or bigger;
    `"align"` in the column's `insert`), the template's own logos hidden, with the "Ombre Score" drop shadow (X 4.525, Y 10.498,
    blur 0, black, opacity 0.9). **Shadow** On adds "Ombre Logo" (the column's `shadow_switch`): a big soft black shadow under
    the whole picture (grown 45 px, blur 50, opacity 0.95); Off (default) = without it. Use a transparent PNG: a white
    background is kept as it is. The **Logo** switch (Starward: Template logo, in the row under the columns; Anomaly: next to Version / Week) shows or
    hides it (the column's `"when"`). A logo whose centre is not the middle of its picture (the Star Rail clock) gets
    `"anchor"` [x, y] (0..1 of the picture) and `"rotate"` (degrees, + = anticlockwise) in its `library.json` entry: that
    point goes on the box's centre line, turned straight (XII and VI over the Anomaly triangle's tip).
  - These looks are presets in `Template_Generator\filters.json`, named by the column in `mode.json` (`shadow`, the `look` pills).
    A GIMP Curves preset is copied in with `.venv\Scripts\python -m Template_Generator.filters import-curve "<preset name>"`
    (GIMP's own 256-step table: the same result as GIMP). Both renderers get the same picture. The file also lists the
    looks of the templates' own character pictures (`looks`): Superstring = Courbe Honkai + "Ombre Hi3" (X 30, Y 45,
    black, 0.9); Starward / Anomaly = Courbe Honkai + Ombre Score + "HSR AA Glow" (white, blur 4.51, grow 1, 0.454); King =
    Courbe Honkai. A column's `shadow` can be a list (applied in order). The **Looks** mode edits all of it (see Looks
    below), and each upload column has **Look** pills once it holds a picture: the template's look (default), another
    look of filters.json, or None.
  - **Bosses and Astral Ops** (Superstring's Boss and Astral Op, Memorial's three bosses and three Astral Ops, Thumbnail's
    boss (right half, 960 × 1080) and MA Thumbnail's boss strip under each character (640 × 250)): the same
    New picture… / Paste picture. The picture gets Courbe Honkai (look "Boss" / "Memorial"), is cut around a face when one
    is found (framed like the template's own: boss panel 3.4 × the face's height in Memorial, 2.2 in Superstring; Astral
    Op 1.6 / 1.8), else kept whole, then fills the template's picture area (Memorial boss 255 × 254, Astral Op 174 × 139;
    Superstring boss 255 × 254, Astral Op 254 × 209), cut to it (Zoom, Across, Down, Flip). Monsters and mechs often have
    no face the detector knows (nor do tilted heads). A face crop never goes past the picture's edges.
  - **No face found → draw the area.** The picture opens in the page with an area the tile's shape: **drag** on the
    picture to draw the area to keep, **click** a face to move the area to it, **mouse wheel** for bigger / smaller,
    then **Use this area** (or **Whole picture**). **Re-crop** (under the column, beside Delete picture) opens it
    again any time, from the uncut original kept in `pictures/<kind>/<style>/_full/` and the area used last; Delete
    picture recycles the original too.
  - **Characters** (Superstring Left / Middle / Right, the nine Memorial portraits, Thumbnail's characters, MA Thumbnail
    Left / Middle / Right, Starward and Anomaly character columns): **New picture…** /
    **Paste picture** add a character that is not a layer of the template (a new release: no GIMP needed). It is saved in the
    Library (`<name> (new).png`, in the entry of the same name or a new one) and the render gives it the look of the
    template's own characters: Superstring = Courbe Honkai + Ombre Hi3, fitted in the slot's frame (990 × 705,
    standing on the same line as the others; **Zoom**, 90% by default, **Up / Down** in pixels to line the eyes up with the
    others, **Flip**); Starward / Anomaly = Courbe Honkai + Ombre Score +
    HSR AA Glow (new pictures only: the template's own pictures carry their look already). **Starward characters and
    bosses, and Anomaly splash art, are placed by their face** (`Template_Generator\autoplace.py`): any picture goes in
    any block, whatever its old `_L` / `_M` / `_R` name. Its face is scaled to the size the template's own faces have
    (28 % of a side block's height, 45 % of the middle one's), put at the block's face point and kept inside the black
    block; a side block mirrors a picture so it opens towards the middle of the card (face on the outer side, as in the
    template); art cut off at its bottom still reaches the block's bottom. **Bosses** (Starward triangles): the head
    is 45 % of the triangle's height, at the triangle's centre of mass (its wide part), and a picture with a background
    then grows around the head (sliding only if growing isn't enough) until it fills the triangle; a cut-out boss on
    transparency is placed like a character. The placement works from the biggest uncut picture of the same art
    (`<style>\_full\`, made by `python -m Template_Generator.library.extract HSR --full`: the template's layers
    exported whole, not cut to the canvas or to their old block; groups marked `"full"` in `extract.json`). When no face is found (bosses, mechs, dark
    splash art) the page asks once: draw a box around the face (or the head of a monster), say whether it looks
    **Left / Front / Right**, or **No face** (the picture then covers its block). Answers and found faces are kept in
    `Template_Generator\games\<GAME>\framing.json`; the column's **Face** button redraws one (the detector can be
    wrong). Under each column: **Size** (85–130 %) and **Looks** (Auto, or forced Left / Front / Right), and
    **Adjust**: the block with the picture in it (faint outside the block); drag to move, **− / +** (or the mouse wheel, or a
    touchpad pinch) for the size, **↺ 5° / 5° ↻** (or Shift + mouse wheel, 1°) to turn it, **Flip**, then **Keep this**: that placement is kept for that picture in that block (in `framing.json`, per
    template / field / side, in template pixels: the same on any screen zoom; what Keep saves is checked
    against what the view drew) and used on every later card instead of the automatic one. Put in another
    block of the same row (characters swapped left ↔ right), the picture takes that placement fitted to the new
    block, mirrored between left and right (flipped, turned the other way), until you Keep one there; **Automatic** forgets it. Older cards'
    template layers become their Library pictures. Memorial = Courbe
    Honkai, the picture first **cut around its face as soon as you add it** (New picture… / Paste picture), like the template's
    portraits (the tile is 1.45 × the face's height, the face's centre 58 % down: the medians of the template's own
    portraits); the Library keeps the cropped picture and the message says "Face cropped." Then it is fitted in the
    174 × 170 tile (Zoom up to 200%, Across, Down, Flip). The face is found by an anime face detector
    (`Template_Generator\tools\animeface\lbpcascade_animeface.xml`, nagadomi, MIT; read by `facecrop.py` with numpy,
    about 2 s); without it, or when no face is found, the whole picture is used;
    Thumbnail = Courbe Honkai, covering the left half (960 × 1080; it replaces the characters ticked there) and MA Thumbnail =
    Courbe Honkai, covering its third (640 × 1080), both cut to it (Zoom, Across, Down, Flip). For thumbnails use a full
    picture with its background (the template's own are): a cut-out leaves black around it. Use a cut-out
    (transparent PNG, e.g. from BG Remover) for Superstring. Choosing one of the template's own characters again replaces it.
    **Delete picture** (under the column) moves the uploaded picture to the Recycle Bin, takes it out of the Library
    (and its entry, if nothing else is left in it) and empties the column. In the picker, every entry has a round bin
    icon (asks **Delete?** first): its pictures of this template's style go to the Recycle Bin, columns showing one are
    emptied, and the entry leaves the Library once it has no picture left (its other styles stay). Pictures taken
    from the templates come back if you extract the library again.
  - **Weapons and stigmata** (Superstring's gear tiles under each character): **New picture…** / **Paste picture** too. A
    weapon is fitted in its tile (128 × 113, on the bottom line; the sync icon stays). A stigmata set is made of its three
    pieces: pick **one** of them (a file named `…_(T)_…`, `…_T…`, M or B) and the other two are found next to it (same name,
    other letter), or copy all three in the Explorer and Paste; they are put side by side in the order T M B (128 × 112
    each, 4 px apart, 392 × 112 like the template's own) and the set is named after the file (`Alexandra_(T)_(Icon).png` →
    "Alexandra"). A picture without a piece letter is taken as the whole set. **Delete picture (Weapon / Stigmata)**
    under the column, or the bin on its tile in the picker, removes it as above.
  - Superstring's **Rank** pills go SSS, SS3, SS2, SS1, SS, S3, S2, S1, S, A. Click the chosen **Sync** pill again for no
    sync: the weapon's number and the circle under it are hidden. The weapon tiles are always the 6★ ones (`"fixed"` in
    the mode's `mode.json`).
  - The picker shows **This template only** by default: entries the template has no picture for are hidden. Click it to
    see the whole Library (those stay greyed: "not in this template").
  - **Search** (the field next to it, ready to type as soon as the picker opens): the grid keeps the entries whose name,
    short name or id holds every word typed (case and accents ignored), in every mode's picker.
  - Choose **None** in the grid to go back to the template's own logo / an empty middle.
- **The whole form** of the template, as in the Template Generator (Superstring's own form, the others from `profiles.py`):
  long lists open a picker with a search box (type, Enter takes the first), Hue sliders (drag along the colour bar; the value and preview follow, double-click = 0), the side of each
  Starward / Anomaly picture, the "Other layers" sections. Every section is shown open (the form scrolls); a mode's
  `replaces` list (`modes/<MODE>/mode.json`) hides the sections that never change for it (Thumbnail: Frame, Support / DPS
  banners, Other layers; Starward: Mode; Memorial, MA Thumbnail, Starward, Anomaly: Other layers / Other text layers, MA Thumbnail's
  Props; they keep their saved values, and **Classic form** still shows them), and its `one_field` list shows a texts section as one line, the
  text of the layer in use (Thumbnail: Rank texts, Score texts, Weather), its `shown_only` list keeps only the texts
  shown on the card, as plain fields (Starward: Scores; Anomaly: Texts), its `value_checks` put a field's layer as a
  tick box in the values box (Anomaly: Logo), and `"output_side": true` puts Output in a
  panel down the right, never scrolled, when the window is big enough (Thumbnail), and `"hue_simple": true` shows each
  Colours (Hue) row as the slider and a bigger picture only (Superstring, Starward, Anomaly; Anomaly's rows: background,
  borders, the triangle's neon "Light"). **YouTube description**: the values
  (`{version}`, King, Cycles…), the label / tags of each boss and character, the description itself and **Copy description**.
  **Output**: size, upscaler, output file name, output folder, Reset to template, presets, **Re-read layers** (after editing the .xcf).
  A template whose layers were never read is read in GIMP the first time its tab opens (~20 s).
- **From the recordings**: boss pictures, boss names and scores of the chosen takes (Star Rail: bosses by side, scores, Pure Fiction
  mode; the MA thumbnail: bosses and scores). A boss that is the same as on your last card keeps the name you typed then. The Notices
  box lists what was filled in. Everything else stays as on your last card (the Template Generator's last settings).
- **Generate card** (or thumbnail) renders it (a few seconds without GIMP, see below; ~20 s in GIMP), writes the YouTube `.txt`
  next to it in `output\`, and saves the values
  as the Template Generator's last settings. The picture then opens **over the app** (centred, the app dimmed): the round yellow ✕
  under it, Escape or a click outside closes it. **View picture** (top right of the form) shows the last one again. A GIMP render
  cut short (empty band at the bottom, e.g. VRAM full) is reported: generate again. Then **Make project** uses this card.
- **Fast renders, without GIMP** (Output → Renderer → *Fast*, the default): each template is first *prepared*: GIMP exports
  its layers once into a kit (`Template_Generator\kits\<template>\`: every layer with its filters, its mask, blend mode,
  text settings, and colour tables of its colour filters). This takes a few minutes, in the background, and again after the
  `.xcf` changes (the kit remembers the `.xcf`'s date). Until then the card renders in GIMP. **Prepare now** in Output starts
  it; on the command line: `.venv\Scripts\python -m Template_Generator.kit` (all templates whose kit is missing or old).
  Then Pillow renders the card from the kit, the way GIMP composites it (blend modes, masks, hue shifts before the layer's
  filters, texts re-drawn with the template's fonts and drop shadows, pictures placed in their blocks). Renderer → *GIMP* renders
  with GIMP as before. Kits hold the templates' art: they are a cache, kept out of git, rebuilt any time.
- **GIMP not found** (looked for in `Program Files\GIMP 3`, `%LOCALAPPDATA%\Programs\GIMP 3`, PATH, or the folder picked in
  Settings › Folders › GIMP 3; the `HONKAI_GIMP` environment variable, a folder or the `.exe`, overrides them all): Output
  shows *GIMP not found: Fast renderer only* instead of the Renderer choice, Re-read layers and Prepare now are hidden,
  and prepared `.xcf` templates still render. An `.xcf` that was never prepared can't be used until GIMP is there.
- The Template Generator's folder is taken from `card_folder` (its parent), or `template_generator_dir` in `user_settings.json`.

### 🎞 Clips step (in the same window)
**Make project** opens the **Clips** page. It shows the video in play order: a bar of the
whole video (each clip as long as it lasts in it), then Intro, Card, Content, Character cards and Outro, each clip with its picture, its
rule and the part kept (bar over the full clip, kept seconds). **Add** (per section), **▲ ▼** to reorder, **✕** to take a clip out of
the project (the file stays), double-click to watch, click a section's title to fold it. Every change is
saved in the project file at once. The ✎ round button opens the preset's **cut rules** in a sheet over the page (name, part, file name, start, end, length, speed,
volume, mute; ▲ ▼ to reorder, ✕, + Add). **Save** checks them and writes rules.json (the hand-written original is kept once as
`rules.json.bak`). On the Music page, ✎ opens the **music rules** (each track's parts: plays during / from / for) and the preset's
music defaults.
**Next: Music** goes to the Music page.

### Background
**Settings** (gear in the switcher) sets the backdrop of every mode: **Choose picture…** or **Paste from clipboard** (Ctrl+V).
A picture smaller than the screen is enlarged with the AI upscaler (Real-ESRGAN anime, from `Template_Generator\tools\realesrgan`),
then fitted to cover it, and saved as `icons\background.jpg`. **Brightness of the picture** (35–75 %, default 55 %, the old look was
72 %) is kept in `studio.json`. Every picture used is kept in `icons\backgrounds\` and shown under **Used before** (click to use it
again). **No picture** uses the violet night sky (Video Maker: a frame of the best fight in your recordings).

### 🎵 Music step (in the same window)
At the top, the video bar and under it one lane per part the music plays over (intro+card, content, outro…): each track where it
really plays (as the render does it: in order, "2×" repeats, "fill" shares the time left, Loop starts the music again; a faded part
is a loop, "silent" means the music ends before that part). **Pick…** opens the music picker over the page (your library on the left: search, ▶ to listen, click a track to add it,
Enter adds the first match, **Choose folder…**; the playlist on the right: ▶ ▲ ▼ ✕ and the 1×/2×/3×/4×/fill chip, with a check of
the picked music against the content's length; **Use this playlist** or **Cancel** / Esc), **Add** a file; per track
**▲ ▼ ✕** and the chip that cycles *as the rule says → 2× → 3× → 4× → fill*. The playlist is remembered per preset.
**Auto mix** (yellow, next to Pick…): one click, no sound knowledge needed. It listens to the fights' own sound and to the
music (the parts the video uses), then sets Clip sound and Music volume so the music sits just under the game sound,
turns ducking off (game sound never stops) and levels the whole video for YouTube (−14 LUFS). A few seconds the first
time, cached after; the values stay editable.
On the right, the sound settings (volume, plays during, loop, fades, ducking, loudness): type a value and press Enter, or click a
switch / the ‹ › arrows. Everything is saved in the project at once. **Next: Render** goes to the Render page.
**Loop** only repeats the main music (the part in **Plays during**): a piece a rule puts in another part (the intro / outro
sting) plays once. A piece shorter than its part fades out where it ends (the rest of the part is silent).
**One track per clip** (music that plays during content): the 1st track over the 1st content clip, the 2nd over the 2nd…
(from the first again when there are more clips). At each cut the two tracks crossfade (Fade out seconds, centred on
the cut), so the music never drops to silence between fights; a longer track is faded out there. A shorter track starts
again when Loop is on (crossfaded with itself), else it ends there.

### ▶ Render step (in the same window)
The YouTube thumbnail (the one made in the Card step; the card when there is none, e.g. Star Rail), the video's length and the output file (**Change…**, **Open folder**, **Write description**, **Copy tags**); on the right the
video settings (resolution and codec with the ‹ › arrows, fps, quality, fade between clips, how long still pictures last, **Videos fill the frame**: a clip of another shape is scaled up to cover the whole video, its edges cut off evenly, instead of black bars; still pictures are always shown whole). **Render
video** renders in the background (progress bar; the round ✕ cancels), writes the description (.txt) next to the video, then goes to
**Done**.

### ✅ Done step (after the render)
Click **Done** in the left bar once the video is rendered in Video Maker. It finds the project of the chosen takes (the one Make
project wrote, or the newest `.vmproj` of the preset that uses them) and its rendered video. Click the picture to watch it.
**It's done · Clean up** asks for confirmation, then does what is ticked:
- **Move the video and its description** to your Videos folder (`finished_folder` in `user_settings.json` to change it), named after the
  YouTube title (first line of the `.txt`; `|` and `:` become `｜` `：`).
- **Takes used in the video**, **Other takes of this run**, and (unticked by default) **Files not recognised**: to the **Recycle Bin**
  with the recorder's `.json`. Nothing is deleted for good.
- Always kept: the card and its description, the `.vmproj`, the preset folders (`Output` included), and the test recordings
  listed in `checks.json` (see Checking a change).
- The run's scores go into the Score History (`history.json`); a score above your best on that boss shows **★ New best** in Notices.
- **Make a Short** (next to Publish): a vertical 1080×1920 YouTube Short from the end of the best fight (highest score; with
  cycles, the last fight), up to the results screen: the fight in the middle over a blurred copy of itself, the title on top, the boss
  and its score below. 45 s by default (`"short": {"seconds": 30}` in a preset of `rules.json` to change it, 59 at most). Written as
  `<video>_short.mp4` with a `.txt` (the description, `#Shorts` added to the title); **Publish Short** uploads it like the video, and it
  moves with the video at clean up.
- **One Short per fight** (Memorial Arena, Starward, Anomaly: `"short": {"per_fight": true, "title": "…"}` in the preset): a row under
  Publish with **Make the Shorts**, then each fight's Short (click its name to watch it) and its own round Publish button. Each is
  `<video>_short_<n>.mp4`, titled from the preset's `"title"` (`{boss}` `{score}` `{cycles}` `{n}` `{pair}`, the card name's `{1}`
  `{2}`…, `{version}` `{round}` `{week}`, Memorial Arena's `{rank}` `{short}` = the card's rank and short boss name; a ` | ` part whose value is missing is left out; `#Shorts` added), and described like the video
  without its timecodes. `{boss}` is the boss's full title as the game writes it when the reading matched one of the Library's
  `"titles"` (e.g. "The Giver, Master of Legions, Lance of Fury"), else the card's name for that fight, else "Fight n" (never raw
  OCR text).
- **Edit a Short and make it again** (one Short per fight): the round ✎ next to a made Short opens a sheet with its **Name on the
  Short**, **Score** (the yellow pill), **Title** and **Description** (keep the Short's own `.txt`, only its title changed, or write it
  again from the video's description), all pre-filled. A new name also changes the title, unless you edited the title yourself.
  **Remake** makes just that Short again in the background (progress on the Shorts row): from its take, or, when the take is gone
  (or you pick **Cut from: The finished video**), from the finished video itself at that fight's chapter times (the cut between two
  clips is found exactly). The new file is written first, then the old Short and its `.txt` go to the **Recycle Bin**. The edits are
  kept in `<video>.shorts.json` (moved with the video at clean up) and used by later remakes, labels and Make the Shorts. A Short
  that is already on YouTube is never uploaded again: the YouTube copy keeps the old version (replace it in YouTube Studio); the
  local file is still made again.
- **No run in the recordings folder** (takes cleaned up or moved): Done shows the last render (**Past render** in the ribbon) and its
  Shorts, found from the video's chapters, so they can still be edited and made again. Clean up stays off for it.
- SUPERSTRING: **Label the fight in Study first** opens the Phase Study page on the chosen take, to add it to the phase library
  before the take goes to the Recycle Bin. The ← button in its side bar comes back here; if you saved the phases, the description is
  rewritten with them.

### ▶ Publish on YouTube (Done step)
**Publish on YouTube** under the finished video opens a window filled from its `.txt`: title (line 1), description, tags (the TAGS
section), the card as thumbnail (**Change…** for another picture), visibility, an optional time to go public (pick the day in a month grid and the time with ‹ ›, or one click: **Now**, **Today / Tomorrow / Saturday** at the hour you
used last time, 18:00 at first), and the playlist (remembered
per preset). **Upload** asks once more, then uploads in the background: a bar under the video shows the percentage, MB sent, speed and time
left, and **Cancel** stops it within a few seconds, closes the upload on YouTube's side and deletes the unfinished video YouTube already
made for it (only that one: same title, created after the upload started); if it can't be found, Notices says so and you delete it
in Studio → Content. Each upload is logged in `youtube/upload.log` (what YouTube confirmed, when). Afterwards the button
opens the video in YouTube Studio. A video is never uploaded twice (`<video>.youtube.json` keeps the link, and moves with the video on Clean up).
The video and each Short are published on their own (each file has its own `.youtube.json`): a Short can go up before the video, after it or without it. One upload runs at a time: **Publish** pressed during an upload (the Shorts stay on a row under its bar) queues that file, shown with a clock; it starts when the current upload ends (a cancelled one too), and a click on it takes it out of the queue.
Videos uploaded from a personal Google project **stay private** until you switch them in YouTube Studio (Google lifts this only after an
audit of the project). About 6 uploads a day fit in the free allowance.

**One-time setup** (about 10 minutes, signed in with the Google account of the channel):
1. Create a project: https://console.cloud.google.com/projectcreate (name: Video Maker).
2. Turn on the YouTube API for it: https://console.cloud.google.com/apis/library/youtube.googleapis.com → **Enable**.
3. Sign-in screen: https://console.cloud.google.com/auth/overview → **Get started**: app name Video Maker, your e-mail, audience
   **External**, your e-mail again → Create.
4. Audience: https://console.cloud.google.com/auth/audience → **Test users → + Add users** → the channel's Gmail. (Publish app would
   need a home page and a privacy policy page; without it you sign in again about once a week, the Publish window opens the tab itself.)
5. Client: https://console.cloud.google.com/auth/clients → **Create client** → type **Desktop app**, name Video Maker → Create →
   **Download JSON**, saved as `Honkai_Studio\youtube\client_secret.json`.
6. First Publish: a browser tab asks you to sign in. Choose the channel's account. Google shows "Google hasn't verified this app"
   (it is your own app): **Advanced → Go to Video Maker** → **Continue**. The sign-in is kept in `youtube\token.json`: keep that file private
   (it lets the app post on your channel); delete it to sign out.
7. Custom thumbnails need a verified channel: https://www.youtube.com/verify (once, by phone).

## Card (image after the intro)
- An image (PNG/JPG) in the recording folder goes to **Card** and shows between the intro and the content. A preset can also set a fixed `"card_image"`, used when the folder has none.
- How long it shows: a rule with `"section": "card", "duration": X`. Music over it: `during` with `card`, e.g. `"intro+card"` or `"card+content"`.

## Character cards (before the outro)
- **Character cards** list in the window: images shown one after the other after the content, before the outro (STARWARD, ANOMALY). Add them with **Add…** and order them with ▲▼. A `Characters` subfolder of the recording folder also fills the list.
- How long each one shows: a rule with `"section": "characters", "duration": 4`.
- Music over them: a music rule with `"during": "characters"`. In STARWARD and ANOMALY, a track whose name starts with `characters` plays there. Change its `match` to your track's name, and use `"repeat": "fill"` if the track is shorter than the cards.
- The description gets a `Characters` line. Its label is `"characters"` in the preset's description block.

## Codec (file size)
- Default: **av1-gpu, CRF 23**. It encodes AV1 on the NVIDIA GPU (RTX 40 series or newer), using the same CRF number translated to NVENC's scale. On SUPERSTRING (2:29 at 1440p60) it made **192 MB in 31 s**, compared with x264's 353 MB in 57 s, and scored slightly better on VMAF (86.6 vs 84.9). Without a supported GPU it switches to x264 automatically.
  - AV1 plays on YouTube, VLC, Chrome/Edge and Windows 11 (AV1 Video Extension, preinstalled). It does **not** open in Vegas Pro 14 or on very old phones and TVs. Use `x264` if the file has to go back into an editor.
- For comparison, Vegas's "Internet HD 1440p" template (MainConcept AVC, 12 Mb/s average) is about the same size as av1-gpu but clearly lower quality: VMAF 74.
- **Quality CRF** is the main size control: higher = smaller file, lower quality. On 1440p60 gameplay, CRF 23 is about 30% smaller than CRF 20. For YouTube, a bigger file only costs upload time, since YouTube re-encodes it anyway (a higher-bitrate upload comes out a bit cleaner).
- **Codec** `x264` plays everywhere. `x265` (HEVC) is only about 15–20% smaller than x264 at the same CRF on this kind of footage, and renders about 8× slower.
- A preset can set these in rules.json: `"settings": { "codec": "av1-gpu", "crf": 23 }`.

## YouTube description (.txt)
- Every render also writes `<output>.txt` next to the video (`SUPERSTRING.mp4` → `SUPERSTRING.txt`). **📝 Write description** writes it without rendering. In order:
  1. The title, built from the card image's name split by `_`.
  2. `"subtitle"` (optional second line; not needed now that the Template Generator writes the header line, e.g. `Honkai Impact 3rd Superstring Dimension 592D Week 7 v9.1`).
  3. The card's `.txt`: the file with the same name next to the card image (Template Generator output): header line, team lines `HLE S2 | FDD S2 | …`, channel link…
  4. `Intro:` link (`"intro_url"`), `Music:` one YouTube link per song, `Outro:` link (`"outro_url"`). A preset can set its own
     `intro_url` / `outro_url` in `rules.json`; otherwise the ones in `user_settings.json` are used. Your own links live there
     (not in the shared files), together with `"channel_url"`, which fills `{channel}` in the Template Generator's description layouts
     (a line holding `{channel}` is left out when it is not set):
     `"channel_url": "https://www.youtube.com/channel/…", "intro_url": "https://www.youtube.com/watch?v=…", "outro_url": "…"`
  5. The timecodes. When the card's `.txt` has a chapters block (Memorial Arena, Starward, Anomaly: `0:00 - Intro`, `?:?? - Team 1: …`), each `?:??` is filled with the start of its video segment, in order: intro, card, each content clip, the character cards, outro (intro and card share the first line when the chapters have one line less, as in Memorial Arena). Otherwise (SUPERSTRING) the Video Maker writes its own: intro+card, content or its phases, outro. If the counts don't match, the lines left over stay `?:??` and the status bar says so.
  6. The card's hashtags.
  7. After a `===== TAGS … =====` line: the video's **YouTube tags** for the Tags box (don't paste this part into the description). **🏷 Copy tags** puts them on the clipboard without writing anything.
- **YouTube tags** (max 500 characters, counted like YouTube does; over that, the other names go first, then the characters/bosses):
  1. The preset's fixed `"tags"` (placeholders work: SUPERSTRING's `{2}` = the boss of the card name, ANOMALY's `{king}` `{cycle}` `HSR {version}`), plus STARWARD's `"mode_tags"` for the mode in the card name (`Pure Fiction, PF`…). ANOMALY's Knights aren't in the card's `.txt`: when the rotation changes, update its `"knights"` (`["Yabuli", "Graphia", "Banacademic"]`, in fight order; the Recordings window orders the fights by it, the King last) and its `"tags"` (which also hold `Voracity`, an enemy state).
  2. Every character and boss of the video, from the card's team and `►` fight lines and the character cards, matched with the Template Generator's entries (`"tags_game"`: HI3 for SUPERSTRING/MEMORIAL).
  3. Their other names, from `"tag_names"` at the top of rules.json (`"Acheron": "Acheron, Raiden Mei"`, `"FoV": "Fu Hua, Garuda, Fenghuang of Vicissitude, FoV"`). A character without one gets its name, label and key; a name shared by several battlesuits (`Mei`, `Kiana`) is tagged as written. Add a line there for each new character you want tagged with its other names.
- **STARWARD / ANOMALY teams** (`"team_size": 4`): the character cards make the teams, 4 cards each in list order. Each chapter line with `►` gets the next full team (`Knight 1 ► Acheron, Cipher, Robin, Gallagher - 0 Cycle`); in ANOMALY, with fewer than 16 cards the King keeps `...`. The cards' hashtags are added to the hashtags, each once. A card's character is the longest start of its name that is an HSR character in the Template Generator's `descriptions.json` (`SW 999` → SW999, `Yao Guang`), using its name/label and tags there; otherwise the first part split by `_`, or the first word (`Acheron_Eagle.png`, `Rin DPS.png` → Acheron, Rin). Set the labels and tags in the Template Generator's YouTube page.
- **STARWARD title**, one per mode (chosen by the card's name, `Memory of Chaos_Starward_1`): `Pure Fiction Starward 4.7 Week 4 | Acheron, Cyrene, Aha | 120000 pts | Honkai Star Rail 4.7` (Apocalyptic Shadow the same), `MoC 12 Starward 4.7 Week 6 | Himeko, SW999, Phainon | 0 Cycles | Honkai Star Rail`. `{version}`/`{week}` are the Template Generator's HSR values (top of its YouTube page), `{mains}` the characters on the thumbnail, `{total}`/`{cycles}` the sum of the chapters' scores.
- **ANOMALY title**: `Anomaly Arbitration : King Asat Pramad | Platinum 0 Cycle | Honkai Star Rail v4.7`, with the King, cycle and version from the Template Generator's HSR values.
- The Template Generator's team line under the header (`Khaslana | SW999 | Castorice`) is replaced by one line per team from the character cards, each name with its **Eidolon and Superimposition** in front, read from the card picture: `32 Acheron | 01 Ashveil | 00 Mortenax | 00 Tribbie` (`22 Acheron` = E2 S2). The chapter lines keep plain names. E = lit Eidolon icons under the name; S = the Roman numeral next to the light cone, counted only for a 5★ light cone (yellow stars on its picture), otherwise 0 (`21 Firefly`, `10 RM`). A picture that isn't a character sheet gets no number. Cards from the **Card Maker** (`Card_Maker`, "Showcase" style, any PNG size) are recognised by their shape (1500 × 616) and read with their own layout: lit Eidolon circles in the column right of the art, the numeral on the gold badge left of `Lv. 80`, the ★ row on the light cone picture. Its default file name `acheron-card.png` works; rename the cards whose tag isn't a Template Generator key (`tohsakarin-card.png` → `Rin.png`).
- Templates are in each preset's `"description"` block in rules.json, e.g. SUPERSTRING `595D_Deliverance Kevin_BLEED_755.png` → `[EU] Nirvana 595D - Deliverance Kevin - Bleed 755 Pts | Honkai Impact 3rd 9.1`.
- **MEMORIAL title**: `[MA EX] SSS Kalpas 47904 | SSS Heimdall 39960 | SS Yae Kasumi 31840 | Honkai Impact 3rd 9.1 Week 8`. Each
  fight is `{rankN} {bossN} {scoreN}`: the card's **Boss rank**, the boss list's short name (the typed name when it is a boss entry
  itself, like `Yae Kasumi`, else the boss picture's entry: `SSS Kalpas` → Kalpas, so the game's long `Flame-Chasers: Kalpas` stays on
  the card only; set a boss's `"label"` in `descriptions.json` to change it) and the score. The week is the Card page's **Round**
  (`{round}`). They come from `<card>.card.json`, written with the card's `.txt` (Generate, or a change in the Version / Round boxes).
  A card without one: the short names from its file name, no rank, the game's current values. The per-fight Shorts use `{rank}` `{short}`.
- `{version}` `{round}` `{week}`… are always the Card page's values (Version / Round boxes = the Template Generator's `"Values"` of the
  preset's `"game"`, or its `"tags_game"`). `"description_vars"` at the top of rules.json are only a fallback for a value neither has.
- With `"phases": true` in the description block (SUPERSTRING), the content line becomes one line per fight phase, already shifted to final-video time (intro + card + the content trim):
  `0:08 - Phase 1`, `1:11 - Transition`, `1:31 - Phase 2`. The phases come from the study library below; a clip that was never studied is detected from it (scanning takes ~15 s per 2–3 min of recording the first time).
  A fight with one phase only gets the boss's name instead of `Phase 1`: `"lone_phase": "{2}"` (the card name's 2nd part).
- MEMORIAL, STARWARD and ANOMALY have no phase lines: with `"each_content": true`, each timecode is the start of one content clip (labelled by its `{pair}` from the card name).

## 🔍 Phase Study (fight phases)
Finds the phases of a recording (Phase 1, Transition, Phase 2, Mobs…) and learns from every video you label. It is a mode of Honkai Studio
(**Phase Study** in the mode switcher), also opened by the Done step's **Label the fight in Study first**, or with
`.venv\Scripts\python main.py --study [video]`. (The classic Video Maker window still has its own Study window.)
- **The page**: left, the toolbar (Open video, Auto-detect, Use detected, Copy timecodes, Keys, Library), the frame under the playhead with
  its readings, Play / speed / zoom, and the timeline (filmstrip, your phases, the detection under them, the HUD and boss bar curves).
  Right: the phase keys (click one to name the part under the playhead), the parts (click to jump, right-click for more), the notices and
  **Save to library**. The preset is chosen at the top right. **Keys** shows every shortcut over the frame. rules.json is read again by
  itself when it changes.
- **Phase names** per preset: `"phases"` in rules.json, in fight order. SUPERSTRING: Phase 1, Transition, Phase 2, Phase 3, Mobs (a fight can have any of them: some have no Transition, some a Phase 3). Only SUPERSTRING uses phases; MEMORIAL, STARWARD and ANOMALY don't.
- **What it looks at**: the game HUD. Each video learns its own HUD shape (skill buttons, HP bars, score…), and every frame is scored by how much of it is on screen. Cutscenes and ult animations score ~0. The boss name/bar strip at the top is read on its own: the SUPERSTRING Transition (false door) is HUD on, boss bar gone. The timeline shows both curves.
- **Labelling** a video:
  - The first time, it's cut where the HUD appears and disappears, with every part named `?`.
  - Move the playhead (click or drag the timeline, ←/→, Space plays), then press a phase's number to name the part under it. **Ctrl+number** starts a new phase at the playhead. **S** splits, **Del** merges with the previous part. Drag a cut on the coloured band to move it. **Ctrl+Z** undoes.
  - Number keys work on AZERTY too: the &é"' row, with or without Shift.
  - Parts left as `?` are not learned from.
- **Boss phase dots**: the red dots after the boss name count its phases (no dots = 1 phase, red = phases left including the current one, e.g. ●○○ = Phase 3 of 3). They're read at 1280×720 during the scan, and the preview shows the reading ("Boss dots ●○○ → Phase 3 of 3"). They fix the phase *number*: a frame showing Phase 2's dots can only be Phase 2 or the Transition into it, the fight never goes back to an earlier phase, and a boss without dots gets Phase 1 only. Frame comparison only decides what *kind* of moment it is (Phase, Transition, Mobs), so a 3-phase boss is numbered right even if the library only has 2-phase fights. A Transition lasts at most 1.5× the longest one in the library.
- **Stage counter (Mobs)**: the "Current 1/2" text under the pause button. Fights with mobs before the boss have 2 stages: 1/2 is the mobs, 2/2 the boss. A boss-only fight shows 1/1. It's read during the scan too, and the preview shows it ("Stage 1/2 → Mobs"). Frames of an earlier stage can only be **Mobs**, Phase 1 starts when the counter turns to the last stage, and a 1/1 fight never gets Mobs. It knows 1/1, 1/2 and 2/2 (templates in `phases.py`); any other count is ignored.
- **💾 Save to library** (Ctrl+S) stores the labels and the scan data in `study/library/<PRESET>/`, so they're still there if the video is moved or deleted.
- **Detection**: opening a new video detects its phases from all the library videos of that preset. Each frame is compared with the labelled frames, and phases must follow the order seen in the library and last about half their shortest labelled length, so a 3 s ult doesn't count as a Transition. The thin row under your phases shows the detection, and the preview shows the top guesses for the current frame. **⤵ Use detected** copies it into your phases.
- **Library** shows the videos saved for the preset in place of the frame: click one to open it (a moved video opens from its saved scan,
  without pictures), the bin button sends its labels to the Recycle Bin (the video isn't touched), and **Check accuracy** detects each
  saved video from the *other* ones and shows how much it got right. It gets better with every video you save: label a new recording
  whenever detection misses.
- `main.py --phases video.mkv -p SUPERSTRING` prints the detected phases without the window.
- `study/cache/` only holds thumbnails and is safe to delete.

## Rules
All in **rules.json**: edit them with ✎ on the Clips / Music pages, or in any editor. Settings files (rules.json, user_settings.json,
the recorder's config, the Template Generator's descriptions.json) are **watched**: a change is used within a second, no reload
button. A file that can't be read is reported in Notices and the last good version stays in use. The order they're checked in:
1. `name_rules`: cuts written in the file name, e.g. `boss_cut5-15.mkv` keeps 5s to 15s, `clip_10s.mkv` keeps the first 10s.
2. The preset's `rules`.
3. `fallback_rules`: the full clip.

Rule fields: `match` / `regex`, `section`, `start`, `end` (negative = from the end), `duration`, `mute`, `speed`, `volume`. Each preset can also override settings (fade, resolution…).

### Music
- **🎵 Pick…** (Music list) opens your music library folder, subfolders included, with search and a ▶ Listen button. You add tracks to the playlist and order them there; it shows the picked length next to the content length.
- **Repeat** per track (picker column; double-click it or use "Repeat selected"): 1×–4×, or **Loop to fill**, which repeats that track to cover whatever time the other tracks leave. Also settable in rules as `"repeat": 2` or `"repeat": "fill"`.
- The playlist is remembered per preset (in `user_settings.json`). Opening a recording folder adds that folder's own audio (e.g. the Intro_Outro theme) plus the last playlist of its preset.
- Rules with `"section": "music"` cut each music track by name, for example start at `"0:30"` and use 60 s at volume 0.8.
- A preset's `"music"` block sets the mix:
  - `volume`: music level
  - `during`: where it plays (all / content / intro+content / content+outro)
  - `loop`, `fade_in`, `fade_out`
  - `per_clip`: one content track per content clip, faded out at the clip's end (the Music page's **One track per clip**)
  - `duck`: sidechain, so the music dips while the clips have sound
  - `loudness_lufs`: final loudness, −14 = YouTube; a limiter keeps peaks below −1 dB
- See SUPERSTRING in rules.json for an example.

Uses the ffmpeg on PATH if there is one, otherwise the copy bundled with `imageio-ffmpeg`.

## 🎵 Music Video
A song and some videos become one video: the cuts land on the song's beats, a circle visualizer pulses around your logo, and the
lyrics are shown with the sung word lit. Steps (left bar):
- **Song**: pick a song of the music library (the folder the Music step uses; **Folder…** changes it, **Other file…** takes any
  file). Its tempo, beats, bars and loud parts are found by themselves (about 10 s, then cached).
- **Videos**: **Add videos…** / **Add a folder…**: recordings, compilations, trailers. Each video is studied once (cached): its scenes,
  how lively each moment is, sharpness, colour, and black bars baked into the picture (they are cut off). Dark and flat stretches
  (loading, fades) are never used. The ✕ on a row or **Remove all** takes videos off the list (the files stay where they are);
  the plan is made again once you stop clicking. Scroll the list with the wheel.
- **Lyrics**: looked up on [lrclib.net](https://lrclib.net) by the song's title and length, and saved as a `.lrc` next to the song
  (read from there next time). Not found: paste the lyrics in the box (one line per sung line) and press **Tap along**: the song
  plays and you press **Space** as each line starts (**Esc** stops and keeps the lines tapped so far). **Guess times** spreads the
  lines over the song instead (a rough start). **− / + 0.1 s / 0.5 s** move every line. The **timeline** shows each line as a
  block over the song's loudness and beats: drag its middle to move it, an end to change when it starts or stops (a line never
  runs over the next one); the strip on top is the whole song (press or drag to jump), wheel scrolls, Ctrl + wheel zooms.
  **▶ Play** plays the song from the chosen line (or where you clicked) with a moving playhead; while it plays, **Space** starts
  the chosen line now and chooses the next one. A time or a word can also be edited in the box. Everything is saved to the
  `.lrc` by itself. **No lyrics** marks an instrumental.
- **Plan**: the cuts. Loud parts cut every beat or two, quiet parts every bar (**Pace**: Calm / Normal / Fast). Lively scenes go
  to loud parts, calm ones to quiet parts, the sharpest and most colourful first, never the same moment twice, the videos in turn.
  The top strip is the whole song (click to move the close-up, or use the wheel); the close-up shows each cut's picture, the
  beats and the lyrics. Click a cut: **Swap** (another piece), **Lock** (kept by **Shuffle** and pace changes), **Watch here**
  (a small 12 s preview in your video player).
- **Look**: a still of the result at **Preview at**, redrawn after each change. Under it: **Flash** (on bar starts in loud
  parts), **Punch** (a small zoom on each loud beat) and **Cinema bars** (black bands top and bottom, so the picture is 2.39:1
  like a film, `cinema.aspect` in styles.json; the lyrics then sit in the bottom band, beside the visualizer). **Drag the
  visualizer or the lyrics on the preview** to put them anywhere (they snap to the middle; a click without dragging opens their
  tab). On the right, four tabs:
  - **Visualizer**: place (**Free (drag)**, with **Across** / **Height** sliders, or **Bottom left** / **Bottom right**), shape (**Bars**, **Blocks**, **Dots**, **Wave**),
    colours (**One**; **Gradient**, colour 1 at the bottom to colour 2 at the top; **By level**, quiet bars colour 1 and loud
    ones colour 2; **Rainbow**, turning slowly), size, bar length, number of bars, height (centred only), glow, pulse (on
    beats), shade (a soft dark disc so the bars read on bright scenes), ring. **+** after the swatches picks any colour.
  - **Logo**: **Choose…** any picture (cropped to a circle, inside the visualizer; without one, a plain disc), spin, size,
    **Beat bump** (how much it grows on each beat, more in loud parts) and **Bar kick** (a harder hit on each bar's first beat).
    **Shown From / Until** (with **Here** = the preview's time) and **Fade**: when the visualizer and logo are on screen.
  - **Lyrics**: text colour, sung-word colour, size, place (**Auto**: the bottom cinema bar, else at **Height**; **Free (drag)**:
    anywhere, with **Across** / **Height**); **When**: shown before it is sung, kept after
    it ends, fade. Each line's own times are on the Lyrics page. Impact, no outline (`lyrics.font` / `lyrics.outline`).
    **Motion** (next to **Text**) moves the lyrics with the music: a style (**Plain**: no motion; **Clean**, **Kinetic**,
    **Neon**, **Impact**: `lyric_styles` in styles.json), then **Enter** (Fade; Rise and Zoom, word after word; Sung, each word
    when it is sung), **Word pop** (a word grows as it is sung), **Beat bump**, **Glow** (behind the sung words, stronger in
    loud parts) and **Shake** (a jolt on each bar's first beat, loud parts only). These lyrics are written as an ASS subtitle file
    that ffmpeg draws (libass, in the usual "full" ffmpeg builds); without libass they are drawn plainly.
  - **Video**: 1080p / 1440p / 4K, 30 / 60 fps, quality.
  Double-click a slider to go back to its default.
- **Render**: the name (pre-filled from the song's title), saved in the render folder (Settings › Folders) under
  `Music Video\`; an existing file is never overwritten (`_2`, `_3`…). The GPU encodes when there is one (AV1 on RTX 40+, else
  HEVC). A 4-minute song at 1080p60 takes about 6–7 minutes.

Defaults of the look are in `musicvideo\styles.json` (sizes are fractions of the picture, so any resolution works); your changes
and each song's plan are kept in `musicvideo.json`. Song and video studies are cached in `study\cache\mv\` (safe to delete).

## 📈 Score History
**Score History** in the mode switcher. Every video finished on the Done step (**It's done · Clean up**) adds a line to
`history.json` at the root (yours, not shared): date, preset, title, each fight's boss and score (or cycles), the total and the
YouTube link once published. The left bar lists the presets; the page shows each boss with its best and last score and a small chart
of every run (gold dot: the best), and the latest videos on the right. It follows the file: no reload needed.

## 🗓 This week
**This week** in the mode switcher. Per game (left bar), each recurring content with the time left until its round ends or
resets, the end date in your local time, and whether a video of it is done for the current round (✓ + its title, read from
`history.json`: a finished video of the content's preset dated after the round started) or not yet. Between two rounds (a content with **Opens** times) it says *Done last round* / *Last round: not done*, dimmed. The rounds come from
`calendar.json` at the root: per game a server time zone (`utc_offset`) and contents that end on weekdays + times
(`"every": "week"`, `"ends": ["Wed 22:00", "Sun 22:00"]`; add `"starts": ["Mon 15:00"]` when it opens at a set time
and is closed in between: the page then shows *next opens in*) or turn every N days from a known round start
(`"every": "days"`, `"start"`, `"days"` (6 weeks = 42), `"at"`). In **Edit calendar** a row shows only the columns of its kind:
**Opens** / **Closes** for *week*, **A round started on** / **Lasts (days)** / **At** for *days*, and **Remind on** for both. The shipped times are guesses, tagged **check the time** until you untick
**Check**. Edit everything with **Edit calendar** (a round with no start date has a link to it): nothing to type for the days and times (a weekday + time picker for when a round ends, a month grid for a round start, ‹ › for the hour); the page follows the file and
counts down once a minute.

**New-round reminders**: when a round has been open for 30 minutes (Superstring resetting at 18:00 → 18:30), or as soon as the
PC wakes up after that, Honkai Studio opens its **New round** panel over the app, or centred on the screen from the background
watcher (see Start with Windows), and the Recorder's tray menu lists the round. The Recorder shows a plain Windows notification
only when neither the app nor the watcher is running (the panel: each round and until when it's open; **Got it** or Enter, **Remind me in 60 min** or Esc). Without an answer it comes back every hour, but only on the day the round comes out: from midnight on it stops. **Got it** in either place (the tray menu's
**✓ Got it: new round of …**, or Got it in Honkai Studio) stops it for that round; a video of the round finished on the Done step
counts as got it. Never while the Recorder is recording (it would be in the video): it waits for the end
(the Recorder holds a `HonkaiRecorder.Recording` mutex while it records). Set it in **Edit
calendar → Reminders of a new round** (on/off, minutes after the start, minutes between reminders); a content's `"remind_after"`
in `calendar.json` overrides the minutes for it. A round playable on several days can be reminded on each of them: **Remind on** in its Edit calendar row (weekday + time picker; empty = once, when it opens), `"remind": ["Tue 04:30", "Wed 04:30", "Thu 04:30"]` in `calendar.json` (server times; Memorial Arena ships with these three days). Each day then reminds once (again every hour that day until **Got it**, which only stops that day's reminder); a finished video of the round stops them all. What was reminded / confirmed is kept in `reminders.json` (yours, not shared).

**Start with Windows** (same Reminders form): reminds you even when Honkai Studio and the Recorder are closed. It adds a small
background watcher (`pythonw main.py --reminders`, no window, nearly no CPU) to your Windows sign-in (the user's Run key, so no
admin rights; Task Manager → Startup apps lists it as *Honkai Studio reminders*) and starts it right away. It shows the same
**New round** panel, centred on the screen, and stays quiet while the Honkai Studio window is open. Turn the switch off to remove it
(an already running watcher stops at the next sign-in, or end `pythonw.exe` in Task Manager).

## Checking a change
There is no test suite. `.venv\Scripts\python tools\check.py` compiles every `.py`, then reads your test files again and lists what
reads differently from last time. The test files are listed in `checks.json` (made on the first run; yours, not shared):
`"identify"` = recordings (files or folders), `"charsheet"` = character cards. `--save` keeps the current readings as the expected ones.
Recordings listed there are never sent to the Recycle Bin by the Done step.

## Library

One picture library per game: `Template_Generator\games\<GAME>\library.json` lists the entries, their pictures are in
`pictures\<kind>\<style>\` (a style = how the picture looks in one template: card portrait, Memorial tile, thumbnail…).
The Library mode shows one tab per kind and a grid of entries (search box at the top). Click an entry to:
- set its **name**, **short name** and **YouTube tags** (saved when you leave the field), its **type** (QUA, MECH…; Star Rail:
  Physical, Fire…) and, for Hi3rd characters, its **default weapon and stigmata** (click, then pick one in the grid);
- sort its **pictures**: click one to show it, then **Make default** (★ = the first of that style), **Own entry** (it becomes
  an entry of its own) or **Recycle picture**;
- **Add picture…** (or Ctrl+V to paste one) into the style shown next to *Add / paste as* (‹ › to change it);
- **Merge into…** another entry: for two spellings of one character (its pictures and tags move over); **Recycle** removes
  the entry.

A boss entry can also list its **`"titles"`**: its name as the game writes it above the life bar (`"titles": ["Alloy
Mechatron: King Pom-Pom"]`, edited in `library.json`). Recordings are matched with them word by word, so a half-read
title still finds its boss and stray OCR text is never used as a name.

Every change is saved at once; editing `library.json` by hand works too (it is read again by itself). Nothing is deleted
for good: pictures go to the Recycle Bin. Small copies for the grid are cached in `games\<GAME>\.thumbs` (safe to delete).

The library was first filled from the GIMP templates with
`.venv\Scripts\python -m Template_Generator.library.extract` (what to take from each template: `library\extract.json`).
Running it again only adds pictures it hasn't seen and keeps your edits.

### Pictures from the game (Hi3rd and Star Rail)

Game pictures can be taken from your own game install with the AnimeStudio CLI (downloaded on first use):
- **Honkai Impact 3rd**: battlesuit cards, stigmata, weapons, Astral Ops, quest boss icons. It reads two folders, shown
  in **Settings › Folders**: **Honkai Impact 3rd folder** (found from HoYoPlay; its `BH3_Data\StreamingAssets\Asb\pc`
  bundles are read) and **Honkai Impact 3rd data cache** (`%USERPROFILE%\AppData\LocalLow\miHoYo\Honkai Impact 3rd\Data\data`,
  where the picture names come from; start the game once so it exists). Battlesuits (with their character), stigmata
  (with their set) and weapons are named.
- **Star Rail**: character splash art (skins too), light cones, relics, medals, story CGs. It reads one folder,
  **Honkai: Star Rail folder** (found from HoYoPlay): the `StarRail_Data\StreamingAssets\Asb\Windows` bundles, and the names
  from `StarRail_Data\Persistent\DesignData\Windows` (its English text map and the avatar, light cone, relic and medal
  tables, found by content). **Characters**, **light cones**, **relics** (one folder per set, each piece with its name
  and slot) and **medals** (named after their challenge group) are named; story CGs are sorted by folder. The first
  update first indexes all the bundles (an asset map, kept in `animestudio\work\maps\` and rebuilt only when the game's
  bundles change), so it takes longer; later ones reuse it.

The folders are detected; **Change…** picks another one (kept in `user_settings.json`), **Default** goes back to the
detected one. Nothing in the game folders is changed.

In the Library mode, **From game** (next to *Entries*, by the title) shows them:
- **Update from game** (yellow button the first time, then *Update* on the right) extracts, names and sorts the pictures
  (a few minutes). Its progress shows in the panel; **Cancel** stops it and keeps the pictures from before. If a folder
  isn't found, the message says so and **Settings › Folders** opens the right page. The line next to the button says when
  the pictures were last updated and how many there are.
- The game pills by the title choose the game. One tab per category (Hi3rd: Battlesuits, Stigmata, Weapons, Astral Ops,
  Boss icons; Star Rail: Characters, Light cones, Relics, Medals, Story CGs; plus Unsorted: the folders of the staging
  library, named in `animestudio\games.json` › `staging`), a search box (Ctrl+F) and the grid; each tile shows the
  picture's name from the game (and its character or set).
- **NEW** marks the pictures that weren't there at the update before, and the **New** tab lists only them.
- Choose an entry in *Entries* first: back in From game, the **★ tab** (gold, named after the entry) lists the pictures
  that fit its name or short name (character, set or picture name; case, spaces and close spellings don't matter).
- Click a picture: the bar under the grid offers **Add to <entry>** (into the style shown next to it, ‹ › to change it;
  pre-filled with the entry's own style), **Add to…** (the grid lists the entries of the matching kind: click one) and
  **New entry** (named after the character / set / picture, of the kind `games.json` gives the category, e.g.
  battlesuits and Star Rail characters → Characters, story CGs → Splash art; if an entry of that name is already there
  the picture goes to it). Categories without a kind (light cones, relics, medals) still work with **Add to…**; their
  **New entry** is named after the light cone, the relic set or the medal's group.

Pictures are **copied** into `Template_Generator\games\<GAME>\pictures\` like any added picture; the staging files are never
moved or deleted. Recycle picture undoes an add. Small copies for the grid are cached in `animestudio\work\.thumbs`.

From the command line: `.\.venv\Scripts\python -m animestudio update HI3` or `update HSR` (`--game-folder DIR` to
override; `--cache DIR` for HI3). It extracts into `animestudio\work\` and builds a sorted, named staging library in
`animestudio\work\library\` (with `index.json`; each game's pictures before its last update are kept in `index.prev.json`,
for NEW). Both games share that folder: an update replaces only its own game's pictures and the other game's stay. It is
rebuilt on each run, is separate from `library.json` and is re-read by the Library mode by itself.

## 🧩 Cards without GIMP (starter pack)

No GIMP, no `.xcf` and no game art? Cards still work out of the box. `Template_Generator\templates\` ships a starter
template for each mode, drawn only with shapes, gradients, frosted panels and Windows fonts (Bahnschrift), rendered with
Pillow:

| Template | Mode | Picture slots | Texts | Saved as |
|---|---|---|---|---|
| Starter Superstring | Superstring (Hi3rd) | 3 valkyries, boss, Astral Op | names, ranks, boss name, weather, difficulty, score | `<difficulty>_<boss>_<weather>_<score>.png` |
| Starter Memorial | Memorial Arena (Hi3rd) | per fight: 3 valkyries, Astral Op, boss | names, ranks, boss name and rank, score | `<boss>_<score>_…` (3 fights) |
| Starter Starward | Starward (Star Rail) | game mode badge, 3 characters, 3 bosses | game mode, title, per fight score and cost | `<mode>_Starward_<n>.png` + `.jpg` |
| Starter Anomaly | Anomaly (Star Rail) | 3 splash arts, King | title, version / week, King, cycles | `Anomaly Arbitration_<ISO week>.png` + `.jpg` |
| Starter Thumbnail | YouTube thumbnail, 1280×720 (Hi3rd) | character, boss | rank, score, boss / difficulty | `Thumbnail_<boss>_<n>.jpg` |

They are pre-filled like the GIMP ones: scores, boss names, cycles and the game mode from the recordings, the version /
week / King from `descriptions.json`, and a boss picture when the Library has an entry of that name. An empty slot shows
a dark panel with a faint label, so a card made before you have any pictures still looks finished.

**Fill the Library with your own pictures** (Library mode, no `.xcf` needed):
- **New** (+) in the kind's tab (Characters, Bosses, Splash art…) makes an entry: type its name;
- **Add picture…** or **Ctrl+V** (a picture copied from a browser or a screenshot tool) adds it to the entry;
- or straight from the Card page: click an empty slot, then **New picture…** / **Paste picture**;
- **From game** (Hi3rd and Star Rail): the pictures of your installed game, see
  [Pictures from the game](#pictures-from-the-game-hi3rd-and-star-rail).

**Customise them** in the **Template Editor** mode: move and resize boxes, change fonts and colours, the shapes'
colour, corners and frosting (**Used for** picks the mode whose Card step uses the template). The starter templates are
plain `template.json` files (format: [docs/template-format.md](docs/template-format.md)); `git checkout` brings one back.

## 🧩 Templates without GIMP

A template can also be a folder `Template_Generator\templates\<Name>\` with a `template.json` and its pictures: no
`.xcf`, no code. It shows up as a tab of the Card page after the GIMP templates, with one column per picture slot
(Library picker, New picture… / Paste picture, Size / Across / Down / Flip / Look pills) and its texts under their
column or in the row under the columns. **Generate** renders it with Pillow in a few seconds, names it from its
`output.name` pattern (`{title_text}_{date}`…) and, with `"description": true`, writes the YouTube `.txt` like the
others. The format is in [docs/template-format.md](docs/template-format.md); `Example_Three` is a sample (three
characters with name and score, a title, a logo; its pictures are drawn, no game art). Your own template folders
are kept out of git (they hold game art). Draw them in the **Template Editor** mode below.

## ✏️ Template Editor

Draws the templates above without GIMP. **Left:** your templates, **+ New template** (size, game, and a start: a
blank card, a picture, or one of your GIMP templates as it is set on its tab, which becomes the background picture),
then the template's layers, top first (click to select; up / down, hide, remove). **Middle:** the card as Generate
makes it, with Library pictures of each slot's kind in the slots (‹ › shows others). **+ Picture slot**, **+ Text** and
**+ Image…** add layers. Click a box to select it, drag it to move it, drag a corner to resize it: it snaps to the card's
edges and middle and to the other boxes (hold Alt not to snap); arrows nudge by 1 px, Shift+arrows by 10. **Right:** the
selected layer's settings (id, label, box, and per type: kind of Library pictures, fit, alignment, look, the text its
name fills, Card page row; or font, size, colour, alignment, lines, capitals, outline, shadow, the column it is typed
under), or with **The template itself** selected: title, game, size, background, output name, numbering, format, .jpg
copy, description, Open folder, Recycle template. Every change is saved to `template.json` at once; **Undo** / Ctrl+Z
goes back. Renaming a layer also renames it where other layers and the output name use it. Pictures you add are copied
into the template's folder; a removed template goes to the Recycle Bin.


## 🎨 Looks

The filters given to pictures put into a card (uploads: characters, bosses, the King, logos) and the looks made of
them, all in `Template_Generator\filters.json`. Left: the looks, then the filters (**+ New look**, **+ New filter**).
Middle: a Library picture (Hi3rd / Star Rail, ‹ › for another) with the selected look or filter, worked at card size
(~900 px) and shown smaller. Right: the selected one.
- A **look** = colour filters in order, then shadows / glows / outlines in order: **+ Add**, ▲ ▼, ✕; click a filter's
  name to open it. A Card page column names its look in `mode.json` (`upload` → `look`); its Look pills pick another.
- Filters: **Colour adjust** (hue, saturation, lightness, brightness, contrast), **Colourize** (one colour, keeping
  lights and darks; strength), **Gradient map** (the picture's brightness mapped on colour stops; strength),
  **Inner glow** (colour along the inside of the edge; size, opacity), **Shadow / Glow / Outline** (GIMP's Drop Shadow:
  offset, blur, spread, colour, opacity; Glow = no offset, Outline = spread with a sharp edge), and the **curves**
  imported from GIMP (read only here: `python -m Template_Generator.filters import-curve "<name>"`).
- Colours: type `#rrggbb`, click a swatch, or **Pick…**. Double-click a slider: back to its default.
- The name field renames it in filters.json and in every `mode.json` that names it. **Delete** only works for what no
  look or template uses; **Duplicate** copies it.
- Colour filters change the picture itself (a copy cached in `kits\_looks`), so GIMP and Pillow cards look the same;
  shadows are drawn by the renderers. Every change is saved at once and the file is watched.

## Look
- Colours: top of `videomaker\theme.py` (same night/violet/gold palette as the Template Generator).
- Icon: `.venv\Scripts\python tools\make_icon.py <picture.png>` writes `icons\video_maker.ico`, used by every window and the taskbar.
- Shortcut: `powershell -ExecutionPolicy Bypass -File tools\make_shortcut.ps1` creates **Honkai Studio.lnk** here and in the Start menu (pin either one to the taskbar; `-Icon some.ico` uses your own icon). Run it again if the folder moves.
