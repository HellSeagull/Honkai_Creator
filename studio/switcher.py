"""The mode switcher: the icon at the top left of every mode opens a frosted panel listing the modes.

draw_switch(view, p, mode) draws that icon (with a small chevron) in a mode's side bar and registers its hit box;
Flyout is the panel itself (a borderless window over the side bar, closed by a click elsewhere or Escape).
"""
from __future__ import annotations

import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageGrab, ImageTk

# key: (name, glyph, one line)
MODES = {
    "video": ("Video Maker", "", "Recordings, card, clips, music, render"),
    "cutout": ("BG Remover", "", "Cut-outs, upscaled to 1080p / 2K / 4K"),
    "cards": ("Card Maker", "", "Star Rail character cards"),
    "musicvideo": ("Music Video", "\ue8d6", "A song + videos: beat cuts, visualizer, lyrics"),
    "templates": ("Template Generator", "", "Every card and thumbnail template"),
    "study": ("Phase Study", "\ue9d9", "Label fight phases, teach auto-detect"),
    "history": ("Score History", "\ue9d2", "Your scores per boss, run after run"),
    "week": ("This week", "\ue787", "Open rounds, resets and what you've posted"),
    "library": ("Library", "\ue8b9", "Characters, bosses, gear: the pictures of the cards"),
    "looks": ("Looks", "\ue790", "Colour filters, shadows, glows and outlines of card pictures"),
    "editor": ("Template Editor", "\ue70f", "Draw card templates without GIMP: picture slots, texts, images"),
    "settings": ("Settings", "", "Look, folders, Recorder hotkeys, setup"),
}
MODE_KEYS = list(MODES)
DIVIDER_BEFORE = "settings"          # a line between the tools and Settings
TOOLS = {   # separate programs, started from the panel
    "recorder": ("Recorder", "", "Tray recorder (hotkeys: Settings › Recorder)"),
}
CHEVRON = ""
ICONS = "Segoe Fluent Icons"
UI, UI_SEMI = "Segoe UI", "Segoe UI Semibold"
WHITE, DIM, FAINT, GOLD_HEX, YELLOW_HEX = "#ffffff", "#cfc8f2", "#8f88b8", "#f6d77a", "#ffe14a"
GOLD = (246, 215, 122)
KEY = "#010203"                      # transparent colour of the panel's corners
SIDE_W = 84
SS = 3


def draw_switch(view, p, mode: str):
    """The mode's own icon at the top of its side bar; a click opens the switcher."""
    cx, cy = SIDE_W / 2, 42
    shell = getattr(view, "shell", None)
    open_ = shell is not None and shell.flyout is not None
    hot = view.hover_key == "mode-switch" or open_
    if hot:
        p.circle(cx, cy + 4, 60, (255, 255, 255, 34 if open_ else 26))
    p.icon(cx, cy, MODES[mode][1], 22, YELLOW_HEX if hot else WHITE)
    p.icon(cx, cy + 24, CHEVRON, 8, DIM if hot else FAINT)
    if shell is not None:
        view.hits.append(((6, 8, SIDE_W - 6, 80), lambda: shell.open_switcher(view), "mode-switch"))


def _rounded(size, r) -> Image.Image:
    w, h = size
    m = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def _circle(d, color) -> Image.Image:
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse((0, 0, d * SS - 1, d * SS - 1), fill=color)
    return big.resize((d, d), Image.LANCZOS)


def _tint(img, box, color, r):
    """A rounded, semi-transparent highlight composited onto img (box in pixels)."""
    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", (x1 - x0, y1 - y0), color[:3] + (0,))
    layer.putalpha(_rounded(layer.size, r).point(lambda v: v * color[3] // 255))
    img.alpha_composite(layer, (x0, y0))


def _ring(d, color, width) -> Image.Image:
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse((0, 0, d * SS - 1, d * SS - 1), outline=color, width=width * SS)
    return big.resize((d, d), Image.LANCZOS)


class Flyout(tk.Toplevel):
    W = 340
    ROW, TOOL_ROW, TOP = 62, 46, 46

    def __init__(self, shell, view):
        super().__init__(shell)
        self.shell, self.view, self.k = shell, view, shell.k
        self.overrideredirect(True)
        self.configure(bg=KEY)
        self.attributes("-topmost", True)
        try:
            self.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        self.hover = None
        self.rows: list[tuple[tuple, str, str]] = []           # (box, kind, key)
        k = self.k
        h = self.TOP + len(MODES) * self.ROW + 14 + 40 + len(TOOLS) * self.TOOL_ROW + 14
        self.w, self.h = round(self.W * k), round(h * k)
        x = shell.winfo_rootx() + round((SIDE_W - 6) * k)
        y = shell.winfo_rooty() + round(12 * k)
        self.geometry(f"{self.w}x{self.h}+{x}+{y}")
        self.bg = self.backdrop(x, y)
        self.cv = tk.Canvas(self, width=self.w, height=self.h, highlightthickness=0, bd=0, bg=KEY)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Leave>", lambda e: self.set_hover(None))
        self.cv.bind("<Button-1>", self.on_click)
        self.bind("<Escape>", lambda e: shell.close_switcher())
        self.bind("<FocusOut>", lambda e: self.after(80, self.lost_focus))
        self.draw()
        self.after(10, self.focus_force)

    def backdrop(self, x, y) -> Image.Image:
        """What is under the panel, blurred (frosted glass)."""
        try:
            shot = ImageGrab.grab((x, y, x + self.w, y + self.h), all_screens=True).convert("RGBA")
            shot = shot.resize((max(1, self.w // 4), max(1, self.h // 4)), Image.BILINEAR)
            shot = shot.filter(ImageFilter.GaussianBlur(5)).resize((self.w, self.h), Image.BILINEAR)
        except Exception:
            shot = Image.new("RGBA", (self.w, self.h), (30, 24, 70, 255))
        return Image.alpha_composite(shot, Image.new("RGBA", shot.size, (16, 12, 44, 196)))

    def lost_focus(self):
        try:
            f = self.focus_get()
        except (tk.TclError, KeyError):
            f = None
        if f is None or not str(f).startswith(str(self)):
            self.shell.close_switcher()

    def K(self, v) -> int:
        return round(v * self.k)

    def draw(self):
        k, K = self.k, self.K
        img = self.bg.copy()
        rim = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle((0, 0, self.w - 1, self.h - 1), K(18), outline=(255, 255, 255, 60),
                                              width=max(1, K(1)))
        img.alpha_composite(rim)
        texts = []
        self.rows = []
        texts.append((K(20), K(24), "HONKAI STUDIO", (UI_SEMI, 8), FAINT, "w"))
        y = self.TOP
        for key, (name, glyph, line) in MODES.items():
            if key == DIVIDER_BEFORE:
                rule = Image.new("RGBA", (K(self.W - 40), max(1, K(1))), (255, 255, 255, 40))
                img.alpha_composite(rule, (K(20), K(y + 4)))
                y += 14
            box = (8, y, self.W - 8, y + self.ROW - 6)
            self.rows.append((box, "mode", key))
            active = key == self.shell.active
            hot = self.hover == key
            if hot or active:
                _tint(img, tuple(K(v) for v in box), (255, 255, 255, 30 if hot else 16), K(12))
            cx, cy = 40, y + (self.ROW - 6) / 2
            d = K(42)
            img.alpha_composite(_circle(d, (255, 255, 255, 40) if hot else (255, 255, 255, 22)),
                                (K(cx) - d // 2, K(cy) - d // 2))
            if active:
                img.alpha_composite(_ring(d, GOLD + (255,), 2), (K(cx) - d // 2, K(cy) - d // 2))
                bar = Image.new("RGBA", (K(3), K(26)), GOLD + (255,))
                img.alpha_composite(bar, (K(8), K(cy - 13)))
            texts.append((K(cx), K(cy), glyph, (ICONS, 15), YELLOW_HEX if hot else WHITE, "center"))
            texts.append((K(72), K(cy - 9), name, (UI_SEMI, 11), WHITE, "w"))
            texts.append((K(72), K(cy + 11), line, (UI, 8), DIM if (hot or active) else FAINT, "w"))
            y += self.ROW
        y += 8
        line = Image.new("RGBA", (K(self.W - 40), max(1, K(1))), (255, 255, 255, 40))
        img.alpha_composite(line, (K(20), K(y)))
        texts.append((K(20), K(y + 18), "ALSO OPEN", (UI_SEMI, 8), FAINT, "w"))
        y += 32
        for key, (name, glyph, line_) in TOOLS.items():
            box = (8, y, self.W - 8, y + self.TOOL_ROW - 4)
            self.rows.append((box, "tool", key))
            hot = self.hover == key
            if hot:
                _tint(img, tuple(K(v) for v in box), (255, 255, 255, 30), K(10))
            cy = y + (self.TOOL_ROW - 4) / 2
            texts.append((K(40), K(cy), glyph, (ICONS, 12), YELLOW_HEX if hot else DIM, "center"))
            texts.append((K(72), K(cy), name, (UI, 10), WHITE, "w"))
            texts.append((K(self.W - 22), K(cy), line_, (UI, 8), DIM if hot else FAINT, "e"))
            y += self.TOOL_ROW
        # rounded corners: outside the panel = the transparent key colour
        out = Image.new("RGBA", img.size, KEY)
        out.paste(img, (0, 0), _rounded(img.size, K(18)))
        self._photo = ImageTk.PhotoImage(out.convert("RGB"))
        self.cv.delete("all")
        self.cv.create_image(0, 0, image=self._photo, anchor="nw")
        for x, y_, s, font, fill, anchor in texts:
            self.cv.create_text(x, y_, text=s, font=font, fill=fill, anchor=anchor)

    def row_at(self, e):
        x, y = e.x / self.k, e.y / self.k
        for (x0, y0, x1, y1), kind, key in self.rows:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return kind, key
        return None

    def set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.cv.configure(cursor="hand2" if key else "")
            self.draw()

    def on_motion(self, e):
        hit = self.row_at(e)
        self.set_hover(hit[1] if hit else None)

    def on_click(self, e):
        hit = self.row_at(e)
        if not hit:
            return
        kind, key = hit
        if kind == "mode":
            self.shell.switch(key)
        else:
            self.shell.run_tool(key)
