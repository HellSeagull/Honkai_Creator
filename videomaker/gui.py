"""Tkinter window for Video Maker."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .engine import (AUDIO_EXT, CODECS, DEFAULT_SETTINGS, IMAGE_EXT, VIDEO_EXT, Cancelled, PresetBook, Project,
                     Renderer, default_rules_path, folder_files, output_for, plan, probe, scan_folder, videos_dir)
from . import description
from .musicpicker import MusicPicker, UserConfig
from .rules import MUSIC_DURING, parse_repeat
from .theme import apply_theme, paint_panels, set_app_id, style_window

VIDEO_TYPES = [("Videos", " ".join(f"*{e}" for e in sorted(VIDEO_EXT))), ("All files", "*.*")]
CARD_TYPES = [("Videos & images", " ".join(f"*{e}" for e in sorted(VIDEO_EXT | IMAGE_EXT))), ("All files", "*.*")]
AUDIO_TYPES = [("Audio", " ".join(f"*{e}" for e in sorted(AUDIO_EXT))), ("All files", "*.*")]
RESOLUTIONS = ["2560x1440", "1920x1080", "1280x720", "3840x2160", "1080x1920"]


def fmt(sec: float | None) -> str:
    if sec is None:
        return "?"
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:04.1f}"


class ClipList(ttk.LabelFrame):
    """A titled list of files with add/remove/reorder buttons."""

    def __init__(self, master, app: "App", section: str, title: str, filetypes, show_cut=True, height=4,
                 extra=()):
        super().__init__(master, padding=4)
        self.app, self.section, self.filetypes, self.show_cut = app, section, filetypes, show_cut
        self.title = title
        self.files: list[str] = []
        self.folded = section in app.cfg.data.get("folded_sections", [])
        # the title is a button: click it to fold the list away (its space goes to the open ones) or unfold it
        self.head = ttk.Label(self, style="TLabelframe.Label", cursor="hand2")
        self.head.bind("<Button-1>", lambda e: self.toggle())
        self.configure(labelwidget=self.head)
        self.update_head()
        cols = ("file", "len", "rule", "cut") if show_cut else ("file", "len")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=height, selectmode="extended")
        widths = {"file": 260, "len": 60, "rule": 230, "cut": 200}
        names = {"file": "File", "len": "Length", "rule": "Rule", "cut": "Kept part (final length)"}
        for c in cols:
            self.tree.heading(c, text=names[c])
            self.tree.column(c, width=widths[c], minwidth=50, stretch=True)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        bar = self.bar = ttk.Frame(self)
        bar.grid(row=0, column=2, sticky="n", padx=(4, 0))
        self.sb = sb
        for txt, cmd in (*extra, ("Add…", self.add), ("Remove", self.remove), ("▲", lambda: self.move(-1)),
                         ("▼", lambda: self.move(1)), ("Clear", self.clear)):
            ttk.Button(bar, text=txt, width=8, command=cmd).pack(pady=1)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        # Tk keeps a frame's size once its last child is hidden: this 1-px stub stays, so folding shrinks the box
        ttk.Frame(self, width=1, height=1).grid(row=1, column=0, sticky="w")
        if self.folded:
            for w in (self.tree, self.sb, self.bar):
                w.grid_remove()

    def update_head(self):
        n = len(self.files)
        self.head.configure(text=f"{'▸' if self.folded else '▾'} {self.title}" + (f"   ({n})" if n else ""))

    def toggle(self):
        self.folded = not self.folded
        for w in (self.tree, self.sb, self.bar):
            w.grid_remove() if self.folded else w.grid()
        self.update_head()
        folded = set(self.app.cfg.data.get("folded_sections", []))
        (folded.add if self.folded else folded.discard)(self.section)
        self.app.cfg.data["folded_sections"] = sorted(folded)
        self.app.cfg.save()
        self.app.layout_lists()

    def add(self):
        is_card = self.section in ("card", "characters")
        card_dir = self.app.cfg.card_folder if is_card else ""
        start = card_dir if card_dir and Path(card_dir).is_dir() else self.app.last_dir
        paths = filedialog.askopenfilenames(parent=self, filetypes=self.filetypes, initialdir=start or None)
        if paths:
            if not is_card:   # picking a card doesn't move the other lists' starting folder
                self.app.last_dir = str(Path(paths[0]).parent)
            self.files.extend(paths)
            self.app.refresh()

    def remove(self):
        idx = sorted((self.tree.index(i) for i in self.tree.selection()), reverse=True)
        for i in idx:
            del self.files[i]
        self.app.refresh()

    def move(self, d):
        sel = [self.tree.index(i) for i in self.tree.selection()]
        if len(sel) != 1:
            return
        i, j = sel[0], sel[0] + d
        if 0 <= j < len(self.files):
            self.files[i], self.files[j] = self.files[j], self.files[i]
            self.app.refresh()
            self.tree.selection_set(self.tree.get_children()[j])

    def clear(self):
        self.files.clear()
        self.app.refresh()

    def refresh(self, rules) -> float:
        self.update_head()
        self.tree.delete(*self.tree.get_children())
        total = 0.0
        img_dur = self.app.float_setting("image_duration", 4)
        section_cuts = rules.section_cuts(self.files, self.section) if rules and self.section != "music" else []
        for n, f in enumerate(self.files):
            name = Path(f).name
            try:
                info = probe(f)
            except Exception as e:  # missing file etc.
                self.tree.insert("", "end", values=(name, "!", str(e), ""))
                continue
            if not self.show_cut:
                self.tree.insert("", "end", values=(name, fmt(info.duration)))
                total += info.duration or 0
                continue
            if rules and self.section == "music":
                # a track can be used several times (rule "play" list): one row, uses joined by " | "
                cuts = rules.music_cuts(f)
                if self.app.music_repeat.get(f, "1") != "1":
                    for c in cuts:
                        c.repeat = parse_repeat(self.app.music_repeat[f])
                self.tree.insert("", "end", values=(name, fmt(info.duration), cuts[0].rule_name,
                                                    " | ".join(c.describe(info.duration) for c in cuts)))
                continue
            cut = section_cuts[n] if rules else None
            if cut is None:
                self.tree.insert("", "end", values=(name, fmt(info.duration), "(rules error)", ""))
            elif info.is_image:
                d = cut.duration or img_dur
                total += d
                self.tree.insert("", "end", values=(name, "image", cut.rule_name, f"still image ({d:.1f}s)"))
            else:
                out = cut.output_length(info.duration) or 0
                total += out
                self.tree.insert("", "end", values=(name, fmt(info.duration), cut.rule_name,
                                                    cut.describe(info.duration)))
        return total


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Video Maker")
        # fit the screen (Windows display scaling makes the usable height smaller than it looks)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1150, sw - 40), min(860, sh - 90)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+10")
        self.minsize(min(900, w), min(560, h))
        self.state("zoomed")   # open maximized; the size above is what "Restore down" goes back to
        self.last_dir = ""
        self.rules_path = default_rules_path()
        self.cfg = UserConfig()
        self.folder = ""          # recording folder currently open
        self.music_repeat: dict[str, str] = {}   # music path -> "1".."4" or "fill"
        self.book: PresetBook | None = None
        self.renderer: Renderer | None = None
        self.q: queue.Queue = queue.Queue()
        apply_theme(self)
        self._build()
        paint_panels(self)
        style_window(self)
        self.load_rules()
        self.after(100, self._poll)

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Button(top, text="📂 Open recording folder…", command=self.open_folder).pack(side="left")
        ttk.Label(top, text="   Preset:").pack(side="left")
        self.preset = tk.StringVar()
        self.preset_box = ttk.Combobox(top, textvariable=self.preset, state="readonly", width=16)
        self.preset_box.pack(side="left")
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.on_preset())
        ttk.Button(top, text="Edit rules", command=self.edit_rules).pack(side="left", padx=(12, 2))
        ttk.Button(top, text="Reload rules", command=self.load_rules).pack(side="left")
        ttk.Button(top, text="🔍 Study video…", command=self.study).pack(side="left", padx=(12, 0))
        ttk.Button(top, text="Save project…", command=self.save_project).pack(side="right")
        ttk.Button(top, text="Load project…", command=self.load_project).pack(side="right", padx=4)

        # The bottom bars are packed first (side=bottom) so they stay visible however small the
        # window is; the file lists take whatever height is left.
        self.status = ttk.Label(self, text="Ready", padding=(6, 2, 6, 6), style="Status.TLabel")
        self.status.pack(side="bottom", fill="x")
        self.pbar = ttk.Progressbar(self, maximum=1000)
        self.pbar.pack(side="bottom", fill="x", padx=6)
        run = ttk.Frame(self, padding=6)
        run.pack(side="bottom", fill="x")
        out = ttk.Frame(self, padding=(6, 0))
        out.pack(side="bottom", fill="x")
        st = ttk.Frame(self, padding=(6, 0))
        st.pack(side="bottom", fill="x", pady=3)

        body = ttk.Frame(self, padding=(6, 0))
        body.pack(fill="both", expand=True)
        self.intro = ClipList(body, self, "intro", "Intro", CARD_TYPES, height=2)
        self.card = ClipList(body, self, "card", "Card (image after the intro)", CARD_TYPES, height=2)
        self.outro = ClipList(body, self, "outro", "Outro", CARD_TYPES, height=2)
        self.content = ClipList(body, self, "content", "Content (in this order)", VIDEO_TYPES, height=5)
        self.characters = ClipList(body, self, "characters", "Character cards (after the content, before the outro)",
                                   CARD_TYPES, height=3)
        self.music = ClipList(body, self, "music", "Music (tracks play in this order; cut by the 'music' rules)",
                              AUDIO_TYPES, height=2, extra=(("🎵 Pick…", self.pick_music),))
        self.intro.grid(row=0, column=0, pady=2, padx=(0, 3))
        self.card.grid(row=0, column=1, pady=2, padx=3)
        self.outro.grid(row=0, column=2, pady=2, padx=(3, 0))
        self.content.grid(row=1, column=0, columnspan=3, pady=2)
        self.characters.grid(row=2, column=0, columnspan=3, pady=2)
        self.music.grid(row=3, column=0, columnspan=3, pady=2)
        self.body = body
        self.layout_lists()

        self.vars: dict[str, tk.StringVar] = {}
        self.bools: dict[str, tk.BooleanVar] = {}
        self.res = tk.StringVar(value=f"{DEFAULT_SETTINGS['width']}x{DEFAULT_SETTINGS['height']}")
        self.during = tk.StringVar(value=DEFAULT_SETTINGS["music_during"])
        self.codec = tk.StringVar(value=DEFAULT_SETTINGS["codec"])

        def entries(frame, fields, per_row):
            for n, (label, key) in enumerate(fields):
                r, c = divmod(n, per_row)
                ttk.Label(frame, text=label).grid(row=r, column=c * 2, sticky="e", padx=(8, 2), pady=2)
                if key == "res":
                    w = ttk.Combobox(frame, textvariable=self.res, values=RESOLUTIONS, width=10)
                elif key == "codec":
                    w = ttk.Combobox(frame, textvariable=self.codec, values=CODECS, state="readonly", width=10)
                elif key == "music_during":
                    w = ttk.Combobox(frame, textvariable=self.during, values=MUSIC_DURING, width=17)
                elif isinstance(DEFAULT_SETTINGS[key], bool):
                    v = self.bools[key] = tk.BooleanVar(value=DEFAULT_SETTINGS[key])
                    w = ttk.Checkbutton(frame, variable=v)
                else:
                    v = self.vars[key] = tk.StringVar(value=str(DEFAULT_SETTINGS[key]))
                    w = ttk.Entry(frame, textvariable=v, width=7)
                    v.trace_add("write", lambda *a: self.after_idle(self.refresh_later))
                w.grid(row=r, column=c * 2 + 1, sticky="w")

        vid = ttk.LabelFrame(st, text="Video", padding=4)
        vid.pack(side="left", fill="y")
        entries(vid, [("Resolution", "res"), ("FPS", "fps"), ("Clip fade (s)", "fade"), ("Quality CRF", "crf"),
                      ("Image card (s)", "image_duration"), ("Codec", "codec")], 2)
        snd = ttk.LabelFrame(st, text="Music & sound", padding=4)
        snd.pack(side="left", fill="both", expand=True, padx=(6, 0))
        entries(snd, [("Music volume", "music_volume"), ("Clip sound", "clip_volume"),
                      ("Music plays during", "music_during"), ("Loop music", "music_loop"),
                      ("Fade in (s)", "music_fade_in"), ("Fade out (s)", "music_fade_out"),
                      ("Duck under clips", "duck"), ("Duck threshold dB", "duck_threshold_db"),
                      ("Duck ratio", "duck_ratio"), ("Duck release ms", "duck_release_ms"),
                      ("Loudness LUFS (0=off)", "loudness_lufs")], 4)

        ttk.Label(out, text="Output file:").pack(side="left")
        self.output = tk.StringVar()
        ttk.Entry(out, textvariable=self.output).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(out, text="Browse…", command=self.pick_output).pack(side="left")

        self.total_lbl = ttk.Label(run, text="Total: 0:00.0", style="Total.TLabel")
        self.total_lbl.pack(side="left")
        self.cancel_btn = ttk.Button(run, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="right")
        self.render_btn = ttk.Button(run, text="▶ Render video", command=self.render, style="Accent.TButton")
        self.render_btn.pack(side="right", padx=4)
        self.open_btn = ttk.Button(run, text="Open output folder", command=self.open_output, state="disabled")
        self.open_btn.pack(side="right", padx=4)
        ttk.Button(run, text="📝 Write description", command=self.write_description).pack(side="right", padx=4)
        ttk.Button(run, text="🏷 Copy tags", command=self.copy_tags).pack(side="right", padx=4)

    # --------------------------------------------------------------- rules
    def load_rules(self):
        try:
            self.book = PresetBook(self.rules_path)
        except Exception as e:
            self.book = None
            messagebox.showerror("Rules error", f"{self.rules_path}\n\n{e}", parent=self)
            return
        self.preset_box["values"] = self.book.names
        if self.preset.get() not in self.book.names:
            self.preset.set(self.book.names[0])
        self.on_preset(apply_settings=False)
        self.status["text"] = f"Rules loaded: {self.rules_path}"

    def on_preset(self, apply_settings=True):
        if apply_settings and self.book:
            self.apply_settings(self.preset_settings(self.preset.get()))
        self.default_output()
        self.refresh()

    def default_output(self):
        """Output = <Videos>/<preset>.mp4, unless a file was picked elsewhere by hand."""
        cur = self.output.get().strip()
        if not cur or Path(cur).parent == videos_dir():
            if self.preset.get():
                self.output.set(output_for(self.preset.get()))

    def preset_settings(self, name: str) -> dict:
        """Defaults + the preset's own values, so nothing leaks over from the previous preset."""
        s = {k: v for k, v in DEFAULT_SETTINGS.items() if k != "output"}
        s.update(self.book.settings(name))
        return s

    @property
    def rules(self):
        if not self.book or self.preset.get() not in self.book.presets:
            return None
        return self.book.ruleset(self.preset.get())

    def study(self):
        """Phase study window, on the selected content clip (or the first one)."""
        from .studygui import StudyWindow
        files = self.content.files
        sel = [self.content.tree.index(i) for i in self.content.tree.selection()]
        video = files[sel[0]] if sel else (files[0] if files else None)
        StudyWindow(self, self.rules_path, self.preset.get(), video)

    def edit_rules(self):
        os.startfile(self.rules_path)  # noqa: S606 - opens in the user's editor
        self.status["text"] = "Edit rules.json, save, then click 'Reload rules'."

    # ------------------------------------------------------------ settings
    def float_setting(self, key, default):
        try:
            return float(self.vars[key].get())
        except (KeyError, ValueError):
            return default

    def settings(self) -> dict:
        s = dict(DEFAULT_SETTINGS)
        for k, v in self.vars.items():
            try:
                s[k] = float(v.get()) if "." in v.get() else int(v.get())
            except ValueError:
                raise ValueError(f"Setting '{k}' is not a number: {v.get()!r}")
        try:
            w, h = (int(x) for x in self.res.get().lower().split("x"))
        except ValueError:
            raise ValueError(f"Resolution must look like 2560x1440, got {self.res.get()!r}")
        s.update(width=w - w % 2, height=h - h % 2, output=self.output.get(), music_during=self.during.get(),
                 codec=self.codec.get())
        for k, v in self.bools.items():
            s[k] = bool(v.get())
        return s

    def apply_settings(self, s: dict):
        for k, v in s.items():
            if k in self.vars:
                self.vars[k].set(str(v))
            elif k in self.bools:
                self.bools[k].set(bool(v))
            elif k == "music_during" and v:
                self.during.set(v)
            elif k == "codec" and v in CODECS:
                self.codec.set(v)
        if "width" in s and "height" in s:
            self.res.set(f"{s['width']}x{s['height']}")
        if s.get("output"):
            self.output.set(s["output"])

    # ------------------------------------------------------------- project
    def project(self) -> Project:
        return Project(intro=list(self.intro.files), card=list(self.card.files), content=list(self.content.files),
                       characters=list(self.characters.files), outro=list(self.outro.files),
                       music=list(self.music.files),
                       music_repeat={f: v for f, v in self.music_repeat.items() if f in self.music.files},
                       rules_file=str(self.rules_path), preset=self.preset.get(), settings=self.settings())

    def set_project(self, p: Project):
        self.intro.files, self.content.files = list(p.intro), list(p.content)
        self.card.files, self.characters.files = list(p.card), list(p.characters)
        self.outro.files, self.music.files = list(p.outro), list(p.music)
        self.music_repeat = dict(p.music_repeat)
        if p.preset and self.book and p.preset in self.book.names:
            self.preset.set(p.preset)
        self.apply_settings(p.settings)
        self.refresh()

    def open_folder(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.last_dir or None,
                                    title="Folder with the recordings (MKV) and music (WAV/MP3)")
        if not d:
            return
        self.last_dir = d
        p = scan_folder(d)
        self.folder = d
        found = self.book.detect(d) if self.book else None
        if found:
            self.preset.set(found)
            self.apply_settings(self.preset_settings(found))
        p.preset = self.preset.get()
        # the folder's own audio (e.g. Intro_Outro theme) + the playlist last picked for this preset
        p.music += [f for f in self.cfg.playlist(p.preset) if f not in p.music]
        if not p.card and self.book and p.preset in self.book.presets and self.book.card_image(p.preset):
            p.card = [self.book.card_image(p.preset)]   # the preset's fixed title card
        p.music_repeat = self.cfg.repeats(p.preset)
        p.settings = self.settings()
        p.settings["output"] = output_for(p.preset, Path(d).name)
        self.set_project(p)
        msg = (f"Loaded {len(p.intro)} intro, {len(p.card)} card, {len(p.content)} content, "
               f"{len(p.characters)} character card(s), {len(p.outro)} outro, "
               f"{len(p.music)} music file(s) from {d}")
        self.status["text"] = msg + (f" — preset {found}" if found else " — no preset name in folder path")

    def _folder_audio(self) -> set[str]:
        """Audio files that come from the open recording folder (not remembered as picks)."""
        if not self.folder:
            return set()
        return {str(p) for p, _ in folder_files(self.folder) if p.suffix.lower() in AUDIO_EXT}

    def remember_playlist(self):
        if self.preset.get():
            own = self._folder_audio()
            self.cfg.set_playlist(self.preset.get(), [f for f in self.music.files if f not in own],
                                  self.music_repeat)

    def pick_music(self):
        dlg = MusicPicker(self, self.cfg, self.music.files, getattr(self, "_content_total", 0),
                          f" — {self.preset.get()}" if self.preset.get() else "", self._folder_audio(),
                          self.music_repeat)
        self.wait_window(dlg)
        if dlg.result is not None:
            self.music.files = dlg.result
            self.music_repeat = {f: v for f, v in dlg.result_repeats.items() if v != "1"}
            self.remember_playlist()
            self.refresh()
            self.status["text"] = f"{len(dlg.result)} music track(s) — remembered for {self.preset.get()}"

    def save_project(self):
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".vmproj",
                                         filetypes=[("Video Maker project", "*.vmproj")],
                                         initialdir=str(self.preset_dir()))
        if f:
            try:
                self.project().save(f)
            except ValueError as e:
                messagebox.showerror("Video Maker", str(e), parent=self)

    def preset_dir(self) -> Path:
        """<app folder>\\<preset>, e.g. C:\\temp\\Developpements\\Honkai_Creator\\ANOMALY (app folder if missing)."""
        base = Path(self.rules_path).resolve().parent
        d = base / self.preset.get() if self.preset.get() else base
        return d if d.is_dir() else base

    def load_project(self):
        f = filedialog.askopenfilename(parent=self, filetypes=[("Video Maker project", "*.vmproj")],
                                       initialdir=str(self.preset_dir()))
        if f:
            self.set_project(Project.load(f))

    def layout_lists(self):
        """Open lists share the height by how many files they hold; folded ones shrink to their title.
        In the top row, folded boxes also give their width to the open ones."""
        top = (self.intro, self.card, self.outro)
        rows = (top, (self.content,), (self.characters,), (self.music,))
        for r, lists in enumerate(rows):
            open_ = [c for c in lists if not c.folded]
            self.body.rowconfigure(r, weight=max((min(10, max(1, len(c.files))) for c in open_), default=0))
            for c in lists:
                c.grid_configure(sticky="new" if c.folded else "nsew")
        some_open = any(not c.folded for c in top)
        for col, c in enumerate(top):
            shrink = c.folded and some_open
            self.body.columnconfigure(col, weight=0 if shrink else 1, uniform="" if shrink else "io")

    def refresh(self):
        rules = self.rules
        self._content_total = self.content.refresh(rules)
        self._total = (self.intro.refresh(rules) + self.card.refresh(rules) + self._content_total
                       + self.characters.refresh(rules) + self.outro.refresh(rules))
        self.music.refresh(rules)
        self.layout_lists()
        self.update_total()

    def refresh_later(self):
        """Debounced refresh while typing in a setting."""
        if getattr(self, "_refresh_job", None):
            self.after_cancel(self._refresh_job)
        self._refresh_job = self.after(400, self.refresh)

    def update_total(self):
        self.total_lbl["text"] = f"Total: {fmt(getattr(self, '_total', 0))}"

    def pick_output(self):
        cur = self.output.get().strip()
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".mp4", filetypes=[("MP4", "*.mp4")],
                                         initialdir=str(Path(cur).parent if cur else videos_dir()),
                                         initialfile=Path(cur or output_for(self.preset.get())).name)
        if f:
            self.output.set(f)

    def open_output(self):
        out = Path(self.output.get())
        # Popen returns at once (os.system waited for explorer and froze the window)
        if out.exists():
            subprocess.Popen(f'explorer /select,"{out}"')
        elif out.parent.is_dir():
            os.startfile(out.parent)  # noqa: S606

    def description_text(self, proj: Project) -> str:
        cfg, values = self.book.description(proj.preset)
        # looks the songs up on YouTube: call it from a worker thread, not the window's
        return description.build(plan(proj, self.rules), proj.card[0] if proj.card else None, cfg, values, proj.music,
                                 preset=proj.preset)

    def write_description(self):
        """Write <output>.txt (title + timecodes + song links) without rendering."""
        try:
            proj = self.project()
            if self.rules is None:
                raise ValueError("Fix rules.json first.")
            if not proj.settings["output"]:
                proj.settings["output"] = output_for(proj.preset)
                self.output.set(proj.settings["output"])
        except Exception as e:
            messagebox.showerror("Video Maker", str(e), parent=self)
            return
        self.status["text"] = "Writing description (looking up the songs on YouTube)…"

        def work():
            try:
                text = self.description_text(proj)
                self.q.put(("desc", description.write(proj.settings["output"], text), text.count("?:??")))
            except Exception as e:
                self.q.put(("descerr", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def copy_tags(self):
        """The video's YouTube tags to the clipboard (same as the TAGS line of the .txt)."""
        try:
            proj = self.project()
            if self.rules is None:
                raise ValueError("Fix rules.json first.")
        except Exception as e:
            messagebox.showerror("Video Maker", str(e), parent=self)
            return
        cfg, values = self.book.description(proj.preset)
        rules = self.rules

        def work():
            try:
                self.q.put(("tags", description.tags_text(plan(proj, rules), proj.card[0] if proj.card else None,
                                                          cfg, values, preset=proj.preset)))
            except Exception as e:
                self.q.put(("descerr", str(e)))

        threading.Thread(target=work, daemon=True).start()

    # -------------------------------------------------------------- render
    def render(self):
        try:
            proj = self.project()
        except ValueError as e:
            messagebox.showerror("Video Maker", str(e), parent=self)
            return
        rules = self.rules
        if rules is None:
            messagebox.showerror("Video Maker", "Fix rules.json first.", parent=self)
            return
        if not (proj.intro or proj.card or proj.content or proj.characters or proj.outro):
            messagebox.showinfo("Video Maker", "Add some videos first.", parent=self)
            return
        out = proj.settings["output"]
        if not out:   # no preset and nothing picked: <Videos>/video_maker_output.mp4
            out = output_for(proj.preset)
            self.output.set(out)
            proj.settings["output"] = out
        # an existing file is overwritten (ffmpeg -y), and so is its .txt
        self.remember_playlist()   # music added by hand (Add…) is remembered too
        self.renderer = Renderer(proj, rules, lambda f, m: self.q.put(("p", f, m)))
        self.render_btn["state"], self.cancel_btn["state"] = "disabled", "normal"

        def work():
            try:
                self.renderer.render(out)
                try:
                    self.q.put(("p", 1.0, "Writing description (looking up the songs on YouTube)…"))
                    description.write(out, self.description_text(proj))
                except Exception:   # never fail a render over the description
                    pass
                self.q.put(("done", out))
            except Cancelled:
                self.q.put(("cancel",))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def cancel(self):
        if self.renderer:
            self.renderer.cancel()

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "p":
                    self.pbar["value"] = msg[1] * 1000
                    self.status["text"] = f"{msg[1] * 100:5.1f}%  {msg[2]}"
                elif msg[0] == "desc":
                    left = f" – {msg[2]} chapter time(s) left as ?:??, the video has a different number of segments" if msg[2] else ""
                    self.status["text"] = f"Description written: {msg[1]}{left}"
                elif msg[0] == "tags":
                    if msg[1]:
                        self.clipboard_clear()
                        self.clipboard_append(msg[1])
                        self.update()   # keeps the clipboard after the window closes
                        n = description.yt_len(msg[1].split(","))
                        self.status["text"] = (f"Tags copied: {msg[1].count(',') + 1} tags, "
                                               f"{n}/{description.TAGS_LIMIT} characters")
                    else:
                        self.status["text"] = "No tags for this preset (\"tags\" in rules.json)"
                elif msg[0] == "descerr":
                    self.status["text"] = "Description failed"
                    messagebox.showerror("Video Maker", msg[1], parent=self)
                else:
                    self.render_btn["state"], self.cancel_btn["state"] = "normal", "disabled"
                    if msg[0] == "done":
                        self.open_btn["state"] = "normal"
                        self.status["text"] = f"Done: {msg[1]}  (+ {Path(msg[1]).with_suffix('.txt').name})"
                    elif msg[0] == "cancel":
                        self.pbar["value"] = 0
                        self.status["text"] = "Cancelled"
                    else:
                        self.status["text"] = "Failed"
                        messagebox.showerror("Render failed", msg[1], parent=self)
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main(project: str | None = None):
    set_app_id()
    app = App()
    if project:
        app.after(50, lambda: app.set_project(Project.load(project)))
    app.mainloop()
