# User-friendly TODO

What a new user (a Honkai player and small content creator) needs before Honkai Studio works for someone other
than its author. From a customer-side review on 2026-12-15. Most important first.

## 1. Cards out of the box
- [x] Ship a **starter template pack with no game art** (frames, layout, picture slots, texts) as `template.json`
      templates, rendered with Pillow: one per preset (Superstring, Memorial, Starward, Anomaly) and one thumbnail.
- [x] Make the Card step say clearly what to do when a preset has no template yet (point to the starter pack or to
      the Template Editor) instead of showing an empty page.
- [x] Explain how to fill the Library from your own pictures when you have no `.xcf` to extract from.

## 2. Requirements said clearly
- [x] One "What you need" list at the top of the README: Windows 10/11, Python 3.12, ffmpeg (Recorder), GIMP 3
      (optional: what it adds), NVIDIA RTX 40+ for AV1 (otherwise x264), game language for the OCR.
- [x] Check for GIMP in the app and say "GIMP not found: Fast renderer only" instead of failing later.
      (Card page Output + Settings › Folders › GIMP 3 row; found in Program Files, LOCALAPPDATA, PATH or that folder.)
- [x] Check that the OCR works with the game / Windows in other languages (French, German, Chinese…), and say which
      ones are supported.
      Documented only: English game text + the en-US Windows OCR are required (Windows UI can be any language);
      Recordings says so when English OCR is missing. Reading other game languages (per-language words in JSON,
      translated boss names) is not done.
- [x] Say which servers (EU / NA / Asia…) and screen sizes are supported.
      Documented: 16:9 recordings at any size; This week = one server time zone per game (Europe shipped). The `[EU]`
      title tag is still in rules.json (section 5).

## 3. README for newcomers
- [x] A **Getting started in 10 minutes** section: install → first recording → first card → first video.
- [x] Screenshots of each step (README's Getting started and docs/guide.md, `docs/images/`): plain backdrop,
      starter template, empty Library, example clips and `H:\` paths, no game art.
- [ ] A short GIF or video of the full Recordings → Publish flow (same rules: no game art, no personal paths).
- [x] Move the very detailed parts (pixel sizes, shadow values, face ratios) to `docs/` and keep the README about
      what to click.
- [x] Mark YouTube upload as **optional** early on (the `.txt` + Copy tags work for uploading by hand).

## 4. First-run setup in the app
- [x] A first-run panel: which games, Recorder folders, channel link, intro / outro links, music folder, render
      folder: written to `user_settings.json`, nothing to edit by hand. (Settings › Setup, studio/setuppage.py +
      studio/firstrun.py; shown on a first run only, existing users are detected and never sent through it.)
      - The games choice drives the Recorder's `game_process` and which game folders Setup lists; the rest of the app
        still shows both games.
- [x] Recorder: detect the screen size and the GPU and choose the crop / encoder, rather than assuming 2560×1600 and
      NVIDIA. (Recorder/detect.py; `output_width`/`output_height` 0 and `encoder` "auto" are the new defaults, set
      values are kept as they are.)
      - AMD AMF arguments are untested on real AMD hardware (no AMD card here); Quick Sync was checked on an Intel iGPU.
- [x] Recorder hotkeys editable in the app (and warn when the NVIDIA overlay already uses Alt+F10 / Alt+F9).
      (Settings › Recorder and Setup step 2; the Recorder re-registers changed hotkeys without a restart.)
      - A combo the running Recorder itself holds doesn't reach the window while it runs (Windows gives global
        hotkeys to their owner), so re-pressing a current key does nothing.

## 5. No personal habits in the defaults
- [x] Server tag (`[EU]` in the Superstring title) as a setting, not in the title template (`{server_tag}`, Settings ›
      Presets / Setup › Channel, user_settings.json `server`).
- [x] Rename the French look names to English (or translatable) names: "Courbe Honkai", "Ombre Score", "Ombre Hi3",
      "Ombre Logo" (now Honkai curve, Score shadow, Hi3 shadow, Logo shadow; old names still resolve: filters.ALIASES).
- [x] The presets' titles, tags and descriptions as editable defaults in the app, not only in `rules.json` (Settings ›
      Presets, saved in user_settings.json `preset_texts` over rules.json's defaults).

## 6. Game data that keeps up with patches
- [x] Version / week (`description_vars`) found or suggested by itself (from the calendar or the recordings), not typed
      every patch. *(patch dates in each game's `gamedata.json`: version / week / round / King suggested for today, gold
      **Use** chip in the Template Generator values row, **This week › THIS PATCH › Use suggestions**, dates fixed in Edit
      calendar; a value never typed uses the suggestion. Not done: suggesting from a recording's own date.)*
- [x] Anomaly Knights, `tag_names` for new characters: one shared data file per game that can be updated (pulled from
      the repo) without touching your own settings. *(`Template_Generator/games/<GAME>/gamedata.json`; yours in
      `user_settings.json` `"game_data"`. Still in tracked `descriptions.json`: the boss / character lists and your
      current `"Values"`.)*
- [x] A "new character" flow from the app: name, other names, tags, picture, all in one place. *(Library › New: name,
      short name, other names, hashtags, YouTube tags, type, picture.)*

## 7. Simple and Advanced
- [x] A **Simple** mode list: Recordings → Card → Clips / Music → Render → Done / Publish, This week. *(Video Maker, This
      week, Settings; `SIMPLE` in `studio/switcher.py`, the only list.)*
- [x] **Advanced** (folded): Phase Study, Looks, Template Editor, Library, Card Maker, BG Remover, Music Video,
      Score History. *(+ Template Generator; every mode not in `SIMPLE`. Folded for a new user, unfolded for an existing
      one; state in `studio.json` `advanced_open`.)*

## 8. More games: left to forks
Honkai Studio stays Honkai Impact 3rd + Honkai: Star Rail. Other games (Genshin Impact, Zenless Zone Zero…) are up to
forks: the per-game JSON design is there for it, and `CONTRIBUTING.md` › *Add a game* outlines where each piece goes.

## 9. Public GitHub release
- [x] `LICENSE` file (MIT) + THIRD_PARTY_NOTICES.md (and credit nagadomi's MIT animeface cascade in a notices file).
- [x] `requirements.txt` for the root `.venv` (the libraries are only listed in `Honkai Studio.bat` now).
- [x] Screenshots / banner in the README (`docs/images/hero.png` under the pitch, one per Getting started step).
      Description and topics are drafted in `docs/releasing.md`, for the user to apply on GitHub.
- [x] `CONTRIBUTING.md`: how to run `tools\check.py`, how to add a preset or a game, what never to commit.
- [x] A release zip (`tools\make_release.py`, `docs/releasing.md`; the user makes the GitHub release) for people who don't use git.
