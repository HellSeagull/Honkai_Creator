"""The new-round watcher: Honkai Studio's reminders without its window, started with Windows.

  pythonw main.py --reminders      run it (one at a time; no window until a round needs a reminder)

Every minute it asks studio/rounds.py for rounds whose reminder is due and shows the same RoundReminder panel as the
app, centred on the screen. While the Honkai Studio window is open it stays quiet: the window reminds itself.
"Start with Windows" (This week → Edit calendar → Reminders) adds / removes it in the user's Run key
(HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run): no service, no admin rights; Task Manager → Startup apps lists it.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Honkai Studio reminders"
OLD_RUN_NAMES = ("Honkai Creator reminders",)   # set before the rename: still counts, removed when changed
from studio.rounds import SHELL_MUTEX, WATCHER_MUTEX   # noqa: E402 (shared with the Recorder)
_held = []                                    # mutex handles kept for the life of the process


# ------------------------------------------------------------ one instance / is the window open
def hold(name: str) -> bool:
    """Create the named mutex; False when another process holds it already."""
    try:
        k = ctypes.windll.kernel32
        h = k.CreateMutexW(None, False, name)
        if not h:
            return True
        if k.GetLastError() == 183:           # ERROR_ALREADY_EXISTS
            k.CloseHandle(h)
            return False
        _held.append(h)
    except Exception:
        pass
    return True


def exists(name: str) -> bool:
    try:
        k = ctypes.windll.kernel32
        h = k.OpenMutexW(0x00100000, False, name)   # SYNCHRONIZE
        if h:
            k.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


# ------------------------------------------------------------ start with Windows
def pythonw() -> Path:
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    if w.exists():
        return w
    venv = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    return venv if venv.exists() else exe


def command() -> str:
    return f'"{pythonw()}" "{ROOT / "main.py"}" --reminders'


def with_windows() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            for name in (RUN_NAME, *OLD_RUN_NAMES):
                try:
                    winreg.QueryValueEx(k, name)
                    return True
                except OSError:
                    pass
        return False
    except OSError:
        return False


def set_with_windows(on: bool):
    """Add or remove the Run entry; when turned on, the watcher also starts now (if it isn't running)."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        for name in OLD_RUN_NAMES:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
    if on and not exists(WATCHER_MUTEX):
        subprocess.Popen([str(pythonw()), str(ROOT / "main.py"), "--reminders"], cwd=str(ROOT))


# ------------------------------------------------------------ the watcher
def run():
    if not hold(WATCHER_MUTEX):
        return                                 # already watching
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    from videomaker.theme import set_app_id
    set_app_id()
    root = tk.Tk()
    root.withdraw()
    root.title("Honkai Studio reminders")
    root.k = max(1.0, root.winfo_fpixels("1i") / 96)
    asking = [False]

    def check():
        try:
            from studio import rounds
            if not asking[0] and not exists(SHELL_MUTEX) and not rounds.recording():
                due = [i for i in rounds.pending() if i["due"]]
                if due:
                    asking[0] = True
                    keys = [i["key"] for i in due]
                    rounds.said(keys)
                    from studio.reminder import RoundReminder

                    def answer(ok):
                        asking[0] = False
                        if ok:
                            rounds.confirm(keys)
                    RoundReminder(root, due, rounds.settings()["every_minutes"], answer)
        except Exception as e:
            asking[0] = False
            print("round watcher:", e)
        root.after(60_000, check)

    root.after(5_000, check)
    root.mainloop()
