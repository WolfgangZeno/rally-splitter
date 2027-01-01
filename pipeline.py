"""Local video processing and export. No GUI dependencies."""
import array
import contextlib
import ctypes
from ctypes import wintypes
import math
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
from threading import Event, Thread
import time
import uuid

from detector import find, impacts, FPS, block_flow
from language import tr
from rallies import clip_names

MASK_W, MASK_H = 256, 144
SILENCE = 120  # Seconds without any result after which the disk or the graphics driver counts as stuck.


class Cancelled(Exception):
    saved = None, 0  # The folder and the number of clips that were saved before.


def binary():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    installed = Path(sys.executable).parent / "ffmpeg"  # Downloaded by the installer.
    return next(root.glob("ffmpeg*.exe"), None) or next(installed.glob("*/bin/ffmpeg.exe"), None) or next(
        root.glob(".vendor/imageio_ffmpeg/binaries/ffmpeg*.exe"), None
    ) or shutil.which("ffmpeg") or "ffmpeg"


class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2),
                ("count", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2),
                ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]


def tie():
    """A Windows job that ends FFmpeg together with this program, also if it is ended in the Task Manager."""
    try:
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job, limits = kernel.CreateJobObjectW(None, None), Limits(flags=0x2000)
        if job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            return lambda proc: kernel.AssignProcessToJobObject(job, int(proc._handle))
    except (AttributeError, OSError):
        pass
    return lambda proc: None


TIE = tie()


def launch(command, **options):
    """Start FFmpeg without a window."""
    proc = sp.Popen(command, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0) | options.pop("flags", 0), **options)
    TIE(proc)
    return proc


def awake(on):
    """Windows must not go to sleep during a long analysis. Counts for the calling thread; the screen may switch off."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(0x80000000 | (1 if on else 0)))


def writable(folder):
    """One attempt. tempfile would try again for ever if Windows refuses, for example on a locked SD card."""
    try:
        os.close(os.open(Path(folder) / f".rally_{uuid.uuid4().hex}.tmp",
                         os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_TEMPORARY", 0)))
        return True
    except OSError:
        return False


def run(source, args, stop, consume=None, probe=False, patience=None, frame_size=0):
    """consume(line) gets every line that FFmpeg prints. patience: seconds without a line until FFmpeg counts as stuck."""
    if stop.is_set():
        raise Cancelled
    command = [str(binary()), "-nostdin", "-hide_banner", "-nostats",
               "-loglevel", "info" if probe else "error", *args]
    if not shutil.which(command[0]):
        raise RuntimeError(tr("FFmpeg is missing. Run RallySplitter-Setup.exe again with an internet connection."))
    silent, ended = [0], []

    def guard():
        """Ends FFmpeg from outside, because reading its output waits as long as it prints nothing."""
        while proc.poll() is None:
            if stop.wait(.1) or silent[0] > (patience or math.inf):
                ended.append("stop" if stop.is_set() else "silent")
                proc.kill()
                return
            silent[0] += .1  # Counted in steps, so that standby does not count.

    with tempfile.TemporaryFile() as log:
        # Below normal priority: the PC stays usable, and the detector gets the same values.
        with launch(command, stdout=sp.PIPE, stderr=log, flags=getattr(sp, "BELOW_NORMAL_PRIORITY_CLASS", 0)) as proc:
            watch = Thread(target=guard, daemon=True)
            watch.start()
            try:
                stream = iter(lambda: proc.stdout.read(frame_size), b"") if frame_size else proc.stdout
                for line in stream:
                    silent[0] = 0
                    if consume:
                        consume(line)
            finally:
                if sys.exc_info()[0]:
                    proc.kill()
                proc.wait()
                watch.join()
        log.seek(0)
        message = log.read().decode("utf8", "replace")
        if "stop" in ended:
            raise Cancelled
        if ended:
            raise RuntimeError(tr("The video could not be read for two minutes. Copy it to this PC and try again."))
        if proc.returncode:
            raise RuntimeError(message[-700:] or tr("FFmpeg failed on {0}", source.name))
        return message


def probe(source, stop):
    """Duration in seconds, codec, pixel format and audio codec of a recording."""
    text = run(source, ["-i", str(source), "-map", "0:V:0", "-c", "copy", "-t", "0",
                        "-f", "null", "-"], stop, probe=True)
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    if not match:
        raise ValueError(tr("Cannot read the video duration."))
    h, m, s = map(float, match.groups())
    video = re.search(r"Stream #0:.*Video: (\w+).*?, (yuv\w+)", text)
    size = re.search(r"Stream #0:.*Video: .*?, (\d{2,5})x(\d{2,5})", text)
    rate = re.search(r"Stream #0:.*Video: .*?, ([\d.]+) fps", text)
    audio = re.search(r"Stream #0:.*Audio: (\w+)", text)
    return {"duration": h*3600 + m*60 + s,
            "codec": video[1] if video else "", "pixels": video[2] if video else "",
            "fps": float(rate[1]) if rate else 0,
            "size": tuple(map(int, size.groups())) if size else (0, 0),
            "audio": audio[1] if audio else "", "rotated": "displaymatrix:" in text}


def court_mask(court):
    """Bounding box (x, y, w, h as fractions), mask bytes and covered share of a court.

    court holds the corner points of a polygon as fractions of the picture."""
    xs, ys = [min(1, max(0, x)) for x, y in court], [min(1, max(0, y)) for x, y in court]
    left, top = min(xs), min(ys)
    width, height = max(xs) - left, max(ys) - top
    if width < .03 or height < .03:
        raise ValueError(tr("The marked court is too small."))
    points = list(zip(xs, ys))
    mask = bytearray()
    for row in range(MASK_H):
        y = top + (row + .5) / MASK_H * height
        cuts = sorted(x1 + (y - y1) / (y2 - y1) * (x2 - x1)
                      for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
                      if (y1 <= y) != (y2 <= y))
        for column in range(MASK_W):
            x = left + (column + .5) / MASK_W * width
            mask.append(255 if sum(cut <= x for cut in cuts) % 2 else 0)
    share = mask.count(255) / len(mask)
    if share < .05:
        raise ValueError(tr("The marked court is too small."))
    return (left, top, width, height), bytes(mask), share


def court_volume(corners, heights, aspect):
    """Outline of the space above a court, where the players are, as a polygon inside the picture.

    corners: far left, far right, near right and near left corner on the floor, as fractions of the picture.
    heights: how high the space is at the far and at the near end, in lengths of that end. aspect: width / height."""
    points = list(corners)
    for end, height in enumerate(heights):
        (x1, y1), (x2, y2) = pair = corners[2*end:2*end + 2]
        up = height * math.hypot((x2 - x1) * aspect, y2 - y1)
        points += [(x, y - up) for x, y in pair]
    points = sorted(set((float(x), float(y)) for x, y in points))
    outline = []
    for way in (points, points[::-1]):  # Convex hull: the lower and the upper chain.
        chain = []
        for p in way:
            while len(chain) > 1 and ((chain[-1][0] - chain[-2][0]) * (p[1] - chain[-2][1]) -
                                      (chain[-1][1] - chain[-2][1]) * (p[0] - chain[-2][0])) <= 0:
                chain.pop()
            chain.append(p)
        outline += chain[:-1]
    for axis, edge, sign in ((0, 0, 1), (0, 1, -1), (1, 0, 1), (1, 1, -1)):  # Cut off what is outside the picture.
        inside, cut = lambda p: sign * (p[axis] - edge) >= 0, []
        for a, b in zip(outline, outline[1:] + outline[:1]):
            if inside(a):
                cut.append(a)
            if inside(a) != inside(b):
                part = (edge - a[axis]) / (b[axis] - a[axis])
                cut.append(tuple(edge if k == axis else a[k] + part * (b[k] - a[k]) for k in (0, 1)))
        outline = cut
    return outline or list(corners)  # All in one place: court_mask() says that it is too small.


class Pace:
    """Reports the part that is done and the time left, at most four times per second."""

    def __init__(self, report, text, duration, low, high, patience=10):
        self.report, self.text, self.duration, self.low, self.high = report, text, duration, low, high
        self.begin = self.last = time.monotonic()
        self.patience = patience

    def at(self, t):
        now = time.monotonic()
        if now - self.last < .25:
            return
        self.last = now
        share, text = min(1, t / self.duration), self.text
        if self.duration >= 120:
            text += "   " + tr("{0} of {1} min", int(t / 60), math.ceil(self.duration / 60))
            if now - self.begin > self.patience and share > 0:
                left = (now - self.begin) * (1 - share) / share
                text += "   " + (tr("about {0} min left", round(left / 60)) if left > 90 else
                                 tr("about {0} s left", max(1, round(left))))
        self.report(self.low + (self.high - self.low) * share, text)


def analyze(source, stop, report, court=None, info=None, cues=None):
    """Movement at 5 Hz, racket hit times and duration.

    With a marked court, only stronger impacts are kept. The detector checks
    whether their timing agrees with movement inside that court."""
    report(0, tr("Reading video details"))
    info = info or probe(source, stop)
    duration = info["duration"]
    if duration < 1:
        raise ValueError(tr("Select a longer recording."))
    # The GPU decodes; only the 5 frames per second that are measured are copied
    # back, so values are identical to software decoding. Small H.264 is faster on the CPU.
    download = {"yuv420p": "nv12", "yuv420p10le": "p010le"}.get(info["pixels"])
    big = info["size"][0] * info["size"][1] > 2_100_000
    # FFmpeg does not turn rotated recordings upright on the GPU, so the court would be misplaced.
    gpu = sys.platform == "win32" and download and not info["rotated"] and (
        info["codec"] in ("hevc", "av1", "vp9") or info["codec"] == "h264" and big)
    with tempfile.TemporaryDirectory(prefix="rally_", ignore_cleanup_errors=True) as tmp:
        sound, mask, share = Path(tmp) / "sound.raw", Path(tmp) / "mask.yuv", 1
        crop = ""
        if court:
            (x, y, w, h), pixels, share = court_mask(court)
            mask.write_bytes(pixels + b"\x80" * (MASK_W * MASK_H // 2))
            crop = f"crop=iw*{w:.5f}:ih*{h:.5f}:iw*{x:.5f}:ih*{y:.5f},"

        def measure(hardware, text, with_audio=True):
            motion, pace = [], Pace(report, text, duration, 0, 58)

            previous, small, vectors = None, None, {}
            track = bool(court) and cues is not None
            if track:
                cues["flow"] = []

            def video(line):
                nonlocal previous, small, vectors
                if track:
                    if len(line) != MASK_W * MASK_H:
                        raise RuntimeError(tr("No readable video frames."))
                    thumb = b"".join(line[i+2:i+MASK_W:4] for i in range(2*MASK_W, len(line), 4*MASK_W))
                    vectors, values = block_flow(small or thumb, thumb, vectors)
                    cues["flow"].append(values)
                    diff = sum(abs(a-b) for a, b in zip(previous, line)) if previous else 0
                    motion.append(float(format(diff / len(line), ".6g")) / share)
                    previous, small = line, thumb
                    pace.at(len(motion) / FPS)
                    return
                if line.startswith(b"lavfi.signalstats.YDIF="):
                    motion.append(float(line.split(b"=")[1]) / share)
                    pace.at(len(motion) / FPS)

            chain = (f"[0:V:0]fps={FPS}," + (f"hwdownload,format={download}," if hardware else "")
                     + crop + f"scale={MASK_W}:{MASK_H}:flags=fast_bilinear,format=yuv420p")
            if court:
                chain += "[v];[v][1:v]blend=c0_mode=multiply:c1_mode=normal:c2_mode=normal"
            chain += (",extractplanes=y[out]" if track else
                      ",signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-:direct=1[out]")
            # More threads make the graphics decoder no faster, but hold many 4K pictures in memory.
            args = (["-hwaccel", "d3d11va", "-hwaccel_output_format", "d3d11", "-threads", "2"] if hardware else
                    ["-threads", str(min(16, max(1, (os.cpu_count() or 2) - 1)))])
            args += ["-i", str(source)]
            if court:
                args += ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{MASK_W}x{MASK_H}",
                         "-i", str(mask)]
            args += ["-filter_complex", chain, "-map", "[out]", "-f", "rawvideo" if track else "null", "-"]
            if info["audio"] and with_audio:
                # Same pass, so a large recording is read from disk only once.
                args += ["-map", "0:a:0", "-ac", "1", "-af", "aresample=8000,highpass=f=1700",
                         "-f", "s16le", "-y", str(sound)]
            try:
                return motion, run(source, args, stop, video, patience=SILENCE, frame_size=MASK_W*MASK_H if track else 0)
            except RuntimeError:
                if not (court and info["audio"] and with_audio and not hardware):
                    raise
                # Broken audio must not prevent court detection.
                sound.unlink(missing_ok=True)
                return measure(False, text, with_audio=False)

        motion, text = [], tr("Watching the court")
        report(0, text)
        if gpu:
            try:
                motion, errors = measure(True, text)
                # Damaged places give some 40 lines each and are no reason to start again. Another decoder
                # would meet them too. A graphics decoder that fails all the time gives lines all the time.
                if len(errors.splitlines()) > 200 + duration or len(motion) < .95 * FPS * duration - 2:
                    motion = []
            except RuntimeError:
                motion = []  # No usable GPU decoder on this PC.
            if not motion:
                text = tr("Watching the court without the graphics decoder, this takes longer")
                report(0, text)
        if not motion:
            motion, _ = measure(False, text)
        if not motion:
            raise ValueError(tr("No readable video frames."))
        report(59, tr("Listening for racket hits"))
        levels = loudness(sound, stop) if sound.exists() else []
    hits = impacts(levels, bool(court))
    if court and cues is not None:
        # Contrast between each attack and its next 80 ms of decay.
        cues["sharp"] = {}
        for t in hits:
            i = round(t*50)
            tail = levels[i+1:i+5]
            cues["sharp"][round(t*FPS)] = min(3, levels[i] / max(1, sum(tail)/len(tail)))
    return motion, hits, duration


def loudness(path, stop):
    """RMS level of 20 ms blocks of 8 kHz mono sound."""
    levels = []
    with path.open("rb") as file:
        while data := file.read(320):
            if len(levels) % 500 == 0 and stop.is_set():
                raise Cancelled
            samples = array.array("h", data[:len(data) // 2 * 2])
            if samples:
                levels.append(math.sqrt(math.sumprod(samples, samples) / len(samples)))
    return levels


def split(source, stop=None, report=lambda percent, status: None, court=None, fast=True):
    source = Path(source).resolve()
    stop = stop or Event()
    cues = {}
    motion, hits, duration = analyze(source, stop, report, court, cues=cues)
    clips = [[a, b] for a, b, sure in find(motion, hits, duration, court, cues) if sure]
    return export(source, clips, stop, report, fast)


def clip_commands(source, start, end, info, fast):
    """FFmpeg arguments to try in order for one clip."""
    head = ["-ss", f"{start:.3f}", "-i", str(source), "-t", f"{end-start:.3f}",
            "-map", "0:V:0", "-map", "0:a:0?"]
    sound = ["-c:a", "aac", "-b:a", "192k"]
    if fast and info["codec"] in ("h264", "hevc", "av1"):
        # Original stream: same quality, frame rate and HDR. The file holds the frames
        # from the keyframe before the start; an edit list tells players to skip them.
        yield [*head, "-c:v", "copy", *(["-tag:v", "hvc1"] if info["codec"] == "hevc" else []),
               *(["-c:a", "copy"] if info["audio"] == "aac" else sound),
               "-strict", "unofficial", "-n"]
    # vfr with the source time base keeps every frame of mixed 30/60 fps recordings.
    yield [*head, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-fps_mode", "vfr", "-enc_time_base", "demux", *sound,
           "-movflags", "+faststart", "-n"]


def shortage(source, clips, duration, folder):
    """None, or the GB that the clips need in original quality and the GB that are free."""
    # The original stream keeps its size. Each clip also holds up to about 1 s before its start.
    need = Path(source).stat().st_size / duration * sum(end - start + 1 for start, end in clips)
    free = shutil.disk_usage(folder).free
    return (f"{need / 1e9:.1f}", f"{free / 1e9:.1f}") if free < need else None


def export(source, clips, stop, report, fast=True, names=None, target=None, info=None):
    """Save the clips [(start, end)] in a new folder in target, else beside the video.

    names are file names without extension."""
    source = Path(source).resolve()
    if not clips:
        return None, []
    info = info or probe(source, stop)
    names = names or clip_names("Rally", len(clips))
    for n in range(1, 10000):
        folder = Path(target or source.parent) / (source.stem + "_rallies" + (f"_{n}" if n > 1 else ""))
        try:
            folder.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise FileExistsError(tr("Too many existing output folders."))
    for i, (start, end) in enumerate(clips):
        text = tr("Saving rally {0} of {1}", i + 1, len(clips))
        report(60 + 40*i/len(clips), text)

        def progress(line, pace=Pace(report, text, end - start, 60 + 40*i/len(clips), 60 + 40*(i+1)/len(clips))):
            if line.startswith(b"out_time_us=") and line[12:].strip().isdigit():
                pace.at(int(line[12:]) / 1e6)

        target = folder / f"{names[i]}.mp4"
        temp = folder / f"{names[i]}.partial.mp4"
        try:
            commands = list(clip_commands(source, start, end, info, fast))
            for attempt, command in enumerate(commands, 1):
                try:
                    run(source, ["-progress", "pipe:1", *command, str(temp)], stop, progress)
                    break
                except RuntimeError:
                    temp.unlink(missing_ok=True)
                    # Converting does not help against a full disk or a card that was pulled out.
                    if attempt == len(commands) or not source.exists() or shutil.disk_usage(folder).free < 1e8:
                        raise
            temp.rename(target)
        except Cancelled as exc:
            exc.saved = folder, i
            raise
        finally:
            temp.unlink(missing_ok=True)
            if not i and not target.exists():  # Nothing was saved, so leave nothing behind.
                with contextlib.suppress(OSError):
                    folder.rmdir()
    report(100, tr("Complete"))
    return folder, clips
