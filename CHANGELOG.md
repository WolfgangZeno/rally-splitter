# Version history

## 1.2.1 (2026-12-31)

Windows and iPhone
- Better detection when you mark your court: about half as many false clips, and clips end closer to the
  point. It now recognises the moment when all players stand still before the serve.
- Parts that may not be a rally are listed as unsure and are not selected.
- Windows: times are shown in minutes and seconds.
- iPhone: correct times for videos that were trimmed on the phone.
- Whole picture: a clip of more than 40 seconds is divided into its rallies.

## 1.2.0 (2026-12-31)

Windows
- New look in the style of Windows 11.
- Review window with the mpv player: smooth playback with sound, and no black flash when stepping.
- Choose which rallies to export, and name the clips, together or one by one.
- Windows open where they were closed, and the file window opens at the last video.
- Undo and redo, keyboard shortcuts, a timeline of all rallies, and a video that follows the window size.
- Clips only: the CSV file with the times is gone.
- Update from inside the app. FFmpeg and mpv are kept and not downloaded again.
- Setup removes an older version by itself.

## 1.1.1 (2026-12-31)

- Setup downloads FFmpeg from its publisher instead of including it.

## 1.1.0 (2026-12-31)

- First public version for Windows and iPhone.
- Mark your court, so that movement on other courts is ignored.
- Clips keep the original quality, frame rate and HDR.
- Faster analysis with GPU decoding and automatic CPU fallback.
