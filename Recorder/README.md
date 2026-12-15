# Honkai Recorder

Lightweight ShadowPlay-style recorder for Windows: instant replay + manual recording, GPU-encoded,
works with any game (captures the display, not the game), outputs 16:9 1440p from a 16:10 screen.

## How it keeps FPS high
* **ddagrab** (Desktop Duplication API) grabs frames directly in GPU memory.
* **NVENC** encodes on the GPU's dedicated video chip, not the 3D cores the game uses.
* 16:10 -> 16:9 is done by cropping *at capture* (2560x1600 -> 2560x1440): no scaling pass.
* Instant replay and recording share one encode (rolling 2 s MPEG-TS segments), so starting a
  recording costs nothing extra.

## Setup
1. `winget install Gyan.FFmpeg` (or drop `ffmpeg.exe` in `ffmpeg\bin\`).
2. Run `setup.bat` once (Python environment + "Honkai Recorder" shortcuts on the Desktop and Start menu), then launch from the shortcut.
3. The tray icon shows a status dot: none = idle, green = instant replay, red = recording.

| Hotkey | Action |
|---|---|
| Alt+F10 | Save last 2 minutes |
| Alt+F9 | Start / stop recording |
| Alt+Shift+F10 | Instant replay on / off |

If the NVIDIA overlay is installed it may own these keys; change them in `config.json`.

## Settings (`config.json`, created on first run)
* `aspect_mode`: `window` (default: follows your game window; a window of another shape, e.g. fullscreen 2560x1600
  on a 16:10 screen, keeps its 16:9 middle where the game draws, no black bars), `crop`, `fit` (black bars), `stretch`, `native`
* `game_process`: list of game exe names to track, e.g. `["StarRail", "GenshinImpact"]`
* `crop_offset_y`: `-1` centred; `0` keeps the top of the screen; `160` keeps the bottom
* `codec`: `hevc` (default), `h264`, `av1`; `quality`: 16-23 (lower = better), `max_bitrate_mbps`
* `replay_seconds`, `fps`, `record_microphone`, volumes, `audio_offset_ms`
* Sound is kept in a 300 ms cushion so a busy PC (game + capture + encoder) doesn't put short silences in the
  recording; the cushion's delay is taken back, so picture and sound stay in sync. `app.log` says how many times
  the sound ran out ("audio: N dropout(s)"), once a minute while recording.
* `capture_mode`: `auto` tries zero-copy first, then falls back to copying through RAM (needed when
  the laptop panel is driven by the Intel iGPU; set NVIDIA "dGPU only"/MUX mode for best performance).

Games must run **borderless / windowed fullscreen** for desktop capture (most modern games default to it).
Clips go to `<output_dir>\<game exe>\` (here `Videos\BH3`, `Videos\StarRail`). Logs: `app.log`.

## Video Maker link
* Each saved clip gets a `<clip>.json` next to it (game, kind, start time, length), written once the video is
  complete. Video Maker's **Recordings** window watches the game folder and reads a take as soon as its
  `.json` appears (boss, score, team), so it is ready when you stop playing.
* Tray menu **Open Recordings (Video Maker)**, or double-click the tray icon: opens that window on the folder of
  the last game recorded. `video_maker_dir` in `config.json` says where Video Maker is (default: next to this folder).
