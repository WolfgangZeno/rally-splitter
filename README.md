# Rally Splitter

Cuts a badminton recording from a fixed camera into one clip per rally. It finds the rallies from
movement on the court and the sound of racket hits. Videos are processed on your own device and are
never uploaded.

| | Windows | iPhone |
|---|---|---|
| Get it | [RallySplitter-Setup.exe](https://github.com/WolfgangZeno/rally-splitter/releases/latest) | [Open the web app](https://wolfgangzeno.github.io/rally-splitter/) in Safari, then Share > Add to Home Screen |
| Needs | Windows 10 or 11, 64 bit. No administrator rights. Internet during setup. | iOS 16.4 or later |
| Language | English or Chinese (简体中文): click a flag at the top right | English or Chinese (简体中文): tap a flag at the top right |
| Clips go to | A new folder next to the video, or in a folder you choose | Photos, through the share window |

## Use

1. Choose a video. On Windows you can also drag it into the window.
2. If other courts are visible, mark yours with a box: drag the yellow points to the corners of your court on the floor,
   then pull the white points up until the box holds the players up to their heads. Only movement inside the box then
   counts. Strong racket sounds help when their timing matches movement inside the box.
3. Check the rallies: play them, choose which to export, and correct the start or end where needed.
   On Windows you can play at 1.5 or 2 times the speed and go through the rallies with the keys W and S. The key F sets
   the serve or the end, whichever is nearer, A and D move by 1 second, Q is undo, Backspace removes the rally, and 1 and 2 change the speed. In the list
   and on the timeline green is the current rally and blue is exported. You can also name the clips, add a rally that was missed, and undo changes.
4. Export. Clips keep the original quality, resolution and frame rate, because the video is copied and
   not compressed again.

**Manual mode:** if the automatic search does not work for your video, mark the rallies yourself. On Windows turn on
"Manual mode" and choose the video, on the iPhone tap "Mark rallies by hand". Play the video, press "Set serve" when a
rally starts and "Set end" when it is over (on Windows press F for both). The video keeps running, and your marks
are kept if you stop in between.

**Updates (Windows):** the app looks for a new version on GitHub when it starts and installs it when you
click Update. This check sends nothing about you or your videos. Setup removes the old version and keeps FFmpeg
and mpv, so they are not downloaded again. See the [version history](CHANGELOG.md).
Versions 1.1.x cannot update themselves: download the new setup once.

**Sharing corrections (voluntary):** if you corrected the rallies, the app asks after the export whether you want to
share the corrections with the developer, who uses them only to improve the detection. You can look at the contents
first, and without your OK nothing is sent.

- Shared: five movement values per second, the times of racket hits, the length of the video, whether a court was
  marked, the rallies found, your corrections, whether you checked the whole video, the version of the app and a
  random number for the report. Never shared: the video, pictures, sound, or names of files, clips or people.
- On Windows the button sends them to the developer's storage at Cloudflare in the EU. They are deleted after two years
  at the latest. Your IP address is needed for the connection but is not stored with the report. "Delete shared
  corrections" in the main window takes back everything sent from this PC. The switch "Help improve the detection"
  turns the question off.
- After manual mode on Windows the app asks as well. Your marks are useful only together with the movement values, so it
  measures them first, which takes as long as the automatic search. Then it asks again before anything is sent.
- On the iPhone the app sends nothing itself: it makes a small file, and you choose in the share window who gets it.

**Windows warns about an unknown publisher** because the installer is not signed. Choose
More info > Run anyway if you downloaded it from this page.

**iPhone with a DJI Osmo Pocket 3:** connect the camera or its card with USB-C, tap Choose video >
Choose File and open the camera there. The original quality is kept, but iOS first copies the file to
the phone, so leave enough space. From the photo library iOS may convert the video first. Keep the app open and the phone unlocked while it works.

## Limits

- The detector only measures movement and sound. It does not know the rules or see the shuttle. It was tuned
  on 81 rallies in three recordings. With a marked court it found about 9 of 10 of them there; other halls and
  camera positions can be worse. Mark your court whenever another one is visible: the whole picture mixes
  the matches.
- A failed serve now gets a clip of its own. It can still be joined with the next rally if the players serve
  again within about 5 seconds, and a very short one may be missed.
- A rally that only decides who serves first is listed like any other. Deselect it if you do not want the clip.
- Clips often run a few seconds past the point, and walking between points can produce extra clips.
- The camera must stand still.
- Copied clips start at the keyframe before the rally and tell the player to skip to the right frame.
  A few players ignore this and show up to a second or so more at the start. On Windows, turn off
  "Keep original quality" to get exact H.264 clips instead.
- The iPhone version is tested in desktop browsers and is new on phones. Check the clips in Photos
  before you delete the original.

## Build

Windows, Python 3.13, Inno Setup 6:

```powershell
python -m pip install pyinstaller==6.22.3 sv-ttk==2.6.1 tkinterdnd2==0.7.0
winget install JRSoftware.InnoSetup
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

`python app.py` starts it from source. `python -m unittest` runs the tests; those in `test_web.py`
also need Node, Playwright and Edge.

The web app in `web/` has no build step. Serve the folder over https. The detector exists twice,
in `detector.py` and `web/detector.js`; `test_web.py` checks that both give the same result.

## Support

[![Support with PayPal](https://img.shields.io/badge/Support_with-PayPal-0070ba?logo=paypal&logoColor=white)](https://paypal.me/WolfgangZeno)

Rally Splitter is free. If it helps you, you can support it voluntarily
through [PayPal](https://paypal.me/WolfgangZeno).

## Licence

MIT, see [LICENSE](LICENSE). Parts by others keep their own licences:

- [Mediabunny](https://mediabunny.dev) in `web/mediabunny.min.mjs`: MPL 2.0, unmodified, see
  `web/mediabunny-LICENSE.txt`.
- [sv-ttk](https://github.com/rdbende/Sun-Valley-ttk-theme), the Windows 11 look: MIT, included in the
  installer.
- [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) (MIT) with [tkdnd](https://github.com/petasis/tkdnd)
  (BSD-style), for dropping a video onto the window: included in the installer.
- [mpv](https://mpv.io) (libmpv), the video player: GPL. Not part of this repository or the installer.
  Setup downloads an unmodified [build](https://sourceforge.net/projects/mpv-player-windows/files/libmpv/)
  and checks its SHA-256. The portable file built from source plays videos with FFmpeg instead.
- [FFmpeg](https://ffmpeg.org), a separate program under GPL 3. It is not part of this repository or
  the installer. Setup downloads the unmodified build from
  [its publisher](https://github.com/GyanD/codexffmpeg/releases/tag/7.1) and checks its SHA-256.
