"""What this PC has, for the Recorder's automatic settings (stdlib only: ctypes, winreg).

config.json "output_width" / "output_height" 0 = from the screen: the screen's own size when it is 16:9, else the
largest 16:9 area of it (2560x1600 -> 2560x1440, 3440x1440 -> 2560x1440). "encoder" "auto" = the graphics card's
encoder when FFmpeg has it and it starts (NVIDIA -> NVENC, AMD -> AMF, Intel -> Quick Sync), else the CPU.
A value set in config.json is always used as it is. Honkai Studio reads this module too (Settings > Recorder).
"""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

CREATE_NO_WINDOW = 0x08000000
VENDORS = {"10de": "nvidia", "1002": "amd", "1022": "amd", "8086": "intel"}    # PCI vendor ids
ORDER = ("nvidia", "amd", "intel")            # a laptop's own (Intel) GPU comes after the gaming one
SUFFIX = {"nvidia": "nvenc", "amd": "amf", "intel": "qsv"}
NAMES = {"nvenc": "NVIDIA NVENC", "amf": "AMD AMF", "qsv": "Intel Quick Sync", "cpu": "CPU"}
CPU = {"h264": "libx264", "hevc": "libx265", "av1": "libsvtav1"}


# ------------------------------------------------------------------ screen
class _DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD),
                ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD),
                ("dmFields", wintypes.DWORD), ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG),
                ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
                ("dmColor", wintypes.SHORT), ("dmDuplex", wintypes.SHORT), ("dmYResolution", wintypes.SHORT),
                ("dmTTOption", wintypes.SHORT), ("dmCollate", wintypes.SHORT), ("dmFormName", wintypes.WCHAR * 32),
                ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD), ("dmPelsWidth", wintypes.DWORD),
                ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
                ("dmDisplayFrequency", wintypes.DWORD), ("dmICMMethod", wintypes.DWORD),
                ("dmICMIntent", wintypes.DWORD), ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]


def primary_screen() -> tuple[int, int]:
    """The primary screen's size in real pixels (whatever the Windows scaling), (0, 0) if unknown."""
    dm = _DEVMODEW()
    dm.dmSize = ctypes.sizeof(_DEVMODEW)
    try:
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):    # ENUM_CURRENT_SETTINGS
            return int(dm.dmPelsWidth), int(dm.dmPelsHeight)
    except Exception:
        pass
    return 0, 0


def _even(v: float) -> int:
    return max(2, int(round(v / 2)) * 2)


def output_size(sw: int, sh: int) -> tuple[int, int]:
    """The 16:9 frame recorded from a sw x sh screen: the screen itself when it is 16:9, else its largest 16:9
    area (cut top/bottom of a 16:10 screen, the sides of an ultrawide): no scaling, native quality."""
    if sw <= 0 or sh <= 0:
        return 1920, 1080
    if abs(sw / sh - 16 / 9) < 0.01:
        return _even(sw), _even(sh)
    if sw / sh < 16 / 9:
        return _even(sw), _even(sw * 9 / 16)
    return _even(sh * 16 / 9), _even(sh)


# ------------------------------------------------------------------ graphics cards
def gpus() -> list[tuple[str, str]]:
    """[(vendor, name)] of the display adapters Windows knows (registry, every adapter even without a screen
    attached: the NVIDIA card of a hybrid laptop too). vendor: nvidia | amd | intel | other."""
    import winreg
    out: list[tuple[str, str]] = []
    path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
    except OSError:
        return out
    i = 0
    while True:
        try:
            sub = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        if not sub.isdigit():
            continue
        try:
            with winreg.OpenKey(root, sub) as k:
                name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                try:
                    dev = str(winreg.QueryValueEx(k, "MatchingDeviceId")[0]).lower()
                except OSError:
                    dev = ""
        except OSError:
            continue
        vendor = "other"
        if "ven_" in dev:
            vendor = VENDORS.get(dev.split("ven_", 1)[1][:4], "other")
        low = name.lower()
        if vendor == "other":
            vendor = ("nvidia" if "nvidia" in low else "amd" if ("amd" in low or "radeon" in low)
                      else "intel" if "intel" in low else "other")
        if (vendor, name) not in out:
            out.append((vendor, name))
    winreg.CloseKey(root)
    return out


def vendors() -> list[str]:
    """The GPU makers found, gaming card first (NVIDIA, AMD, Intel)."""
    have = {v for v, _ in gpus()}
    return [v for v in ORDER if v in have]


# ------------------------------------------------------------------ encoder
def encoder_works(ffmpeg: str, name: str) -> bool:
    """One tiny frame through the encoder: FFmpeg builds list AMF / Quick Sync / NVENC even without the card."""
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=black:s=256x256:r=30", "-frames:v", "1", "-c:v", name, "-f", "null", "-"],
                           capture_output=True, text=True, creationflags=CREATE_NO_WINDOW, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


def auto_encoder(codec: str, available: str, ffmpeg: str | None = None, found: list[str] | None = None) -> str:
    """The FFmpeg encoder "auto" picks: the first GPU maker's encoder FFmpeg lists (and that starts, when ffmpeg
    is given), else the CPU one."""
    for v in (vendors() if found is None else found):
        name = f"{codec}_{SUFFIX[v]}"
        if name in available and (ffmpeg is None or encoder_works(ffmpeg, name)):
            return name
    return CPU.get(codec, "libx264")


def describe(cfg: dict) -> dict:
    """What the Recorder will use, for Honkai Studio's Settings > Recorder (no FFmpeg run here):
    {'screen': (w, h), 'size': (w, h), 'size_auto': bool, 'gpus': [names], 'encoder': text, 'encoder_auto': bool}."""
    sw, sh = primary_screen()
    ow, oh = int(cfg.get("output_width") or 0), int(cfg.get("output_height") or 0)
    auto_size = ow <= 0 or oh <= 0
    size = output_size(sw, sh) if auto_size else (ow, oh)
    enc = str(cfg.get("encoder") or "auto").lower()
    found = vendors()
    if enc == "auto":
        kind = SUFFIX[found[0]] if found else "cpu"
    else:
        kind = enc if enc in NAMES else "cpu"
    return {"screen": (sw, sh), "size": size, "size_auto": auto_size, "gpus": [n for _, n in gpus()],
            "encoder": NAMES[kind], "encoder_auto": enc == "auto"}


if __name__ == "__main__":       # python detect.py : what this PC gets
    s = primary_screen()
    print("screen", s, "-> output", output_size(*s))
    print("gpus", gpus())
    print("vendors", vendors())
