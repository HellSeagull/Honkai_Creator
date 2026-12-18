"""A background job for a page: work runs in a daemon thread, its news reaches Tk through after() polling.

    job = Job(self, work, on_status=show, on_progress=bar, on_done=finished, on_error=failed)
    def work(job):                  # in the thread: no Tk calls here
        job.status("Extracting…")
        job.progress(3, 10)
        if job.cancelled: return
        return result               # → on_done(result) in the window's thread

Status and progress are coalesced: a job that reports thousands of lines a second only shows the latest one
each poll. on_error(exc) gets the exception (on_done is not called then). job.cancel() only sets a flag that
work reads (job.cancelled / job.stop() for APIs that take a stop callback).
"""
from __future__ import annotations

import threading
import tkinter as tk
from typing import Any, Callable


class Job:
    def __init__(self, widget: tk.Misc, work: Callable[["Job"], Any], *,
                 on_status: Callable[[str], None] | None = None,
                 on_progress: Callable[[int, int], None] | None = None,
                 on_done: Callable[[Any], None] | None = None,
                 on_error: Callable[[BaseException], None] | None = None,
                 poll_ms: int = 100):
        self.widget = widget
        self.work = work
        self.on_status, self.on_progress, self.on_done, self.on_error = on_status, on_progress, on_done, on_error
        self.poll_ms = poll_ms
        self._lock = threading.Lock()
        self._status: str | None = None
        self._progress: tuple[int, int] | None = None
        self._outcome: tuple[str, Any] | None = None
        self._cancel = threading.Event()
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()
        widget.after(poll_ms, self._poll)

    # ------------------------------------------------ called from the work thread
    def status(self, text: str) -> None:
        with self._lock:
            self._status = text

    def progress(self, done: int, total: int) -> None:
        with self._lock:
            self._progress = (done, total)

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def stop(self) -> bool:
        """For APIs that take a stop() callback."""
        return self._cancel.is_set()

    # ------------------------------------------------ called from the window's thread
    def cancel(self) -> None:
        self._cancel.set()

    def _run(self):
        try:
            outcome = ("done", self.work(self))
        except BaseException as e:      # reported in the window's thread
            outcome = ("error", e)
        with self._lock:
            self._outcome = outcome

    def _poll(self):
        with self._lock:
            status, self._status = self._status, None
            prog, self._progress = self._progress, None
            outcome = self._outcome
        if status is not None and self.on_status:
            self.on_status(status)
        if prog is not None and self.on_progress:
            self.on_progress(*prog)
        if outcome is None:
            try:
                self.widget.after(self.poll_ms, self._poll)
            except tk.TclError:         # the page was destroyed: nobody to tell
                self.running = False
            return
        self.running = False
        kind, value = outcome
        if kind == "done":
            if self.on_done:
                self.on_done(value)
        elif self.on_error:
            self.on_error(value)
