"""🔍 Study video: tag the phases of a recording, save it to the library, auto-detect the next ones."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import phases as P
from .engine import VIDEO_EXT, PresetBook
from .theme import (BOLD, FIELD, FIELD_EDGE, GOLD, NIGHT, NIGHT_2, PANEL, TEXT, TEXT_DIM, VIOLET_HI,
                    apply_theme, paint_panels, style_window)

VIDEO_TYPES = [("Videos", " ".join(f"*{e}" for e in sorted(VIDEO_EXT))), ("All files", "*.*")]

# timeline rows (y, height)
RULER = (0, 16)
STRIP = (18, 54)
BAND = (90, 30)       # caption above it, in the gap after the filmstrip
DET = (124, 12)
HUD = (152, 32)       # caption above it
TL_HEIGHT = 188
PAD = 8           # left/right margin inside the timeline
THUMB_W = 96      # filmstrip thumbnail width (height = STRIP[1])
GRAB = 6          # px: how close to a boundary the mouse must be to drag it

HELP = ("Click / drag the timeline to move · ←/→ one step (Shift: 5 s) · Space play\n"
        "1-9 phase of the part under the playhead · Ctrl+1-9 new phase from here\n"
        "S split here · Del merge with previous · PgUp/PgDn previous / next cut\n"
        "Drag a cut on the coloured band to move it · right-click a part for more\n"
        "Ctrl+wheel zoom · Ctrl+Z undo · Ctrl+S save to library")


class StudyWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, rules_path: str | Path, preset: str | None = None,
                 video: str | None = None):
        super().__init__(master)
        self.title("Video Maker – Study video")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1400, sw - 60), min(880, sh - 100)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+20")
        self.minsize(900, 600)
        self.rules_path = Path(rules_path)
        self.book: PresetBook | None = None
        self.scan: P.Scan | None = None
        self.segs: list[P.Segment] = []
        self.det: P.Detection | None = None
        self.hud = None              # (n,) overall HUD score
        self.boss = None             # (n,) boss bar score
        self.pos = 0                 # playhead frame
        self.undo: list[list[P.Segment]] = []
        self.dirty = False
        self.saved_entry: P.Entry | None = None
        self.pps = 10.0              # timeline pixels per second
        self.fit = True
        self.drag: tuple | None = None
        self.playing = False
        self.busy = False
        self.q: queue.Queue = queue.Queue()
        self._img_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._preview_img = None

        self._build()
        paint_panels(self)
        self._no_button_focus(self)   # Space = play, never "press the focused button"
        style_window(self)
        self.load_book(preset)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Key>", self.on_key)
        self.after(100, self._poll)
        if video:
            self.after(200, lambda: self.open_video(video))

    # ================================================================== UI
    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Button(top, text="📂 Open video…", command=self.pick_video).pack(side="left")
        ttk.Label(top, text="   Preset:").pack(side="left")
        self.preset = tk.StringVar()
        self.preset_box = ttk.Combobox(top, textvariable=self.preset, state="readonly", width=16)
        self.preset_box.pack(side="left")
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.on_preset())
        self.detect_btn = ttk.Button(top, text="🔍 Auto-detect", command=self.run_detect)
        self.detect_btn.pack(side="left", padx=(12, 2))
        self.use_btn = ttk.Button(top, text="⤵ Use detected", command=self.use_detected)
        self.use_btn.pack(side="left", padx=2)
        self.save_btn = ttk.Button(top, text="💾 Save to library", command=self.save, style="Accent.TButton")
        self.save_btn.pack(side="left", padx=(12, 2))
        ttk.Button(top, text="📋 Copy timecodes", command=self.copy_timecodes).pack(side="left", padx=2)
        ttk.Button(top, text="📚 Library…", command=self.show_library).pack(side="right")
        ttk.Button(top, text="Reload rules", command=lambda: self.load_book(self.preset.get())).pack(side="right",
                                                                                                    padx=4)

        self.status = ttk.Label(self, text="Open a recording to study.", padding=(6, 2, 6, 6),
                                style="Status.TLabel")
        self.status.pack(side="bottom", fill="x")
        self.pbar = ttk.Progressbar(self, maximum=1000)
        self.pbar.pack(side="bottom", fill="x", padx=6)

        # timeline
        tl = ttk.Frame(self, padding=(6, 0))
        tl.pack(side="bottom", fill="x")
        bar = ttk.Frame(tl)
        bar.pack(fill="x")
        self.lib_lbl = ttk.Label(bar, text="", style="Status.TLabel")
        self.lib_lbl.pack(side="left")
        ttk.Button(bar, text="Fit", width=4, command=self.zoom_fit).pack(side="right")
        ttk.Button(bar, text="+", width=3, command=lambda: self.zoom(1.6)).pack(side="right", padx=2)
        ttk.Button(bar, text="−", width=3, command=lambda: self.zoom(1 / 1.6)).pack(side="right")
        ttk.Label(bar, text="Zoom ", style="Status.TLabel").pack(side="right")
        self.tl = tk.Canvas(tl, height=TL_HEIGHT, bg=FIELD, highlightthickness=1, highlightbackground=FIELD_EDGE)
        self.tl.pack(fill="x")
        self.tl_sb = ttk.Scrollbar(tl, orient="horizontal", command=self._xview)
        self.tl_sb.pack(fill="x")
        self.tl.configure(xscrollcommand=self.tl_sb.set)
        self.tl.bind("<Configure>", lambda e: self.redraw())
        self.tl.bind("<ButtonPress-1>", self.on_press)
        self.tl.bind("<B1-Motion>", self.on_motion)
        self.tl.bind("<ButtonRelease-1>", self.on_release)
        self.tl.bind("<Motion>", self.on_hover)
        self.tl.bind("<Button-3>", self.on_right_click)
        self.tl.bind("<MouseWheel>", self.on_wheel)

        body = ttk.Frame(self, padding=6)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.preview = tk.Canvas(body, bg="black", highlightthickness=1, highlightbackground=FIELD_EDGE)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview.bind("<Configure>", lambda e: self.show_frame())

        side = ttk.Frame(body, width=380)
        side.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        side.rowconfigure(1, weight=1)
        self.phase_box = ttk.LabelFrame(side, text="Phases (key)", padding=6)
        self.phase_box.grid(row=0, column=0, sticky="ew")
        segf = ttk.LabelFrame(side, text="Parts", padding=4)
        segf.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        segf.rowconfigure(0, weight=1)
        segf.columnconfigure(0, weight=1)
        cols = ("start", "end", "len", "phase")
        self.tree = ttk.Treeview(segf, columns=cols, show="headings", selectmode="browse", height=8)
        for c, t, wd in (("start", "Start", 64), ("end", "End", 64), ("len", "Length", 60), ("phase", "Phase", 150)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=wd, minwidth=40, stretch=c == "phase")
        sb = ttk.Scrollbar(segf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Button-3>", self.on_tree_right_click)
        speed = ttk.Frame(side)
        speed.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.play_btn = ttk.Button(speed, text="▶ Play", width=8, command=self.toggle_play)
        self.play_btn.pack(side="left")
        ttk.Label(speed, text="  Speed").pack(side="left")
        self.speed = tk.StringVar(value="2x")
        ttk.Combobox(speed, textvariable=self.speed, values=["1x", "2x", "4x", "8x"], width=4,
                     state="readonly").pack(side="left", padx=4)
        ttk.Label(side, text=HELP, style="Status.TLabel", justify="left", wraplength=380).grid(
            row=3, column=0, sticky="ew", pady=(6, 0))

    def _no_button_focus(self, w: tk.Misc):
        for c in w.winfo_children():
            if isinstance(c, ttk.Button):
                c.configure(takefocus=False)
            elif isinstance(c, ttk.Combobox):
                c.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self.tl.focus_set), add="+")
            self._no_button_focus(c)

    # ================================================================== rules / presets
    def load_book(self, preset: str | None = None):
        try:
            self.book = PresetBook(self.rules_path)
        except Exception as e:
            messagebox.showerror("Rules error", f"{self.rules_path}\n\n{e}", parent=self)
            return
        with_phases = [n for n in self.book.names if P.phase_list(self.book.presets[n])]
        names = with_phases or self.book.names
        self.preset_box["values"] = names
        if preset in names:
            self.preset.set(preset)
        elif self.preset.get() not in names:
            self.preset.set(names[0])
        self.on_preset(redetect=False)

    @property
    def phase_defs(self) -> list[tuple[str, str]]:
        if not self.book or self.preset.get() not in self.book.presets:
            return []
        return P.phase_list(self.book.presets[self.preset.get()])

    def color(self, label: str) -> str:
        if label == P.UNKNOWN:
            return P.UNKNOWN_COLOR
        for name, col in self.phase_defs:
            if name == label:
                return col
        return P.PALETTE[-1]

    def on_preset(self, redetect=True):
        for w in self.phase_box.winfo_children():
            w.destroy()
        defs = self.phase_defs
        if not defs:
            ttk.Label(self.phase_box, text='This preset has no "phases" in rules.json.', style="Panel.TLabel",
                      foreground=TEXT_DIM).pack(anchor="w")
        for i, (name, col) in enumerate(defs[:9]):
            self._phase_button(f"{i + 1}", name, col, lambda n=name: self.label_here(n))
        self._phase_button("0", P.UNKNOWN + "  (not sure / don't learn)", P.UNKNOWN_COLOR,
                           lambda: self.label_here(P.UNKNOWN))
        self.lib_lbl["text"] = P.Library(self.preset.get()).summary()
        self.redraw()
        if redetect and self.scan:
            self.run_detect()

    def _phase_button(self, key, name, col, cmd):
        row = tk.Frame(self.phase_box, bg=PANEL, cursor="hand2")
        row.pack(fill="x", pady=1)
        sw = tk.Label(row, text=key, bg=col, fg="#111", width=3, font=BOLD)
        sw.pack(side="left")
        lbl = tk.Label(row, text="  " + name, bg=PANEL, fg=TEXT, anchor="w", font=("Segoe UI", 10))
        lbl.pack(side="left", fill="x", expand=True)
        for w in (row, sw, lbl):
            w.bind("<Button-1>", lambda e: cmd())
            w.bind("<Enter>", lambda e, l=lbl: l.configure(bg=NIGHT_2))
            w.bind("<Leave>", lambda e, l=lbl: l.configure(bg=PANEL))

    # ================================================================== open / scan
    def pick_video(self):
        if not self.confirm_discard():
            return
        start = str(Path(self.scan.video).parent) if self.scan else str(Path.home() / "Videos")
        path = filedialog.askopenfilename(parent=self, filetypes=VIDEO_TYPES, initialdir=start)
        if path:
            self.open_video(path)

    def open_video(self, path: str):
        if self.busy:
            return
        if not Path(path).exists():
            messagebox.showerror("Study video", f"File not found:\n{path}", parent=self)
            return
        self.stop_play()
        self.busy = True
        self._set_buttons()
        self.status["text"] = f"Opening {Path(path).name}…"

        def work():
            try:
                s = P.scan(path, progress=lambda f, m: self.q.put(("p", f, m)))
                self.q.put(("scanned", s))
            except Exception as e:  # noqa: BLE001 - shown to the user
                self.q.put(("error", f"Could not scan {path}:\n{e}"))
        threading.Thread(target=work, daemon=True).start()

    def open_entry(self, e: P.Entry):
        """Open a library video (works even if the video file was moved: no thumbnails then)."""
        if not self.confirm_discard():
            return
        if Path(e.video).exists():
            self.open_video(e.video)
            return
        s = P.Scan.load_npz(e.npz_path)
        self.q.put(("scanned", s))

    def _scanned(self, s: P.Scan):
        self.scan = s
        self._img_cache.clear()
        r, self.hud = P.hud_scores(s)
        self.boss = r[:, 0]
        self._dot_total = P.dot_phases(s.dots)[0] if s.dots is not None else None
        self.pos = 0
        self.undo.clear()
        self.det = None
        self.fit = True
        entry = P.Library(self.preset.get()).get(s.vid)
        if entry is None:   # saved under another preset?
            for name in self.preset_box["values"]:
                entry = P.Library(name).get(s.vid)
                if entry:
                    self.preset.set(name)
                    self.on_preset(redetect=False)
                    break
        self.saved_entry = entry
        self.segs = [P.Segment(x.start, x.end, x.label) for x in entry.segments] if entry else \
            [P.Segment(0, s.duration, P.UNKNOWN)]
        self.dirty = False
        self.title(f"Video Maker – Study video – {Path(s.video).name}")
        self.refresh()
        self.show_frame()
        self.status["text"] = (f"{Path(s.video).name}: {P.fmt_time(s.duration)}, labels loaded from the library."
                               if entry else f"{Path(s.video).name}: {P.fmt_time(s.duration)}. Detecting…")
        self.pbar["value"] = 0
        self.run_detect(auto_apply=entry is None)

    # ================================================================== detection
    def run_detect(self, auto_apply=False):
        if not self.scan or (self.busy and not auto_apply):
            return
        self.busy = True
        self._set_buttons()
        s, preset, order = self.scan, self.preset.get(), [n for n, _ in self.phase_defs]
        self.status["text"] = "Detecting phases…"

        def work():
            try:
                self.q.put(("detected", P.detect(s, preset, order), auto_apply))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", f"Detection failed:\n{e}"))
        threading.Thread(target=work, daemon=True).start()

    def _detected(self, d: P.Detection, auto_apply: bool):
        self.det = d
        fresh = all(x.label == P.UNKNOWN for x in self.segs)
        msg = d.note
        if auto_apply and fresh:
            self.segs = [P.Segment(x.start, x.end, x.label) for x in d.segments]
            self.dirty = d.probs is not None
            if d.probs is not None:
                msg += "  Check the parts, fix them, then 💾 Save to library."
        elif not fresh and d.probs is not None:
            pct = P.agreement(self.segs, d.segments, self.scan.n, self.scan.fps) * 100
            msg += f"  It matches your labels on {pct:.0f}% of the video."
        self.status["text"] = msg
        self.refresh()

    def use_detected(self):
        if not self.det:
            return
        self.push_undo()
        self.segs = [P.Segment(x.start, x.end, x.label) for x in self.det.segments]
        self.changed()

    # ================================================================== segment editing
    def push_undo(self):
        self.undo.append([P.Segment(x.start, x.end, x.label) for x in self.segs])
        del self.undo[:-100]

    def do_undo(self):
        if self.undo:
            self.segs = self.undo.pop()
            self.changed()

    def changed(self):
        self.normalize()
        self.dirty = True
        self.refresh()

    def normalize(self):
        out: list[P.Segment] = []
        for s in self.segs:
            if s.end - s.start <= 1e-6:
                continue
            if out and out[-1].label == s.label and s.label != P.UNKNOWN:   # '?' parts keep their cuts
                out[-1].end = s.end
            else:
                out.append(s)
        if out:
            out[0].start = 0.0
            out[-1].end = self.scan.duration
        self.segs = out

    @property
    def t(self) -> float:
        return self.pos / self.scan.fps if self.scan else 0.0

    def seg_at(self, t: float) -> int:
        for i, s in enumerate(self.segs):
            if t < s.end:
                return i
        return len(self.segs) - 1

    def label_here(self, label: str, split=False):
        if not self.scan:
            return
        self.push_undo()
        if split:
            self._split(self.t)
        self.segs[self.seg_at(self.t)].label = label
        self.changed()

    def label_seg(self, i: int, label: str):
        self.push_undo()
        self.segs[i].label = label
        self.changed()

    def _split(self, t: float) -> bool:
        i = self.seg_at(t)
        s = self.segs[i]
        step = 1 / self.scan.fps
        if t - s.start < step / 2 or s.end - t < step / 2:
            return False
        self.segs[i:i + 1] = [P.Segment(s.start, t, s.label), P.Segment(t, s.end, s.label)]
        return True

    def split_here(self, t: float | None = None):
        if not self.scan:
            return
        self.push_undo()
        if self._split(self.t if t is None else t):
            # keep both halves even though they have the same label: normalise only on the next change
            self.dirty = True
            self.refresh()
        else:
            self.undo.pop()

    def merge_prev(self, i: int):
        if i <= 0:
            return
        self.push_undo()
        self.segs[i - 1].end = self.segs[i].end
        del self.segs[i]
        self.changed()

    def merge_next(self, i: int):
        if i >= len(self.segs) - 1:
            return
        self.push_undo()
        self.segs[i].end = self.segs[i + 1].end
        del self.segs[i + 1]
        self.changed()

    # ================================================================== save / export
    def save(self):
        if not self.scan:
            return
        preset = self.preset.get()
        known = [x for x in self.segs if x.label != P.UNKNOWN]
        if not known:
            messagebox.showinfo("Save to library", "Give at least one part a phase first (keys 1-9).", parent=self)
            return
        unk = [x for x in self.segs if x.label == P.UNKNOWN]
        if unk and not messagebox.askyesno(
                "Save to library", f"{len(unk)} part(s) are still '?' ({P.fmt_time(sum(x.length for x in unk))}). "
                                   "They won't be learned from.\n\nSave anyway?", parent=self):
            return
        try:
            self.saved_entry = P.Library(preset).save(self.scan, self.segs)
        except OSError as e:
            messagebox.showerror("Save to library", str(e), parent=self)
            return
        self.dirty = False
        self.lib_lbl["text"] = P.Library(preset).summary()
        self.status["text"] = f"Saved to the {preset} library. Next videos are detected from it."
        self.refresh()

    def copy_timecodes(self):
        if not self.scan:
            return
        txt = P.timecodes(self.segs)
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.status["text"] = "Copied (times in the recording): " + txt.replace("\n", " · ")

    def confirm_discard(self) -> bool:
        if not self.dirty or not self.scan:
            return True
        r = messagebox.askyesnocancel("Study video", f"Save the phases of {Path(self.scan.video).name} "
                                                     "to the library first?", parent=self)
        if r is None:
            return False
        if r:
            self.save()
            return not self.dirty
        return True

    def close(self):
        if self.confirm_discard():
            self.stop_play()
            self.destroy()

    # ================================================================== library window
    def show_library(self):
        LibraryWindow(self)

    # ================================================================== drawing
    def refresh(self):
        self._set_buttons()
        self.redraw()
        self.fill_tree()
        self.show_frame()

    def _set_buttons(self):
        has = self.scan is not None and not self.busy
        for b in (self.detect_btn, self.save_btn):
            b["state"] = "normal" if has else "disabled"
        self.use_btn["state"] = "normal" if has and self.det else "disabled"
        self.save_btn["text"] = "💾 Save to library" + (" *" if self.dirty else "")

    def x_of(self, t: float) -> float:
        return PAD + t * self.pps

    def t_of(self, x: float) -> float:
        if not self.scan:
            return 0.0
        return min(self.scan.duration, max(0.0, (self.tl.canvasx(x) - PAD) / self.pps))

    def total_width(self) -> int:
        return int(2 * PAD + (self.scan.duration if self.scan else 0) * self.pps)

    def zoom(self, f: float, around_x: float | None = None):
        if not self.scan:
            return
        w = self.tl.winfo_width()
        ax = w / 2 if around_x is None else around_x
        t = self.t_of(ax)
        self.fit = False
        self.pps = min(200.0, max((w - 2 * PAD) / max(1, self.scan.duration), self.pps * f))
        self.redraw()
        left = self.x_of(t) - ax
        self.tl.xview_moveto(max(0, left) / max(1, self.total_width()))
        self.draw_strip()

    def zoom_fit(self):
        self.fit = True
        self.redraw()

    def _xview(self, *a):
        self.tl.xview(*a)
        self.draw_strip()

    def redraw(self):
        c = self.tl
        c.delete("all")
        if not self.scan:
            return
        w = max(100, c.winfo_width())
        if self.fit:
            self.pps = (w - 2 * PAD) / max(1, self.scan.duration)
        tw = self.total_width()
        c.configure(scrollregion=(0, 0, max(tw, w - 2), TL_HEIGHT))
        dur = self.scan.duration
        # ruler: pick a tick step that leaves ~70 px between labels
        step = next((s for s in (1, 2, 5, 10, 15, 30, 60, 120, 300) if s * self.pps >= 70), 600)
        t = 0.0
        while t <= dur:
            x = self.x_of(t)
            c.create_line(x, RULER[0] + 10, x, RULER[0] + RULER[1], fill=TEXT_DIM)
            c.create_text(x + 3, RULER[0] + 1, text=P.fmt_time(t), anchor="nw", fill=TEXT_DIM,
                          font=("Segoe UI", 8))
            t += step
        x0 = c.canvasx(0) + 4   # captions stay at the left edge of the visible part
        c.create_text(x0, BAND[0] - 1, text="Your phases (detected below)", anchor="sw", fill=GOLD,
                      font=("Segoe UI", 8, "bold"), tags="caption")
        c.create_text(x0, HUD[0] - 1, text="HUD on screen (white) · boss bar (gold)", anchor="sw", fill=TEXT_DIM,
                      font=("Segoe UI", 8), tags="caption")
        self.draw_band()
        self.draw_detected()
        self.draw_hud()
        self.draw_strip()
        self.draw_playhead()

    def draw_band(self):
        c = self.tl
        c.delete("band")
        y, h = BAND
        for i, s in enumerate(self.segs):
            x0, x1 = self.x_of(s.start), self.x_of(s.end)
            c.create_rectangle(x0, y, x1, y + h, fill=self.color(s.label), outline=NIGHT, width=1, tags="band")
            if x1 - x0 > 30:
                c.create_text((x0 + x1) / 2, y + h / 2, text=s.label, fill="#111" if s.label != P.UNKNOWN else TEXT,
                              font=("Segoe UI", 9, "bold"), width=max(30, x1 - x0 - 4), tags="band")
        for s in self.segs[1:]:   # cuts
            x = self.x_of(s.start)
            c.create_line(x, y - 3, x, y + h + 3, fill="white", width=2, tags="band")

    def draw_detected(self):
        c = self.tl
        c.delete("det")
        if not self.det:
            return
        y, h = DET
        for s in self.det.segments:
            c.create_rectangle(self.x_of(s.start), y, self.x_of(s.end), y + h, fill=self.color(s.label),
                               outline=NIGHT, stipple="gray50" if s.label == P.UNKNOWN else "", tags="det")

    def draw_hud(self):
        c = self.tl
        c.delete("hud")
        if self.hud is None:
            return
        y, h = HUD
        n = len(self.hud)
        for vals, col in ((self.boss, GOLD), (self.hud, "white")):
            pts = []
            for i in range(n):
                pts += [self.x_of(i / self.scan.fps), y + h - float(vals[i]) * h]
            if len(pts) >= 4:
                c.create_line(*pts, fill=col, width=1, tags="hud")

    def draw_strip(self):
        c = self.tl
        c.delete("strip")
        if not self.scan:
            return
        y, h = STRIP
        x_left = c.canvasx(0)
        x_right = x_left + c.winfo_width()
        for item in c.find_withtag("caption"):
            c.coords(item, x_left + 4, c.coords(item)[1])
        tw = self.total_width()
        k0 = max(0, int((x_left - PAD) // THUMB_W))
        k = k0
        while True:
            x = PAD + k * THUMB_W
            if x > x_right or x > tw - PAD:
                break
            t = (x - PAD + THUMB_W / 2) / self.pps
            i = min(self.scan.n - 1, int(t * self.scan.fps))
            img = self.thumb_img(i, THUMB_W, h)
            if img:
                c.create_image(x, y, image=img, anchor="nw", tags="strip")
            else:
                c.create_rectangle(x, y, x + THUMB_W - 1, y + h, fill=NIGHT_2, outline="", tags="strip")
            k += 1
        c.tag_raise("playhead")

    def draw_playhead(self):
        c = self.tl
        c.delete("playhead")
        if not self.scan:
            return
        x = self.x_of(self.t)
        c.create_line(x, 0, x, TL_HEIGHT, fill="#ff5a7a", width=2, tags="playhead")
        c.create_polygon(x - 5, 0, x + 5, 0, x, 7, fill="#ff5a7a", tags="playhead")

    def thumb_img(self, i: int, w: int, h: int):
        key = (i, w, h)
        img = self._img_cache.get(key)
        if img is None:
            p = self.scan.thumb(i)
            if not p.exists():
                return None
            try:
                im = Image.open(p)
                im.draft("RGB", (w, h))
                img = ImageTk.PhotoImage(im.resize((w, h), Image.BILINEAR))
            except OSError:
                return None
            if len(self._img_cache) > 600:
                self._img_cache.clear()
            self._img_cache[key] = img
        return img

    def show_frame(self):
        c = self.preview
        c.delete("all")
        cw, ch = c.winfo_width(), c.winfo_height()
        if not self.scan:
            c.create_text(cw / 2, ch / 2, text="📂 Open a recording", fill=TEXT_DIM, font=("Segoe UI", 14))
            return
        p = self.scan.thumb(self.pos)
        if p.exists() and cw > 10 and ch > 10:
            im = Image.open(p)
            sc = min(cw / im.width, ch / im.height)
            im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BILINEAR)
            self._preview_img = ImageTk.PhotoImage(im)
            c.create_image(cw / 2, ch / 2, image=self._preview_img)
        else:
            c.create_text(cw / 2, ch / 2, text="(no picture: video moved or not scanned)", fill=TEXT_DIM)
        seg = self.segs[self.seg_at(self.t)] if self.segs else None
        txt = f" {P.fmt_time(self.t, True)} / {P.fmt_time(self.scan.duration, True)} "
        c.create_rectangle(8, 8, 8 + 8 * len(txt), 32, fill=NIGHT, outline="")
        c.create_text(12, 20, text=txt, fill=TEXT, anchor="w", font=("Consolas", 11))
        if seg:
            c.create_rectangle(8, 38, 8 + 9 * len(seg.label) + 20, 62, fill=self.color(seg.label), outline="")
            c.create_text(18, 50, text=seg.label, fill="#111" if seg.label != P.UNKNOWN else TEXT, anchor="w",
                          font=BOLD)
        dots = self.scan.dots[self.pos] if self.scan.dots is not None else None
        if dots is not None and dots[0] > 0:
            total = self._dot_total
            red, allk = int(dots[0]), int(dots[1])
            txt = "●" * red + "○" * max(0, allk - red)
            if total and allk == total:
                txt += f"  → Phase {total - red + 1} of {total}"
            c.create_rectangle(8, 68, 18 + 11 * len(txt), 90, fill=NIGHT, outline="")
            c.create_text(14, 79, text="Boss dots " + txt, fill="#ff6b6b", anchor="w", font=("Segoe UI", 9, "bold"))
        stage = self.scan.stage[self.pos] if self.scan.stage is not None else None
        if stage is not None and stage[1] > 0:
            cur, tot = int(stage[0]), int(stage[1])
            txt = f"Stage {cur}/{tot}" + ("  → Mobs" if cur < tot else "  → boss" if tot > 1 else "")
            c.create_rectangle(8, 94, 18 + 8 * len(txt), 116, fill=NIGHT, outline="")
            c.create_text(14, 105, text=txt, fill="#3fd0d4", anchor="w", font=("Segoe UI", 9, "bold"))
        if self.det and self.det.probs is not None:
            i = min(self.pos, len(self.det.probs) - 1)
            pr = sorted(zip(self.det.probs[i], self.det.labels), reverse=True)[:3]
            guess = "   ".join(f"{lab} {p * 100:.0f}%" for p, lab in pr if p > 0.05)
            c.create_rectangle(8, ch - 30, 16 + 7 * len(guess) + 90, ch - 8, fill=NIGHT, outline="")
            c.create_text(14, ch - 19, text="Looks like: " + guess, fill=TEXT_DIM, anchor="w", font=("Segoe UI", 9))

    def fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, s in enumerate(self.segs):
            tag = f"c{i}"
            self.tree.insert("", "end", iid=str(i), values=(P.fmt_time(s.start, True), P.fmt_time(s.end, True),
                                                            f"{s.length:.1f}s", s.label), tags=(tag,))
            self.tree.tag_configure(tag, foreground=self.color(s.label) if s.label != P.UNKNOWN else TEXT_DIM)
        self._select_current()

    def _select_current(self):
        if not self.segs:
            return
        iid = str(self.seg_at(self.t))
        if self.tree.exists(iid) and self.tree.selection() != (iid,):
            self._tree_lock = True
            self.tree.selection_set(iid)
            self.tree.see(iid)

    # ================================================================== playhead
    def seek(self, frame: int):
        if not self.scan:
            return
        self.pos = max(0, min(self.scan.n - 1, frame))
        self.draw_playhead()
        self.show_frame()
        self._select_current()
        # keep the playhead visible
        x = self.x_of(self.t)
        left = self.tl.canvasx(0)
        w = self.tl.winfo_width()
        if x < left + 20 or x > left + w - 20:
            self.tl.xview_moveto(max(0, x - w / 2) / max(1, self.total_width()))
            self.draw_strip()

    def toggle_play(self):
        if self.playing:
            self.stop_play()
        elif self.scan:
            self.playing = True
            self.play_btn["text"] = "⏸ Pause"
            self._tick()

    def stop_play(self):
        self.playing = False
        self.play_btn["text"] = "▶ Play"

    def _tick(self):
        if not self.playing or not self.scan:
            return
        if self.pos >= self.scan.n - 1:
            self.stop_play()
            return
        self.seek(self.pos + 1)
        speed = float(self.speed.get().rstrip("x") or 1)
        self.after(max(15, int(1000 / self.scan.fps / speed)), self._tick)

    # ================================================================== mouse
    def _boundary_near(self, x_canvas: float, y: float) -> int | None:
        if not (BAND[0] - 4 <= y <= BAND[0] + BAND[1] + 4):
            return None
        best, bd = None, GRAB + 1
        for k in range(1, len(self.segs)):
            d = abs(self.x_of(self.segs[k].start) - x_canvas)
            if d < bd:
                best, bd = k, d
        return best

    def on_press(self, e):
        if not self.scan:
            return
        self.tl.focus_set()
        k = self._boundary_near(self.tl.canvasx(e.x), e.y)
        if k is not None:
            self.push_undo()
            self.drag = ("cut", k)
        else:
            self.drag = ("seek",)
            self.seek(int(round(self.t_of(e.x) * self.scan.fps)))

    def on_motion(self, e):
        if not self.drag or not self.scan:
            return
        if self.drag[0] == "cut":
            k = self.drag[1]
            step = 1 / self.scan.fps
            t = round(self.t_of(e.x) * self.scan.fps) / self.scan.fps
            t = min(self.segs[k].end - step, max(self.segs[k - 1].start + step, t))
            self.segs[k - 1].end = self.segs[k].start = t
            self.draw_band()
            self.seek(int(round(t * self.scan.fps)))
        else:
            self.seek(int(round(self.t_of(e.x) * self.scan.fps)))

    def on_release(self, e):
        if self.drag and self.drag[0] == "cut":
            self.changed()
        self.drag = None

    def on_hover(self, e):
        k = self._boundary_near(self.tl.canvasx(e.x), e.y) if self.scan else None
        self.tl.configure(cursor="sb_h_double_arrow" if k is not None else "")

    def on_wheel(self, e):
        if e.state & 0x4:   # Ctrl: zoom around the mouse
            self.zoom(1.25 if e.delta > 0 else 0.8, e.x)
        else:
            self.tl.xview_scroll(-1 if e.delta > 0 else 1, "units")
            self.draw_strip()

    def _seg_menu(self, i: int, t: float, x_root: int, y_root: int):
        m = tk.Menu(self, tearoff=0, bg=FIELD, fg=TEXT, activebackground=VIOLET_HI, activeforeground="white")
        for n, (name, _) in enumerate(self.phase_defs[:9]):
            m.add_command(label=f"{n + 1}  {name}", command=lambda nm=name: self.label_seg(i, nm))
        m.add_command(label=f"0  {P.UNKNOWN}", command=lambda: self.label_seg(i, P.UNKNOWN))
        m.add_separator()
        m.add_command(label="Split here (S)", command=lambda: self.split_here(t))
        m.add_command(label="Merge with previous (Del)", command=lambda: self.merge_prev(i),
                      state="normal" if i > 0 else "disabled")
        m.add_command(label="Merge with next", command=lambda: self.merge_next(i),
                      state="normal" if i < len(self.segs) - 1 else "disabled")
        m.tk_popup(x_root, y_root)

    def on_right_click(self, e):
        if not self.scan or not self.segs:
            return
        t = self.t_of(e.x)
        self.seek(int(round(t * self.scan.fps)))
        self._seg_menu(self.seg_at(t), t, e.x_root, e.y_root)

    def on_tree_select(self, e):
        if getattr(self, "_tree_lock", False):
            self._tree_lock = False
            return
        sel = self.tree.selection()
        if sel and self.scan:
            i = int(sel[0])
            if i < len(self.segs) and self.seg_at(self.t) != i:
                self.seek(int(round(self.segs[i].start * self.scan.fps)))

    def on_tree_right_click(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and self.scan:
            i = int(iid)
            self.seek(int(round(self.segs[i].start * self.scan.fps)))
            self._seg_menu(i, self.t, e.x_root, e.y_root)

    # ================================================================== keys
    def on_key(self, e):
        if isinstance(e.widget, (ttk.Combobox, ttk.Entry, tk.Entry)) or not self.scan:
            return
        ks = e.keysym
        shift = bool(e.state & 0x1)
        ctrl = bool(e.state & 0x4)
        # digits by physical key (Windows key codes), so AZERTY's &é"'( row works with or without Shift
        digit = None
        if 48 <= e.keycode <= 57:
            digit = e.keycode - 48
        elif 96 <= e.keycode <= 105:     # numpad
            digit = e.keycode - 96
        elif ks.isdigit() and len(ks) == 1:
            digit = int(ks)
        if digit is not None:
            if digit == 0:
                self.label_here(P.UNKNOWN, split=ctrl)
            elif digit <= len(self.phase_defs):
                self.label_here(self.phase_defs[digit - 1][0], split=ctrl)
        elif ctrl and ks.lower() == "z":
            self.do_undo()
        elif ctrl and ks.lower() == "s":
            self.save()
        elif ctrl:
            return
        elif ks == "Left":
            self.seek(self.pos - (int(5 * self.scan.fps) if shift else 1))
        elif ks == "Right":
            self.seek(self.pos + (int(5 * self.scan.fps) if shift else 1))
        elif ks == "Home":
            self.seek(0)
        elif ks == "End":
            self.seek(self.scan.n - 1)
        elif ks == "space":
            self.toggle_play()
            return "break"
        elif ks.lower() == "s":
            self.split_here()
        elif ks in ("Delete", "BackSpace"):
            self.merge_prev(self.seg_at(self.t))
        elif ks in ("bracketleft", "Prior"):
            cuts = [s.start for s in self.segs if s.start < self.t - 1e-6]
            self.seek(int(round((cuts[-1] if cuts else 0) * self.scan.fps)))
        elif ks in ("bracketright", "Next"):
            cuts = [s.start for s in self.segs if s.start > self.t + 1e-6]
            if cuts:
                self.seek(int(round(cuts[0] * self.scan.fps)))

    # ================================================================== worker messages
    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "p":
                    self.pbar["value"] = msg[1] * 1000
                    self.status["text"] = msg[2]
                elif msg[0] == "scanned":
                    self.busy = False
                    self._scanned(msg[1])
                elif msg[0] == "detected":
                    self.busy = False
                    self._detected(msg[1], msg[2])
                elif msg[0] == "error":
                    self.busy = False
                    self.pbar["value"] = 0
                    self.status["text"] = "Failed"
                    self._set_buttons()
                    messagebox.showerror("Study video", msg[1], parent=self)
                elif msg[0] == "call":
                    msg[1]()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(80, self._poll)


class LibraryWindow(tk.Toplevel):
    """The videos saved for the current preset: open, remove, and check how well detection does."""

    def __init__(self, study: StudyWindow):
        super().__init__(study)
        self.study = study
        self.preset = study.preset.get()
        self.title(f"Study library – {self.preset}")
        self.geometry("820x420")
        self.transient(study)
        f = ttk.Frame(self, padding=8)
        f.pack(fill="both", expand=True)
        cols = ("video", "len", "phases", "saved", "check")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("video", "Video", 220), ("len", "Length", 60), ("phases", "Phases", 280),
                        ("saved", "Saved", 120), ("check", "Detected right", 100)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, stretch=c in ("video", "phases"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.open())
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(6, 0))
        ttk.Button(bar, text="Open", command=self.open).pack(side="left")
        ttk.Button(bar, text="Remove from library", command=self.remove).pack(side="left", padx=4)
        self.check_btn = ttk.Button(bar, text="🧪 Check accuracy", command=self.check)
        self.check_btn.pack(side="left", padx=4)
        self.info = ttk.Label(bar, text="Check: each video is detected from the others and compared with "
                                        "its labels.", style="Status.TLabel")
        self.info.pack(side="left", padx=8)
        style_window(self)
        self.scores: dict[str, float] = {}
        self.fill()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        self.entries = P.Library(self.preset).entries()
        for e in self.entries:
            names = []
            for s in e.segments:
                if s.label != P.UNKNOWN and (not names or names[-1] != s.label):
                    names.append(s.label)
            sc = self.scores.get(e.id)
            self.tree.insert("", "end", iid=e.id, values=(
                Path(e.video).name + ("" if Path(e.video).exists() else "  (moved)"), P.fmt_time(e.duration),
                " → ".join(names), e.saved, f"{sc * 100:.0f}%" if sc is not None else ""))

    def selected(self) -> P.Entry | None:
        sel = self.tree.selection()
        return next((e for e in self.entries if sel and e.id == sel[0]), None)

    def open(self):
        e = self.selected()
        if e:
            self.study.open_entry(e)
            self.destroy()

    def remove(self):
        e = self.selected()
        if e and messagebox.askyesno("Study library", f"Remove {Path(e.video).name} from the {self.preset} "
                                                      "library? Detection stops learning from it.\n"
                                                      "(The video file itself is not touched.)", parent=self):
            P.Library(self.preset).remove(e.id)
            self.fill()
            self.study.lib_lbl["text"] = P.Library(self.preset).summary()

    def check(self):
        if len(self.entries) < 2:
            self.info["text"] = "Needs at least 2 labelled videos (each one is checked against the others)."
            return
        self.check_btn["state"] = "disabled"
        order = [n for n, _ in self.study.phase_defs]

        def work():
            res = P.leave_one_out(self.preset, order,
                                  lambda f, m: self.study.q.put(("p", f, m)))
            self.study.q.put(("call", lambda: self._checked(res)))
        threading.Thread(target=work, daemon=True).start()

    def _checked(self, res):
        if not self.winfo_exists():
            return
        self.check_btn["state"] = "normal"
        self.scores = {e.id: s for e, s in res}
        self.fill()
        if res:
            avg = sum(s for _, s in res) / len(res)
            self.info["text"] = f"Average: {avg * 100:.0f}% of each video detected right."
        self.study.pbar["value"] = 0
        self.study.status["text"] = "Accuracy check done."


def open_study(master: tk.Misc, rules_path, preset=None, video=None) -> StudyWindow:
    return StudyWindow(master, rules_path, preset, video)


def main(rules_path, video: str | None = None, preset: str | None = None):
    """Standalone: python main.py --study [video]"""
    from .theme import set_app_id
    set_app_id()
    root = tk.Tk()
    root.withdraw()
    apply_theme(root)
    style_window(root)
    w = StudyWindow(root, rules_path, preset, video)
    w.protocol("WM_DELETE_WINDOW", lambda: (w.close(), None if w.winfo_exists() else root.destroy()))
    root.mainloop()
