"""Configuration loading / saving. Settings live in config.json next to the app."""
import json
import logging
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS = {
    # Path to ffmpeg.exe. Empty = auto-detect (./ffmpeg/bin, PATH, winget).
    "ffmpeg_path": "",
    "output_dir": str(Path.home() / "Videos" / "Honkai Recorder"),
    # Put clips in a sub-folder named after the app in the foreground (like ShadowPlay's per-game folders).
    "organize_by_app": True,
    # Honkai Studio's folder: the tray's "Open Recordings" starts its Recordings window there.
    "video_maker_dir": str(APP_DIR.parent),
    # Where rolling buffer segments are stored. Empty = system temp folder.
    "temp_dir": "",

    # --- Video ---
    "monitor_index": 0,          # 0 = primary display
    "fps": 60,
    # Output frame. 0 = from the screen (detect.py): the screen's size when it is 16:9, else its largest 16:9 area
    # (a 2560x1600 screen gives 2560x1440: native quality, zero scaling cost). Set both to force a size.
    "output_width": 0,
    "output_height": 0,
    # window  = find the game window whose inner (client) area is output_width x output_height
    #           (e.g. a 2560x1440 windowed game) and capture exactly that area, wherever it sits.
    #           Follows the window if you move it. Until a window is found, behaves like "crop".
    # crop    = cut top/bottom (or sides) to reach 16:9, scale only if the crop isn't already the output size
    # fit     = whole screen, scaled down with black bars on the sides
    # stretch = whole screen squashed to 16:9
    # native  = record the screen as-is, ignore output_width/height
    "aspect_mode": "window",
    "crop_offset_y": -1,         # -1 = centered crop; 0 = keep top, cut 160 px at bottom, etc.
    # window mode: optionally only track these games' exe names (any window size), e.g.
    # ["StarRail", "GenshinImpact", "ZenlessZoneZero"]. Empty = any window whose inner size
    # matches output_width x output_height.
    "game_process": [],
    # h264 plays everywhere. hevc/av1 give ~30-50% smaller files but Windows needs the
    # "HEVC/AV1 Video Extensions" from the Microsoft Store to play them (VLC plays all).
    "codec": "h264",
    # auto = the graphics card's encoder (NVIDIA nvenc, AMD amf, Intel qsv) when FFmpeg has it and it starts, else cpu.
    # Or force one: nvenc | amf | qsv | cpu (libx264/libx265/libsvtav1).
    "encoder": "auto",
    "quality": 20,               # constant quality, lower = better (16 = near lossless, 23 = smaller)
    "max_bitrate_mbps": 80,
    "preset": "p5",              # nvenc only: p1 (fastest) .. p7 (best)
    "draw_mouse": True,
    # auto: try GPU zero-copy, fall back to copying frames through system RAM
    # (needed on some hybrid Intel+NVIDIA laptops). Or force "zerocopy" / "download".
    "capture_mode": "auto",
    # After each save, count the clip's different frames per second ("unique_fps" in its .json) and warn when it is
    # below this share of fps (0.92 x 60 = 55): the game or the capture couldn't keep the frame rate. 0 = no check.
    "frame_check_ratio": 0.92,

    # --- Instant replay ---
    "replay_enabled_on_start": True,
    "replay_seconds": 120,
    "segment_seconds": 2,

    # --- Audio ---
    "record_system_audio": True,
    "record_microphone": False,
    "microphone_device": "",     # substring of the device name; empty = default mic
    "system_volume": 1.0,
    "microphone_volume": 1.0,
    "audio_bitrate_kbps": 192,
    "audio_offset_ms": 0,        # positive = delay audio, if you notice A/V drift

    # --- Hotkeys (same defaults as ShadowPlay: change them if the NVIDIA overlay is on) ---
    # Edited in Honkai Studio (Settings > Recorder); a running Recorder picks changes up within a few seconds.
    "hotkeys": {
        "save_replay": "alt+f10",
        "toggle_record": "alt+f9",
        "toggle_replay": "alt+shift+f10",
    },

    # Pop-ups and sounds are captured in your videos (screen + system audio), so they are off.
    # Errors always show. A saved clip makes the tray dot flash blue instead.
    "notifications": False,
    "sounds": False,
}


def _merge(defaults: dict, user: dict) -> dict:
    out = dict(defaults)
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(defaults.get(k), dict):
            out[k] = _merge(defaults[k], v)
        else:
            out[k] = v
    return out


CONFIG_ERROR = ""  # set when config.json can't be parsed, so the app can show it


def load_config() -> dict:
    global CONFIG_ERROR
    user = {}
    if CONFIG_PATH.exists():
        try:
            user = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except Exception as e:  # keep running with defaults, but don't overwrite the broken file
            CONFIG_ERROR = str(e)
            logging.error("config.json is invalid (%s); using defaults", e)
            return dict(DEFAULTS)
    cfg = _merge(DEFAULTS, user)
    if cfg != user:
        save_config(cfg)  # write back so new options become visible to the user
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=4), encoding="utf-8")
