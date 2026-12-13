"""Honkai Recorder - lightweight ShadowPlay-style recorder (instant replay + manual recording).

Runs in the system tray. Default hotkeys:
  Alt+F10        save the last N seconds (instant replay)
  Alt+F9         start / stop recording
  Alt+Shift+F10  turn instant replay on / off
"""
import ctypes
import logging
import os
import subprocess
import sys
import threading

from pathlib import Path

import pystray
from PIL import Image, ImageDraw

import config
from config import APP_DIR, CONFIG_PATH, load_config
from hotkeys import HotkeyManager
from recorder import CaptureEngine, find_ffmpeg

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    handlers=[logging.FileHandler(APP_DIR / "app.log", encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("app")


APP_NAME = "Honkai Recorder"
ICON_PNG = APP_DIR / "assets" / "icon_rounded.png"


def make_icon(color: str | None) -> Image.Image:
    """App picture with a status dot in the corner (none = idle)."""
    try:
        img = Image.open(ICON_PNG).convert("RGBA").resize((64, 64), Image.LANCZOS)
    except OSError:
        img = Image.new("RGBA", (64, 64), (32, 32, 36, 255))
    if color:
        d = ImageDraw.Draw(img)
        d.ellipse((38, 38, 63, 63), fill=(20, 20, 20, 255))
        d.ellipse((42, 42, 59, 59), fill=color)
    return img


ICONS = {"idle": make_icon(None), "replay": make_icon("#76b900"), "rec": make_icon("#e02424"),
         "saved": make_icon("#2f8cff")}


class App:
    def __init__(self):
        self.cfg = load_config()
        if config.CONFIG_ERROR:
            ctypes.windll.user32.MessageBoxW(
                None, f"config.json has an error and was ignored (default settings are used):\n\n"
                      f"{config.CONFIG_ERROR}\n\nCommon causes: a comma after the last setting, "
                      f"a missing comma between settings, or a missing quote.",
                APP_NAME, 0x30)
        ffmpeg = find_ffmpeg(self.cfg)
        if not ffmpeg:
            ctypes.windll.user32.MessageBoxW(
                None, "ffmpeg.exe was not found.\n\nInstall it with:\n  winget install Gyan.FFmpeg\n"
                      "or put it in ReplayRecorder\\ffmpeg\\bin\\, or set ffmpeg_path in config.json.",
                APP_NAME, 0x10)
            sys.exit(1)
        log.info("Using ffmpeg: %s", ffmpeg)

        self.icon = pystray.Icon("HonkaiRecorder", ICONS["idle"], APP_NAME, self._menu())
        self.engine = CaptureEngine(self.cfg, ffmpeg, self.notify, self.refresh)
        self.engine.on_saved = self.flash_saved
        hk = self.cfg["hotkeys"]
        self.hotkeys = HotkeyManager({
            "save_replay": (hk["save_replay"], self.engine.save_replay),
            "toggle_record": (hk["toggle_record"], self.engine.toggle_record),
            "toggle_replay": (hk["toggle_replay"], self.engine.toggle_replay),
        }, on_error=lambda m: self.notify("Hotkey problem", m, error=True))

    def _menu(self):
        hk = self.cfg["hotkeys"]
        item = pystray.MenuItem
        return pystray.Menu(
            item(lambda _: f"Instant Replay ({hk['toggle_replay'].upper()})",
                 lambda: threading.Thread(target=self.engine.toggle_replay, daemon=True).start(),
                 checked=lambda _: self.engine.replay_on),
            item(lambda _: f"Save replay ({hk['save_replay'].upper()})",
                 lambda: threading.Thread(target=self.engine.save_replay, daemon=True).start(),
                 enabled=lambda _: self.engine.replay_on),
            item(lambda _: ("Stop recording" if self.engine.recording else "Start recording")
                 + f" ({hk['toggle_record'].upper()})",
                 lambda: threading.Thread(target=self.engine.toggle_record, daemon=True).start()),
            pystray.Menu.SEPARATOR,
            item("Open Recordings (Video Maker)", self.open_recordings, default=True),
            item("Open videos folder", self.open_folder),
            item("Settings (config.json)", lambda: os.startfile(CONFIG_PATH)),
            item("Open log", lambda: os.startfile(APP_DIR / "app.log")),
            pystray.Menu.SEPARATOR,
            item("Quit", self.quit),
        )

    def open_recordings(self):
        """Video Maker's Recordings window on the folder of the last game recorded (double-click the tray
        icon does the same)."""
        vm = Path(self.cfg.get("video_maker_dir", ""))
        main = vm / "main.py"
        pyw = vm / ".venv" / "Scripts" / "pythonw.exe"
        if not main.exists() or not pyw.exists():
            self.notify("Video Maker not found", f"Set video_maker_dir in config.json (now: {vm})", error=True)
            return
        folder = self.engine.last_folder or ""
        subprocess.Popen([str(pyw), str(main), "--inbox"] + ([str(folder)] if folder else []), cwd=str(vm))

    def open_folder(self):
        self.engine._reload_output_dir()
        path = self.cfg["output_dir"]
        os.makedirs(path, exist_ok=True)
        subprocess.Popen(["explorer", path])

    def notify(self, title: str, message: str, error: bool = False):
        """Windows pop-ups appear on screen and would be captured in the video, so only
        errors are shown unless "notifications" is turned on in config.json."""
        (log.warning if error else log.info)("%s: %s", title, message)
        if error or self.cfg["notifications"]:
            try:
                self.icon.notify(message or " ", title)
            except Exception:
                pass

    def flash_saved(self):
        """Silent confirmation: the tray dot turns blue for 2 seconds."""
        self.icon.icon = ICONS["saved"]
        threading.Timer(2.0, self.refresh).start()

    def refresh(self):
        e = self.engine
        state = "rec" if e.recording else "replay" if e.replay_on else "idle"
        self.icon.icon = ICONS[state]
        self.icon.title = {"rec": f"{APP_NAME} - recording", "replay": f"{APP_NAME} - instant replay on",
                           "idle": f"{APP_NAME} - idle"}[state]
        self.icon.update_menu()

    def _setup(self, icon):
        icon.visible = True
        self.hotkeys.start()
        if self.cfg["replay_enabled_on_start"]:
            threading.Thread(target=self.engine.set_replay, args=(True,), daemon=True).start()

    def quit(self):
        log.info("Quitting")
        self.hotkeys.stop()
        self.engine.shutdown()
        self.icon.stop()

    def run(self):
        self.icon.run(setup=self._setup)


if __name__ == "__main__":
    # single instance
    ctypes.windll.kernel32.CreateMutexW(None, False, "ReplayRecorder_single_instance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(None, f"{APP_NAME} is already running (see the tray).",
                                         APP_NAME, 0x40)
        sys.exit(0)
    App().run()
