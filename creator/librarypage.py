"""Library mode: the pictures the Card step uses (characters, bosses, weapons...), per game.

Left: one tab per kind, a search box and the entries as a grid. Right: the chosen entry: its picture, name,
short name, tags, type, default weapon / stigmata (kinds linked in library.json "defaults"), and every picture
it has, per style (how it looks in each template). What it can do:
  Make default / Own entry / Recycle         on the chosen picture
  Add picture… (Ctrl+V pastes one) / Merge into… / Recycle entry    on the entry
Every change is saved to Template_Generator/games/<GAME>/library.json at once; edits made to that file outside
the app are read again by themselves. Nothing is deleted for good: pictures go to the Recycle Bin.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog

from PIL import Image, ImageDraw, ImageGrab

from creator import appearance as ap
from creator.canvaspage import CanvasPage, ScrollDrag
from creator.switcher import draw_switch
from creator.watch import watch
from Template_Generator.library.lib import Library, games
from videomaker.launcher import (SIDE_W, SIDEBAR, DIM, FAINT, GOLD, GOLD_HEX, WHITE, YELLOW, Paint, Recordings,
                                 backdrop, ribbon_band)
from videomaker.tgpage import PANEL_TINT

PICS = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")]
GAME_NAMES = {"HI3": "Honkai Impact 3rd", "HSR": "Star Rail"}
DETAIL_W = 430
TILE_W, TILE_H, TILE_PIC, GAP = 124, 156, 116, 12
FIELD_BG, FIELD_EDGE, FIELD_FOCUS = "#231d4e", "#4b4385", "#f6d77a"
SS = 3


def _rr(w, h, r, color) -> Image.Image:
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, fill=color)
    return big.resize((w, h), Image.LANCZOS)


class LibraryPage(CanvasPage, tk.Frame):
    round_button = Recordings.round_button
    fit = Recordings.fit

    def __init__(self, master):
        super().__init__(master, bg="#120e30")
        self.shell = master
        self.k = max(1.0, self.winfo_fpixels("1i") / 96)
        self.hits: list = []
        self.hover_key = None
        self.message = ""
        self._fonts: dict = {}
        self._base = None
        self._job = None
        self._tiles: dict = {}
        self.entries: dict = {}
        self.games = games()
        self.game = self.games[0] if self.games else ""
        self.lib: Library | None = None
        self.kind = ""
        self.search = ""
        self.scroll = 0
        self.max_scroll = 0
        self.sel: dict | None = None
        self.pic: tuple | None = None          # (style, rel) shown big
        self.add_style = ""
        self.picker: dict | None = None        # Merge into… / default weapon…: the grid picks instead
        self.thumbs: dict = {}                 # (game, rel, size) -> Image | None
        self.sized: dict = {}
        self.wanted: set = set()
        self.calls: queue.Queue = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.keys = [("<Control-v>", lambda e: self.paste()), ("<Escape>", lambda e: self.escape())]
        self.cv = tk.Canvas(self, highlightthickness=0, bd=0, bg="#120e30")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.redraw_later())
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<MouseWheel>", self.on_wheel)
        self.init_canvas_page()
        self.open_game(self.game)
        self.after(60, self.poll)

    # ------------------------------------------------------------ data
    def open_game(self, game: str):
        self.game = game
        self.sel, self.pic, self.picker, self.scroll, self.message = None, None, None, 0, ""
        if not game:
            self.lib = None
            return
        self.lib = Library.load(game)
        kinds = self.lib.kinds_used()
        self.kind = self.kind if self.kind in kinds else (kinds[0] if kinds else "")
        watch(self, self.lib.file, lambda g=game: self.reload(g))
        self.redraw_later()

    def reload(self, game):
        if game != self.game:
            return
        sel = (self.sel["kind"], self.sel["id"]) if self.sel else None
        try:
            self.lib = Library.load(game)
        except (OSError, ValueError) as e:
            self.message = f"⚠ library.json can't be read ({e}); fix it and it is read again."
            return self.redraw_later()
        self.sel = self.lib.get(*sel) if sel else None
        self.message = "library.json changed: read again."
        self.redraw_later()

    def changed(self, msg: str = ""):
        try:
            self.lib.save()
            self.message = msg
        except OSError as e:
            self.message = f"⚠ library.json could not be saved: {e}"
        self.redraw_later()

    def select(self, it: dict | None):
        self.sel = it
        self.pic = None
        if it:
            pics = it.get("pictures", {})
            style = next((s for s in pics if pics[s]), None)
            self.pic = (style, pics[style][0]) if style else None
            self.add_style = style or (self.lib.styles(it["kind"]) or ["default"])[0]
        self.redraw_later()

    def show_kind(self, kind: str):
        if kind != self.kind:
            order = self.lib.kinds_used()
            self.slide(1 if self.kind not in order or order.index(kind) > order.index(self.kind) else -1)
            self.kind, self.scroll, self.picker = kind, 0, None
            self.redraw_later()

    # ------------------------------------------------------------ thumbnails (loaded in the background)
    def thumb(self, rel: str, px: int, size: int = 256) -> Image.Image | None:
        """The picture fitted in px × px (pixels), or None while it loads."""
        key = (self.game, rel, size)
        base = self.thumbs.get(key)
        if base is None:
            if key not in self.thumbs and key not in self.wanted:
                self.wanted.add(key)
                lib = self.lib
                self.pool.submit(self._load, lib, key)
            return None
        if base is False:                                   # unreadable picture
            return False
        sk = (key, px)
        im = self.sized.get(sk)
        if im is None:
            im = base.copy()
            scale = min(px / im.width, px / im.height)
            im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
            if len(self.sized) > 1500:
                self.sized.clear()
            self.sized[sk] = im
        return im

    def _load(self, lib, key):
        im = lib.thumb(key[1], key[2])
        self.calls.put(lambda: self._loaded(key, im))

    def _loaded(self, key, im):
        self.wanted.discard(key)
        self.thumbs[key] = im if im is not None else False

    def poll(self):
        got = False
        while True:
            try:
                self.calls.get_nowait()()
                got = True
            except queue.Empty:
                break
        if got and not self.wanted:
            self.redraw_later()
        elif got and not self._job:
            self._job = self.after(120, self.redraw)        # a few at a time while many still load
        self.after(60, self.poll)

    # ------------------------------------------------------------ entries (text fields)
    def entry(self, key, box, value, apply, ident=None):
        got = self.entries.get(key)
        if got is None:
            frame = tk.Frame(self.cv, bg=FIELD_BG, highlightthickness=1, highlightbackground=FIELD_EDGE,
                             highlightcolor=FIELD_FOCUS)
            e = tk.Entry(frame, bg=FIELD_BG, fg=WHITE, insertbackground=WHITE, relief="flat", bd=0,
                         font=("Segoe UI", 10), highlightthickness=0, selectbackground="#5a4ea0",
                         selectforeground=WHITE)
            e.pack(fill="both", expand=True, padx=round(6 * self.k))
            e.frame, e.ident = frame, object()
            e.bind("<KeyRelease>", lambda ev, k=key: self._typed(k), add="+")
            e.bind("<FocusOut>", lambda ev, k=key: self._typed(k, final=True), add="+")
            e.bind("<Return>", lambda ev: self.cv.focus_set())
            e.bind("<Escape>", lambda ev: self.cv.focus_set())
            got = self.entries[key] = [e, apply]
        e = got[0]
        got[1] = apply
        try:
            focused = self.focus_get() is e
        except (tk.TclError, KeyError):
            focused = False
        if e.ident != ident or (not focused and e.get() != value):
            e.delete(0, "end")
            e.insert(0, value)
            e.ident = ident
        self.widgets.append((e.frame, box))

    def _typed(self, key, final=False):
        e, apply = self.entries[key]
        apply(e.get(), final)

    # ------------------------------------------------------------ actions
    def set_field(self, it, field, final):
        def apply(text, done):
            text = text.strip()
            if (it.get(field) or "") == text:
                return
            if text:
                it[field] = text
            else:
                it.pop(field, None)
            if done:
                self.changed(f"{it.get('name')}: {field} saved.")
        return apply

    def set_search(self, text, final):
        if text != self.search:
            self.search, self.scroll = text, 0
            self.redraw_later()

    def set_type(self, it, t):
        if it.get("type") == t:
            it.pop("type")
        else:
            it["type"] = t
        self.changed(f"{it['name']}: type {it.get('type') or 'cleared'}.")

    def new_entry(self):
        it = self.lib.new_item(self.kind, "New")
        self.select(it)
        self.search = ""
        self.changed("New entry: name it, then Add picture… or paste one (Ctrl+V).")

    def pick_for(self, title, kind, on_pick, allow_none=False, exclude=None):
        self.picker = {"title": title, "kind": kind, "on_pick": on_pick, "none": allow_none, "exclude": exclude,
                       "scroll": 0}
        self.slide(1)
        self.redraw_later()

    def escape(self):
        if self.picker:
            self.picker = None
            self.slide(-1)
            self.redraw_later()
        else:
            self.cv.focus_set()

    def merge(self, it):
        def done(target):
            self.lib.merge(it, target)
            self.picker = None
            self.select(target)
            self.changed(f"{it['name']} merged into {target['name']}.")
        self.pick_for(f"Merge {it['name']} into…", it["kind"], done, exclude=it)

    def set_default(self, it, kind):
        def done(target):
            if target is None:
                it.pop(kind, None)
            else:
                it[kind] = target["id"]
            self.picker = None
            self.changed(f"{it['name']}: {self.lib.one(kind).lower()} "
                         f"{target['name'] if target else 'cleared'}.")
        self.pick_for(f"Default {self.lib.one(kind).lower()} of {it['name']}", kind, done, allow_none=True)

    def make_default(self, it, style, rel):
        self.lib.make_default(it, style, rel)
        self.changed(f"{it['name']}: this picture is now the first for {style}.")

    def own_entry(self, it, style, rel):
        new = self.lib.split(it, style, rel)
        self.select(new)
        self.changed(f"New entry {new['name']} with that picture: rename it, or Merge into… another.")

    def recycle_picture(self, it, style, rel):
        if self.lib.recycle_picture(it, style, rel):
            self.select(it)
            self.changed(f"Picture sent to the Recycle Bin ({Path(rel).name}).")
        else:
            self.message = f"⚠ {Path(rel).name} couldn't go to the Recycle Bin (is it open somewhere?)."
            self.redraw_later()

    def recycle_entry(self, it):
        name = it["name"]
        if self.lib.recycle_item(it):
            self.select(None)
            self.changed(f"{name} removed; its pictures are in the Recycle Bin.")
        else:
            self.message = f"⚠ Some pictures of {name} couldn't go to the Recycle Bin."
            self.changed(self.message)

    def cycle_style(self, d):
        styles = self.lib.styles(self.sel["kind"]) or ["default"]
        i = styles.index(self.add_style) if self.add_style in styles else 0
        self.add_style = styles[(i + d) % len(styles)]
        self.redraw_later()

    def add_files(self):
        if not self.sel:
            return
        files = filedialog.askopenfilenames(parent=self, title=f"Pictures for {self.sel['name']} ({self.add_style})",
                                            filetypes=PICS)
        added = 0
        for f in files:
            try:
                im = Image.open(f)
                im.load()
            except (OSError, ValueError):
                continue
            rel = self.lib.add_picture(self.sel, self.add_style, im, Path(f).stem)
            self.pic, added = (self.add_style, rel), added + 1
        if added:
            self.changed(f"{added} picture{'s' * (added > 1)} added to {self.sel['name']} ({self.add_style}).")

    def paste(self):
        if self.focus_get().__class__ is tk.Entry:
            return
        if not self.sel:
            self.message = "Choose an entry first (or + New), then paste its picture."
            return self.redraw_later()
        try:
            got = ImageGrab.grabclipboard()
        except Exception:
            got = None
        name = self.sel.get("short") or self.sel["name"]
        if isinstance(got, list):
            f = next((f for f in got if Path(f).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")), None)
            got = Image.open(f) if f else None
            name = Path(f).stem if f else name
        if got is None:
            self.message = "⚠ No picture in the clipboard (copy one: right-click → Copy image)."
            return self.redraw_later()
        rel = self.lib.add_picture(self.sel, self.add_style, got, name)
        self.pic = (self.add_style, rel)
        self.changed(f"Pasted into {self.sel['name']} ({self.add_style}).")

    # ------------------------------------------------------------ events
    def hit(self, e):
        x, y = e.x / self.k, e.y / self.k
        for (x0, y0, x1, y1), fn, key in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return fn, key
        return None, None

    def on_click(self, e):
        fn, _ = self.hit(e)
        self.cv.focus_set()
        if fn:
            fn()

    def on_motion(self, e):
        fn, key = self.hit(e)
        cursor = "hand2" if fn and key else ""
        if self.cv.cget("cursor") != cursor:
            self.cv.configure(cursor=cursor)
        self.set_hover(key if fn else None, self.box_of(key))

    def set_scroll(self, v):
        """The scroll bar dragged (whole rows)."""
        v = max(0, min(self.max_scroll, round(v)))
        if self.picker:
            self.picker["scroll"] = v
        else:
            self.scroll = v

    def on_wheel(self, e):
        step = -1 if e.delta > 0 else 1
        if self.picker:
            self.picker["scroll"] = max(0, min(self.max_scroll, self.picker["scroll"] + step))
        else:
            self.scroll = max(0, min(self.max_scroll, self.scroll + step))
        self.redraw_later()

    def on_show(self):
        self.redraw_later()

    # ------------------------------------------------------------ drawing
    def redraw_later(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(12, self.redraw)

    def base(self, W, H) -> Image.Image:
        key = (W, H, ap.wallpaper_key())
        if not self._base or self._base[0] != key:
            p = ap.wallpaper_path()
            try:
                wall = Image.open(p).convert("RGB") if p else None
            except OSError:
                wall = None
            img = backdrop((W, H), wall, wallpaper=True)
            sw = round(SIDE_W * self.k)
            img.alpha_composite(Image.new("RGBA", (sw, H), SIDEBAR), (0, 0))
            img.alpha_composite(Image.new("RGBA", (1, H), (255, 255, 255, 30)), (sw, 0))
            self._base = (key, img)
        return self._base[1].copy()

    def redraw(self):
        self._job = None
        if self.defer_paint():
            return
        W, H = max(self.cv.winfo_width(), 400), max(self.cv.winfo_height(), 300)
        self.begin_paint()
        p = Paint(self.base(W, H), self.k, self._base[0])
        self.layout(p, W / self.k, H / self.k)
        self.present(p, self._base[1])

    def button(self, p, box, label, fn, key, main=False, size=9, icon=None):
        hot = self.hover_key == key
        if main:
            p.pill(box, YELLOW + (255,), False)
        else:
            p.pill(box, (255, 255, 255, 62 if hot else 30), False)
        cx = (box[0] + box[2]) / 2
        if icon:
            p.icon(box[0] + 18, (box[1] + box[3]) / 2, icon, 10, "#1c1a12" if main else WHITE)
            cx += 9
        p.text(cx, (box[1] + box[3]) / 2, label, size, "semi", fill="#1c1a12" if main else WHITE, anchor="center")
        self.hits.append((box, fn, key))

    def bw(self, p, label, size=9, icon=False) -> float:
        return p.tw(label, size, "semi") + 32 + (18 if icon else 0)

    def layout(self, p: Paint, w: float, h: float):
        draw_switch(self, p, "library")
        x0 = 128
        p.text(x0 + 2, 34, "Library", 30, "semi", fill="#2a1f66")
        p.text(x0, 32, "Library", 30, "semi")
        # game pills, top right
        gx = w - 36
        for g in reversed(self.games):
            label = GAME_NAMES.get(g, g)
            bw = p.tw(label, 10, "semi") + 36
            box = (gx - bw, 34, gx, 68)
            on = g == self.game
            p.pill(box, (255, 255, 255, 235) if on else (255, 255, 255, 60 if self.hover_key == f"g:{g}" else 26))
            p.text((box[0] + box[2]) / 2, 51, label, 10, "semi", fill="#1c1838" if on else WHITE, anchor="center")
            if not on:
                self.hits.append((box, lambda g=g: self.open_game(g), f"g:{g}"))
            gx = box[0] - 8
        if not self.lib:
            p.text(x0, 120, "No library yet: run Template_Generator\\library\\extract.py, or add a game folder with a "
                            "library.json under Template_Generator\\games.", 11, fill=DIM, width=w - x0 - 60)
            return
        n_pics = sum(len(v) for it in self.lib.items for v in it.get("pictures", {}).values())
        band_w, band_h, by = 600, 36, 104
        p.paste(ribbon_band(p.K(band_w), p.K(band_h), p.K(90)), x0 - 10, by)
        parts = [GAME_NAMES.get(self.game, self.game), f"{len(self.lib.items)} entries", f"{n_pics} pictures"]
        p.text(x0 - 10 + band_w / 2, by + band_h / 2, "    ✦    ".join(parts), 11, "semi", anchor="center")
        if self.message:
            mx = x0 - 10 + band_w + 24
            p.text(mx, by + band_h / 2, self.message, 9, fill="#ff9f9f" if self.message.startswith("⚠") else DIM,
                   anchor="w", width=w - 36 - mx, lines=2)

        dx0 = w - 36 - DETAIL_W
        main = (120, 160, dx0 - 20, h - 24)
        p.glass(main, 20, tint=PANEL_TINT)
        self.layout_grid(p, main)
        detail = (dx0, 160, w - 36, h - 24)
        p.glass(detail, 20, tint=PANEL_TINT)
        self.layout_detail(p, detail)

    # -- the grid (entries of a kind, or the picker's)
    def layout_grid(self, p, box):
        px0, py0, px1, py1 = box
        X, X1 = px0 + 24, px1 - 24
        y = py0 + 20
        pk = self.picker
        if pk:
            p.text(X, y + 15, pk["title"], 13, "semi", anchor="w", width=X1 - X - 140, lines=1)
            cw = self.bw(p, "Cancel")
            self.button(p, (X1 - cw, y, X1, y + 30), "Cancel", self.escape, "pk-cancel")
            kind = pk["kind"]
        else:
            kind = self.kind
            tx = X
            for k in self.lib.kinds_used():
                label = f"{self.lib.label(k)}  {sum(1 for it in self.lib.items if it['kind'] == k)}"
                tw = p.tw(label, 10, "semi") + 28
                if tx + tw > X1 - 345:
                    break
                tb = (tx, y, tx + tw, y + 30)
                on = k == self.kind
                p.pill(tb, (255, 255, 255, 235) if on else (255, 255, 255, 60 if self.hover_key == f"k:{k}" else 22))
                p.text(tx + tw / 2, y + 15, label, 10, "semi", fill="#1c1838" if on else WHITE, anchor="center")
                if not on:
                    self.hits.append((tb, lambda k=k: self.show_kind(k), f"k:{k}"))
                tx += tw + 6
            nw = self.bw(p, "New", icon=True)
            self.button(p, (X1 - nw, y, X1, y + 30), "New", self.new_entry, "new", icon="add")
            sx1 = X1 - nw - 10
            self.entry("search", (sx1 - 200, y, sx1, y + 30), self.search, self.set_search)
            p.icon(sx1 - 214, y + 15, "\ue721", 11, DIM)                       # magnifier
        y += 46
        items = self.lib.of_kind(kind, "" if pk else self.search)
        tiles = ([None] if pk and pk["none"] else []) + [it for it in items if not (pk and it is pk["exclude"])]
        cols = max(1, int((X1 - X + GAP) // (TILE_W + GAP)))
        rows_vis = max(1, int((py1 - 16 - y + GAP) // (TILE_H + GAP)))
        rows = (len(tiles) + cols - 1) // cols
        self.max_scroll = max(0, rows - rows_vis)
        scroll = min(pk["scroll"] if pk else self.scroll, self.max_scroll)
        if pk:
            pk["scroll"] = scroll
        else:
            self.scroll = scroll
        if not tiles:
            p.text(X, y + 4, "Nothing here." + ("  + New adds an entry." if not pk else ""), 10, fill=FAINT)
        gx0 = X + (X1 - X - (cols * (TILE_W + GAP) - GAP)) / 2
        for i, it in enumerate(tiles[scroll * cols:(scroll + rows_vis) * cols]):
            r, c = divmod(i, cols)
            tx, ty = gx0 + c * (TILE_W + GAP), y + r * (TILE_H + GAP)
            self.tile(p, tx, ty, it, pk)
        if self.max_scroll:
            top, bot = y, py1 - 16
            th = max(30, (bot - top) * rows_vis / rows)
            t = top + (bot - top - th) * scroll / self.max_scroll
            p.rect((px1 - 12, t, px1 - 8, t + th), (255, 255, 255, 70))
            ScrollDrag((px1 - 12, top, px1 - 8, bot), (t, t + th), self.max_scroll, self.set_scroll).add(self)

    def tile(self, p, tx, ty, it, pk):
        key = f"t:{it['id'] if it else '-none-'}"
        on = it is not None and it is self.sel and not pk
        hot = self.hover_key == key
        TW, TH = p.K(TILE_W), p.K(TILE_H)
        bg = self._tiles.get((TW, TH, hot))
        if bg is None:
            bg = self._tiles[(TW, TH, hot)] = _rr(TW, TH, p.K(12), (255, 255, 255, 34 if hot else 16))
        p.composite(bg, p.K(tx), p.K(ty))
        if on:
            p.outline((tx, ty, tx + TILE_W, ty + TILE_H), 12, GOLD + (255,), 2)
        if it is None:
            p.icon(tx + TILE_W / 2, ty + TILE_PIC / 2 + 4, "close", 22, FAINT)
            p.text(tx + TILE_W / 2, ty + TILE_H - 22, "None", 9, "semi", fill=DIM, anchor="center")
            self.hits.append(((tx, ty, tx + TILE_W, ty + TILE_H), lambda: pk["on_pick"](None), key))
            return
        rel = Library.first_picture(it)
        if rel:
            im = self.thumb(rel, p.K(TILE_PIC - 8))
            if im:
                p.composite(im, p.K(tx + TILE_W / 2) - im.width // 2, p.K(ty + 4 + TILE_PIC / 2) - im.height // 2)
            elif im is None and (self.game, rel, 256) not in self.thumbs:
                p.text(tx + TILE_W / 2, ty + TILE_PIC / 2, "…", 12, fill=FAINT, anchor="center")
        else:
            p.text(tx + TILE_W / 2, ty + TILE_PIC / 2, "no picture", 8, fill=FAINT, anchor="center")
        p.text(tx + TILE_W / 2, ty + TILE_PIC + 18, self.fit(it.get("short") or it["name"], 9, "semi", TILE_W - 12),
               9, "semi", anchor="center")
        if it.get("name") and it.get("name") != it.get("short"):
            p.text(tx + TILE_W / 2, ty + TILE_PIC + 32, self.fit(it["name"], 7, "", TILE_W - 12), 7, fill=FAINT,
                   anchor="center")
        if it.get("type"):
            t = it["type"]
            bw = p.tw(t, 7, "semi") + 12
            p.pill((tx + 6, ty + 6, tx + 6 + bw, ty + 22), (12, 10, 32, 200))
            p.text(tx + 6 + bw / 2, ty + 14, t, 7, "semi", fill=GOLD_HEX, anchor="center")
        n = sum(len(v) for v in it.get("pictures", {}).values())
        if n > 1:
            p.text(tx + TILE_W - 8, ty + 8, str(n), 7, "semi", fill=DIM, anchor="ne")
        fn = (lambda it=it: pk["on_pick"](it)) if pk else (lambda it=it: self.select(it))
        self.hits.append(((tx, ty, tx + TILE_W, ty + TILE_H), fn, key))

    # -- the chosen entry
    def layout_detail(self, p, box):
        px0, py0, px1, py1 = box
        X, X1 = px0 + 24, px1 - 24
        it = self.sel
        if it is None or it not in self.lib.items:
            p.text(X, py0 + 24, "Choose an entry on the left.", 11, "semi")
            p.text(X, py0 + 52, "Here you name it, set its type and default gear, sort its pictures, merge two "
                                "spellings of one character (Merge into…) and add pictures (Add picture… or "
                                "Ctrl+V).", 9, fill=DIM, width=X1 - X, lines=5)
            return
        kinfo = self.lib.kinds.get(it["kind"], {})
        ident = (self.game, it["kind"], it["id"], id(it))
        # bottom up: actions, pictures, links/type, fields; the preview gets the rest
        y = py1 - 20 - 32
        acts = [("Add picture…", self.add_files, "add", True), ("Merge into…", lambda: self.merge(it), "merge", False),
                ("Recycle", lambda: self.recycle_entry(it), "recycle", False)]
        ax = X
        for label, fn, key, main in acts:
            bw = self.bw(p, label)
            self.button(p, (ax, y, ax + bw, y + 32), label, fn, f"d:{key}", main=main)
            ax += bw + 8
        y -= 34
        # the style new pictures go to
        p.text(X, y + 13, "Add / paste as", 8, fill=FAINT, anchor="w")
        cx = X + p.tw("Add / paste as", 8) + 10
        sb = (cx, y, cx + 170, y + 26)
        p.pill(sb, (255, 255, 255, 30))
        p.text((sb[0] + sb[2]) / 2, y + 13, self.fit(self.add_style, 9, "semi", 120), 9, "semi", anchor="center")
        for d, ic, bx in ((-1, "left", sb[0] + 12), (1, "right", sb[2] - 12)):
            p.icon(bx, y + 13, ic, 7, DIM)
            self.hits.append(((bx - 12, y, bx + 12, y + 26), lambda d=d: self.cycle_style(d), f"st:{d}"))
        # pictures per style
        pics = it.get("pictures", {})
        TH = 58
        rows = []
        for style, lst in pics.items():
            per = max(1, int((X1 - X - 96) // (TH + 6)))
            rows += [(style if i == 0 else "", lst[i:i + per]) for i in range(0, len(lst), per)]
        pic_h = len(rows) * (TH + 8) + (40 if self.pic else 0) + 22
        y_pics = y - 10 - pic_h
        # fields
        fields_h = 3 * 36 + (34 if kinfo.get("typed") and self.lib.types else 0) + 46 * bool(kinfo.get("defaults"))
        y_fields = y_pics - 6 - fields_h
        prev_h = max(0, y_fields - 10 - (py0 + 20))
        yy = py0 + 20
        if self.pic and prev_h > 60:
            im = self.thumb(self.pic[1], p.K(min(prev_h, X1 - X)), 512)
            if im:
                p.composite(im, p.K((X + X1) / 2) - im.width // 2, p.K(yy + prev_h / 2) - im.height // 2)
            p.text(X1, yy + prev_h - 2, self.fit(f"{self.pic[0]} · {Path(self.pic[1]).name}", 8, "", X1 - X), 8,
                   fill=FAINT, anchor="se")
        elif prev_h > 60:
            p.text((X + X1) / 2, yy + prev_h / 2, "No picture yet: Add picture… or Ctrl+V", 9, fill=FAINT,
                   anchor="center")
        y = y_fields
        for field, label in (("name", "Name"), ("short", "Short name"), ("tags", "YouTube tags")):
            p.text(X, y + 15, label, 9, fill=DIM, anchor="w")
            self.entry(f"f:{field}", (X + 100, y + 1, X1, y + 29), it.get(field, ""),
                       self.set_field(it, field, False), ident)
            y += 36
        if kinfo.get("typed") and self.lib.types:
            p.text(X, y + 13, "Type", 9, fill=DIM, anchor="w")
            tx = X + 100
            tw = (X1 - tx - 4 * (len(self.lib.types) - 1)) / len(self.lib.types)
            for t in self.lib.types:
                b = (tx, y, tx + tw, y + 26)
                on = it.get("type") == t
                p.pill(b, YELLOW + (255,) if on else (255, 255, 255, 60 if self.hover_key == f"ty:{t}" else 22))
                p.text((b[0] + b[2]) / 2, y + 13, self.fit(t, 8, "semi", tw - 6), 8, "semi",
                       fill="#1c1a12" if on else WHITE, anchor="center")
                self.hits.append((b, lambda t=t: self.set_type(it, t), f"ty:{t}"))
                tx += tw + 4
            y += 34
        if kinfo.get("defaults"):
            dx = X
            for kind in kinfo["defaults"]:
                other = self.lib.get(kind, it.get(kind, "")) if it.get(kind) else None
                b = (dx, y, dx + (X1 - X - 10) / 2, y + 40)
                hot = self.hover_key == f"df:{kind}"
                p.pill(b, (255, 255, 255, 50 if hot else 22))
                rel = Library.first_picture(other) if other else None
                im = self.thumb(rel, p.K(32)) if rel else None
                if im:
                    p.composite(im, p.K(b[0] + 24) - im.width // 2, p.K(y + 20) - im.height // 2)
                elif not other:
                    p.icon(b[0] + 24, y + 20, "add", 10, DIM)
                label = self.lib.one(kind)
                p.text(b[0] + 46, y + 12, label.upper(), 7, "semi", fill=GOLD_HEX, anchor="w")
                p.text(b[0] + 46, y + 28, self.fit(other["name"] if other else "none", 9, "semi", b[2] - b[0] - 56),
                       9, "semi", fill=WHITE if other else FAINT, anchor="w")
                self.hits.append((b, lambda kind=kind: self.set_default(it, kind), f"df:{kind}"))
                dx = b[2] + 10
            y += 46
        # pictures
        y = y_pics
        p.text(X, y, "PICTURES", 9, "semi", fill=GOLD_HEX)
        y += 22
        for style, lst in rows:
            if style:
                p.text(X, y + TH / 2, self.fit(style, 8, "semi", 88), 8, "semi", fill=DIM, anchor="w")
            tx = X + 96
            for rel in lst:
                st = next(s for s, l in pics.items() if rel in l)
                b = (tx, y, tx + TH, y + TH)
                key = f"p:{rel}"
                p.composite(self._small_bg(p.K(TH), self.hover_key == key), p.K(tx), p.K(y))
                im = self.thumb(rel, p.K(TH - 6))
                if im:
                    p.composite(im, p.K(tx + TH / 2) - im.width // 2, p.K(y + TH / 2) - im.height // 2)
                if self.pic == (st, rel):
                    p.outline(b, 8, GOLD + (255,), 2)
                if pics[st][0] == rel and len(pics[st]) > 1:
                    p.text(tx + 4, y + 2, "★", 7, fill=GOLD_HEX)
                self.hits.append((b, lambda st=st, rel=rel: self._show_pic(st, rel), key))
                tx += TH + 6
            y += TH + 8
        if self.pic:
            st, rel = self.pic
            ax = X
            acts = []
            if pics.get(st) and pics[st][0] != rel:
                acts.append(("Make default", lambda: self.make_default(it, st, rel), "mk"))
            if sum(len(v) for v in pics.values()) > 1:
                acts.append(("Own entry", lambda: self.own_entry(it, st, rel), "own"))
            acts.append(("Recycle picture", lambda: self.recycle_picture(it, st, rel), "rp"))
            for label, fn, key in acts:
                bw = self.bw(p, label, 8)
                self.button(p, (ax, y + 4, ax + bw, y + 30), label, fn, f"pa:{key}", size=8)
                ax += bw + 6

    def _small_bg(self, px, hot):
        k = ("s", px, hot)
        if k not in self._tiles:
            self._tiles[k] = _rr(px, px, round(8 * self.k), (255, 255, 255, 40 if hot else 18))
        return self._tiles[k]

    def _show_pic(self, style, rel):
        self.pic = (style, rel)
        self.add_style = style
        self.redraw_later()
