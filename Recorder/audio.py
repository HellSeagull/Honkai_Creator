"""System audio (WASAPI loopback) + microphone capture, mixed into one clock-driven PCM stream.

WASAPI loopback delivers *nothing* while no sound is playing, so we can't just forward
callbacks to FFmpeg: the stream would stall and drift out of sync with the video.
Instead a feeder thread produces exactly `rate` samples per second of wall-clock time,
pulling real audio from jitter buffers when available and filling silence otherwise.
"""
import logging
import threading
import time

import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError:  # pragma: no cover
    pyaudio = None

log = logging.getLogger("audio")

# The jitter buffer's cushion = the sound's delay. 60 ms was too small: on a loaded PC (game + capture + encoder)
# the loopback sound sometimes arrives late in one batch, the buffer ran dry and ~0.2 s of silence went into the
# recording, again and again (choppy sound).
# The buffer is HELD at this level (see _Source.read): the sound card's clock and the PC's clock never run at quite
# the same speed, so a free-running buffer slowly fills up (the sound lagging more and more, up to MAX_BUFFER_S) or
# drains. The delay is therefore always CUSHION_S, and recorder.py takes exactly that off the audio's timestamps.
CUSHION_S = 0.30
MAX_BUFFER_S = 1.0          # safety net only: beyond this, jump back to the cushion at once
DEADBAND_S = 0.02           # level error tolerated before the speed is nudged
MAX_NUDGE = 0.005           # at most 0.5 % faster / slower (inaudible), i.e. up to 5 ms corrected per second


def _resample(a: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or len(a) == 0:
        return a
    n_out = int(round(len(a) * dst / src))
    x_old = np.linspace(0.0, 1.0, len(a), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.stack([np.interp(x_new, x_old, a[:, c]) for c in range(a.shape[1])], axis=1).astype(np.float32)


class _Source:
    """One capture device with a small jitter buffer (stereo float32 at the mixer rate)."""

    def __init__(self, pa, info: dict, out_rate: int, gain: float, name: str):
        self.name = name
        self.gain = float(gain)
        self.rate = int(info["defaultSampleRate"])
        self.channels = max(1, int(info["maxInputChannels"]))
        self.out_rate = out_rate
        self.prebuffer = int(out_rate * CUSHION_S)    # cushion against late batches of sound
        self.max_buffer = int(out_rate * MAX_BUFFER_S)  # beyond this, drop to stay in sync
        self.underruns = 0                              # times the buffer ran dry while sound was playing
        self.drops = 0
        self.level = 0.0                                # smoothed buffer level (samples)
        self._frac = 0.0
        self.nudged = 0                                 # samples added (+) / skipped (-) to hold the level
        self._chunks: list[np.ndarray] = []
        self._avail = 0
        self._priming = True
        self._lock = threading.Lock()
        self.stream = pa.open(
            format=pyaudio.paFloat32,
            channels=self.channels,
            rate=self.rate,
            input=True,
            input_device_index=info["index"],
            frames_per_buffer=int(self.rate * 0.01),
            stream_callback=self._callback,
        )
        log.info("%s: '%s' %d Hz, %d ch", name, info["name"], self.rate, self.channels)

    def _callback(self, data, frame_count, time_info, status):
        a = np.frombuffer(data, dtype=np.float32).reshape(-1, self.channels)
        if self.channels == 1:
            a = np.repeat(a, 2, axis=1)
        else:
            a = a[:, :2]
        a = _resample(a, self.rate, self.out_rate)
        with self._lock:
            self._chunks.append(a.copy())
            self._avail += len(a)
        return (None, pyaudio.paContinue)

    def _drop(self, n: int):
        while n > 0 and self._chunks:
            c = self._chunks[0]
            if len(c) <= n:
                n -= len(c)
                self._avail -= len(c)
                self._chunks.pop(0)
            else:
                self._chunks[0] = c[n:]
                self._avail -= n
                n = 0

    def _pop(self, m: int) -> np.ndarray:
        parts, got = [], 0
        while got < m and self._chunks:
            c = self._chunks[0]
            take = min(len(c), m - got)
            parts.append(c[:take])
            got += take
            self._avail -= take
            if take == len(c):
                self._chunks.pop(0)
            else:
                self._chunks[0] = c[take:]
        return np.concatenate(parts) if parts else np.zeros((0, 2), np.float32)

    def read(self, n: int) -> np.ndarray:
        out = np.zeros((n, 2), dtype=np.float32)
        with self._lock:
            if self._priming:
                extra = self._avail - self.prebuffer
                if extra <= 0:
                    return out
                # Sound (re)starts: play only what lies beyond the cushion, at the end of this window (its start is
                # from before the sound came), so exactly the cushion stays buffered. (A big first read, e.g. after
                # FFmpeg's start-up, used to empty the buffer here and leave the sound early until it was nudged back.)
                if extra > n:
                    self._drop(extra - n)
                    extra = n
                out[n - extra:] = self._pop(extra)
                self._priming = False
                self.level = float(self._avail)
                self._frac = 0.0
                return out * self.gain
            if self._avail > self.max_buffer:
                self._drop(self._avail - self.prebuffer - n)
                self.drops += 1
                self.level = float(self._avail - n)
            # Hold the buffer (= the sound's delay) at the cushion: a smoothed level (about 1 s) so the 10 ms
            # callback jitter is ignored, then play up to 0.5 % faster or slower until it is back. (The level is
            # measured as it will be after this read.)
            self.level += (self._avail - n - self.level) * min(1.0, n / self.out_rate)
            err = self.level - self.prebuffer
            k = 0
            if abs(err) > DEADBAND_S * self.out_rate:
                self._frac += n * MAX_NUDGE
                k = min(int(self._frac), int(abs(err)))
                self._frac -= k
                if err < 0:
                    k = -k
            got = self._pop(n + k)
            if len(got) < n + k:   # underrun: sound stopped -> wait for a fresh cushion before resuming
                out[:min(n, len(got))] = got[:n]
                self._priming = True
                self.underruns += 1  # (also counts the game going quiet: compare with a recording's real holes)
            elif k:
                out[:] = _resample(got, n + k, n)[:n]
                self.nudged -= k
            else:
                out[:] = got
        return out * self.gain

    @property
    def delay_s(self) -> float:
        """Current buffer level in seconds (for app.log)."""
        return self._avail / self.out_rate

    def close(self):
        try:
            self.stream.stop_stream()
            self.stream.close()
        except Exception:
            pass


class AudioCapture:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.pa = None
        self.sources: list[_Source] = []
        self.rate = 48000

    @property
    def enabled(self) -> bool:
        return bool(self.sources)

    def open(self) -> None:
        if pyaudio is None:
            log.error("pyaudiowpatch not installed; recording without audio")
            return
        want_sys = self.cfg["record_system_audio"]
        want_mic = self.cfg["record_microphone"]
        if not (want_sys or want_mic):
            return
        self.pa = pyaudio.PyAudio()
        wasapi = self.pa.get_host_api_info_by_type(pyaudio.paWASAPI)

        loop_info = mic_info = None
        if want_sys:
            loop_info = self._find_loopback(wasapi)
        if want_mic:
            mic_info = self._find_mic(wasapi)

        first = loop_info or mic_info
        if first is None:
            log.error("No audio devices found")
            return
        self.rate = int(first["defaultSampleRate"])
        for info, gain, name in ((loop_info, self.cfg["system_volume"], "system"),
                                 (mic_info, self.cfg["microphone_volume"], "mic")):
            if info is None:
                continue
            try:
                self.sources.append(_Source(self.pa, info, self.rate, gain, name))
            except Exception as e:
                log.error("Could not open %s audio device '%s': %s", name, info.get("name"), e)

    def _find_loopback(self, wasapi):
        try:
            speakers = self.pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            if speakers.get("isLoopbackDevice"):
                return speakers
            for lb in self.pa.get_loopback_device_info_generator():
                if speakers["name"] in lb["name"]:
                    return lb
        except Exception as e:
            log.error("Loopback device lookup failed: %s", e)
        return None

    def _find_mic(self, wasapi):
        wanted = (self.cfg.get("microphone_device") or "").lower()
        try:
            if wanted:
                for i in range(self.pa.get_device_count()):
                    d = self.pa.get_device_info_by_index(i)
                    if (d["hostApi"] == wasapi["index"] and d["maxInputChannels"] > 0
                            and not d.get("isLoopbackDevice") and wanted in d["name"].lower()):
                        return d
                log.warning("Microphone '%s' not found; using default", wanted)
            return self.pa.get_device_info_by_index(wasapi["defaultInputDevice"])
        except Exception as e:
            log.error("Microphone lookup failed: %s", e)
        return None

    def mix(self, n: int) -> bytes:
        acc = np.zeros((n, 2), dtype=np.float32)
        for s in self.sources:
            acc += s.read(n)
        np.clip(acc, -1.0, 1.0, out=acc)
        return acc.tobytes()

    def close(self) -> None:
        for s in self.sources:
            s.close()
        self.sources.clear()
        if self.pa is not None:
            self.pa.terminate()
            self.pa = None


def clock_anchor() -> tuple[float, float]:
    """(wall-clock time, perf_counter) read together: the moment the audio stream's sample 0 stands for."""
    return time.time(), time.perf_counter()


class AudioFeeder(threading.Thread):
    """Writes a continuous, wall-clock-paced PCM stream into `sink` (FFmpeg's stdin).

    Sample k is written at anchor + k / rate (perf_counter), whenever the thread actually starts, so the stream's
    timeline is known in advance and recorder.py can put it on the same clock as the picture."""

    def __init__(self, capture: AudioCapture, sink, anchor: tuple[float, float] | None = None):
        super().__init__(daemon=True, name="audio-feeder")
        self.capture = capture
        self.sink = sink
        self.anchor = anchor or clock_anchor()
        self._stop = threading.Event()

    def run(self):
        rate = self.capture.rate
        t0 = self.anchor[1]
        written = 0
        told, last = time.perf_counter(), (0, 0, 0)
        while not self._stop.is_set():
            if time.perf_counter() - told > 60:          # dropouts in app.log, once a minute when there are new ones
                told = time.perf_counter()
                src = self.capture.sources
                now = (sum(s.underruns for s in src), sum(s.drops for s in src), sum(s.nudged for s in src))
                if now != last:
                    log.info("audio: %d dropout(s), %d catch-up drop(s), %+d sample(s) nudged to hold the delay;"
                             " buffer %s", *now, ", ".join(f"{s.name} {s.delay_s * 1000:.0f} ms" for s in src))
                    last = now
            due = int((time.perf_counter() - t0) * rate) - written
            if due > 0:
                try:
                    self.sink.write(self.capture.mix(due))
                    self.sink.flush()
                except (BrokenPipeError, OSError, ValueError):
                    return  # ffmpeg exited
                written += due
            self._stop.wait(0.01)

    def stop(self):
        self._stop.set()
