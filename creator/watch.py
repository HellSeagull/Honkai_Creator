"""Watches the app's settings files: when one changes on disk (saved from an editor, or from the app's own
settings pop-up), what reads it is told, so nothing needs a "reload" button.

A background thread looks at each file's date and size every half second; the callbacks run in the window's
thread (Tk is not thread-safe). Usage, from any page:

    from creator.watch import watch
    watch(widget, path, callback)         # callback() runs after each change of path
"""
from __future__ import annotations

import os
import queue
import threading
from pathlib import Path

INTERVAL = 0.5

_lock = threading.Lock()
_files: dict[str, tuple] = {}            # normcased path -> (mtime, size) last seen
_callbacks: dict[str, list] = {}         # normcased path -> [callback]
_changed: queue.Queue = queue.Queue()
_started = False
_pump = None


def _stamp(path: str) -> tuple:
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return (0, 0)


def _loop():
    import time
    while True:
        time.sleep(INTERVAL)
        with _lock:
            items = list(_files.items())
        for key, seen in items:
            now = _stamp(key)
            if now != seen:
                with _lock:
                    _files[key] = now
                _changed.put(key)


def _drain(widget):
    """Runs in the window's thread: calls the callbacks of the files that changed."""
    global _pump
    done = set()
    while True:
        try:
            key = _changed.get_nowait()
        except queue.Empty:
            break
        if key in done:
            continue
        done.add(key)
        for fn in list(_callbacks.get(key, [])):
            try:
                fn()
            except Exception:              # one reader failing must not stop the others
                import traceback
                traceback.print_exc()
    try:
        _pump = widget.after(200, lambda: _drain(widget))
    except Exception:
        _pump = None


def watch(widget, path, callback):
    """Call callback() (in the window's thread) whenever path changes on disk."""
    global _started
    key = os.path.normcase(str(Path(path).resolve()))
    with _lock:
        if key not in _files:
            _files[key] = _stamp(key)
        _callbacks.setdefault(key, []).append(callback)
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="settings-watch").start()
    if _pump is None:
        _drain(widget.winfo_toplevel())


def touch_seen(path):
    """The app itself just wrote path: don't report that as a change from outside."""
    key = os.path.normcase(str(Path(path).resolve()))
    with _lock:
        if key in _files:
            _files[key] = _stamp(key)
