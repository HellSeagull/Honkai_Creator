"""Honkai Studio's window: one Tk window that holds every mode as a page.

A mode is a tk.Frame that draws itself (launcher look) and offers:
  shell        the Shell (set before __init__ returns, via the constructor argument)
  keys         [(sequence, handler)] bound on the window while the mode is shown
  can_close()  optional: False keeps the window open (e.g. a render is running)
  save()       optional: write its settings before the window closes
The icon at the top left of every mode's side bar opens the mode switcher (studio.switcher).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for sub in ("BG_Remover", "Card_Maker"):          # their packages: bgremover, cardmaker
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from videomaker.theme import set_app_id, style_window   # noqa: E402

from . import switcher                                    # noqa: E402

try:
    from tkinterdnd2 import TkinterDnD
    BaseTk = TkinterDnD.Tk                                # drop pictures on BG Remover
except Exception:
    BaseTk = tk.Tk

from .appearance import STATE                             # noqa: E402  studio.json: last mode (creator.json renamed once)
NIGHT = "#120e30"


def read_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _first_run() -> bool:
    try:
        from studio import firstrun
        return firstrun.needed()
    except Exception as e:
        print("first run check:", e)
        return False


class Shell(BaseTk):
    def __init__(self, mode: str = "", **opts):
        super().__init__()
        self.title("Honkai Studio")
        self.configure(bg=NIGHT)
        self.k = max(1.0, self.winfo_fpixels("1i") / 96)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W, H = min(int(1360 * self.k), int(sw * 0.92)), min(int(840 * self.k), int(sh * 0.88))
        self.geometry(f"{W}x{H}+{(sw - W) // 2}+{max(0, (sh - H) // 2 - 20)}")
        self.minsize(int(1180 * self.k), int(720 * self.k))
        style_window(self)
        self.state("zoomed")
        self.views: dict[str, tk.Frame] = {}
        self.active = ""
        self._bound: list[str] = []
        self.flyout: switcher.Flyout | None = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        switcher.advanced_open()                          # decided once, before Setup writes anything (new user: folded)
        first = not mode and _first_run()
        mode = mode if mode in switcher.MODE_KEYS else read_state().get("mode", "video")
        self.switch("settings" if first else mode if mode in switcher.MODE_KEYS else "video", **opts)
        if first:                                         # Settings › Setup instead of the last mode (studio/firstrun)
            self.views["settings"].show_page("setup")
        self.after(3000, self.round_notice)

    def round_notice(self):
        """Every minute: a new round whose reminder time has come (studio/rounds.py, calendar.json "reminders") asks
        Got it (no more reminders) or Later (again in an hour). Not while the Recorder records. The Recorder's tray menu
        lists the round too (its Windows notification only when no panel can show); Got it in either stops both."""
        try:
            from studio import rounds
            due = [i for i in rounds.pending() if i["due"]]
            if due and not getattr(self, "_asking_round", False) and not rounds.recording():
                self._asking_round = True
                rounds.said([i["key"] for i in due])
                from studio.reminder import RoundReminder

                def answer(ok, keys=[i["key"] for i in due]):
                    self._asking_round = False
                    if ok:
                        rounds.confirm(keys)
                RoundReminder(self, due, rounds.settings()["every_minutes"], answer)
        except Exception as e:
            self._asking_round = False
            print("round notice:", e)
        self.after(60_000, self.round_notice)

    # ------------------------------------------------------------ modes
    def make_view(self, name: str, **opts) -> tk.Frame:
        if name == "video":
            from videomaker.launcher import Recordings
            return Recordings(self, opts.get("folder"))
        if name == "cutout":
            from bgremover.app import App
            return App(self, opts.get("files") or ())
        if name == "settings":
            from studio.settings import Settings
            return Settings(self)
        if name == "templates":
            from videomaker.tgmode import TemplateMode
            return TemplateMode(self)
        if name == "library":
            from studio.librarypage import LibraryPage
            return LibraryPage(self)
        if name == "looks":
            from studio.lookspage import LooksPage
            return LooksPage(self)
        if name == "editor":
            from studio.editorpage import EditorPage
            return EditorPage(self)
        if name == "study":
            from videomaker.studypage import StudyPage
            return StudyPage(self, opts.get("video"), opts.get("preset"), bool(opts.get("back")))
        if name == "musicvideo":
            from musicvideo.page import MusicVideoPage
            return MusicVideoPage(self)
        if name == "history":
            from studio.historypage import HistoryPage
            return HistoryPage(self)
        if name == "week":
            from studio.weekpage import WeekPage
            return WeekPage(self)
        if name == "cards":
            from cardmaker.app import CardMaker
            return CardMaker(self)
        raise KeyError(name)

    def switch(self, name: str, **opts):
        self.close_switcher()
        if name == self.active and not opts:
            return
        old = self.views.get(self.active)
        view = self.views.get(name)
        if view is None:
            try:
                self.config(cursor="watch")
                self.update_idletasks()
                view = self.views[name] = self.make_view(name, **opts)
            except Exception as e:                 # a mode that can't start must not take the others down
                import traceback
                traceback.print_exc()
                from tkinter import messagebox
                messagebox.showerror("Honkai Studio", f"{switcher.MODES[name][0]} could not start:\n\n{e}", parent=self)
                return
            finally:
                self.config(cursor="")
        elif opts:
            hook = getattr(view, "reopen", None)
            if hook:
                hook(**opts)
        if old is not None:
            old.pack_forget()
            hide = getattr(old, "on_hide", None)
            if hide:
                hide()
        view.pack(fill="both", expand=True)
        self.active = name
        for seq in self._bound:
            self.unbind(seq)
        self._bound = []
        for seq, fn in getattr(view, "keys", []):
            self.bind(seq, fn)
            self._bound.append(seq)
        self.title(f"Honkai Studio · {switcher.MODES[name][0]}")
        show = getattr(view, "on_show", None)
        if show:
            show()
        again = getattr(view, "redraw_later", None)       # e.g. the backdrop changed in Settings meanwhile
        if again:
            view.after(30, again)
        try:
            STATE.write_text(json.dumps({**read_state(), "mode": name}, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------ switcher
    def open_switcher(self, view):
        if self.flyout is not None:
            return self.close_switcher()
        self.flyout = switcher.Flyout(self, view)

    def close_switcher(self):
        if self.flyout is not None:
            try:
                self.flyout.destroy()
            except tk.TclError:
                pass
            self.flyout = None
            v = self.views.get(self.active)
            if v is not None and hasattr(v, "redraw_later"):
                v.redraw_later()

    def run_tool(self, name: str):
        """Recorder (tray app) and Template Generator (GIMP's Python) stay separate programs."""
        self.close_switcher()
        view = self.views.get(self.active)
        say = (lambda m: (setattr(view, "message", m), view.redraw_later())) if view is not None else print
        try:
            if name == "recorder":
                d = ROOT / "Recorder"
                pyw = d / ".venv" / "Scripts" / "pythonw.exe"
                if not pyw.exists():
                    os.startfile(d / "setup.bat")
                    return say("Recorder: first run, setting it up…")
                subprocess.Popen([str(pyw), str(d / "app.py")], cwd=str(d))
                try:
                    from studio import recorderkeys as rk
                    keys = rk.label(rk.hotkeys().get("save_replay", ""))
                except Exception:
                    keys = "its hotkey"
                say(f"Recorder started: it waits in the tray ({keys} saves the last moments; "
                    "Settings › Recorder changes the keys).")
            elif name == "templates":
                d = ROOT / "Template_Generator"
                os.startfile(d / "Template Generator.bat")
                say("Opening the Template Generator (GIMP)…")
        except OSError as e:
            say(f"Could not start it: {e}")

    # ------------------------------------------------------------ closing
    def close(self):
        for v in self.views.values():
            ok = getattr(v, "can_close", None)
            if ok and not ok():
                return
        for v in self.views.values():
            save = getattr(v, "save", None)
            if save:
                try:
                    save()
                except Exception:
                    pass
        self.destroy()


def run(mode: str = "", **opts):
    set_app_id()
    try:   # sharp on scaled screens (125 %, 150 %…): the layout is scaled by hand (Paint)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    from studio.watcher import SHELL_MUTEX, hold
    hold(SHELL_MUTEX)                                     # the background watcher stays quiet while the window is open
    Shell(mode, **opts).mainloop()
