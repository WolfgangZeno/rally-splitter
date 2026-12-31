import tempfile
import unittest
from pathlib import Path
import subprocess
from threading import Event

from detector import detect, impacts, refine
from review import score_total
from pipeline import analyze, binary, court_mask, probe, split, Cancelled


class Tests(unittest.TestCase):
    def test_score(self):
        self.assertIsNone(score_total(" "))
        self.assertEqual(score_total("21-18"), 39)
        self.assertEqual(score_total("21-18, 19:21, 21-16"), 116)
        with self.assertRaises(ValueError):
            score_total("21-")

    def test_trim_walks(self):
        hits = list(range(3, 11)) + list(range(16, 24))
        self.assertEqual(refine([[0, 30]], hits), [[2.45, 10.95], [15.45, 23.95]])

    def test_sparse_hits(self):
        self.assertEqual(refine([[0, 30]], [1, 3, 5, 15, 17, 19]), [[0, 30]])

    def test_mixed_breaks(self):
        motion = [5]*20 + [0]*8 + [5]*20 + [0]*55 + [5]*20
        clips = detect(motion, [], len(motion)/5)
        self.assertEqual(len(clips), 3)
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(clips, clips[1:])))

    def test_same_length_lulls(self):
        still = [5]*20 + [0]*8 + [5]*20
        moving = [5]*20 + [3]*8 + [5]*20
        self.assertEqual(len(detect(still, [], 9.6)), 2)
        self.assertEqual(len(detect(moving, [], 9.6)), 1)
        self.assertEqual(len(detect(still, [3.8, 5.6], 9.6)), 1)

    def test_quiet(self):
        self.assertFalse(detect([0]*100, [1, 2, 3], 20))

    def test_impact(self):
        self.assertEqual(impacts([10]*20 + [500] + [10]*20), [.4])

    def test_stop(self):
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            split("unused.mp4", stop=event)

    def test_silent_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "court test.mp4"
            subprocess.run([binary(), "-v", "error", "-f", "lavfi", "-i",
                "testsrc2=s=320x180:d=14,drawbox=color=black:t=fill:enable='between(t,4,10)'",
                "-c:v", "libx264", str(src)], check=True)
            folder, clips = split(src)
            self.assertEqual(len(clips), 2)
            self.assertEqual(len(list(folder.glob("*.mp4"))), 2)
            self.assertTrue((folder / "rallies.csv").is_file())
            self.assertTrue(src.exists())

    def make(self, folder, name, *args):
        target = Path(folder) / name
        subprocess.run([binary(), "-v", "error", *args, str(target)], check=True)
        return target

    def stamps(self, path):
        """Decoded frame times in seconds, as a player shows them."""
        text = subprocess.run([binary(), "-v", "error", "-i", str(path), "-map", "0:v:0",
            "-fps_mode", "passthrough", "-enc_time_base", "1/90000", "-f", "framecrc", "-"],
            capture_output=True, text=True, check=True).stdout
        base = next(l for l in text.splitlines() if l.startswith("#tb")).split(":")[1]
        num, den = map(int, base.split("/"))
        return [int(l.split(",")[2]) * num / den for l in text.splitlines() if l[:1] == "0"]

    def test_mask(self):
        box, mask, share = court_mask([(.2, .2), (.6, .2), (.6, .7), (.2, .7)])
        self.assertEqual([round(v, 3) for v in box], [.2, .2, .4, .5])
        self.assertEqual(share, 1)
        self.assertAlmostEqual(court_mask([(.5, 0), (1, 1), (0, 1)])[2], .5, places=2)
        with self.assertRaises(ValueError):
            court_mask([(.5, .5)] * 4)

    def test_frame_rate(self):
        """Both export modes keep every frame of 60 fps and of mixed 30/60 fps footage."""
        flash = "drawbox=color=black:t=fill:enable='between(t,4,10)'"
        with tempfile.TemporaryDirectory() as tmp:
            steady = self.make(tmp, "steady.mp4", "-f", "lavfi", "-i",
                f"testsrc2=s=320x180:r=60:d=14,{flash}", "-g", "30")
            mixed = self.make(tmp, "mixed.mp4", "-f", "lavfi", "-i",
                f"testsrc2=s=320x180:r=60:d=14,{flash},select='gte(t,11)+not(mod(n,2))'",
                "-fps_mode", "vfr", "-g", "30")
            for source in (steady, mixed):
                times = self.stamps(source)
                for fast in (True, False):
                    folder, clips = split(source, fast=fast)
                    self.assertEqual(len(clips), 2)
                    for (a, b), clip in zip(clips, sorted(folder.glob("*.mp4"))):
                        wanted = sum(a - .001 <= t < b - .001 for t in times)
                        got = len(self.stamps(clip))
                        self.assertTrue(wanted <= got <= wanted + 3, (source.name, fast, wanted, got))
                        if not fast:
                            self.assertEqual(probe(clip, Event())["codec"], "h264")

    def test_sound(self):
        """Hits are heard and clips keep their sound in both export modes."""
        with tempfile.TemporaryDirectory() as tmp:
            source = self.make(tmp, "hits.mp4", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=8",
                "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t,1),.02)*gt(t,.5),.5*sin(2*PI*3000*t),0)':d=8", "-c:a", "aac")
            motion, hits, duration = analyze(source, Event(), lambda *a: None)
            self.assertEqual([round(t) for t in hits], [1, 2, 3, 4, 5, 6, 7])
            for fast in (True, False):
                folder, clips = split(source, fast=fast)
                for clip in folder.glob("*.mp4"):
                    self.assertEqual(probe(clip, Event())["audio"], "aac")

    def test_rotated_court(self):
        """The court is marked on the upright picture, also when the GPU could decode it."""
        with tempfile.TemporaryDirectory() as tmp:
            flat = self.make(tmp, "flat.mp4", "-f", "lavfi", "-i",
                "testsrc2=s=1280x720:d=2,drawbox=x=640:color=black:t=fill", "-c:v", "libx265",
                "-x265-params", "log-level=error", "-pix_fmt", "yuv420p")
            turned = self.make(tmp, "turned.mp4", "-display_rotation", "180", "-i", str(flat), "-c", "copy")
            left, right = ([(x, 0), (x+.4, 0), (x+.4, 1), (x, 1)] for x in (.05, .55))
            for source, busy, quiet in ((flat, left, right), (turned, right, left)):
                level = lambda court: sum(analyze(source, Event(), lambda *a: None, court)[0])
                self.assertGreater(level(busy), 1)
                self.assertLess(level(quiet), .1)

    def test_long_lead(self):
        """The lead of a clip must not take the end of the rally before it."""
        motion = [5]*40 + [0]*8 + [5]*40
        first, second = detect(motion, [], len(motion)/5, 2.5)
        self.assertGreaterEqual(first[1], 7.8)
        self.assertEqual(first[1], second[0])

    def test_other_court(self):
        """Movement on another court must not hide a break on the marked one."""
        with tempfile.TemporaryDirectory() as tmp:
            source = self.make(tmp, "two.mp4", "-filter_complex",
                "testsrc2=s=160x180:d=14,drawbox=color=black:t=fill:enable='between(t,4,10)'[a];"
                "testsrc2=s=160x180:d=14,drawbox=color=black:t=fill:enable='not(between(t,4,10))'[b];"
                "[a][b]hstack")
            left = [(0, 0), (.5, 0), (.5, 1), (0, 1)]
            self.assertEqual(len(split(source)[1]), 1)
            self.assertEqual(len(split(source, court=left)[1]), 2)


if __name__ == "__main__":
    unittest.main()
