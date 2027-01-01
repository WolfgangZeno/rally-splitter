"""Optional visual correction of predicted timestamps before rendering."""
import ctypes
from ctypes import wintypes
import re
from pathlib import Path
import subprocess as sp
import sys
import tkinter as tk
from tkinter import messagebox, ttk

try:
    import win11_style as look
except ImportError:  # From source it lies in the folder that all tools share.
    sys.path.append(str(Path(__file__).resolve().parent.parent / "00_shared files"))
    import win11_style as look

from language import tr
from pipeline import binary
from player import open_player
from rallies import NEW, Rallies, time_text
from settings import keep_place, load_settings, save_settings


SPEEDS = "1", "1.5", "2"


def score_total(text):
    if not text.strip():
        return None
    total = 0
    for game in text.split(","):
        match = re.fullmatch(r"\s*(\d{1,3})\s*[-:]\s*(\d{1,3})\s*", game)
        if not match:
            raise ValueError(tr("Enter each game as 21-18 or 21-18, 19-21, 21-16."))
        total += sum(map(int, match.groups()))
    if not total:
        raise ValueError(tr("Enter a completed score or leave it blank."))
    return total


def preview(path, t, width=560, height=316, pad=True):
    size = f"scale={width}:{height}:force_original_aspect_ratio=decrease"
    if pad:
        size += f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    return sp.check_output([str(binary()), "-v", "error", "-ss", str(t), "-i",
        str(path), "-map", "0:V:0", "-frames:v", "1", "-vf", size,
        "-c:v", "png", "-f", "image2pipe", "-"], stderr=sp.DEVNULL,
        creationflags=getattr(sp, "CREATE_NO_WINDOW", 0), timeout=12)


def review(root, path, clips, info, expected, base="Rally", store=None):
    """Check, select and name the rallies. Returns ([(start, end, name)], base name, all rows), [] if cancelled.

    store is for manual mode, where the user marks all rallies: it keeps the rows after every change."""
    duration = info["duration"]
    manual = store is not None
    list_ = Rallies(clips, duration, base, manual)
    win = tk.Toplevel(root)
    win.title(tr("Mark rallies" if manual else "Review rallies"))
    win.geometry(f"{int(win.winfo_screenwidth()*.86)}x{int(win.winfo_screenheight()*.82)}")
    scale = win.winfo_fpixels("1i") / 96
    result = []
    allowed = {}  # State of the buttons that depend on the position.
    hovered = [None]  # The rally under the mouse.
    pressed = [0]  # Where the mouse button went down on the timeline.
    listed = []  # What the list shows now.
    naming_field = []  # Ends the rename that is open, if any.
    pad = int(8 * scale)
    page = ttk.Frame(win, padding=pad * 3 // 2)
    page.pack(fill="both", expand=True)
    page.columnconfigure(1, weight=1)
    page.rowconfigure(0, weight=1)

    # ---- Left: the rallies and their names ----
    left = ttk.Frame(page)
    left.grid(row=0, column=0, sticky="ns", padx=(0, pad * 3 // 2))
    left.rowconfigure(1, weight=1)
    summary = ttk.Label(left, font=look.SUBTITLE)
    summary.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, pad))
    # The colours are those of the timeline, so the theme must not paint over the current row.
    ttk.Style(win).layout("Rally.Treeview", ttk.Style(win).layout("Treeview"))
    ttk.Style(win).map("Rally.Treeview", background=[], foreground=[])
    tree = ttk.Treeview(left, selectmode="browse", show="headings", style="Rally.Treeview",
                        columns=("name", "start", "end", "length"))
    for column, text, width in (("name", "File name", 150), ("start", "Serve", 98), ("end", "End", 98),
                                ("length", "Length", 98)):
        tree.heading(column, text=tr(text))
        tree.column(column, width=int(width * scale), anchor="center", stretch=column == "name")
    for tag, back, text in (("on", "#dcebf9", look.INK), ("off", look.PAGE, look.MUTED),
                            ("current on", look.GREEN, "white"), ("current off", "#6b6b6b", "white")):
        tree.tag_configure(tag, background=back, foreground=text)
    frame = [tk.Frame(tree, bg=look.INK) for _ in range(4)]  # Around the row under the mouse.
    tree.grid(row=1, column=0, sticky="ns")
    look.tip(summary, tr("Green: the rally you are checking. Blue: exported. Without colour or grey: not exported."))
    bar = ttk.Scrollbar(left, command=tree.yview)
    bar.grid(row=1, column=1, sticky="ns")
    tree.configure(yscrollcommand=lambda *at: (bar.set(*at), box()))
    picks = ttk.Frame(left)
    picks.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(pad, 0))
    naming = ttk.LabelFrame(left, text=tr("Clip names"), padding=pad)
    naming.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(pad, 0))
    naming.columnconfigure(1, weight=1)
    ttk.Label(naming, text=tr("Name")).grid(row=0, column=0, padx=(0, pad))
    name = tk.StringVar(value=base)
    ttk.Entry(naming, textvariable=name).grid(row=0, column=1, sticky="ew")
    example = ttk.Label(naming, style="Muted.TLabel")
    example.grid(row=1, column=0, columnspan=2, sticky="w", pady=(pad // 2, 0))

    # ---- Right: the video ----
    right = ttk.Frame(page)
    right.grid(row=0, column=1, sticky="nsew")
    right.columnconfigure(0, weight=1)
    right.rowconfigure(0, weight=1)
    line = tk.Canvas(right, height=int(30 * scale), bg=look.LINE, highlightthickness=0, cursor="hand2")
    label = tk.Label(right, bg=look.INK, fg="white", font=look.CAPTION, padx=pad, pady=pad // 2)
    buttons = {}

    def moved(t, playing):
        clock.config(text=time_text(t))
        buttons["play"].config(text=tr("Pause" if playing else "Play"))
        if not naming_field and list_.follow(t):  # The buttons work on the rally that is seen.
            refresh()
        allow()
        head()

    player = open_player(right, path, duration, info, moved, lambda text: message.config(text=text))
    player.view.grid(row=0, column=0, sticky="nsew")
    line.grid(row=1, column=0, sticky="ew", pady=pad)

    def button(parent, text, action, key=None):
        item = ttk.Button(parent, text=tr(text), command=action, takefocus=False)
        item.pack(side="left", fill="x", expand=True, padx=2)
        if key:
            buttons[key] = item
        return item

    transport = ttk.Frame(right)
    transport.grid(row=2, column=0, sticky="ew")
    clock = ttk.Label(transport, width=13, anchor="center", font=("Consolas", 12))
    clock.pack(side="left")
    look.tip(clock, tr("In the bar above, green is the rally you are checking, blue the other rallies and grey what is "
                       "not exported. Click or drag there to move."))
    edits = ttk.Frame(right)
    edits.grid(row=3, column=0, sticky="ew", pady=(pad // 2, 0))
    foot = ttk.Frame(page)
    foot.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(pad, 0))
    message = ttk.Label(foot, foreground=look.WARNING, anchor="w")

    # ---- Timeline ----
    def head():
        x = player.position / duration * line.winfo_width()
        line.coords("head", x, 0, x, line.winfo_height())

    def draw_line(*_):
        line.delete("all")
        w, h = line.winfo_width(), line.winfo_height()
        for i, row in enumerate(list_.rows):
            color = look.GREEN if i == list_.index else look.ACCENT if row["keep"] else "#8a8a8a"
            line.create_rectangle(row["start"]/duration*w, 0, max(row["start"]/duration*w + 2, row["end"]/duration*w), h,
                                  fill=color, width=0, stipple="" if row["keep"] else "gray25")
        line.create_line(0, 0, 0, h, fill="#d00000", width=max(2, int(2 * scale)), tags="head")
        box()
        head()

    def near(x):
        """The rally under the mouse on the timeline. In a long video it may be only a few pixels wide."""
        t, reach = x / max(1, line.winfo_width()) * duration, 4 * scale / max(1, line.winfo_width()) * duration
        gaps = [(max(row["start"] - t, t - row["end"], 0), i) for i, row in enumerate(list_.rows)]
        gap, i = min(gaps, default=(reach + 1, None))
        return i if gap <= reach else None

    def box():
        """A frame around the rally under the mouse, in the list and on the timeline, and its name."""
        line.delete("box")
        i = hovered[0]
        place = tree.bbox(str(i)) if i is not None and tree.exists(str(i)) else ""  # Empty if scrolled away.
        if place:
            x, y, w, h = place
            edge = max(2, round(2 * scale))
            for side, (left_, top, wide, high) in zip(frame, ((x, y, w, edge), (x, y + h - edge, w, edge), (x, y, edge, h),
                                                              (x + w - edge, y, edge, h))):
                side.place(x=left_, y=top, width=wide, height=high)
        else:
            for side in frame:
                side.place_forget()
        if i is None:
            label.place_forget()
            return
        row, w, h, edge = list_.rows[i], line.winfo_width(), line.winfo_height(), max(2, round(2 * scale))
        a, b = row["start"] / duration * w, row["end"] / duration * w
        room = max(0, 10 * scale - (b - a)) / 2 + edge  # Wide enough to be seen.
        line.create_rectangle(max(edge, a - room), edge, min(w - edge, b + room), h - edge, outline=look.INK, width=edge,
                              tags="box")
        label.config(text=f"{tree.set(str(i), 'name')}   {time_text(row['start'])} \u2013 {time_text(row['end'])}")
        half = label.winfo_reqwidth() / 2
        label.place(x=min(max(half, (a + b) / 2), max(half, w - half)), y=line.winfo_y() - pad // 2, anchor="s")
        label.lift()

    def hover(i):
        """Mark a rally in the list and on the timeline while the mouse is on it in one of them."""
        if i != hovered[0]:
            hovered[0] = i
            box()

    def scrub(event, press=False):
        if press:
            finish_rename()
            pressed[0] = event.x
            hit = near(event.x)
            if hit is not None:  # A click on a rally goes to its serve, a drag to any place.
                go_to(hit)
                return
        elif abs(event.x - pressed[0]) < 4 * scale:
            return  # The hand is never quite still during a click.
        player.limit = duration
        player.show(min(max(event.x / max(1, line.winfo_width()), 0), 1) * duration)

    line.bind("<Configure>", draw_line)
    line.bind("<Button-1>", lambda e: scrub(e, True))
    line.bind("<B1-Motion>", scrub)
    line.bind("<Motion>", lambda e: hover(near(e.x)))
    line.bind("<Leave>", lambda e: hover(None))
    tree.bind("<Motion>", lambda e: hover(int(tree.identify_row(e.y)) if tree.identify_row(e.y) else None))
    tree.bind("<Leave>", lambda e: None if 0 <= e.x < tree.winfo_width() and 0 <= e.y < tree.winfo_height()
              else hover(None))  # Inside, the mouse only went onto the frame.

    # ---- List ----
    def refresh():
        names, rows = list_.names(), list_.rows
        if len(listed) != len(rows):
            hovered[0] = None
            tree.delete(*tree.get_children())
            for i in range(len(rows)):
                tree.insert("", "end", iid=str(i))
            listed[:] = [None] * len(rows)
        for i, (row, label) in enumerate(zip(rows, names)):
            values = (label or tr("not exported" if row["sure"] else "unsure"), time_text(row["start"]),
                      *((tr("not set"), "") if list_.open(row) else
                        (time_text(row["end"]), time_text(round(row["end"]) - round(row["start"]), short=True))))
            tag = ("current " if i == list_.index else "") + ("on" if label else "off")
            if listed[i] != (values, tag):  # Only what changed, a long match has many rows.
                listed[i] = values, tag
                tree.item(str(i), tags=(tag,), values=values)
        if rows:
            tree.selection_set(str(list_.index))
            tree.focus(str(list_.index))
            tree.see(str(list_.index))
        kept = sum(row["keep"] for row in rows)
        text = tr("{0} rallies, {1} selected", sum(row["sure"] for row in rows), kept)
        if expected:
            text += "   " + tr("({0} points expected)", expected)
        summary.config(text=text)
        first = next((label for label in names if label), None)
        example.config(text=tr("Saved as {0}.mp4 and so on" if kept > 1 else "Saved as {0}.mp4", first)
                       if first else tr("Nothing selected"))
        buttons["export"].config(text=tr("Export {0} clip" if kept == 1 else "Export {0} clips", kept),
                                 state="normal" if kept else "disabled")
        buttons["keep"].config(text=tr("Deselect" if list_.current and list_.current["keep"] else "Select"),
                               state="normal" if rows else "disabled")
        buttons["previous"].config(state="normal" if list_.index > 0 else "disabled")
        buttons["next"].config(state="normal" if list_.index + 1 < len(rows) else "disabled")
        buttons["undo"].config(state="normal" if list_.past else "disabled")
        buttons["redo"].config(state="normal" if list_.future else "disabled")
        allow()
        draw_line()
        if manual and (list_.past or list_.future):
            store(rows)

    def allow():
        """Only what is possible at the current position can be pressed."""
        for action in ("start", "end", "split", "add", "merge", "remove"):
            state = "normal" if list_.can(action, player.position) else "disabled"
            if state != allowed.get(action):
                allowed[action] = state
                buttons[action].config(state=state)

    def finish_rename(save=True):
        """End a rename that is still open. Buttons take no focus, so they do not end it."""
        if naming_field:
            naming_field.pop()(save)

    def say(text=""):
        message.config(text=text)

    def last():
        """Where the video stops: after the current rally, but in manual mode the user looks for the next one."""
        return duration if manual or not list_.current else list_.current["end"]

    def jump():
        """Go to the serve of the current rally."""
        if list_.current:
            player.limit = last()
            player.show(list_.current["start"])

    def play_rally():
        if list_.current:
            player.play(list_.current["start"], duration if list_.open(list_.current) else list_.current["end"])

    def turn(by):
        """To the next or previous rally."""
        finish_rename()
        if 0 <= list_.index + by < len(list_.rows):
            go_to(list_.index + by)

    def go_to(i):
        """To the serve of a rally. A video that plays goes on playing there."""
        playing = player.playing
        list_.index = i
        refresh()
        play_rally() if playing else jump()

    def keep_current():
        finish_rename()
        say()
        if list_.current:
            list_.keep(not list_.current["keep"], list_.index)
            refresh()

    def set_speed():
        player.set_speed(float(speed.get()))
        save_settings(speed=speed.get())

    def step(amount):
        """A video that plays goes on playing there."""
        t = min(max(0, player.position + amount), max(0, duration - .1))
        if player.playing:
            player.play(t, player.limit if t < player.limit - .1 else duration)
        else:
            player.show(t)

    def faster(value):
        speed.set(value)
        set_speed()

    def edit(action):
        finish_rename()
        say()
        t = player.position
        if not list_.edit(action, t):
            say(tr("Go to a free position between two rallies to add one." if action == "add" else
                   "Not possible at this position. Rallies stay in order and cannot overlap."))
            return
        refresh()
        if action in ("merge", "remove") and not manual:
            jump()
            return
        player.limit = last()  # Manual mode: a mistake is taken back while the video runs.
        if player.playing and not manual:  # There the user marks while the video runs.
            player.show(t)

    def travel(move):
        finish_rename(False)
        say()
        rally = list_.index, len(list_.rows)
        if move():
            refresh()
            if rally != (list_.index, len(list_.rows)) and not manual:
                jump()
            elif list_.current:
                player.limit = last()

    def keep_all(value):
        finish_rename()
        list_.keep(value)
        refresh()

    def chosen(_):
        picked = tree.selection()
        if picked and int(picked[0]) != list_.index and int(picked[0]) < len(list_.rows):
            go_to(int(picked[0]))

    def clicked(event):
        """Also a click on the current rally goes back to its serve."""
        finish_rename()
        if tree.identify_region(event.x, event.y) != "cell":  # For example the headings.
            return None
        go_to(int(tree.identify_row(event.y)))
        tree.focus_set()
        return "break"  # The list may have scrolled, so Tk must not look again for the row under the mouse.

    def doubled(event):
        item, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if item and column == "#1":
            rename()
        elif item:
            play_rally()
        return "break"

    def rename(*_):
        """Edit the name in place."""
        finish_rename()
        if not list_.current or not list_.current["keep"]:
            say(tr("Select the rally for export first."))
            return
        i = list_.index
        tree.see(str(i))
        win.update_idletasks()
        x, y, w, h = tree.bbox(str(i), "name")
        field = ttk.Entry(tree)
        field.insert(0, list_.names()[i])
        before = field.get()
        field.select_range(0, "end")
        field.place(x=x, y=y, width=w, height=h)
        field.focus_set()

        def finish(save):
            text = field.get()
            field.destroy()
            if save and text != before:
                list_.rename(i, text)
                refresh()

        def key(save):
            finish_rename(save)
            tree.focus_set()
            return "break"

        naming_field.append(finish)
        field.bind("<Return>", lambda e: key(True))
        field.bind("<Escape>", lambda e: key(False))
        field.bind("<FocusOut>", lambda e: finish_rename())

    def renamed(*_):
        list_.base = name.get()
        refresh()

    def leave():
        win.withdraw()
        player.close(win.destroy)

    def accept():
        finish_rename()
        missing = sum(list_.open(row) and row["keep"] for row in list_.rows)
        if missing and not messagebox.askyesno(win.title(), tr(
                "Rallies without an end: {0}. Their clips are at most {1} seconds long. Export anyway?", missing, NEW), parent=win):
            return
        result[:] = list_.result()
        leave()

    def cancel():
        if list_.past and not manual and not messagebox.askyesno(tr("Review rallies"), tr(
                "Close without exporting? Your changes will be lost."), parent=win):
            return
        leave()

    button(transport, "Previous rally", lambda: turn(-1), "previous")
    button(transport, "Play rally", play_rally)
    button(transport, "Play", player.toggle, "play")
    button(transport, "Next rally", lambda: turn(1), "next")
    for text, amount in (("\u2212 1 s", -1), ("+ 1 s", 1)):
        button(transport, text, lambda a=amount: step(a))
    speed = tk.StringVar(win, str(load_settings().get("speed")))
    if speed.get() not in SPEEDS:
        speed.set(SPEEDS[0])
    for value in SPEEDS:
        ttk.Radiobutton(transport, text=f"{value}\u00d7", value=value, variable=speed, command=set_speed,
                        style="Toggle.TButton", width=4, takefocus=False).pack(side="left", padx=2)
    set_speed()
    look.tip(button(edits, "Select", keep_current, "keep"), tr("Choose whether the current rally is exported."))
    for text, action, help_ in (
            ("Set serve", "start", "A rally starts at the current position. At a free place this adds a new rally. Up to 5 seconds "
             "before a rally it moves the start of that rally. Key F sets the serve and then the end." if manual else
             "The rally starts at the current position. Between two rallies this moves the start of the next one. "
             "Key F sets the serve or the end, whichever is nearer."),
            ("Set end", "end", "The rally ends at the current position. Key F sets the serve and then the end." if manual else
             "The rally ends at the current position. Key F sets the serve or the end, whichever is nearer."),
            ("Split", "split", "Cut the rally in two at the current position."),
            ("Add rally", "add", "Add a rally that was missed. Go to its start, between two rallies. "
                                 "It gets 5 seconds, then use Set end."),
            ("Merge next", "merge", "Join this rally and the next one."),
            ("Remove", "remove", "Take this rally off the list (key Backspace). Undo brings it back.")):
        look.tip(button(edits, text, lambda a=action: edit(a), action), tr(help_))
    button(edits, "Undo", lambda: travel(list_.undo), "undo")
    button(edits, "Redo", lambda: travel(list_.redo), "redo")
    button(picks, "Select all", lambda: keep_all(True))
    button(picks, "Select none", lambda: keep_all(False))
    button(picks, "Rename", rename)
    ttk.Button(foot, text=tr("Cancel"), command=cancel, takefocus=False).pack(side="left")
    buttons["export"] = ttk.Button(foot, command=accept, style="Accent.TButton", takefocus=False)
    buttons["export"].pack(side="right")
    message.pack(side="left", padx=pad * 2)
    doubts = sum(not row["sure"] for row in list_.rows)
    if doubts:
        say(tr("{0} unsure part is not selected. Select it if it is a rally." if doubts == 1 else
               "{0} unsure parts are not selected. Select what is a rally.", doubts))
    ttk.Label(foot, style="Muted.TLabel", text=tr(
        "Space play/pause   F serve, then end   W/S rally   A/D 1 s   Q undo   Backspace remove   1/2 = 1\u00d7/2\u00d7 speed" if manual else
        "Space play/pause   F serve/end   W/S rally   A/D 1 s   Q undo   Backspace remove   1/2 = 1\u00d7/2\u00d7 speed")).pack(side="right", padx=pad * 2)

    def serve_or_end():
        finish_rename()
        found = list_.one_key(player.position)
        if found:
            list_.index, action = found
            edit(action)
        elif manual:
            edit("start")
        elif list_.rows:
            say(tr("Not possible at this position. Rallies stay in order and cannot overlap."))

    def focus(event):
        """Keys work again after a click beside a text field, also with a Chinese keyboard switched on."""
        typing = isinstance(event.widget, (tk.Entry, ttk.Entry))
        if event.type == tk.EventType.ButtonPress:
            if not typing and event.widget.winfo_toplevel() == win:
                tree.focus_set()
            return
        imm, window = ctypes.WinDLL("imm32"), ctypes.WinDLL("user32").GetFocus()
        imm.ImmAssociateContextEx(wintypes.HWND(window), None, 0x10 if typing else 0)

    win.bind("<Button-1>", focus)
    win.bind("<FocusIn>", focus)

    held = set()  # Keys that are down.
    win.bind("<KeyRelease>", lambda e: held.discard(e.keycode))
    win.bind("<FocusOut>", lambda e: held.clear())

    def shortcut(action, once=False):
        """once: Windows repeats a key that is held down, which must not set an end or remove the next rally."""
        def handler(event):
            if isinstance(event.widget, (tk.Entry, ttk.Entry)):
                return None
            if once and event.keycode in held:
                return "break"
            held.add(event.keycode)
            action()
            return "break"
        return handler

    for target in (win, tree):
        for key, action in (("<space>", player.toggle), ("<Left>", lambda: step(-1)), ("<Right>", lambda: step(1)),
                            *((letter, action) for letters, action in (
                                ("fF", serve_or_end), ("wW", lambda: turn(-1)), ("sS", lambda: turn(1)), ("aA", lambda: step(-1)), ("dD", lambda: step(1)),
                                ("qQ", lambda: travel(list_.undo))) for letter in letters),
                            ("<BackSpace>", lambda: edit("remove") if list_.current else None),
                            ("<Key-1>", lambda: faster("1")), ("<Key-2>", lambda: faster("2")),
                            ("<Up>", lambda: turn(-1)), ("<Down>", lambda: turn(1)),
                            ("<Control-z>", lambda: travel(list_.undo)), ("<Control-y>", lambda: travel(list_.redo)),
                            ("<F2>", rename)):
            target.bind(key, shortcut(action, once=key in ("f", "F", "<BackSpace>", "<space>")))
    tree.bind("<<TreeviewSelect>>", chosen)
    tree.bind("<Button-1>", clicked)
    tree.bind("<Double-1>", doubled)
    name.trace_add("write", renamed)
    win.protocol("WM_DELETE_WINDOW", cancel)
    win.update_idletasks()  # All buttons fit, except on a very small screen.
    win.minsize(min(page.winfo_reqwidth(), win.winfo_screenwidth() - int(40 * scale)), int(560 * scale))
    keep_place(win, "review", large=True)  # Not transient, because that removes the maximize button.
    refresh()
    try:
        # One window at a time. A grab would block the main window too, but then Windows cannot minimize this one.
        root.withdraw()
        win.update()
        if win.winfo_exists():
            tree.focus_set()
            tree.yview_moveto(0)  # Rows that are not selected may come first.
            if list_.rows:
                tree.see(str(list_.index))
            jump() if list_.rows else player.show(0)
            if manual and not list_.rows:
                say(tr("Play the video. Press Set serve when a rally starts and Set end when it is over."))
            root.wait_window(win)
    finally:
        player.close()
        root.deiconify()
    return result, name.get(), list_.rows
