"""Checks the iPhone web app against the Windows version. Needs Node, Playwright and Edge.

python test_web.py [video ...]  - synthetic video by default. Uses Edge, not Safari."""
import functools
import http.server
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import threading
import unittest

from detector import detect, find, impacts, LEAD, COURT_LEAD
from pipeline import analyze, binary, probe, court_volume
from court import START, TALL

HERE = Path(__file__).parent
VIDEOS = []


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".mjs": "text/javascript"}

    def log_message(self, *args):
        pass

    def copyfile(self, source, target):
        try:
            super().copyfile(source, target)
        except ConnectionError:
            pass  # The page was reloaded.


def frames(path, *options):
    """(time in seconds, checksum) of every decoded picture."""
    text = subprocess.run([binary(), "-v", "error", *options, "-i", str(path), "-map", "0:V:0",
        "-fps_mode", "passthrough", "-enc_time_base", "1/90000", "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout
    base = next(line for line in text.splitlines() if line.startswith("#tb")).split(":")[1]
    num, den = map(int, base.split("/"))
    rows = [line.split(",") for line in text.splitlines() if line[:1] == "0"]
    return [(int(row[2]) * num / den, row[-1].strip()) for row in rows]


class Web(unittest.TestCase):
    def test_version(self):
        version = re.search("'rally-\\d+'", (HERE / "web/sw.js").read_text("utf8"))[0]
        self.assertIn(f"VERSION = {version}", (HERE / "web/app.js").read_text("utf8"))

    def test_same_box(self):
        rng = random.Random(5)
        number = lambda: round(rng.uniform(0, 1), 3)
        cases = [[[[number(), number()] for _ in range(4)], [number(), number()], rng.choice([16 / 9, 9 / 16])] for _ in range(300)]
        cases.append([[[.3, .5], [.3, .5], [.3, .5], [.3, .5]], [.3, .3], 1.5])
        script = ("import {courtVolume} from './web/detector.js';let s='';for await(const c of process.stdin)s+=c;"
                  "console.log(JSON.stringify(JSON.parse(s).map(c=>courtVolume(...c))))")
        out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(cases),
                             capture_output=True, text=True, cwd=HERE, check=True).stdout
        for case, got in zip(cases, json.loads(out)):
            want = court_volume(*case)
            self.assertEqual(len(got), len(want), case)
            for a, b in zip(got, want):
                self.assertLess(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1e-9)
                self.assertTrue(all(0 <= v <= 1 for v in b))

    def test_same_detector(self):
        rng, cases = random.Random(3), []
        for n in (0, 3, 40, 300, 900, 1500):
            for _ in range(8):
                motion, level = [], 1
                for _ in range(n):
                    level = rng.choice([.2, 2, 5]) if rng.random() < .06 else level
                    motion.append(round(level * rng.uniform(.6, 1.4), 5))
                hits = sorted({round(rng.uniform(0, n / 5 + .1), 2) for _ in range(n // 5)})
                sound = [rng.uniform(5, 40) * (30 if rng.random() < .04 else 1) for _ in range(n)]
                cases.append([motion, hits, n / 5, sound, rng.choice([LEAD, COURT_LEAD])])
        script = ("import {detect,find,impacts} from './web/detector.js';let s='';"
                  "for await(const c of process.stdin)s+=c;"
                  "console.log(JSON.stringify(JSON.parse(s).map(([m,h,d,l,p])=>[detect(m,h,d,p),impacts(l),find(m,h,d,p>1)])))")
        out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(cases),
                             capture_output=True, text=True, cwd=HERE, check=True).stdout
        for (motion, hits, duration, sound, lead), (clips, events, found) in zip(cases, json.loads(out)):
            self.assertEqual(events, impacts(sound))
            both = find(motion, hits, duration, lead > 1)
            self.assertEqual([c[2] for c in found], [c[2] for c in both])
            for got, want in zip(found, both):
                self.assertAlmostEqual(got[0], want[0], places=9)
                self.assertAlmostEqual(got[1], want[1], places=9)
            wanted = detect(motion, hits, duration, lead)
            self.assertEqual(len(clips), len(wanted))
            for got, want in zip(clips, wanted):
                self.assertAlmostEqual(got[0], want[0], places=9)
                self.assertAlmostEqual(got[1], want[1], places=9)

    def test_in_browser(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            videos = VIDEOS
            if not videos:
                video = Path(tmp) / "court.mp4"
                # Below: my court with a break from 4 to 10 s and audible hits. Above: another
                # court that is busy in exactly this break.
                subprocess.run([binary(), "-v", "error", "-filter_complex",
                    "testsrc2=s=640x270:r=60:d=14,drawbox=color=black:t=fill:enable='between(t,4,10)'[a];"
                    "testsrc2=s=640x90:r=60:d=14,drawbox=color=black:t=fill:enable='not(between(t,4,10))'[b];"
                    "[b][a]vstack;aevalsrc='if(lt(mod(t,1),.02)*gt(t,.5)*not(between(t,4,10)),"
                    ".5*sin(2*PI*3000*t),0)':d=14", "-g", "60", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(video)], check=True)
                videos = [video]
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                functools.partial(Quiet, directory=str(HERE / "web")))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with sync_playwright() as play:
                browser = play.chromium.launch(channel="msedge")
                page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
                problems = []
                page.on("pageerror", lambda e: problems.append(str(e)))
                page.on("console", lambda m: m.type == "error" and problems.append(m.text))
                page.goto(f"http://127.0.0.1:{server.server_port}/?nocache")
                for video in videos:
                    for court in (False, True):
                        with self.subTest(video=Path(video).name, court=court):
                            self.drive(page, Path(video), court, Path(tmp))
                self.assertEqual(problems, [])
                browser.close()
            server.shutdown()

    def resume(self, page, video):
        """Work that continues after an interruption gives the same values."""
        page.evaluate("document.body.insertAdjacentHTML('beforeend', '<input type=file id=extra>')")
        page.set_input_files("#extra", str(video))
        whole, parts = page.evaluate("""async () => {
            const worker = new Worker('worker.js', { type: 'module' });
            const ask = (job, args) => new Promise((resolve, reject) => {
                const got = [];
                worker.onmessage = ({ data }) => data.part ? got.push(...data.part) : data.error ? reject(data.error)
                    : resolve(job === 'motion' ? [...got, ...data.result] : data.result);
                worker.postMessage({ id: 1, job, args });
            });
            await ask('open', { file: document.getElementById('extra').files[0] });
            const whole = await ask('motion', { court: null }), parts = [];
            for (const from of [1, 2, 17, whole.length - 1, whole.length])
                parts.push([from, await ask('motion', { court: null, from })]);
            worker.terminate();
            return [whole, parts];
        }""")
        for start, rest in parts:
            self.assertEqual(whole[start:], rest, start)

    def follow(self, page):
        """The list follows the video into the next rally, and a tap on another rally stays there."""
        chosen = lambda: page.evaluate("[...document.querySelectorAll('#list li')].findIndex(r => r.className === 'on')")
        ends = [clip[1] for clip in page.evaluate("signals.rallies")]
        starts = [clip[0] for clip in page.evaluate("signals.rallies")]
        move = lambda t: page.evaluate("t => { const s = document.getElementById('seek'); s.value = t; s.oninput(); }", t)
        page.locator("#list li button").nth(1).click()
        self.assertEqual(chosen(), 1)
        page.locator("#list li button").nth(0).click()
        self.assertEqual(chosen(), 0)
        for t, wanted in ((ends[0], 0), ((ends[0] + starts[1]) / 2, 0), (starts[1] + .5, 1), (starts[1] - .3, 1), (1, 0)):
            move(t)
            self.assertEqual(chosen(), wanted, t)
        move(starts[1] - .6)
        page.click("#play")
        for _ in range(60):  # wait_for_function needs eval, which the page forbids.
            if float(page.input_value("#seek")) > starts[1] + .6:
                break
            page.wait_for_timeout(100)
        self.assertGreater(float(page.input_value("#seek")), starts[1] + .6)
        page.click("#play")
        self.assertEqual(chosen(), 1)

    def share(self, page):
        """Corrections are offered after a change only and hold no name. The result is still there after a reload."""
        self.assertFalse(page.is_visible("#share"))
        page.locator("#list li input").first.click()
        page.click("#save")
        page.wait_for_selector("#share:not([hidden])", timeout=30000)
        page.evaluate("Object.defineProperty(navigator, 'canShare', { value: () => false })")
        with page.expect_download() as event:
            page.click("#share-go")
        text = Path(event.value.path()).read_text("utf8")
        data = json.loads(text)
        self.assertNotIn("court", text.replace('"court":', ""))  # The name of the video.
        self.assertEqual(data["motion"], [round(v, 2) for v in data["motion"]])
        self.assertEqual(len(data["final"]), len(data["detected"]))
        self.assertNotEqual(data["final"][0]["selected"], data["detected"][0][2])
        self.assertFalse(page.is_visible("#share"))

    def manual(self, page):
        """Rallies marked by hand: no search, nothing to share, and the list survives a look at the court."""
        rows = lambda: page.locator("#list li button span:last-child").all_inner_texts()
        move = lambda t: page.evaluate("t => { const s = document.getElementById('seek'); s.value = t; s.oninput(); }", t)
        tap = lambda action: page.click(f"[data-edit={action}]")
        asked = []
        answer = lambda d: (asked.append(d.message), d.accept())
        page.on("dialog", answer)
        page.click("#again")
        page.click("#manual")  # Asks before it drops the result of the search.
        self.assertEqual((rows(), len(asked)), ([], 1))
        for action, t in (("start", 1), ("end", 3), ("start", 9)):
            move(t)
            tap(action)
        self.assertEqual(rows(), ["0:01.0 to 0:03.0", "0:09.0, end not set"])
        page.click("#save")
        page.wait_for_selector("#single:not([hidden])", timeout=30000)
        self.assertIn("without an end: 1", asked[1])
        move(11)
        tap("end")
        move(8.5)
        tap("start")
        self.assertEqual(rows(), ["0:01.0 to 0:03.0", "0:08.5 to 0:11.0"])
        page.click("#again")
        page.click("#manual")
        self.assertEqual(len(rows()), 2)
        page.click("#save")
        page.wait_for_selector("#single:not([hidden])", timeout=30000)
        self.assertEqual(len(page.locator("#files a").all()), 2)
        self.assertFalse(page.is_visible("#share"))
        page.click("#again")
        page.click("#find")
        page.wait_for_selector("#result:not([hidden])", timeout=60000)
        self.assertEqual((len(asked), "by hand: 2" in asked[2]), (3, True))
        page.remove_listener("dialog", answer)
        # From the rally before into the pause: the serve is that of the next one.
        end, start = page.evaluate("[signals.rallies[0][1], signals.rallies[1][0]]")
        move(end - 1)
        move((end + start) / 2)
        tap("start")
        self.assertFalse(page.is_visible("#message"))
        self.assertEqual(page.evaluate("[...document.querySelectorAll('#list li')].findIndex(r => r.className === 'on')"), 1)

    def drive(self, page, video, court, tmp):
        page.evaluate("localStorage.removeItem('last')")
        page.reload()
        page.set_input_files("#file", str(video))
        page.wait_for_selector("#court:not([hidden]), #message:not([hidden])", timeout=20000)
        self.assertTrue(page.is_visible("#court"), page.inner_text("#message"))
        corners = court_volume(START, (TALL, TALL), 640 / 360)
        page.click("text=Only my court" if court else "text=Whole picture")
        page.click("#find")
        page.wait_for_selector("#result:not([hidden]), #court:not([hidden])", timeout=60000)
        self.assertTrue(page.is_visible("#result"), page.inner_text("#message"))
        shown = page.locator("#list li button span:last-child").all_inner_texts()
        seconds = lambda text: int(text.split(":")[0]) * 60 + float(text.split(":")[1])
        got = [[seconds(t) for t in line.split(" to ")] for line in shown]
        cues = {}
        motion, hits, duration = analyze(video, threading.Event(), lambda *a: None, corners if court else None, cues=cues)
        want = [c[:2] for c in find(motion, hits, duration, court, cues)]
        print(f"\n{video.name} court={court}\n  web     {got}\n  windows {[[round(v, 1) for v in c] for c in want]}")
        self.assertEqual(len(got), len(want))
        for a, b in zip(got, want):
            self.assertLess(max(abs(a[0] - b[0]), abs(a[1] - b[1])), .45)
        signals = page.evaluate("signals")
        if not VIDEOS:
            other_court = max(signals["motion"][23:47])
            self.assertTrue(other_court == 0 if court else other_court > .3, other_court)
        near = lambda t, others: min((abs(t - u) for u in others), default=9) < .05
        self.assertEqual(bool(signals["hits"]), bool(hits))
        self.assertGreaterEqual(sum(near(t, hits) for t in signals["hits"]), .8 * len(signals["hits"]))
        self.assertGreaterEqual(sum(near(t, signals["hits"]) for t in hits), .8 * len(hits))
        page.click("#save")
        page.wait_for_selector("#single:not([hidden]), #message:not([hidden])", timeout=30000)
        self.assertTrue(page.is_visible("#single"), page.inner_text("#message"))
        page.evaluate("document.getElementById('single').open = true")
        original = frames(video)
        links = page.locator("#files a").all()
        sure = [clip[:2] for clip in signals["rallies"] if clip[2]]
        self.assertEqual(len(links), len(sure))
        for (start, end), link in zip(sure, links):
            with page.expect_download() as event:
                link.click()
            clip = tmp / f"{court}_{event.value.suggested_filename}"
            event.value.save_as(clip)
            pictures = [md5 for _, md5 in frames(clip)]
            # Exactly the pictures of the rally, none missing: right time, quality and frame rate.
            wanted = [md5 for t, md5 in original if start - .001 <= t < end - .001]
            self.assertEqual(pictures[:len(wanted) - 1], wanted[:-1])
            self.assertLess(len(pictures) - len(wanted), 6)
            self.assertEqual(probe(clip, threading.Event())["audio"], probe(video, threading.Event())["audio"])
        if not VIDEOS:
            self.follow(page)
            self.assertTrue(page.is_visible("#single"))
        # Looking at a rally keeps the finished clips, an edit discards them.
        page.locator("#list li button").first.click()
        self.assertEqual(len(page.locator("#files a").all()), len(sure))
        page.locator("#list li input").first.click()
        self.assertFalse(page.is_visible("#single"))
        if not VIDEOS:
            page.locator("#list li input").first.click()
            self.share(page)
            page.reload()
            page.set_input_files("#file", str(video))
            page.wait_for_selector("#result:not([hidden])", timeout=20000)
            self.assertIn("last time", page.inner_text("#message"))
            self.manual(page)
            self.resume(page, video)


if __name__ == "__main__":
    VIDEOS = [Path(a) for a in sys.argv[1:]]
    unittest.main(argv=sys.argv[:1])
