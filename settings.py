"""Remembers settings and window positions between starts."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re

SETTINGS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RallySplitter" / "settings.json"


def load_settings():
    try:
        data = json.loads(SETTINGS.read_text("utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(**values):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps({**load_settings(), **values}, ensure_ascii=False), "utf8")
    except OSError:
        pass  # Remembering is a convenience only.


class Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("screen", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD)]


def fit(x, y, w, h, frame=(16, 40)):
    """Move and shrink a window so that all of it is on its screen. None if that screen is gone."""
    user = ctypes.WinDLL("user32")
    user.MonitorFromRect.restype = wintypes.HMONITOR
    user.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(Monitor)]
    bar = wintypes.RECT(x + 60, y + 8, x + max(61, w - 160), y + 30)
    screen, info = user.MonitorFromRect(ctypes.byref(bar), 0), Monitor(size=ctypes.sizeof(Monitor))
    if not screen or not user.GetMonitorInfoW(screen, ctypes.byref(info)):
        return None
    area = info.work
    w = min(w, area.right - area.left - frame[0])
    h = min(h, area.bottom - area.top - frame[1])
    return (max(area.left, min(x, area.right - w - frame[0])), max(area.top, min(y, area.bottom - h - frame[1])), w, h)


def keep_place(window, key, large=False):
    """Open a window where it was closed last time, and remember where it is closed next.

    large says whether it starts maximized the first time."""
    saved = load_settings().get(key)
    place = saved if isinstance(saved, dict) else {}
    window.withdraw()  # Otherwise it appears at the wrong place first.
    window.update_idletasks()
    first = window.geometry()
    match = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", str(place.get("place")))
    if match:
        w, h, x, y = map(int, match.groups())
        w, h = max(w, window.winfo_reqwidth()), max(h, window.winfo_reqheight())
        spot = fit(x, y, w, h, (round(16 * window.winfo_fpixels("1i") / 96), round(40 * window.winfo_fpixels("1i") / 96)))
        if spot:
            x, y, w, h = spot
            window.geometry(f"{w}x{h}+{x}+{y}")
            window.update_idletasks()  # Tk forgets the position if the window is shown before this.
    window.state("zoomed" if place.get("large", large) else "normal")
    now = {"place": first, "large": large, **place}

    def track(event):
        if event.widget is not window:
            return
        state = window.state()
        if state == "normal":
            now.update(place=window.geometry(), large=False)
        elif state == "zoomed":
            # Keep the normal size, but follow a maximized window to another screen.
            size = str(now.get("place") or f"{window.winfo_reqwidth()}x{window.winfo_reqheight()}").split("+")[0]
            now.update(place=f"{size}+{window.winfo_rootx() + 40}+{window.winfo_rooty() + 10}", large=True)

    window.bind("<Configure>", track, add="+")
    window.bind("<Destroy>", lambda e: save_settings(**{key: now}) if e.widget is window and now else None, add="+")
