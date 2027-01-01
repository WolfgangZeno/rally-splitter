"""The mpv player inside a Tk window, through its C interface (libmpv, https://mpv.io)."""
import ctypes
from ctypes import wintypes, c_char_p, c_double, c_int, c_uint64, c_void_p, POINTER
from pathlib import Path
import sys
import threading
import time
import tkinter as tk

from language import tr

REPLY, END_FILE, FILE_LOADED, RESTART, PROPERTY = 5, 7, 8, 21, 22
FLAG, DOUBLE = 3, 5

user = ctypes.WinDLL("user32")
user.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user.FindWindowExW.restype = wintypes.HWND
user.GetClientRect.argtypes = [wintypes.HWND, POINTER(wintypes.RECT)]
user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [c_int] * 4 + [wintypes.UINT]


class Event(ctypes.Structure):
    _fields_ = [("id", c_int), ("error", c_int), ("reply", c_uint64), ("data", c_void_p)]


class Property(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("format", c_int), ("data", c_void_p)]


class EndFile(ctypes.Structure):
    _fields_ = [("reason", c_int), ("error", c_int)]


def library():
    """libmpv next to the installed app or in .vendor of the source code, else None."""
    for path in (Path(sys.executable).parent / "mpv" / "libmpv-2.dll",
                 Path(__file__).parent / ".vendor" / "mpv" / "libmpv-2.dll"):
        if path.is_file():
            try:
                lib = ctypes.CDLL(str(path))
            except OSError:
                return None
            lib.mpv_create.restype = c_void_p
            lib.mpv_wait_event.restype = POINTER(Event)
            lib.mpv_wait_event.argtypes = [c_void_p, c_double]
            lib.mpv_initialize.argtypes = lib.mpv_terminate_destroy.argtypes = [c_void_p]
            lib.mpv_set_option_string.argtypes = [c_void_p, c_char_p, c_char_p]
            lib.mpv_command_async.argtypes = [c_void_p, c_uint64, POINTER(c_char_p)]
            lib.mpv_observe_property.argtypes = [c_void_p, c_uint64, c_char_p, c_int]
            return lib
    return None


class MpvPlayer:
    """Same interface as player.Player."""

    def __init__(self, parent, path, duration, info, moved, failed):
        self.lib = library()
        if not self.lib:
            raise OSError("libmpv is missing")
        self.duration, self.moved, self.failed = duration, moved, failed
        # Tk never shows a frame that starts without a size.
        self.view = tk.Frame(parent, bg="black", cursor="hand2", width=64, height=36)
        self.position, self.limit = 0, duration
        self.playing = self.loaded = self.closed = False
        self.target = None  # Time of a seek that is under way.
        self.seeks = 0
        self.after = None
        self.handle = self.lib.mpv_create()
        if not self.handle:
            self.view.destroy()
            raise OSError("mpv cannot start")
        options = {"profile": "fast", "wid": int(self.view.winfo_id()), "pause": "yes", "keep-open": "yes", "hr-seek": "yes",
                   "hwdec": "auto-safe", "osc": "no", "osd-level": 0, "input-default-bindings": "no",
                   "input-vo-keyboard": "no", "input-builtin-bindings": "no", "sid": "no", "ytdl": "no",
                   "load-scripts": "no", "terminal": "no", "audio-display": "no", "volume-max": 100,
                   "force-window": "yes", "keepaspect": "yes"}
        for key, value in options.items():
            self.lib.mpv_set_option_string(self.handle, key.encode(), str(value).encode())
        if self.lib.mpv_initialize(self.handle) < 0:
            self.lib.mpv_terminate_destroy(self.handle)
            self.view.destroy()
            raise OSError("mpv cannot start")
        for number, (name, kind) in enumerate((("time-pos", DOUBLE), ("pause", FLAG), ("eof-reached", FLAG)), 1):
            self.lib.mpv_observe_property(self.handle, number, name.encode(), kind)
        self.command("loadfile", path)
        self.view.bind("<Button-1>", lambda e: self.toggle())  # mpv leaves the mouse to this window.
        self.poll()

    def command(self, *words, reply=0):
        if self.handle:
            parts = [str(word).encode() for word in words]
            self.lib.mpv_command_async(self.handle, reply, (c_char_p * (len(parts) + 1))(*parts, None))

    def poll(self):
        """Take over what mpv reports. Never waits, so the window stays responsive."""
        if self.closed:
            return
        self.fit()
        while True:
            event = self.lib.mpv_wait_event(self.handle, 0).contents
            if event.id == 0:
                break
            if event.id == FILE_LOADED:
                self.loaded = True
                self.seek(self.position if self.target is None else self.target)
                if self.playing:
                    self.command("set", "pause", "no")
            elif event.id == END_FILE and ctypes.cast(event.data, POINTER(EndFile)).contents.reason == 4:
                self.failed(tr("The player cannot show this video."))
            elif event.id == REPLY and event.reply:  # A seek has started or failed.
                self.seeks -= 1
                if event.error < 0 and not self.seeks:
                    self.target = None
            elif event.id == RESTART and not self.seeks:  # The picture of the last seek is on screen.
                self.target = None
            elif event.id == PROPERTY:
                self.changed(ctypes.cast(event.data, POINTER(Property)).contents)
            if self.closed:
                return
        self.after = self.view.after(10, self.poll)

    def fit(self):
        """mpv follows the size of the view by itself, but misses changes while it starts."""
        child = user.FindWindowExW(self.view.winfo_id(), None, "mpv", None)
        box, size = wintypes.RECT(), (self.view.winfo_width(), self.view.winfo_height())
        if child and user.GetClientRect(child, ctypes.byref(box)) and (box.right, box.bottom) != size:
            user.SetWindowPos(child, None, 0, 0, *size, 0x4014)  # No activation, no waiting.

    def changed(self, item):
        if not item.data:
            return
        if item.name == b"time-pos" and self.target is None and self.playing:
            self.position = ctypes.cast(item.data, POINTER(c_double))[0]
            if self.position >= self.limit - .02:
                self.show(self.limit)
            else:
                self.moved(self.position, True)
        elif item.name == b"eof-reached" and ctypes.cast(item.data, POINTER(c_int))[0] and self.playing:
            self.playing = False
            self.command("set", "pause", "yes")
            self.moved(self.position, False)

    def seek(self, t):
        self.target = t
        if self.loaded:
            self.seeks += 1
            self.command("seek", f"{t:.4f}", "absolute+exact", reply=1)

    def show(self, t):
        """Go to a time and pause there."""
        self.playing = False
        self.command("set", "pause", "yes")
        self.position = min(max(0, t), max(0, self.duration - .05))
        self.seek(self.position)
        self.moved(self.position, False)

    def play(self, start, end):
        if end - start < .05:
            return
        self.limit, self.position, self.playing = end, start, True
        self.seek(start)
        self.command("set", "pause", "no")
        self.moved(start, True)

    def toggle(self):
        if self.playing:
            self.playing = False
            self.command("set", "pause", "yes")
            self.show(self.position)
        else:
            self.play(self.position, self.limit if self.position < self.limit - .1 else self.duration)

    def set_speed(self, speed):
        """mpv keeps the pitch of the sound."""
        self.command("set", "speed", speed)

    def close(self, done=lambda: None):
        """done is called when mpv has ended. Meanwhile the window lives on, because mpv draws into it."""
        if not self.closed:
            self.closed = True
            if self.after:
                try:
                    self.view.after_cancel(self.after)
                except tk.TclError:
                    pass
            handle, self.handle = self.handle, None
            ending = threading.Thread(target=self.lib.mpv_terminate_destroy, args=(handle,), daemon=True)
            ending.start()  # Waits for the disk, so not in the thread of the window.
            until = time.monotonic() + 5

            def check():
                if ending.is_alive() and time.monotonic() < until:
                    self.view.after(20, check)
                else:
                    done()
            check()
