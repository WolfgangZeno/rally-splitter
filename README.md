# Rally Splitter

Cuts a badminton recording from a fixed camera into one clip per rally. It finds the rallies from
movement on the court and the sound of racket hits. Videos are processed on your own device and are
never uploaded.

| | Windows | iPhone |
|---|---|---|
| Get it | [RallySplitter-Setup.exe](https://github.com/WolfgangZeno/rally-splitter/releases/latest) | [Open the web app](https://wolfgangzeno.github.io/rally-splitter/) in Safari, then Share > Add to Home Screen |
| Needs | Windows 10 or 11, 64 bit. No administrator rights. Internet during setup. | iOS 16.4 or later |
| Clips go to | A folder next to the video, with a CSV of the times | Photos, through the share window |

## Use

1. Choose a video.
2. If other courts are visible, drag the four corners around yours. Include the far players up to
   their heads. Only movement inside the outline then counts. Sound is ignored, because it may come
   from another court.
3. Check the rallies and correct the start or end where needed. On Windows, tick the review option first.
4. Export. Clips keep the original quality, resolution and frame rate, because the video is copied and
   not compressed again.

**Windows warns about an unknown publisher** because the installer is not signed. Choose
More info > Run anyway if you downloaded it from this page.

**iPhone with a DJI Osmo Pocket 3:** connect the camera or its card with USB-C, tap Choose video >
Choose File and open the camera there. The original quality is kept, but iOS first copies the file to
the phone, so leave enough space. From the photo library iOS may convert the video first. Keep the app open and the phone unlocked while it works.

## Limits

- The detector is a simple heuristic that was tested on a few short recordings. Clips often run a few
  seconds past the point, and walking between points can produce extra clips. It does not know the
  rules or see the shuttle.
- The camera must stand still.
- Copied clips start at the keyframe before the rally and tell the player to skip to the right frame.
  A few players ignore this and show up to a second or so more at the start. On Windows, untick
  "Keep original quality" to get exact H.264 clips instead.
- The iPhone version is tested in desktop browsers and is new on phones. Check the clips in Photos
  before you delete the original.

## Build

Windows, Python 3.13, Inno Setup 6:

```powershell
python -m pip install pyinstaller==6.22.3
winget install JRSoftware.InnoSetup
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

`python app.py` starts it from source. `python -m unittest` runs the tests; those in `test_web.py`
also need Node, Playwright and Edge.

The web app in `web/` has no build step. Serve the folder over https. The detector exists twice,
in `detector.py` and `web/detector.js`; `test_web.py` checks that both give the same result.

## Licence

MIT, see [LICENSE](LICENSE). Two parts by others keep their own licences:

- [Mediabunny](https://mediabunny.dev) in `web/mediabunny.min.mjs`: MPL 2.0, unmodified, see
  `web/mediabunny-LICENSE.txt`.
- [FFmpeg](https://ffmpeg.org), a separate program under GPL 3. It is not part of this repository or
  the installer. Setup downloads the unmodified build from
  [its publisher](https://github.com/GyanD/codexffmpeg/releases/tag/7.1) and checks its SHA-256.
