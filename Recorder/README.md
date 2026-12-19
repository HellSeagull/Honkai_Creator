# Honkai Recorder

Lightweight ShadowPlay-style recorder for Windows: instant replay + manual recording, GPU-encoded,
works with any game (captures the display, not the game), outputs 16:9 1440p from a 16:10 screen.

## How it keeps FPS high
* **ddagrab** (Desktop Duplication API) grabs frames directly in GPU memory.
* **NVENC** encodes on the GPU's dedicated video chip, not the 3D cores the game uses.
* 16:10 -> 16:9 is done by cropping *at capture* (2560x1600 -> 2560x1440): no scaling pass. The output size comes from
  the screen (`detect.py`): the screen's size when it is 16:9, else its largest 16:9 area.
* Instant replay and recording share one encode (rolling 2 s MPEG-TS segments), so starting a
  recording costs nothing extra.
* The sound is stamped with the time it reaches FFmpeg (300 ms after it was heard, see the cushion below) and moved
  back by those 300 ms when the clip is saved. Stamped 300 ms back while capturing, it made FFmpeg pause the screen
  grab to wait for the sound, and about a third of the frames came out as repeats (~42 real fps in a 60 fps file).

## Frame check (judder warning)
After each save the Recorder samples three 4 s pieces of the clip in the background (low priority, a few seconds)
and counts how many *different* pictures per second it really holds. The result goes into the clip's `.json` as
`"unique_fps"` (next to `"fps"`) and into `app.log` ("Frame check ..."). Below `frame_check_ratio` x `fps`
(default 0.92 x 60 = 55) a warning pops up (at most once every 10 minutes): the game or the capture couldn't keep
the frame rate, and the video will judder. Clips with too little movement (a menu, a pause) are not judged.

If it warns:
* Check the game's own FPS setting (60 or more; Star Rail: Settings > Graphics > FPS) and lower heavy graphics
  options (render scale, shadows, reflections) until the game stays above 60.
* Laptops with an Intel/AMD iGPU + NVIDIA dGPU: plug in the charger and switch the display to **dGPU only / MUX**
  mode (the vendor's control app, or NVIDIA Control Panel > Manage Display Mode) so the game, the screen grab and
  NVENC all run on the NVIDIA GPU. On "Optimus" mode the screen belongs to the iGPU and every frame is copied across.
* A high refresh rate panel (165-240 Hz) is fine: the capture takes 60 of them per second.

## Setup
1. `winget install Gyan.FFmpeg` (or drop `ffmpeg.exe` in `ffmpeg\bin\`).
2. Run `setup.bat` once (Python environment + "Honkai Recorder" shortcuts on the Desktop and Start menu), then launch from the shortcut.
3. The tray icon shows a status dot: none = idle, green = instant replay, red = recording.

| Hotkey | Action |
|---|---|
| Alt+F10 | Save last 2 minutes |
| Alt+F9 | Start / stop recording |
| Alt+Shift+F10 | Instant replay on / off |

If the NVIDIA overlay is installed it owns these keys: change them in **Honkai Studio › Settings › Recorder** (click
**Change…**, press the keys; it warns about the NVIDIA overlay's / Windows Game Bar's keys and duplicates). They are written
to `config.json` `hotkeys`; a running Recorder registers the new ones within a few seconds (a Recorder started before
this version needs one restart).

## Settings (`config.json`, created on first run)
* `aspect_mode`: `window` (default: follows your game window; a window of another shape, e.g. fullscreen 2560x1600
  on a 16:10 screen, keeps its 16:9 middle where the game draws, no black bars), `crop`, `fit` (black bars), `stretch`, `native`
* `game_process`: list of game exe names to track, e.g. `["StarRail", "GenshinImpact"]` (Honkai Studio's Setup /
  Settings › Recorder fill it from the games you pick)
* `output_width` / `output_height`: `0` (default) = from the screen (see above); set both to force a size
* `encoder`: `auto` (default) = the graphics card's encoder when ffmpeg has it and a test frame encodes: NVIDIA `nvenc`,
  AMD `amf`, Intel `qsv` (a hybrid laptop's NVIDIA card first), else `cpu`. Or force `nvenc` / `amf` / `qsv` / `cpu`.
  `python detect.py` prints the screen and graphics cards found. `preset` is NVENC's only.
* `crop_offset_y`: `-1` centred; `0` keeps the top of the screen; `160` keeps the bottom
* `codec`: `hevc` (default), `h264`, `av1`; `quality`: 16-23 (lower = better), `max_bitrate_mbps`
* `replay_seconds`, `fps`, `record_microphone`, volumes, `audio_offset_ms`
* Picture and sound are both stamped with the real time they were captured, so they stay in sync whatever the
  capture's start-up delay (the screen grab starts 0.15-0.55 s after the sound, longer with a heavy game).
  Sound is kept in a 300 ms cushion so a busy PC (game + capture + encoder) doesn't put short silences in the
  recording. The cushion is held at 300 ms (playing up to 0.5 % faster or slower: the sound card's clock and the
  PC's never run at quite the same speed) and that delay is taken back exactly. `audio_offset_ms` is only for a
  fine correction (positive = sound later). `app.log` says, once a minute when something changed, how many times
  the sound ran out ("audio: N dropout(s)"), how much was nudged and the current cushion.
* `frame_check_ratio`: warn when a saved clip has fewer different frames per second than this share of `fps`
  (default `0.92`); `0` turns the frame check off.
* `capture_mode`: `auto` tries zero-copy first, then falls back to copying through RAM (needed when
  the laptop panel is driven by the Intel iGPU; set NVIDIA "dGPU only"/MUX mode for best performance).

Games must run **borderless / windowed fullscreen** for desktop capture (most modern games default to it).
Clips go to `<output_dir>\<game exe>\` (here `Videos\BH3`, `Videos\StarRail`). Logs: `app.log`.

## Video Maker link
* Each saved clip gets a `<clip>.json` next to it (game, kind, start time, length), written once the video is
  complete; a few seconds later the frame check adds `fps` and `unique_fps`. Video Maker's **Recordings** window watches the game folder and reads a take as soon as its
  `.json` appears (boss, score, team), so it is ready when you stop playing.
* Tray menu **Open Recordings (Video Maker)**, or double-click the tray icon: opens that window on the folder of
  the last game recorded. `video_maker_dir` in `config.json` says where Video Maker is (default: next to this folder).
