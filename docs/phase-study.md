# Phase Study (fight phases)

Details of the Phase Study mode. The short version is in the [README](../README.md#-phase-study).

## Phase Study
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
