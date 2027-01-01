"""Video view with playback and sound for a Tk window (Windows). open_player() prefers mpv.

Player is the replacement if mpv is missing and needs only FFmpeg. Tk needs 30-70 ms to draw one
large picture, so its frames go straight to the window with GDI."""
import ctypes
from ctypes import wintypes
import os
import queue
import subprocess as sp
import tempfile
import threading
import time
import tkinter as tk
import winsound

from language import tr
from pipeline import binary, launch
from mpv_player import MpvPlayer

HIDDEN = getattr(sp, "CREATE_NO_WINDOW", 0)
PART = 180  # Seconds of sound prepared at once.

gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
user.GetDC.argtypes, user.GetDC.restype = [wintypes.HWND], wintypes.HDC
user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi.PatBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.DWORD]
gdi.StretchDIBits.argtypes = ([wintypes.HDC] + [ctypes.c_int] * 8
                              + [ctypes.c_char_p, ctypes.c_void_p, wintypes.UINT, wintypes.DWORD])
BLACKNESS, SRCCOPY = 0x42, 0xCC0020


class Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("bytes", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class Player:
    def __init__(self, parent, path, duration, info, moved, failed):
        """moved(seconds, playing) reports the position, failed(text) a problem."""
        self.path, self.duration, self.moved, self.failed = str(path), duration, moved, failed
        w, h = info["size"]
        # Up to 60 fps for normal sizes. 4K decoding on the CPU leaves room for 30.
        self.speed = 1
        self.rate = min(info["fps"] or 30, 60 if w * h <= 2_100_000 else 30)
        self.sound = bool(info["audio"])
        self.view = tk.Frame(parent, bg="", cursor="hand2")
        self.view.bind("<Expose>", lambda e: self.paint())
        self.view.bind("<Configure>", self.resized)
        self.view.bind("<Button-1>", lambda e: self.toggle())
        self.position = 0
        self.picture = None  # (width, height, pixels)
        self.playing = False
        self.limit = duration  # Where the next playback stops.
        self.run = 0  # Every still or playback has a number; results of older ones are ignored.
        self.process = None
        self.clip = None
        self.wanted = None
        self.wake = threading.Condition()
        self.closed = False
        self.stills = queue.Queue()
        self.job = None
        threading.Thread(target=self.still_worker, daemon=True).start()
        self.poll()

    # ---- Drawing ----
    def size(self):
        w, h = max(64, self.view.winfo_width()), max(36, self.view.winfo_height())
        scale = min(1, 1920 / w, 1080 / h)
        return int(w * scale) // 2 * 2, int(h * scale) // 2 * 2

    def paint(self):
        handle = self.view.winfo_id()
        w, h = self.view.winfo_width(), self.view.winfo_height()
        dc = user.GetDC(handle)
        try:
            if not self.picture:
                gdi.PatBlt(dc, 0, 0, w, h, BLACKNESS)
                return
            pw, ph, pixels = self.picture
            scale = min(w / pw, h / ph)
            dw, dh = round(pw * scale), round(ph * scale)
            x, y = (w - dw) // 2, (h - dh) // 2
            for box in ((0, 0, w, y), (0, y + dh, w, h - y - dh), (0, y, x, dh), (x + dw, y, w - x - dw, dh)):
                if box[2] > 0 and box[3] > 0:
                    gdi.PatBlt(dc, *box, BLACKNESS)
            head = Header(ctypes.sizeof(Header), pw, -ph, 1, 32, 0, 0, 0, 0, 0, 0)
            gdi.SetStretchBltMode(dc, 3)
            gdi.StretchDIBits(dc, x, y, dw, dh, 0, 0, pw, ph, pixels, ctypes.byref(head), 0, SRCCOPY)
        finally:
            user.ReleaseDC(handle, dc)

    def resized(self, event):
        self.paint()
        if not self.playing:
            if self.job:
                self.view.after_cancel(self.job)
            self.job = self.view.after(150, self.request)

    def command(self, start, size, *more):
        w, h = size
        fit = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=fast_bilinear,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
        rate, *more = more
        return [str(binary()), "-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-i", self.path,
                "-map", "0:V:0", *more, "-vf", rate + fit, "-pix_fmt", "bgr0", "-f", "rawvideo", "-"]

    # ---- Single pictures ----
    def show(self, t):
        """Go to a time. The old picture stays until the new one is ready."""
        self.stop()
        self.position = min(max(0, t), max(0, self.duration - .05))
        self.moved(self.position, False)
        self.request()

    def request(self):
        self.job = None
        if self.closed or self.playing:
            return
        self.run += 1
        with self.wake:
            self.wanted = (self.run, self.position, self.size())
            self.wake.notify()

    def still_worker(self):
        while True:
            with self.wake:
                self.wake.wait_for(lambda: self.wanted or self.closed)
                if self.closed:
                    return
                (number, t, size), self.wanted = self.wanted, None
            data = b""
            for back in (0, .3, 1):  # The last picture may begin a little before the end.
                try:
                    data = sp.run(self.command(max(0, t - back), size, "", "-frames:v", "1"),
                                  stdout=sp.PIPE, stderr=sp.DEVNULL, creationflags=HIDDEN, timeout=20).stdout
                except (OSError, sp.TimeoutExpired):
                    break
                if data:
                    break
            self.stills.put((number, size, data))

    def poll(self):
        if self.closed:
            return
        while not self.stills.empty():
            number, size, data = self.stills.get()
            if number != self.run:
                continue
            if len(data) == size[0] * size[1] * 4:
                self.picture = (*size, data)
                self.paint()
            else:
                self.failed(tr("Picture unavailable here. Move the position slightly."))
        self.view.after(10, self.poll)

    # ---- Playback ----
    def toggle(self):
        if self.playing:
            self.show(self.position)
        else:
            self.play(self.position, self.limit if self.position < self.limit - .1 else self.duration)

    def play(self, start, end):
        self.stop()
        self.limit = end
        if end - start < .05:
            return
        self.playing, self.position = True, start
        self.run += 1
        self.moved(start, True)
        until = min(end, start + PART)
        frames, size = queue.Queue(maxsize=16), self.size()
        clip = {"frames": frames, "size": size, "start": start, "until": until, "end": end,
                "wav": None, "ready": threading.Event(), "clock": None, "number": self.run,
                "speed": self.speed, "rate": self.rate / self.speed}  # Pictures per second of the recording.
        self.clip = clip
        try:
            self.process = launch(
                self.command(start, size, f"fps={clip['rate']:.4f}:start_time=0,", "-t", f"{until-start:.3f}"),
                stdout=sp.PIPE, stderr=sp.DEVNULL, bufsize=0)
        except OSError as exc:
            self.playing = False
            self.moved(start, False)
            self.failed(str(exc))
            return
        threading.Thread(target=self.read, args=(self.process, clip), daemon=True).start()
        threading.Thread(target=self.prepare_sound, args=(clip,), daemon=True).start()
        self.advance(clip)

    def read(self, process, clip):
        w, h = clip["size"]
        length, n = w * h * 4, 0
        while clip["number"] == self.run:
            data = bytearray(length)
            view, got = memoryview(data), 0
            while got < length:
                try:
                    count = process.stdout.readinto(view[got:])
                except (OSError, ValueError):
                    count = 0
                if not count:
                    break
                got += count
            item = (clip["start"] + n / clip["rate"], bytes(data)) if got == length else None
            while clip["number"] == self.run:
                try:
                    clip["frames"].put(item, timeout=.2)
                    break
                except queue.Full:
                    pass
            if item is None:
                break
            n += 1
        process.stdout.close()

    def prepare_sound(self, clip):
        try:
            if self.sound:
                handle, name = tempfile.mkstemp(suffix=".wav", prefix="rally_")
                os.close(handle)
                clip["wav"] = name
                sp.run([str(binary()), "-nostdin", "-v", "error", "-ss", f"{clip['start']:.3f}", "-i", self.path,
                        "-t", f"{clip['until']-clip['start']:.3f}", "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-af", f"atempo={clip['speed']}",
                        "-y", name], stdout=sp.DEVNULL, stderr=sp.DEVNULL, creationflags=HIDDEN, timeout=20)
        except (OSError, sp.TimeoutExpired):
            pass
        clip["ready"].set()
        if clip["number"] != self.run:
            self.discard(clip)

    @staticmethod
    def discard(clip):
        name, clip["wav"] = clip["wav"], None
        if name:
            try:
                os.unlink(name)
            except OSError:
                pass

    def advance(self, clip):
        """Show the newest frame that is due, so slow drawing skips frames and stays in time."""
        if self.closed or clip["number"] != self.run:
            return
        frames = clip["frames"]
        if clip["clock"] is None:
            if not clip["ready"].is_set() or frames.empty():
                self.view.after(5, self.advance, clip)
                return
            if clip["wav"] and os.path.getsize(clip["wav"]) > 100:
                try:
                    winsound.PlaySound(clip["wav"], winsound.SND_FILENAME | winsound.SND_ASYNC)
                except RuntimeError:
                    pass  # No sound device.
            clip["clock"] = time.perf_counter()
        now = clip["start"] + (time.perf_counter() - clip["clock"]) * clip["speed"]
        due, finished = None, False
        while frames.queue and (frames.queue[0] is None or frames.queue[0][0] <= now):
            item = frames.get()
            if item is None:
                finished = True
                break
            due = item
        if due:
            self.picture = (*clip["size"], due[1])
            self.position = due[0]
            self.paint()
            self.moved(self.position, True)
        if finished:
            if clip["until"] < clip["end"] - .1:
                self.play(clip["until"], clip["end"])
            else:
                self.show(clip["until"])
            return
        self.view.after(4, self.advance, clip)

    def set_speed(self, speed):
        self.speed = speed
        if self.playing:
            self.play(self.position, self.limit)

    def stop(self):
        if self.playing:
            self.playing = False
            self.run += 1  # The running playback sees this and cleans up.
            winsound.PlaySound(None, 0)
            if self.clip["ready"].is_set():
                self.discard(self.clip)
        if self.process and self.process.poll() is None:
            self.process.kill()
        self.process = None

    def close(self, done=lambda: None):
        self.stop()
        self.run += 1
        self.closed = True
        with self.wake:
            self.wake.notify()
        done()


def open_player(*args):
    try:
        return MpvPlayer(*args)
    except OSError:
        return Player(*args)
