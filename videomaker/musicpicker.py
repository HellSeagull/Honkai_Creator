"""Music library picker: choose tracks from a library folder and set their play order."""
from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .engine import AUDIO_EXT, probe
from .theme import paint_panels, style_window

CONFIG_PATH = Path(__file__).resolve().parent.parent / "user_settings.json"
DEFAULT_CARD_FOLDER = str(Path(__file__).resolve().parent.parent / "Template_Generator" / "output")
_SHARED: dict[str, dict] = {}       # one settings dict per file, shared by every UserConfig of the app


class UserConfig:
    """Things remembered between sessions: music library folder and the last playlist of each preset.
    Every UserConfig of one file shares the same data, so a change made in one mode is seen (and saved)
    by all the others."""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        key = os.path.normcase(str(path))
        if key not in _SHARED:
            try:
                _SHARED[key] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _SHARED[key] = {}
        self.data = _SHARED[key]
        self.data.setdefault("music_library", "")
        self.data.setdefault("playlists", {})
        self.data.setdefault("repeats", {})
        # where cards and thumbnails are saved (Generate) and read (Recordings, Card "Add…")
        self.data.setdefault("card_folder", DEFAULT_CARD_FOLDER)

    @property
    def card_folder(self) -> str:
        return self.data["card_folder"] or DEFAULT_CARD_FOLDER

    @card_folder.setter
    def card_folder(self, v: str):
        self.data["card_folder"] = str(Path(v)) if v else DEFAULT_CARD_FOLDER
        self.save()

    @property
    def library(self) -> str:
        return self.data["music_library"]

    @library.setter
    def library(self, v: str):
        self.data["music_library"] = v
        self.save()

    def playlist(self, preset: str) -> list[str]:
        return [f for f in self.data["playlists"].get(preset, []) if Path(f).exists()]

    def repeats(self, preset: str) -> dict:
        return dict(self.data["repeats"].get(preset, {}))

    def set_playlist(self, preset: str, files: list[str], repeats: dict | None = None):
        self.data["playlists"][preset] = list(files)
        if repeats is not None:
            self.data["repeats"][preset] = {f: v for f, v in repeats.items() if f in files and v != "1"}
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        try:
            from creator.watch import touch_seen
            touch_seen(self.path)               # our own write: not a change from outside
        except Exception:
            pass

    def reload(self):
        """Read the file again (changed outside the app); every UserConfig of it sees the new values."""
        try:
            new = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self.data.clear()
        self.data.update(new)
        self.data.setdefault("music_library", "")
        self.data.setdefault("playlists", {})
        self.data.setdefault("repeats", {})
        self.data.setdefault("card_folder", DEFAULT_CARD_FOLDER)
        return True


def fmt(sec):
    if sec is None:
        return "…"
    m, s = divmod(sec, 60)
    return f"{int(m)}:{int(s):02d}"


REPEAT_CHOICES = ("1", "2", "3", "4", "fill")      # stored values
REPEAT_LABELS = {"1": "1×", "2": "2×", "3": "3×", "4": "4×", "fill": "Loop to fill"}


class MusicPicker(tk.Toplevel):
    """Modal window. `result` is the new playlist (list of paths), or None if cancelled."""

    def __init__(self, master, config: UserConfig, playlist: list[str], content_len: float, title_extra="",
                 folder_files: set[str] = frozenset(), repeats: dict | None = None):
        super().__init__(master)
        self.title("Pick music" + title_extra)
        self.transient(master)
        self.config_ = config
        self.content_len = content_len
        self.result: list[str] | None = None
        self.lengths: dict[str, float | None] = {}
        self.library_files: list[str] = []
        self.playlist = list(playlist)
        self.folder_files = set(folder_files)   # from the recording folder (e.g. Intro_Outro theme)
        self.repeats: dict[str, str] = {f: str(v) for f, v in (repeats or {}).items()}
        self._build()
        paint_panels(self)
        style_window(self)
        self.geometry(f"{min(1000, self.winfo_screenwidth() - 60)}x{min(600, self.winfo_screenheight() - 120)}")
        self.load_library()
        self.refresh_playlist()
        self.grab_set()
        self.filter_entry.focus_set()

    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Music library:").pack(side="left")
        self.lib = tk.StringVar(value=self.config_.library)
        ttk.Entry(top, textvariable=self.lib, state="readonly").pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(top, text="Choose folder…", command=self.choose_library).pack(side="left")

        bottom = ttk.Frame(self, padding=6)
        bottom.pack(side="bottom", fill="x")
        self.info = ttk.Label(bottom, text="")
        self.info.pack(side="left")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="OK", command=self.ok).pack(side="right", padx=4)

        body = ttk.Frame(self, padding=(6, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(2, weight=1)
        body.rowconfigure(1, weight=1)

        # left: library
        lf = ttk.Frame(body)
        lf.grid(row=0, column=0, sticky="ew")
        ttk.Label(lf, text="Search:").pack(side="left")
        self.filter = tk.StringVar()
        self.filter.trace_add("write", lambda *a: self.refresh_library())
        self.filter_entry = ttk.Entry(lf, textvariable=self.filter)
        self.filter_entry.pack(side="left", fill="x", expand=True, padx=4)
        self.lib_tree = self._tree(body, ("name", "len"), ("Library (double-click to add)", "Length"))
        self.lib_tree.master.grid(row=1, column=0, sticky="nsew")
        self.lib_tree.bind("<Double-1>", lambda e: self.add())
        self.lib_tree.bind("<Return>", lambda e: self.add())

        # middle buttons
        mid = ttk.Frame(body, padding=6)
        mid.grid(row=1, column=1, sticky="n")
        for txt, cmd in (("Add →", self.add), ("← Remove", self.remove), ("▲ Up", lambda: self.move(-1)),
                         ("▼ Down", lambda: self.move(1)), ("Clear", self.clear), ("", None),
                         ("▶ Listen", self.preview)):
            if cmd is None:
                ttk.Separator(mid).pack(fill="x", pady=6)
            else:
                ttk.Button(mid, text=txt, width=10, command=cmd).pack(pady=2)
        ttk.Separator(mid).pack(fill="x", pady=6)
        ttk.Label(mid, text="Repeat selected:").pack()
        self.rep = tk.StringVar()
        rep_box = ttk.Combobox(mid, textvariable=self.rep, state="readonly", width=11,
                               values=[REPEAT_LABELS[v] for v in REPEAT_CHOICES])
        rep_box.pack(pady=2)
        rep_box.bind("<<ComboboxSelected>>", lambda e: self.set_repeat(
            next(k for k, v in REPEAT_LABELS.items() if v == self.rep.get())))

        # right: playlist
        ttk.Label(body, text="Playlist (plays in this order)").grid(row=0, column=2, sticky="w")
        self.pl_tree = self._tree(body, ("n", "name", "len", "rep"),
                                  ("#", "Track", "Length", "Repeat (double-click)"))
        self.pl_tree.column("n", width=30, stretch=False)
        self.pl_tree.column("rep", width=130, stretch=False)
        self.pl_tree.master.grid(row=1, column=2, sticky="nsew")
        self.pl_tree.bind("<Delete>", lambda e: self.remove())
        self.pl_tree.bind("<Double-1>", self._cycle_repeat)
        self.pl_tree.bind("<<TreeviewSelect>>", lambda e: self._show_repeat())

    def _tree(self, parent, cols, heads):
        f = ttk.Frame(parent)
        t = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended")
        for c, h in zip(cols, heads):
            t.heading(c, text=h)
            t.column(c, width=70 if c == "len" else 260, stretch=c == "name")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        return t

    # ---------------------------------------------------------- library
    def choose_library(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.lib.get() or None, title="Music library folder")
        if d:
            self.lib.set(d)
            self.config_.library = d
            self.load_library()

    def load_library(self):
        root = self.lib.get()
        self.library_files = []
        if root and Path(root).is_dir():
            self.library_files = sorted((str(p) for p in Path(root).rglob("*") if p.suffix.lower() in AUDIO_EXT),
                                        key=lambda s: s.lower())
        self.refresh_library()
        todo = [f for f in self.library_files + self.playlist if f not in self.lengths]
        if todo:
            self._probing = True
            threading.Thread(target=self._probe_all, args=(todo,), daemon=True).start()
            self.after(250, self._wait_lengths)
        if not root:
            self.info["text"] = "Choose your music library folder (subfolders included)."

    def _probe_all(self, files):
        for f in files:
            try:
                self.lengths[f] = probe(f).duration
            except Exception:
                self.lengths[f] = None
        self._probing = False   # Tk is only touched from the main thread (see _wait_lengths)

    def _wait_lengths(self):
        if getattr(self, "_probing", False):
            self.after(250, self._wait_lengths)
            return
        sel_lib, sel_pl = self.lib_tree.selection(), self._sel()
        self.refresh_library()
        self.refresh_playlist(select=sel_pl)
        self.lib_tree.selection_set([i for i in sel_lib if self.lib_tree.exists(i)])

    def _label(self, f):
        root = self.lib.get()
        if f in self.folder_files:
            return Path(f).name + "   (recording folder)"
        try:
            return str(Path(f).relative_to(root)) if root else Path(f).name
        except ValueError:
            return Path(f).name + "   (outside library)"

    def refresh_library(self):
        q = self.filter.get().lower().split()
        self.lib_tree.delete(*self.lib_tree.get_children())
        for f in self.library_files:
            label = self._label(f)
            if all(w in label.lower() for w in q):
                self.lib_tree.insert("", "end", iid=f, values=(label, fmt(self.lengths.get(f))))

    # --------------------------------------------------------- playlist
    def refresh_playlist(self, select: list[int] | None = None):
        self.pl_tree.delete(*self.pl_tree.get_children())
        for i, f in enumerate(self.playlist):
            self.pl_tree.insert("", "end", iid=str(i), values=(
                i + 1, self._label(f), fmt(self.lengths.get(f)), REPEAT_LABELS[self.repeats.get(f, "1")]))
        if select:
            self.pl_tree.selection_set([str(i) for i in select])
        picks = [f for f in self.playlist if f not in self.folder_files]
        fill = any(self.repeats.get(f) == "fill" for f in picks)
        total = sum((self.lengths.get(f) or 0) * int(self.repeats.get(f, "1"))
                    for f in picks if self.repeats.get(f) != "fill")
        txt = f"Picked music: {fmt(total)}{' + loop to fill' if fill else ''}   ·   content to cover: {fmt(self.content_len)}"
        if fill:
            txt += "   → covered" if total < self.content_len else "   → already longer: the fill track won't play"
        elif picks and total < self.content_len:
            txt += "   → shorter: whole playlist loops if 'Loop music' is on, else silence at the end"
        self.info["text"] = txt

    def set_repeat(self, value: str):
        sel = self._sel()
        for i in sel:
            self.repeats[self.playlist[i]] = value
        self.refresh_playlist(select=sel)

    def _cycle_repeat(self, event):
        row = self.pl_tree.identify_row(event.y)
        if not row:
            return
        f = self.playlist[int(row)]
        cur = self.repeats.get(f, "1")
        self.pl_tree.selection_set(row)
        self.set_repeat(REPEAT_CHOICES[(REPEAT_CHOICES.index(cur) + 1) % len(REPEAT_CHOICES)])

    def _show_repeat(self):
        vals = {self.repeats.get(self.playlist[i], "1") for i in self._sel()}
        self.rep.set(REPEAT_LABELS[vals.pop()] if len(vals) == 1 else "")

    def add(self):
        sel = list(self.lib_tree.selection())
        if not sel:
            return
        self.playlist.extend(sel)
        self.refresh_playlist(select=list(range(len(self.playlist) - len(sel), len(self.playlist))))

    def _sel(self) -> list[int]:
        return sorted(int(i) for i in self.pl_tree.selection())

    def remove(self):
        for i in reversed(self._sel()):
            del self.playlist[i]
        self.refresh_playlist()

    def move(self, d):
        sel = self._sel()
        if not sel or (d < 0 and sel[0] == 0) or (d > 0 and sel[-1] == len(self.playlist) - 1):
            return
        for i in (sel if d < 0 else reversed(sel)):
            self.playlist[i], self.playlist[i + d] = self.playlist[i + d], self.playlist[i]
        self.refresh_playlist(select=[i + d for i in sel])

    def clear(self):
        self.playlist.clear()
        self.refresh_playlist()

    def preview(self):
        sel = list(self.lib_tree.selection()) or [self.playlist[i] for i in self._sel()]
        if sel:
            os.startfile(sel[0])  # noqa: S606 - opens in the default music player

    def ok(self):
        self.result = list(self.playlist)
        self.result_repeats = {f: self.repeats.get(f, "1") for f in self.playlist}
        self.destroy()
