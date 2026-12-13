"""A settings sheet over a page: edit part of a JSON settings file in the app instead of in a text editor.

What it shows is described, not drawn by hand, so any page can open one:

  Field(key, label, kind, width, options=(), hint="")    kind: text | num | time | bool | choice
  Form(title, data, fields)                    one record (dotted keys reach inside: "duck.ratio")
  Rows(title, rows, fields, new, sub=None)     a list of records: ▲ ▼ to reorder, ✕ to remove, + Add
  Sub(key, fields, new, label)                 a list inside each row (e.g. the uses of a music track)

  Sheet(title, subtitle, groups, save)         save() writes the file; raise ValueError to refuse (the message
                                               is shown in the sheet)

The host page (a CanvasPage) calls sheet.draw(page, p, w, h) last in its layout, sends the mouse wheel to
sheet.wheel(d) and Escape to page.close_sheet().
"""
from __future__ import annotations

import copy
import tkinter as tk
from dataclasses import dataclass, field

from PIL import Image

WHITE, DIM, FAINT, GOLD_HEX = "#ffffff", "#cfc8f2", "#8f88b8", "#f6d77a"
RED = "#ff9f9f"
YELLOW = (255, 225, 74)
ROW_H = 34
FIELD_BG, FIELD_EDGE, FIELD_FOCUS = "#231d4e", "#4b4385", "#f6d77a"


@dataclass
class Field:
    key: str
    label: str
    kind: str = "text"             # text | num | time | bool | choice
    width: float = 90
    options: tuple = ()
    hint: str = ""


@dataclass
class Form:
    title: str
    data: dict
    fields: list
    note: str = ""


@dataclass
class Sub:
    key: str
    fields: list
    new: dict
    label: str = "use"


@dataclass
class Rows:
    title: str
    rows: list
    fields: list
    new: dict
    sub: Sub | None = None
    note: str = ""


def get(d: dict, key: str):
    for part in key.split(".")[:-1]:
        d = d.get(part) or {}
    return d.get(key.split(".")[-1])


def put(d: dict, key: str, value):
    parts = key.split(".")
    for part in parts[:-1]:
        d = d.setdefault(part, {})
    if value is None:
        d.pop(parts[-1], None)
    else:
        d[parts[-1]] = value


def shown(value, kind) -> str:
    if value is None:
        return ""
    if kind == "num" and isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse(text: str, kind: str):
    """What was typed -> the JSON value (None = leave the key out). Raises ValueError."""
    t = text.strip()
    if t == "":
        return None
    if kind == "num":
        v = float(t.replace(",", "."))
        return int(v) if v.is_integer() else v
    if kind == "time":                      # 12, 12.5, 1:05, -0:02
        if ":" in t:
            from videomaker.rules import parse_time
            parse_time(t)
            return t
        v = float(t.replace(",", "."))
        return int(v) if v.is_integer() else v
    return t


class Sheet:
    def __init__(self, title: str, subtitle: str, groups: list, save):
        self.title, self.subtitle, self.groups, self.save_fn = title, subtitle, groups, save
        self.original = copy.deepcopy([self._data(g) for g in groups])
        self.scroll = 0.0
        self.error = ""
        self.entries: dict = {}
        self.max_scroll = 0.0

    @staticmethod
    def _data(g):
        return g.data if isinstance(g, Form) else g.rows

    def changed(self) -> bool:
        return [self._data(g) for g in self.groups] != self.original

    # ------------------------------------------------------------ drawing
    def draw(self, page, p, w, h):
        p.composite(Image.new("RGBA", p.img.size, (6, 4, 20, 160)))
        p.texts.clear()                       # the page's own text sits under the sheet
        p.icons.clear()
        p.ops.clear()
        page.widgets.clear()
        page.drags.clear()
        page.hits.append(((0, 0, w, h), lambda: None, None))           # the page underneath is not clickable
        x0, y0, x1, y1 = 150, 60, w - 60, h - 40
        p.glass((x0, y0, x1, y1), 22, tint=(24, 18, 60, 215))
        p.text(x0 + 28, y0 + 20, self.title, 18, "semi")
        p.text(x0 + 28, y0 + 54, self.subtitle, 10, fill=DIM, width=x1 - x0 - 300, lines=2)
        # Save / Cancel, top right
        bx = x1 - 28
        for label, fn, key, main in (("Save", self.do_save, "sh-save", True), ("Cancel", page.close_sheet,
                                                                                "sh-cancel", False)):
            bw = 36 + p.tw(label, 10, "semi")
            box = (bx - bw, y0 + 22, bx, y0 + 54)
            if main:
                p.pill(box, YELLOW + (255,) if self.changed() else (120, 112, 150, 255))
                p.text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, label, 10, "semi", fill="#1c1a12",
                       anchor="center")
            else:
                p.glass(box, 16, tint=(255, 255, 255, 30))
                p.text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, label, 10, "semi", anchor="center")
            page.hits.append((box, fn, key))
            bx = box[0] - 10
        if self.error:
            p.text(x0 + 28, y0 + 92, "⚠ " + self.error, 10, fill=RED, width=x1 - x0 - 56, lines=2)
        # content, scrolled
        top, bottom = y0 + (122 if self.error else 96), y1 - 20
        self.band = (top, bottom)
        self.page, self.p = page, p
        y = top - self.scroll
        cx0, cx1 = x0 + 28, x1 - 28
        for gi, g in enumerate(self.groups):
            y = self._group(gi, g, cx0, cx1, y)
            y += 18
        self.max_scroll = max(0.0, (y + self.scroll) - bottom)
        self.scroll = min(self.scroll, self.max_scroll)
        if self.max_scroll > 0:                       # a thin scroll bar
            frac = (bottom - top) / (bottom - top + self.max_scroll)
            th = max(30, (bottom - top) * frac)
            ty = top + (bottom - top - th) * (self.scroll / self.max_scroll)
            p.rect((x1 - 12, ty, x1 - 8, ty + th), (255, 255, 255, 70))
            from creator.canvaspage import ScrollDrag
            ScrollDrag((x1 - 12, top, x1 - 8, bottom), (ty, ty + th), self.max_scroll,
                       lambda v: setattr(self, "scroll", v)).add(page)

    def vis(self, y0, y1) -> bool:
        return y0 >= self.band[0] - 1 and y1 <= self.band[1] + 1

    def _group(self, gi, g, x0, x1, y):
        p = self.p
        if self.vis(y, y + 24):
            p.text(x0, y, g.title.upper(), 9, "semi", fill=GOLD_HEX)
        y += 24
        if g.note:
            if self.vis(y, y + 18):
                p.text(x0, y, g.note, 9, fill=FAINT, width=x1 - x0, lines=1)
            y += 20
        if isinstance(g, Form):
            for f in g.fields:
                if self.vis(y, y + ROW_H):
                    p.text(x0 + 4, y + ROW_H / 2, f.label, 10, fill=DIM, anchor="w")
                    self._cell(f"{gi}|{f.key}", g.data, f, x0 + 220, y)
                    if f.hint:
                        p.text(x0 + 220 + f.width + 10, y + ROW_H / 2, f.hint, 8, fill=FAINT, anchor="w")
                y += ROW_H + 4
            return y
        # Rows: a header, then one line per record (+ its sub-list)
        hx = x0 + 56
        if self.vis(y, y + 18):
            for f in g.fields:
                p.text(hx + 2, y, f.label, 8, "semi", fill=FAINT)
                hx += f.width + 8
        y += 20
        for ri, row in enumerate(g.rows):
            y = self._row(gi, g, ri, row, x0, x1, y)
        if self.vis(y, y + 30):
            self._button((x0, y + 2, x0 + 40 + p.tw("Add", 10, "semi") + 20, y + 30), "+  Add",
                         lambda g=g: self._add(g), f"sh-add|{gi}")
        return y + 36

    def _row(self, gi, g, ri, row, x0, x1, y):
        p = self.p
        if self.vis(y, y + ROW_H):
            p.glass((x0, y - 2, x1, y + ROW_H + 2), 10, tint=(255, 255, 255, 14))
            for d, ic, bx in ((-1, "up", x0 + 14), (1, "down", x0 + 36)):
                ok = 0 <= ri + d < len(g.rows)
                p.icon(bx, y + ROW_H / 2, ic, 8, WHITE if ok else "#4d4775")
                if ok:
                    self.page.hits.append(((bx - 10, y, bx + 10, y + ROW_H),
                                           lambda d=d: self._move(g.rows, ri, d), f"sh-mv|{gi}|{ri}|{d}"))
            x = x0 + 56
            for f in g.fields:
                self._cell(f"{gi}|{ri}|{f.key}", row, f, x, y)
                x += f.width + 8
            self._x(x1 - 18, y + ROW_H / 2, lambda: self._remove(g.rows, ri), f"sh-del|{gi}|{ri}")
        y += ROW_H + 6
        if g.sub:
            items = row.setdefault(g.sub.key, [])
            for si, item in enumerate(items):
                if self.vis(y, y + ROW_H):
                    p.text(x0 + 70, y + ROW_H / 2, "↳", 10, fill=FAINT, anchor="w")
                    x = x0 + 92
                    for f in g.sub.fields:
                        p.text(x, y + ROW_H / 2, f.label, 8, fill=FAINT, anchor="w")
                        lw = p.tw(f.label, 8) + 8
                        self._cell(f"{gi}|{ri}|{g.sub.key}|{si}|{f.key}", item, f, x + lw, y)
                        x += lw + f.width + 16
                    if len(items) > 1:
                        self._x(x + 6, y + ROW_H / 2, lambda items=items, si=si: self._remove(items, si),
                                f"sh-sdel|{gi}|{ri}|{si}")
                y += ROW_H + 4
            if self.vis(y, y + 26):
                label = f"+  Add a {g.sub.label}"
                self._button((x0 + 92, y, x0 + 92 + p.tw(label, 9, "semi") + 28, y + 26), label,
                             lambda items=items, new=g.sub.new: self._append(items, new), f"sh-sadd|{gi}|{ri}",
                             size=9)
            y += 34
        return y

    def _x(self, cx, cy, fn, key):
        self.p.icon(cx, cy, "close", 8, DIM)
        self.page.hits.append(((cx - 12, cy - 12, cx + 12, cy + 12), fn, key))

    def _button(self, box, label, fn, key, size=10):
        self.p.glass(box, (box[3] - box[1]) / 2, tint=(255, 255, 255, 26))
        self.p.text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, label, size, "semi", anchor="center")
        self.page.hits.append((box, fn, key))

    def _cell(self, key, data, f: Field, x, y):
        p, page = self.p, self.page
        box = (x, y + 3, x + f.width, y + ROW_H - 3)
        value = get(data, f.key)
        cy = y + ROW_H / 2
        if f.kind == "bool":
            on = bool(value)
            pb = (x, cy - 11, x + 44, cy + 11)
            p.pill(pb, (YELLOW if on else (90, 84, 130)) + (255,))
            p.circle(pb[2] - 11 if on else pb[0] + 11, cy, 16, (28, 26, 18, 255) if on else (220, 215, 240, 255))
            page.hits.append((pb, lambda: self._set(data, f.key, not on), f"sh|{key}"))
            return
        if f.kind == "choice":
            cur = shown(value, "text") or (f.options[0] if f.options else "")
            p.glass(box, 12, tint=(255, 255, 255, 30))
            p.text((box[0] + box[2]) / 2, cy, page.fit(cur, 9, "semi", f.width - 36), 9, "semi", anchor="center")
            opts = list(f.options)
            for d, ic, bx in ((-1, "left", box[0] + 11), (1, "right", box[2] - 11)):
                p.icon(bx, cy, ic, 7, DIM)

                def cycle(d=d, cur=cur):
                    i = opts.index(cur) if cur in opts else 0
                    self._set(data, f.key, opts[(i + d) % len(opts)])
                page.hits.append(((bx - 11, box[1], bx + 11, box[3]), cycle, f"sh|{key}|{d}"))
            return
        self._entry(key, box, shown(value, f.kind), lambda t: put(data, f.key, parse(t, f.kind)))

    def _entry(self, key, box, value, apply):
        page = self.page
        got = self.entries.get(key)
        if got is None:
            frame = tk.Frame(page.cv, bg=FIELD_BG, highlightthickness=1, highlightbackground=FIELD_EDGE,
                             highlightcolor=FIELD_FOCUS)
            e = tk.Entry(frame, bg=FIELD_BG, fg=WHITE, insertbackground=WHITE, relief="flat", bd=0,
                         font=("Segoe UI", 10), highlightthickness=0, selectbackground="#5a4ea0",
                         selectforeground=WHITE)
            e.pack(fill="both", expand=True, padx=round(6 * page.k))
            e.frame = frame
            e._shown = None
            e.bind("<KeyRelease>", lambda ev, k=key: self._commit(k), add="+")
            e.bind("<FocusOut>", lambda ev, k=key: self._commit(k, final=True), add="+")
            e.bind("<Return>", lambda ev: page.cv.focus_set())
            got = [e, apply]
            self.entries[key] = got
        e = got[0]
        got[1] = apply
        try:
            focused = page.focus_get() is e
        except (tk.TclError, KeyError):
            focused = False
        if not focused and e._shown != value:
            e.delete(0, "end")
            e.insert(0, value)
            e._shown = value
        page.widgets.append((e.frame, box))

    def _commit(self, key, final=False):
        e, apply = self.entries[key]
        text = e.get()
        try:
            apply(text)
            e._shown = text
            e.frame.configure(highlightbackground=FIELD_EDGE)
            if final:
                self.page.redraw_later()
        except ValueError:
            e.frame.configure(highlightbackground="#ff6b81")      # not a number / time: red rim, not saved

    # ------------------------------------------------------------ edits
    def _set(self, data, key, value):
        put(data, key, value)
        self.page.redraw_later()

    def _move(self, rows, i, d):
        rows[i], rows[i + d] = rows[i + d], rows[i]
        self.page.redraw_later()

    def _remove(self, rows, i):
        del rows[i]
        self.page.redraw_later()

    def _append(self, rows, new):
        rows.append(copy.deepcopy(new))
        self.page.redraw_later()

    def _add(self, g: Rows):
        g.rows.append(copy.deepcopy(g.new))
        self.scroll = self.max_scroll + 200
        self.page.redraw_later()

    def wheel(self, d):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll - d / 120 * 60))
        self.page.redraw_later()

    def do_save(self):
        self.page.cv.focus_set()              # the field being typed in commits first
        self.page.update_idletasks()
        try:
            self.save_fn()
        except (ValueError, OSError) as e:
            self.error = str(e)
            self.page.redraw_later()
            return
        self.page.close_sheet(saved=True)
