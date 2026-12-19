"""Settings mode of Honkai Studio.
  Look     the backdrop picture (any picture, enlarged to cover the screen) and how bright it shows
           (studio.appearance, shared by every mode)
  Folders  where cards and thumbnails are saved (user_settings.json card_folder, also read by the
           Template Generator), where the Recorder saves clips (Recorder\\config.json output_dir), and the game
           folders the picture extraction reads (studio.folders, animestudio.gamelib)
  Presets  each preset's titles, tags and description lines, and the server tag of titles (studio.presetspage)
  Recorder its hotkeys, the games it follows, the screen size and encoder it detected (studio.setuppage)
  Setup    the first-run steps (studio.setuppage, studio.firstrun): shown instead of the last mode on a first run"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from PIL import Image, ImageGrab, ImageTk

from studio import appearance as ap
from studio.canvaspage import CanvasPage
from studio.switcher import draw_switch
from studio.folders import FOLDERS, same
from studio.presetspage import PresetsPage
from studio.setuppage import SetupPage
from studio.look import (SIDE_W, SIDEBAR, DIM, FAINT, GOLD, GOLD_HEX, WHITE, YELLOW, Paint, backdrop, ribbon_band,
                          rounded_picture)
from videomaker.launcher import Recordings
from videomaker.tgpage import PANEL_TINT

PICS = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")]
PAGES = [("look", "\ue771", "Look"), ("folders", "folder", "Folders"), ("presets", "\ue8a5", "Presets"),
         ("recorder", "\ue714", "Recorder"),
         ("setup", "\ue8fb", "Setup")]


def _open(path) -> Image.Image | None:
    try:
        return Image.open(path).convert("RGB")
    except (OSError, ValueError):
        return None


class Settings(PresetsPage, SetupPage, CanvasPage, tk.Frame):
    notices = Recordings.notices
    round_button = Recordings.round_button
    big_button = Recordings.big_button
    fit = Recordings.fit

    def __init__(self, master):
        super().__init__(master, bg="#120e30")
        self.shell = master
        self.k = max(1.0, self.winfo_fpixels("1i") / 96)
        self.hits: list = []
        self.hover_key = None
        self.message = ""
        self.busy = ""
        self.calls: queue.Queue = queue.Queue()
        self._fonts: dict = {}
        self._photo = None
        self._base = None
        self._job = None
        self._thumbs: dict = {}
        self._preview = None
        self.page = "look"
        self.keys = [("<Control-v>", lambda e: self.paste())]
        self.cv = tk.Canvas(self, highlightthickness=0, bd=0, bg="#120e30")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.redraw_later())
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Motion>", self.on_motion)
        self.init_canvas_page()
        self.init_setup()
        self.after(100, self.poll)

    # ------------------------------------------------------------ actions
    def screen(self) -> tuple[int, int]:
        return self.winfo_screenwidth(), self.winfo_screenheight()

    def apply(self, pic: Image.Image | None, source: str):
        if pic is None:
            self.message = f"⚠ {source}: not a picture."
            return self.redraw()
        if self.busy:
            return
        self.busy = "Preparing…"
        self.message = ""
        self.redraw()

        def progress(m):
            self.calls.put(lambda: setattr(self, "busy", m))

        def work():
            try:
                msg = ap.set_background(pic, self.screen(), progress)
            except Exception as e:
                msg = f"⚠ Could not set the background: {e}"
            self.calls.put(lambda: self.applied(msg))
        threading.Thread(target=work, daemon=True).start()

    def applied(self, msg: str):
        self.busy = ""
        self.message = msg
        self.refresh_all()

    def refresh_all(self):
        """Every mode draws its backdrop again (they notice the change by themselves; this repaints them)."""
        for v in self.shell.views.values():
            fn = getattr(v, "redraw_later", None)
            if fn:
                fn()

    def choose(self):
        f = filedialog.askopenfilename(parent=self, title="Background picture", filetypes=PICS,
                                       initialdir=str(Path.home() / "Pictures"))
        if f:
            self.apply(_open(f), Path(f).name)

    def paste(self):
        if self.capturing or self.page != "look":
            return
        try:
            got = ImageGrab.grabclipboard()
        except Exception:
            got = None
        if isinstance(got, list):
            got = next((_open(f) for f in got if _open(f) is not None), None)
        if got is None:
            self.message = "⚠ No picture in the clipboard: copy one (right-click → Copy image), then Paste."
            return self.redraw()
        self.apply(got, "Clipboard")

    def use(self, f: Path):
        ap.use_from_history(f)
        self.message = f"Background: {f.name} again."
        self.refresh_all()

    def default(self):
        ap.use_default()
        self.message = "No picture: the violet night sky (Video Maker shows the best fight of the recordings)."
        self.refresh_all()

    def set_strength(self, v):
        ap.set_strength(v)
        self.refresh_all()

    # ------------------------------------------------------------ folders
    def show_page(self, page: str):
        self.commit_entries()
        self.capturing = ""
        self.page = page
        self.message = ""
        self.redraw_later()

    def open_folder(self, folder: str, create: bool = True):
        if not create and not Path(folder).is_dir():
            self.message = f"⚠ {folder} doesn't exist: Change… to pick the right folder."
            return self.redraw()
        try:
            if create:
                Path(folder).mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as e:
            self.message = f"⚠ Can't open {folder}: {e}"
            self.redraw()

    def set_folder(self, f, folder: str):
        """folder "" = back to the default."""
        if same(folder or f.default(), f.get(self.shell)):
            return
        try:
            self.message = f.set(self.shell, folder)
        except Exception as e:
            self.message = f"⚠ {f.title}: the folder couldn't be changed ({e})"
        self.refresh_all()
        self.redraw_later()

    def pick_folder(self, f):
        cur = f.get(self.shell)
        d = filedialog.askdirectory(parent=self, title=f"{f.title}: {'read from' if f.reads else 'save in'}…",
                                    initialdir=cur if Path(cur).is_dir() else None)
        if d:
            self.set_folder(f, str(Path(d)))

    # ------------------------------------------------------------ events
    def poll(self):
        changed = False
        while True:
            try:
                self.calls.get_nowait()()
                changed = True
            except queue.Empty:
                break
        if changed:
            self.redraw_later()
        self.after(100, self.poll)

    def hit(self, e):
        x, y = e.x / self.k, e.y / self.k
        for (x0, y0, x1, y1), fn, key in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return fn, key
        return None, None

    def on_click(self, e):
        self.cv.focus_set()                    # a text field being typed in is saved (setuppage.entry)
        fn, _ = self.hit(e)
        if fn and not self.busy:
            fn()

    def on_motion(self, e):
        fn, key = self.hit(e)
        cursor = "hand2" if fn and key else ""
        if self.cv.cget("cursor") != cursor:
            self.cv.configure(cursor=cursor)
        self.set_hover(key if fn else None, self.box_of(key))   # an overlay: the page is not repainted

    # ------------------------------------------------------------ drawing
    def redraw_later(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(12, self.redraw)

    def wall(self) -> Image.Image | None:
        p = ap.wallpaper_path()
        return _open(p) if p else None

    def base(self, W, H) -> Image.Image:
        key = (W, H, ap.wallpaper_key())
        if not self._base or self._base[0] != key:
            img = backdrop((W, H), self.wall(), wallpaper=True)
            sw = round(SIDE_W * self.k)
            img.alpha_composite(Image.new("RGBA", (sw, H), SIDEBAR), (0, 0))
            img.alpha_composite(Image.new("RGBA", (1, H), (255, 255, 255, 30)), (sw, 0))
            self._base = (key, img)
        return self._base[1].copy()

    def redraw(self):
        self._job = None
        W, H = max(self.cv.winfo_width(), 400), max(self.cv.winfo_height(), 300)
        self.begin_paint()
        p = Paint(self.base(W, H), self.k, self._base[0] if self._base else None)
        self.layout(p, W / self.k, H / self.k)
        self.present(p, self._base[1] if self._base else None)

    def pill_button(self, p, box, label, fn, key, icon=None, size=10):
        hot = self.hover_key == key and not self.busy
        p.pill(box, (255, 255, 255, 62 if hot else 30), False)
        cx = (box[0] + box[2]) / 2
        if icon:
            p.icon(box[0] + 22, (box[1] + box[3]) / 2, icon, 11)
            cx += 10
        p.text(cx, (box[1] + box[3]) / 2, label, size, "semi", anchor="center")
        self.hits.append((box, fn, key))

    def thumb(self, f: Path, size) -> Image.Image | None:
        try:
            key = (str(f), f.stat().st_mtime, size)
        except OSError:
            return None
        if key not in self._thumbs:
            im = _open(f)
            if im is None:
                return None
            self._thumbs[key] = rounded_picture(im, size, round(8 * self.k))
        return self._thumbs[key]

    def layout(self, p: Paint, w: float, h: float):
        draw_switch(self, p, "settings")
        for i, (key, icon, name) in enumerate(PAGES):
            cy = 132 + i * 80
            active = key == self.page
            self.hits.append(((0, cy - 34, SIDE_W, cy + 46), lambda k=key: self.show_page(k), f"page:{key}"))
            if not active and self.hover_key == f"page:{key}":
                p.circle(SIDE_W / 2, cy, 50, (255, 255, 255, 28))
            if active:
                p.outline((SIDE_W / 2 - 25, cy - 25, SIDE_W / 2 + 25, cy + 25), 25, GOLD + (255,), 2)
                p.rect((0, cy - 16, 3, cy + 16), GOLD + (255,))
            p.icon(SIDE_W / 2, cy, icon, 16, WHITE if active else FAINT)
            p.text(SIDE_W / 2, cy + 31, name, 8, fill=DIM if active else FAINT, anchor="n")
        if self.page == "folders":
            return self.layout_folders(p, w, h)
        if self.page == "recorder":
            return self.layout_recorder(p, w, h)
        if self.page == "presets":
            return self.layout_presets(p, w, h)
        if self.page == "setup":
            return self.layout_setup(p, w, h)

        x0 = 128
        p.text(x0 + 2, 34, "Settings", 30, "semi", fill="#2a1f66")
        p.text(x0, 32, "Settings", 30, "semi")
        cur = ap.wallpaper_path()
        band_w, band_h, by = 600, 36, 104
        p.paste(ribbon_band(p.K(band_w), p.K(band_h), p.K(90)), x0 - 10, by)
        parts = ["Background", cur.name if cur else "violet sky", f"brightness {round(ap.strength() * 100)} %"]
        p.text(x0 - 10 + band_w / 2, by + band_h / 2, "    ✦    ".join(parts), 11, "semi", anchor="center")

        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20, tint=PANEL_TINT)
        X, Y = px0 + 28, py0 + 22
        p.text(X, Y, "BACKGROUND", 10, "semi", fill=GOLD_HEX)
        # preview: the backdrop as the app draws it
        pw = min((px1 - px0) * 0.52, (py1 - py0 - 200) * 16 / 9)
        ph = pw * 9 / 16
        bx0, by0 = X, Y + 30
        PW, PH = p.K(pw), p.K(ph)
        key = (PW, PH, ap.wallpaper_key())
        if not self._preview or self._preview[0] != key:
            prev = backdrop((PW, PH), self.wall(), wallpaper=True)
            self._preview = (key, rounded_picture(prev.convert("RGB"), (PW, PH), p.K(12)))
        p.composite(self._preview[1], p.K(bx0), p.K(by0))
        p.outline((bx0, by0, bx0 + pw, by0 + ph), 12, (255, 255, 255, 90), 1)
        p.text(bx0 + 14, by0 + ph - 14, "Preview (as every mode draws it)", 8, fill=DIM, anchor="sw")
        if self.busy:
            p.rect((bx0, by0 + ph / 2 - 22, bx0 + pw, by0 + ph / 2 + 22), (10, 8, 30, 170))
            p.text(bx0 + pw / 2, by0 + ph / 2, self.busy, 11, "semi", anchor="center")

        # right: the picture, the brightness
        rx0, rx1 = bx0 + pw + 36, px1 - 28
        y = by0
        bw = rx1 - rx0
        self.pill_button(p, (rx0, y, rx1, y + 40), "Choose picture…", self.choose, "choose", "folder")
        y += 50
        self.pill_button(p, (rx0, y, rx1, y + 40), "Paste from clipboard  (Ctrl+V)", self.paste, "paste", "")
        y += 50
        self.pill_button(p, (rx0, y, rx1, y + 40), "No picture (violet sky)", self.default, "default", "")
        y += 56
        sw, sh = self.screen()
        how = ("upscaled with the AI upscaler (Real-ESRGAN, anime)" if ap.REALESRGAN.exists()
               else "enlarged (AI upscaler not found)")
        p.text(rx0, y, f"A picture smaller than your screen ({sw}×{sh}) is {how}, then fitted to cover it. "
                       "Every picture used is kept below.", 9, fill=DIM, width=bw)
        y += 62
        p.text(rx0, y, "Brightness of the picture", 10, "semi")
        y += 28
        cur_s = ap.strength()
        n = len(ap.STRENGTHS)
        gw = (bw - 6 * (n - 1)) / n
        for i, v in enumerate(ap.STRENGTHS):
            b = (rx0 + i * (gw + 6), y, rx0 + i * (gw + 6) + gw, y + 32)
            on = abs(v - cur_s) < 0.005
            hot = self.hover_key == f"st:{v}"
            p.pill(b, (255, 255, 255, 235) if on else (255, 255, 255, 60 if hot else 26), False)
            p.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, f"{round(v * 100)} %", 10, "semi",
                   fill="#1c1838" if on else WHITE, anchor="center")
            self.hits.append((b, lambda v=v: self.set_strength(v), f"st:{v}"))
        y += 40
        p.text(rx0, y, "Lower = darker, easier to read. 72 % was the old look.", 9, fill=DIM, width=bw)

        # history
        hy = by0 + ph + 26
        p.text(X, hy, "USED BEFORE", 10, "semi", fill=GOLD_HEX)
        hy += 28
        tw, th, gap = 160, 90, 12
        room = int((px1 - 28 - X + gap) // (tw + gap))
        hist = ap.history()
        cur_bytes = cur.stat().st_size if cur else -1
        if not hist:
            p.text(X, hy + 4, "Nothing yet.", 9, fill=FAINT)
        for i, f in enumerate(hist[:max(0, room)]):
            tx = X + i * (tw + gap)
            if hy + th > py1 - 10:
                break
            im = self.thumb(f, (p.K(tw), p.K(th)))
            if im is not None:
                p.composite(im, p.K(tx), p.K(hy))
            hot = self.hover_key == f"h:{f.name}"
            used = cur is not None and f.stat().st_size == cur_bytes
            if used or hot:
                p.outline((tx, hy, tx + tw, hy + th), 8, GOLD + ((255,) if used else (170,)), 2 if used else 1)
            self.hits.append(((tx, hy, tx + tw, hy + th), lambda f=f: self.use(f), f"h:{f.name}"))

        self.notices(p, w, h, self.message or "Choose a picture or paste one: it becomes the backdrop of every mode.")

    # ------------------------------------------------------------ Folders page
    def short(self, path: str, size: int, weight: str, width: float) -> str:
        """The path as it fits: the drive, then … and as many of the last folders as there is room for."""
        if self.fit(path, size, weight, width) == path:
            return path
        parts = Path(path).parts
        for i in range(2, len(parts)):
            s = parts[0].rstrip("\\") + "\\…\\" + "\\".join(parts[i:])
            if self.fit(s, size, weight, width) == s:
                return s
        return self.fit("…\\" + parts[-1], size, weight, width)

    def layout_folders(self, p: Paint, w: float, h: float):
        x0 = 128
        p.text(x0 + 2, 34, "Settings", 30, "semi", fill="#2a1f66")
        p.text(x0, 32, "Settings", 30, "semi")
        band_w, band_h, by = 600, 36, 104
        p.paste(ribbon_band(p.K(band_w), p.K(band_h), p.K(90)), x0 - 10, by)
        changed = sum(not same(f.get(self.shell), f.default()) for f in FOLDERS)
        parts = ["Folders", f"{len(FOLDERS)} places", f"{changed} changed" if changed else "all default"]
        p.text(x0 - 10 + band_w / 2, by + band_h / 2, "    ✦    ".join(parts), 11, "semi", anchor="center")

        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20, tint=PANEL_TINT)
        X, Y = px0 + 28, py0 + 22
        p.text(X, Y, "WHERE THINGS ARE SAVED, AND THE GAME FOLDERS READ", 10, "semi", fill=GOLD_HEX)
        X1 = px1 - 28
        LW = min(380, (X1 - X) * 0.3)                  # title + what it is
        y = Y + 34
        # rows share the panel's height: 2-line descriptions when there is room, 1 line, else none (a row is never
        # lower than its 38-high folder box)
        rh = max(40, min(84, (py1 - 16 - y) / len(FOLDERS)))
        what_lines = 2 if rh >= 58 else 1 if rh >= 44 else 0
        for i, f in enumerate(FOLDERS):
            if i:
                p.rect((X, y - 8, X1, y - 7), (255, 255, 255, 22))
            self.folder_row(p, f, X, X1, y, LW, what_lines)
            y += rh
        self.notices(p, w, h, self.message or "Every folder Honkai Studio saves into. Change… picks another one; "
                                              "files already saved stay where they are.")

    def folder_row(self, p: Paint, f, X: float, X1: float, y: float, LW: float, what_lines: int):
        """One folder: its name (and what it is, in what_lines lines), the folder, Change… / Open / Default.
        38 high (plus the description lines under the name when what_lines)."""
        BW = (110, 84, 96)                             # Change…, Open, Default
        gap = 8
        bx = X1 - sum(BW) - gap * 2
        got = f.get(self.shell)
        folder = str(Path(got)) if got else ""
        default = bool(folder) and same(folder, f.default())
        if what_lines:
            p.text(X, y + 4, self.fit(f.title, 11, "semi", LW - 16), 11, "semi")
            p.text(X, y + 26, f.what, 8, fill=DIM, width=LW - 16, lines=what_lines)
        else:
            p.text(X, y + 19, self.fit(f.title, 11, "semi", LW - 16), 11, "semi", anchor="w")
        box = (X + LW, y, bx - 14, y + 38)
        p.glass(box, 10, tint=(10, 8, 30, 110))
        tag_w = 56 if default else 0
        p.icon(box[0] + 18, y + 19, "folder", 11, GOLD_HEX)
        if folder:
            p.text(box[0] + 36, y + 19, self.short(folder, 10, "semi", box[2] - box[0] - 50 - tag_w), 10,
                   "semi", anchor="w")
        else:
            p.text(box[0] + 36, y + 19, self.fit("Not found: Change… to pick it", 10, "", box[2] - box[0] - 50),
                   10, fill=FAINT, anchor="w")
        if default:
            p.text(box[2] - 12, y + 19, "default", 8, fill=FAINT, anchor="e")
        b = bx
        self.pill_button(p, (b, y + 2, b + BW[0], y + 36), "Change…", lambda f=f: self.pick_folder(f),
                         f"{f.key}:pick", size=9)
        b += BW[0] + gap
        if folder:
            self.pill_button(p, (b, y + 2, b + BW[1], y + 36), "Open",
                             lambda d=folder, c=not f.reads: self.open_folder(d, c), f"{f.key}:open", size=9)
        b += BW[1] + gap
        if folder and not default:
            self.pill_button(p, (b, y + 2, b + BW[2], y + 36), "Default", lambda f=f: self.set_folder(f, ""),
                             f"{f.key}:default", size=9)
