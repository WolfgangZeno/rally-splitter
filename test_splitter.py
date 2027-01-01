import ast
import re
import tempfile
import unittest
from pathlib import Path
import subprocess
from threading import Event

import language
from detector import detect, find, impacts, refine
from rallies import Rallies, clean_name, clip_names, time_text
from review import score_total
from pipeline import analyze, binary, court_mask, court_volume, export, probe, split, Cancelled

language.use("en")


class Tests(unittest.TestCase):
    def test_score(self):
        self.assertIsNone(score_total(" "))
        self.assertEqual(score_total("21-18"), 39)
        self.assertEqual(score_total("21-18, 19:21, 21-16"), 116)
        with self.assertRaises(ValueError):
            score_total("21-")

    def test_names(self):
        self.assertEqual(clip_names("Final", 2), ["Final_001", "Final_002"])
        self.assertEqual(clip_names("a", 3, [None, "a_001", "Best"]), ["a_001", "a_001 (2)", "Best"])
        self.assertEqual(clean_name('Set 1: 21/18?'), "Set 1_ 21_18_")
        self.assertEqual([clean_name(t) for t in ("con", "nul.x", "  ", "..", "end. ")],
                         ["_con", "_nul.x", "Rally", "Rally", "end"])

    def test_time_text(self):
        self.assertEqual([time_text(t) for t in (0, 5.04, 59.96, 83.46, 600)],
                         ["0 min 0 s", "0 min 5 s", "1 min 0 s", "1 min 23 s", "10 min 0 s"])

    def test_select_and_undo(self):
        r = Rallies([[0, 4], [6, 10], [12, 20]], 30, "Set1")
        first = [dict(row) for row in r.rows]
        r.keep(False, 1)
        self.assertEqual(r.names(), ["Set1_001", None, "Set1_002"])
        r.rename(2, "Match point")
        self.assertEqual(r.result(), [(0, 4, "Set1_001"), (12, 20, "Match point")])
        r.index = 2
        self.assertFalse(r.edit("start", 9))
        self.assertTrue(r.edit("split", 15))
        self.assertTrue(r.edit("end", 18))
        self.assertTrue(r.edit("add", 22))
        self.assertEqual([(x["start"], x["end"]) for x in r.rows], [(0, 4), (6, 10), (12, 15), (15, 18), (22, 27)])
        r.index = 0
        self.assertTrue(r.edit("merge", 0))
        self.assertTrue(r.edit("remove", 0))
        last = [dict(row) for row in r.rows]
        steps = 0
        while r.undo():
            steps += 1
        self.assertEqual((steps, r.rows), (7, first))
        while r.redo():
            pass
        self.assertEqual(r.rows, last)
        while r.rows:
            r.edit("remove", 0)
        self.assertEqual(r.result(), [])
        self.assertTrue(r.edit("add", 3) and r.undo())

    def test_places(self):
        import tkinter as tk
        from unittest import mock
        import settings
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("no screen")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(settings, "SETTINGS", Path(folder) / "a" / "s.json"):
            def opened(change=None):
                root = tk.Tk()
                settings.keep_place(root, "window")
                root.update()
                place = root.geometry()
                if change:
                    root.geometry(change)
                    root.update()
                root.destroy()
                return place
            opened("500x400+120+90")
            self.assertEqual([opened(), opened()], ["500x400+120+90"] * 2)
            settings.save_settings(window={"place": "500x400+90000+90"}, video="x")
            self.assertNotIn("+90000", opened())  # That screen is gone.
            settings.save_settings(window=5)
            opened()
            self.assertEqual(settings.load_settings()["video"], "x")
            settings.SETTINGS.write_text("{", "utf8")
            opened()

    def test_update(self):
        """Only a newer release with a matching checksum is accepted."""
        import hashlib
        import io
        import json
        from unittest import mock
        import updates
        setup = b"new version" * 50000
        def release(tag, digest="sha256:" + hashlib.sha256(setup).hexdigest(), host=updates.PAGE):
            return json.dumps({"tag_name": tag, "assets": [{"name": updates.SETUP, "digest": digest,
                "size": len(setup), "browser_download_url": host + "/download/x/" + updates.SETUP}]}).encode()
        def answer(api, file=setup):
            return mock.patch("updates.fetch", lambda url, timeout=0: io.BytesIO(api if url == updates.API else file))
        with mock.patch("updates.VERSION", "1.9.0"):
            for tag in ("v1.9.0", "v1.8.7"):
                with answer(release(tag)):
                    self.assertIsNone(updates.newer())
            with answer(release("v1.10.0")):
                found = updates.newer()
                self.assertEqual(found["version"], "1.10.0")
                self.assertEqual(updates.download(found).read_bytes(), setup)
            with answer(release("v1.10.0"), b"changed"), self.assertRaises(ValueError):
                updates.download(updates.newer())
            for bad in (release("v2.0.0", ""), release("v2.0.0", host="https://example.org")):
                with answer(bad), self.assertRaises(ValueError):
                    updates.newer()

    def test_trim_walks(self):
        hits = list(range(3, 11)) + list(range(16, 24))
        self.assertEqual(refine([[0, 30]], hits), [[2.45, 10.95], [15.45, 23.95]])

    def test_serves(self):
        """Marked court: walking between points is not a rally."""
        motion = []
        for _ in range(8):  # Stand still, play, walk.
            motion += [.4] * 15 + [9, 11, 8, 10, 12, 9, 7, 10, 11, 9] * 4 + [4, 5, 4, 3, 5] * 8
        clips = [c for c in find(motion, [], len(motion) / 5, True) if c[2]]
        self.assertEqual(len(clips), 8)
        for k, (start, end, _) in enumerate(clips):
            # At the very start of a video there is nothing to compare with, so it may begin early.
            self.assertTrue((19 * k - 1.5 if k else 0) <= start <= 19 * k + 3, (k, start))
            self.assertTrue(11 <= end - 19 * k <= 15, (k, end))
        self.assertEqual(find([], [], 0, True), [])
        for a, b in zip(clips, clips[1:]):
            self.assertLessEqual(a[1], b[0])

    def test_failed_serve(self):
        """A failed serve is a clip of its own, and a short lull does not divide a rally."""
        play, still = [9, 11, 8, 10, 12, 9, 7, 10, 11, 9], [.4] * 15
        motion = []
        for _ in range(8):  # Serve into the net, fetch the shuttle, serve again, play, walk.
            motion += still + [9, 10, 8] * 3 + [4, 3, 4, 3, 4] * 2 + still + play * 4 + [4, 5, 4, 3, 5] * 6
        period = (len(still) * 2 + 9 + 10 + 40 + 30) / 5
        clips = [c for c in find(motion, [], len(motion) / 5, True) if c[2]]
        for k in range(1, 8):
            fault, rally = period * k + 3.5, period * k + 15
            inside = lambda t: [i for i, c in enumerate(clips) if c[0] <= t <= c[1]]
            self.assertTrue(inside(fault) and inside(rally), k)
            self.assertNotEqual(inside(fault), inside(rally), k)
        motion = (still + play * 3 + [3] * 7 + play * 3 + [4, 5, 4, 3, 5] * 8) * 6
        # The last one ends with the video, where the movement after it is unknown.
        self.assertEqual(sum(c[2] and c[0] < 120 for c in find(motion, [], len(motion) / 5, True)), 5)

    def test_translations(self):
        """Every visible text has a Chinese version with the same placeholders."""
        holes = lambda text: sorted(re.findall(r"{\d}", text))
        for english, chinese in language.CHINESE.items():
            self.assertEqual(holes(english), holes(chinese), english)
        for name in ("app", "court", "review", "rallies", "pipeline", "updates", "player", "mpv_player", "feedback"):
            tree = ast.parse((Path(__file__).parent / f"{name}.py").read_text("utf8"))
            for call in ast.walk(tree):
                if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "tr" and call.args:
                    choice = [call.args[0]]
                    while choice:
                        node = choice.pop()
                        if isinstance(node, ast.IfExp):
                            choice += [node.body, node.orelse]
                        elif isinstance(node, ast.Constant):
                            self.assertIn(node.value, language.CHINESE, name)
        try:
            language.use("zh")
            self.assertEqual((time_text(83), time_text(4, short=True)), ("1 分 23 秒", "4 秒"))
        finally:
            language.use("en")

    def test_manual(self):
        """Serve and end are set while the video runs. A serve at a free place begins a new rally."""
        r = Rallies([], 100, "A", manual=True)
        self.assertFalse(r.can("end", 10) or r.can("start", 99.95))
        spans = lambda: [(row["start"], row["end"]) for row in r.rows]
        for action, t in (("start", 10), ("end", 22), ("start", 30), ("end", 33), ("start", 50)):
            r.follow(t)
            self.assertTrue(r.edit(action, t), t)
        self.assertEqual(spans(), [(10, 22), (30, 33), (50, 55)])
        self.assertEqual([r.open(row) for row in r.rows], [False, False, True])
        r.follow(51)
        r.edit("start", 51)  # Inside a rally, or shortly before one: a better start.
        r.follow(27)
        r.edit("start", 27)
        self.assertEqual((spans(), r.index), ([(10, 22), (27, 33), (51, 56)], 1))
        r.edit("start", 40)  # Forgotten before, in the middle.
        self.assertEqual((spans()[2], r.index), ((40, 45), 2))
        r.undo()
        self.assertEqual(len(r.rows), 3)
        again = Rallies(r.rows, 100, "A", manual=True)
        self.assertEqual((again.rows, again.names()), (r.rows, ["A_001", "A_002", "A_003"]))
        self.assertFalse(Rallies([[10, 15]], 100).can("start", 40))  # Only in manual mode.

    def test_one_key(self):
        """One key sets the serve and the end."""
        r = Rallies([], 100, "A", manual=True)

        def press(r, t):
            r.follow(t)
            r.index, action = r.one_key(t)
            return r.edit(action, t) and action
        self.assertEqual([press(r, t) for t in (10, 22, 23, 40, 50)], ["start", "end", "start", "end", "start"])
        self.assertEqual([(row["start"], row["end"]) for row in r.rows], [(10, 22), (23, 40), (50, 55)])
        self.assertEqual((press(r, 52), press(r, 21), press(r, 11)), ("end", "end", "start"))
        self.assertEqual([(row["start"], row["end"]) for row in r.rows], [(11, 21), (23, 40), (50, 52)])
        r = Rallies([[10, 20], [40, 60]], 100)
        self.assertEqual([press(r, t) for t in (22, 38, 57, 65, 5)], ["end", "start", "end", "end", "start"])
        self.assertEqual([(row["start"], row["end"]) for row in r.rows], [(5, 22), (38, 65)])
        self.assertIsNone(Rallies([], 100).one_key(5))
        r = Rallies([[10, 40], [60, 80]], 100)  # The two halves of a split touch.
        r.edit("split", 25)
        self.assertEqual((r.one_key(28), press(r, 28), r.index), ((1, "start"), "start", 1))

    def test_lost_answer(self):
        """A report whose answer got lost can still be deleted, and sending it again is no error."""
        import settings, tkinter as tk
        import urllib.error
        from unittest import mock
        import feedback
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(settings, "SETTINGS", Path(tmp) / "s.json"):
            root = tk.Tk()
            root.withdraw()
            try:
                data = feedback.report([1], [], 9, None, [], [])
                errors = [OSError(), urllib.error.HTTPError("", 409, "", None, None)]
                with mock.patch.object(feedback, "request", side_effect=errors), mock.patch.object(
                        feedback.messagebox, "showinfo") as thanks:
                    win = feedback.ask(root, data)
                    send = next(w for page in win.winfo_children() for foot in page.winfo_children()
                                for w in foot.winfo_children() if w["text"] == "Send")
                    for shown in (0, 1):
                        send.invoke()
                        for _ in range(30):
                            root.after(20)
                            root.update()
                        self.assertEqual((feedback.sent(), thanks.call_count), ([data["id"]], shown))
            finally:
                root.destroy()

    def test_cancelled_export(self):
        """Saved clips stay and are counted, an empty folder does not."""
        from unittest import mock
        import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            source, calls = Path(tmp) / "a.mp4", []
            source.write_bytes(b"x")

            def work(source, args, stop, consume):
                calls.append(1)
                if len(calls) > limit:
                    raise Cancelled
                Path(args[-1]).write_bytes(b"clip")
            for limit, saved in ((0, 0), (1, 1)):
                calls.clear()
                with mock.patch("pipeline.run", work), self.assertRaises(Cancelled) as caught:
                    pipeline.export(source, [(0, 1), (2, 3)], Event(), lambda *a: None, info={"audio": None, "codec": "h264"})
                folder, count = caught.exception.saved
                self.assertEqual((count, folder.exists()), (saved, bool(saved)))
            self.assertEqual([p.name for p in folder.iterdir()], ["Rally_001.mp4"])

    def test_point(self):
        """The clip ends soon after the last shot, not after fetching the shuttle."""
        play, fetch = [9, 11, 8, 10, 12, 9, 7, 10, 11, 9], [5, 6, 5, 6, 6]
        motion = ([.4] * 20 + play * 4 + fetch * 5) * 8
        clips = [c for c in find(motion, [], len(motion) / 5, True) if c[2]]
        for k in range(1, 7):
            end = 17 * k + 12
            self.assertTrue(any(end <= b <= end + 3 for a, b, _ in clips), (end, clips))
        # A video that stops in the middle of a rally keeps it to the last picture.
        half = motion[:17 * 5 * 5 + 20 + 30]
        self.assertEqual(find(half, [], len(half) / 5, True)[-1][1], len(half) / 5)

    def test_opening(self):
        """Walking onto the court is not selected, the first rally after it is."""
        game = ([.4] * 15 + [9, 11, 8, 10, 12, 9, 7, 10, 11, 9] * 4 + [4, 5, 4, 3, 5] * 8) * 6
        motion = [9, 12, 8, 11] * 5 + [.4] * 20 + game
        clips = find(motion, [], len(motion) / 5, True)
        self.assertEqual((clips[0][0], clips[0][2]), (0, False))
        self.assertTrue(clips[1][2] and clips[1][0] < 13 < clips[1][1], clips[1])

    def test_refused_folder(self):
        """Windows refuses writing, for example on a locked card: one attempt and no endless loop."""
        from unittest import mock
        import pipeline
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(pipeline.writable(folder))
            self.assertEqual(list(Path(folder).iterdir()), [])
            with mock.patch("pipeline.os.open", side_effect=PermissionError) as attempt:
                self.assertFalse(pipeline.writable(folder))
            self.assertEqual(attempt.call_count, 1)
            self.assertFalse(pipeline.writable(Path(folder) / "missing"))

    def test_silent_ffmpeg(self):
        """Cancel works and a stuck disk is noticed although FFmpeg prints nothing."""
        import time
        from threading import Timer
        import pipeline
        endless = ["-re", "-f", "lavfi", "-i", "color=s=16x16", "-f", "null", "-"]
        stop, begin = Event(), time.monotonic()
        Timer(.5, stop.set).start()
        with self.assertRaises(Cancelled):
            pipeline.run(Path("x"), endless, stop, lambda line: None, patience=60)
        with self.assertRaisesRegex(RuntimeError, "two minutes"):
            pipeline.run(Path("x"), endless, Event(), lambda line: None, patience=.5)
        self.assertLess(time.monotonic() - begin, 10)

    def test_full_disk(self):
        from unittest import mock
        import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "a.mp4"
            source.write_bytes(bytes(10_000))
            with mock.patch("pipeline.shutil.disk_usage", return_value=mock.Mock(free=2900)):
                self.assertEqual(pipeline.shortage(source, [(1, 3)], 10, tmp), ("0.0", "0.0"))
                self.assertIsNone(pipeline.shortage(source, [(1, 2)], 10, tmp))

    def test_feedback(self):
        """The report holds the corrections, but no name, and its contents are fixed."""
        import feedback
        found = [(0, 4, False), (6, 10, True), (11, 15, True), (20, 30, True), (40, 50, True), (60, 66, True)]
        r = Rallies([list(c) for c in found], 90, "SECRET")
        self.assertFalse(any(feedback.changes(found, r.rows).values()))
        r.rename(1, "SECRET name")
        self.assertFalse(any(feedback.changes(found, r.rows).values()))
        r.index = 1
        r.edit("merge", 0)
        r.index = 2
        r.edit("split", 25)
        r.index = 4
        r.edit("end", 52)
        r.index = 5
        r.edit("remove", 0)
        r.edit("add", 70)
        r.keep(True, 0)
        self.assertEqual(feedback.changes(found, r.rows),
                         {"merged": 1, "split": 1, "added": 1, "removed": 1, "moved": 1, "selected": 1})
        data = feedback.report([1.234] * 9, [2], 90, [(0, 0)], found, r.rows)
        self.assertEqual(set(data), {"format", "id", "consent", "app", "platform", "duration", "court", "motion",
                                     "hits", "detected", "final", "changes", "complete"})
        self.assertNotIn(b"SECRET", feedback.packed(data))
        self.assertEqual(data["hits"], [])
        self.assertEqual(feedback.report([1], [2], 90, None, found, r.rows)["hits"], [2])
        hand = feedback.report([1.234] * 9, [2], 90, [(0, 0)], found, r.rows, manual=True)
        self.assertEqual((set(hand), hand["platform"]), (set(data), "windows manual"))
        self.assertEqual(data["final"][-1], {"start": 70, "end": 75, "selected": True, "start_set": True, "end_set": False})

    def test_follow(self):
        """The rally on the screen is the one that is changed."""
        r = Rallies([[0, 4], [4, 10], [12, 20]], 30, "A")
        steps = [(3, 0), (4, 0), (4.1, 1), (9, 1), (11, 1), (12.5, 2), (25, 2), (11, 2), (1, 0)]
        self.assertEqual([(t, r.follow(t) or r.index, r.index)[::2] for t, _ in steps], steps)
        r.follow(13)
        self.assertTrue(r.edit("end", 18))
        self.assertEqual((r.rows[2]["end"], r.rows[0]["end"]), (18, 4))
        able = lambda t: [a for a in ("start", "end", "split", "add", "merge") if r.can(a, t)]
        self.assertEqual((able(15), able(11), able(19)), (["start", "end", "split"], ["start", "add"], ["end", "add"]))
        r.follow(5)  # From the rally before into the pause: the serve is that of the next one.
        self.assertFalse(r.follow(11))
        self.assertTrue(r.edit("start", 11))
        self.assertEqual((r.index, r.rows[1]["end"], r.rows[2]["start"], r.can("start", 25)), (2, 10, 11, False))
        r.rows.clear()
        self.assertFalse(r.follow(3))

    def test_unsure(self):
        rows = Rallies([[0, 4, False], [5, 9, True]], 20, "A")
        self.assertEqual((rows.index, rows.names()), (1, [None, "A_001"]))
        rows.keep(True, 0)
        self.assertEqual(rows.names(), ["A_001", "A_002"])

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
            folder, clips = export(src, clips, Event(), lambda *a: None, names=["Set 1.5", "Größe 羽"])
            other = Path(tmp) / "My clips"
            other.mkdir()
            for name in "court test_rallies", "court test_rallies_2":
                self.assertEqual(export(src, clips[:1], Event(), lambda *a: None, target=other)[0], other / name)
            self.assertEqual({f.name for f in folder.iterdir()}, {"Set 1.5.mp4", "Größe 羽.mp4"})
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

    def test_court_volume(self):
        """The box reaches above the floor at both ends and ends with the picture."""
        floor = [(.4, .6), (.6, .6), (.9, .9), (.1, .9)]
        self.assertEqual(sorted(court_volume(floor, (0, 0), 2)), sorted(floor))
        box = {(round(x, 3), round(y, 3)) for x, y in court_volume(floor, (.5, .25), 2)}
        self.assertEqual(box, {(.4, .4), (.6, .4), (.9, .5), (.9, .9), (.1, .9), (.1, .5)})
        high = court_volume(floor, (4, 4), 2)
        self.assertEqual({y for x, y in high if y < .5}, {0})
        self.assertAlmostEqual(court_mask(high)[2], 1, places=2)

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

    def test_flow_reversal(self):
        from detector import block_flow
        import random
        rng = random.Random(7)
        frame = bytes(rng.randrange(256) for _ in range(64*36))
        shifted = bytes(1) + frame[:-1]
        vectors, (speed, _, _) = block_flow(frame, shifted, {})
        self.assertGreater(speed, 0)
        _, (speed, acceleration, turns) = block_flow(shifted, frame, vectors)
        self.assertGreater(turns, 0)
        self.assertGreater(acceleration, speed)

    def test_serve_adjustment(self):
        from detector import align_serves
        level = [0]*20 + [1]*40 + [0]*40
        cues = {"flow": [(3*v, 4*v, 0) for v in level]}
        clips = [[1., 10., True], [11., 18., False]]
        align_serves(clips, level, [], cues)
        self.assertEqual(clips, [[1.4, 10., True], [11., 18., False]])

    def test_short_rally_in_gap(self):
        from detector import recover_short
        weak = [-1]*20 + [.2]*7 + [-1]*15
        level = [-.1]*20 + [.35]*7 + [.1]*15
        expected = [[4, 5.4, True]]
        self.assertEqual(recover_short([], level, weak, []), expected)
        walking = level[:27] + [.5]*15
        self.assertFalse(recover_short([], walking, weak, [4.1]))
        self.assertEqual(recover_short([], walking, weak, [4.1, 5.2]), expected)
        self.assertFalse(recover_short([], [.3]*42, weak, [4.1, 5.2]))
        self.assertFalse(recover_short([], [0]*42, weak, [4.1, 5.2]))
        existing = [[3, 10, True]]
        self.assertEqual(recover_short(existing, level, weak, [4.1, 5.2]), existing)

    def test_marked_court_sound(self):
        from detector import acoustic_support
        levels = [0] * 500
        for i in range(1, 10):
            levels[50*i] = i * 100
        self.assertEqual(impacts(levels, True), [5, 6, 7, 8, 9])
        active = [0]*15 + [1]*20 + [0]*15
        level = active * 10
        hits = list(range(5, 100, 10))
        self.assertIsNone(acoustic_support(level, []))
        self.assertIsNone(acoustic_support(level, hits[:5]))
        self.assertIsNone(acoustic_support(level, list(range(1, 100, 10))))
        self.assertIsNone(acoustic_support([0]*500, hits))
        self.assertGreater(acoustic_support(level, hits)[25], 0)
        self.assertEqual(find(level, [], 100, True), find(level, [1, 2], 100, True))

    def test_sound(self):
        """Hits are heard and clips keep their sound in both export modes."""
        with tempfile.TemporaryDirectory() as tmp:
            source = self.make(tmp, "hits.mp4", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=8",
                "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t,1),.02)*gt(t,.5),.5*sin(2*PI*3000*t),0)':d=8", "-c:a", "aac")
            motion, hits, duration = analyze(source, Event(), lambda *a: None)
            self.assertEqual([round(t) for t in hits], [1, 2, 3, 4, 5, 6, 7])
            cues = {}
            motion, strong, _ = analyze(source, Event(), lambda *a: None, [(0,0),(1,0),(1,1),(0,1)], cues=cues)
            self.assertEqual(len(motion), len(cues["flow"]))
            self.assertTrue(cues["sharp"])
            self.assertGreaterEqual(len(strong), 4)
            self.assertTrue(set(strong) <= set(hits))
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
