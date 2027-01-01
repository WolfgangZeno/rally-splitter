# Version history

## 1.5.0 (2027-01-01)

Windows and web
- Mark the court to refine rally starts using changes in movement speed and direction, plus the sound of racket hits. Clip endings stay the same.
- With a marked court, the detector checks gaps for brief rallies that follow a quiet ready position.
  A short exchange can still be found when the microphone misses a hit.

## 1.4.3 (2027-01-01)

Windows and web
- When a court is marked, strong impact sounds can help separate rallies. The app checks whether the sounds line up with movement inside the court. If they do not, detection uses the picture alone.
- Sound analysis runs locally. Sharing corrections for a marked court still excludes hit times.
- Automatic detection uses changes in the pace of play to separate rallies from walking.
- The detector checks again for short, isolated rallies and keeps the last movement when a cut looks early.

## 1.4.1 (2027-01-01)

Windows
- New keys in the review, close together for one hand: F sets the serve and the end (in manual mode first the serve, then
  the end; otherwise whichever is nearer), W and S go to the previous and next rally, A and D move
  by 1 second, Q is undo, Backspace removes the current rally, 1 and 2 set the speed. The key E is gone.
  The arrow keys and Ctrl+Z still work.
- Moving by 1 second does not pause a video that is playing.

Windows and iPhone
- A click on a rally, in the list or on the timeline, always goes to its serve. Before, a click on the timeline went to
  the place under the mouse, and a click on the selected rally did nothing. On Windows you can still drag to any place.
- With a marked court the clips end earlier after the point: about 2 instead of 3 seconds in the test recordings, without
  cutting off more rallies.
- Your court is now marked as a box instead of a flat outline: four yellow points for the corners on the floor and white
  points for the height at the far and the near end, so that it holds the players up to their heads.
- The position slider is gone where you mark your court. The court is the same in the whole video.

## 1.4.0 (2027-01-01)

Windows and iPhone
- New manual mode: no search, you mark every rally yourself. Play the video, press "Set serve" when a rally starts and
  "Set end" when it is over, while the video keeps running. On Windows turn on "Manual mode" in the main window, on the
  iPhone tap "Mark rallies by hand". Your marks are kept if you stop in between.
- Removed: the option that took the first rally for the one that decides who serves. It is now treated like any other rally.

Windows
- The keys S and E set the serve and the end.
- After manual mode you can share your marks to improve the detection. The app first asks, then measures the movement in
  the video, shows what would be sent and asks again.
- If the connection breaks while corrections are sent, they can still be deleted in the main window.
- After Cancel the status says how many clips were already saved. If there are none, no empty folder stays behind.
- Play the video in the review at 1.5 or 2 times the speed. The sound keeps its pitch, and the choice is remembered.
- New buttons "Previous rally" and "Next rally" (also the keys Up and Down) and "Select" / "Deselect" for the
  current rally, so that the mouse can stay beside the video.
- With the mouse on a rally, in the list or on the timeline, a box marks it in both places and shows its name and times.
- The list has no checkboxes any more. Colours show the state, as on the timeline: green is the current rally, blue is
  exported, no colour is not exported.
- Buttons that cannot work at the current position are grey, for example "Add rally" inside a rally.

Windows and iPhone
- The rally that you are watching is always the selected one. When the video plays or is moved into the next rally, the
  list and the green block move with it, so that all buttons change the rally on the screen. Between two rallies the
  last one stays selected.
- "Set serve" between two rallies moves the start of the next one, so a serve that was found too late is easy to correct.
- Windows: the buttons "Go to serve" and "Go to end" are gone. A click on a rally goes to its serve.

## 1.3.0 (2027-01-01)

Windows
- Large videos no longer freeze the window. Reading the video now works in the background, Cancel reacts at once,
  and the app can also be closed while a slow card or disk does not answer.
- Fixed: the app froze for good if the folder of the video refused writing, for example on a locked SD card.
  It now asks for another folder.
- The PC stays usable during the work: lower priority, about 40 % less memory for 4K, and no standby
  in the middle while it is plugged in.
- The status shows how many minutes are done and the time left.
- Damaged places in a video rarely start the whole analysis again. If the free space is too small for clips in
  original quality, the app offers another folder before it saves them.
- Ending the app in the Task Manager also ends FFmpeg.

iPhone
- If iOS interrupts the work on a long video, it continues where it was. Cancel always works.
- A note explains that iOS first copies a large video. The time left is shown from the start.
- The rallies and corrections of the last video are still there after the page was closed.

Windows and iPhone
- You can share your corrections to improve the detection: joined, divided, added or removed rallies and the movement
  values, but no video, picture, sound or name. You are asked for each video and can look at the contents first.
  Without your OK nothing is sent. On Windows the button sends it, and "Delete shared corrections" in the main window
  takes it back. On the iPhone you pass on a small file yourself.

## 1.2.3 (2027-01-01)

Windows and iPhone
- Chinese (简体中文) as a second language. The app starts in the language of the system. The flags at the top right switch it.
- A failed serve gets a clip of its own instead of being joined with the rally before or after it. In our test
  recordings no rallies are joined any more. With pauses cut to 5 seconds, 6 of 81 are joined instead of 24.
- New option: the first rally only decides who serves. It is listed but not selected. Turn it off if it counts.
- Players who walk onto the court at the start of a recording are listed as unsure and not selected.
- Windows: the list of rallies is centred, and no window shows the name of the video in its title.

## 1.2.2 (2026-12-31)

Windows
- Drop a video onto the window to choose it.
- Choose the folder for the clips. Without a choice they are saved beside the video, as before.
- The review window can be minimized. The main window is hidden during the review.
- Windows 11 checkboxes in the list of rallies.
- Times are shown in whole seconds.
- The title of the main window no longer shows the name of the video.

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
