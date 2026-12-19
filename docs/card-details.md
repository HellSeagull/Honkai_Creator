# Card step: every option

The Card step in detail: Library columns, uploads, looks, face placement, pixel sizes, fast renderer. The short version is in the [README](../README.md#-card-step). Template file format: [template-format.md](template-format.md).

## Card step (in the same window)
Click **Card** in the left bar (or **Next: Card** when the run has no card yet). It is the Template Generator, inside this window:
- **Tabs from the recordings**: the run's card (MEMORIAL → `Template_MA_HD`, SUPERSTRING → `Template_Abyss_HD`, STARWARD →
  `Template_HSR_Starward`, ANOMALY → `HSR_Anomaly`) and, for Hi3rd, its thumbnail (`Template_Thumbnail_MA` / `Template_Thumbnail`).
  Before the recordings say which mode it is, every template of the game picked at the top right. The starter
  templates made for the mode (see [Cards without GIMP](../README.md#-cards-without-gimp-starter-pack)) are tabs too; with no `.xcf`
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
    Courbe Honkai. A column's `shadow` can be a list (applied in order). The **Looks** mode edits all of it (see [Looks](editor-and-looks.md#looks)), and each upload column has **Look** pills once it holds a picture: the template's look (default), another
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
- **Generate card** (or thumbnail) renders it (a few seconds without GIMP, see Fast renders below; ~20 s in GIMP), writes the YouTube `.txt`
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
