"""Local video processing and export. No GUI dependencies."""
import array
import math
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
from threading import Event

from detector import find, impacts, FPS
from language import tr
from rallies import clip_names

MASK_W, MASK_H = 256, 144


class Cancelled(Exception):
    pass


def binary():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    installed = Path(sys.executable).parent / "ffmpeg"  # Downloaded by the installer.
    return next(root.glob("ffmpeg*.exe"), None) or next(installed.glob("*/bin/ffmpeg.exe"), None) or next(
        root.glob(".vendor/imageio_ffmpeg/binaries/ffmpeg*.exe"), None
    ) or shutil.which("ffmpeg") or "ffmpeg"


def run(source, args, stop, consume=None, probe=False):
    if stop.is_set():
        raise Cancelled
    command = [str(binary()), "-nostdin", "-hide_banner", "-nostats",
               "-loglevel", "info" if probe else "error", *args]
    if not shutil.which(command[0]):
        raise RuntimeError(tr("FFmpeg is missing. Run RallySplitter-Setup.exe again with an internet connection."))
    with tempfile.TemporaryFile() as log:
        with sp.Popen(command, stdout=sp.PIPE, stderr=log,
                      creationflags=getattr(sp, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                if consume:
                    consume(proc.stdout)
                while proc.poll() is None:
                    if stop.wait(.1):
                        raise Cancelled
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        log.seek(0)
        message = log.read().decode("utf8", "replace")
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


def analyze(source, stop, report, court=None):
    """Movement at 5 Hz, racket hit times and duration.

    With a marked court only movement inside it counts. Sound is then ignored,
    because hits on the neighbouring courts cannot be told apart."""
    report(0, tr("Reading video details"))
    info = probe(source, stop)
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

        def measure(hardware):
            motion = []

            def video(stream):
                for line in stream:
                    if stop.is_set():
                        raise Cancelled
                    if line.startswith(b"lavfi.signalstats.YDIF="):
                        motion.append(float(line.split(b"=")[1]) / share)
                        if len(motion) % 10 == 0:
                            report(min(58, 58 * len(motion) / FPS / duration), tr("Watching the court"))

            chain = (f"[0:V:0]fps={FPS}," + (f"hwdownload,format={download}," if hardware else "")
                     + crop + f"scale={MASK_W}:{MASK_H}:flags=fast_bilinear,format=yuv420p")
            if court:
                chain += "[v];[v][1:v]blend=c0_mode=multiply:c1_mode=normal:c2_mode=normal"
            chain += ",signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-:direct=1[out]"
            args = ["-hwaccel", "d3d11va", "-hwaccel_output_format", "d3d11"] if hardware else []
            args += ["-i", str(source)]
            if court:
                args += ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{MASK_W}x{MASK_H}",
                         "-i", str(mask)]
            args += ["-filter_complex", chain, "-map", "[out]", "-f", "null", "-"]
            if info["audio"] and not court:
                # Same pass, so a large recording is read from disk only once.
                args += ["-map", "0:a:0", "-ac", "1", "-af", "aresample=8000,highpass=f=1700",
                         "-f", "s16le", "-y", str(sound)]
            return motion, run(source, args, stop, video)

        motion = []
        if gpu:
            try:
                motion, errors = measure(True)
                if errors.strip() or len(motion) < .95 * FPS * duration - 2:
                    motion = []
            except RuntimeError:
                motion = []  # No usable GPU decoder on this PC.
        if not motion:
            report(0, tr("Watching the court"))
            motion, _ = measure(False)
        if not motion:
            raise ValueError(tr("No readable video frames."))
        report(59, tr("Listening for racket hits"))
        levels = loudness(sound, stop) if sound.exists() else []
    return motion, impacts(levels), duration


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
    motion, hits, duration = analyze(source, stop, report, court)
    clips = [[a, b] for a, b, sure in find(motion, hits, duration, court) if sure]
    return export(source, clips, stop, report, fast)


def clip_commands(source, start, end, info, fast):
    """FFmpeg arguments to try in order for one clip."""
    head = ["-ss", f"{start:.3f}", "-i", str(source), "-t", f"{end-start:.3f}",
            "-map", "0:V:0", "-map", "0:a:0?"]
    tail = ["-movflags", "+faststart", "-n"]
    sound = ["-c:a", "aac", "-b:a", "192k"]
    if fast and info["codec"] in ("h264", "hevc", "av1"):
        # Original stream: same quality, frame rate and HDR. The file holds the frames
        # from the keyframe before the start; an edit list tells players to skip them.
        yield [*head, "-c:v", "copy", *(["-tag:v", "hvc1"] if info["codec"] == "hevc" else []),
               *(["-c:a", "copy"] if info["audio"] == "aac" else sound),
               "-strict", "unofficial", *tail]
    # vfr with the source time base keeps every frame of mixed 30/60 fps recordings.
    yield [*head, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-fps_mode", "vfr", "-enc_time_base", "demux", *sound, *tail]


def export(source, clips, stop, report, fast=True, names=None, target=None):
    """Save the clips [(start, end)] in a new folder in target, else beside the video.

    names are file names without extension."""
    source = Path(source).resolve()
    if not clips:
        return None, []
    info = probe(source, stop)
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
        report(60 + 40*i/len(clips), tr("Saving rally {0} of {1}", i + 1, len(clips)))
        target = folder / f"{names[i]}.mp4"
        temp = folder / f"{names[i]}.partial.mp4"
        try:
            commands = list(clip_commands(source, start, end, info, fast))
            for attempt, command in enumerate(commands, 1):
                try:
                    run(source, [*command, str(temp)], stop)
                    break
                except RuntimeError:
                    temp.unlink(missing_ok=True)
                    if attempt == len(commands):
                        raise
            temp.rename(target)
        finally:
            temp.unlink(missing_ok=True)
    report(100, tr("Complete"))
    return folder, clips
