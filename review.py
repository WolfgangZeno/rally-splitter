"""Optional visual correction of predicted timestamps before rendering."""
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
from rallies import Rallies, time_text
from settings import keep_place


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


def review(root, path, clips, info, expected, base="Rally"):
    """Check, select and name the rallies. Returns ([(start, end, name)], base name, all rows), [] if cancelled."""
    duration = info["duration"]
    list_ = Rallies(clips, duration, base)
    win = tk.Toplevel(root)
    win.title(tr("Review rallies"))
    win.geometry(f"{int(win.winfo_screenwidth()*.86)}x{int(win.winfo_screenheight()*.82)}")
    scale = win.winfo_fpixels("1i") / 96
    result = []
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
    tree = ttk.Treeview(left, selectmode="browse", columns=("name", "start", "end", "length"))
    mark = look.check_list(tree, tr("Export"), int(58 * scale))
    for column, text, width in (("name", "File name", 150), ("start", "Serve", 98), ("end", "End", 98),
                                ("length", "Length", 98)):
        tree.heading(column, text=tr(text))
        tree.column(column, width=int(width * scale), anchor="center", stretch=column == "name")
    tree.tag_configure("off", foreground=look.MUTED)
    tree.grid(row=1, column=0, sticky="ns")
    bar = ttk.Scrollbar(left, command=tree.yview)
    bar.grid(row=1, column=1, sticky="ns")
    tree.configure(yscrollcommand=bar.set)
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
    look.tip(line, tr("The whole video. Green: the rally you are checking. Blue: the other rallies. "
                      "Grey: not exported. Click or drag to move."))
    buttons = {}

    def moved(t, playing):
        clock.config(text=time_text(t))
        buttons["play"].config(text=tr("Pause" if playing else "Play"))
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
    clock = ttk.Label(transport, width=15, anchor="center", font=("Consolas", 12))
    clock.pack(side="left")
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
        head()

    def scrub(event, press=False):
        t = min(max(event.x / max(1, line.winfo_width()), 0), 1) * duration
        if press:
            finish_rename()
            hit = next((i for i, r in enumerate(list_.rows) if r["start"] <= t <= r["end"]), None)
            if hit is not None and hit != list_.index:
                list_.index = hit
                refresh()
        player.limit = duration
        player.show(t)

    line.bind("<Configure>", draw_line)
    line.bind("<Button-1>", lambda e: scrub(e, True))
    line.bind("<B1-Motion>", scrub)

    # ---- List ----
    def refresh():
        names, rows = list_.names(), list_.rows
        if len(listed) != len(rows):
            tree.delete(*tree.get_children())
            for i in range(len(rows)):
                tree.insert("", "end", iid=str(i))
            listed[:] = [None] * len(rows)
        for i, (row, label) in enumerate(zip(rows, names)):
            values = (label or tr("decides serve" if row["first"] else "not exported" if row["sure"] else "unsure"),
                      time_text(row["start"]), time_text(row["end"]),
                      time_text(round(row["end"]) - round(row["start"]), short=True))
            if listed[i] != (values, bool(label)):  # Only what changed, a long match has many rows.
                listed[i] = values, bool(label)
                tree.item(str(i), tags=() if label else ("off",), values=values)
                mark(str(i), label)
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
        buttons["undo"].config(state="normal" if list_.past else "disabled")
        buttons["redo"].config(state="normal" if list_.future else "disabled")
        draw_line()

    def finish_rename(save=True):
        """End a rename that is still open. Buttons take no focus, so they do not end it."""
        if naming_field:
            naming_field.pop()(save)

    def say(text=""):
        message.config(text=text)

    def jump(side):
        if list_.current:
            player.limit = list_.current["end"] if side == "start" else duration
            player.show(list_.current[side])

    def play_rally():
        if list_.current:
            player.play(list_.current["start"], list_.current["end"])

    def step(amount):
        player.show(player.position + amount)

    def edit(action):
        finish_rename()
        say()
        t = player.position
        if not list_.edit(action, t):
            say(tr("Go to a free position between two rallies to add one." if action == "add" else
                   "Not possible at this position. Rallies stay in order and cannot overlap."))
            return
        refresh()
        if action in ("merge", "remove"):
            jump("start")
            return
        player.limit = list_.current["end"]
        if player.playing:
            player.show(t)

    def travel(move):
        finish_rename(False)
        say()
        rally = list_.index, len(list_.rows)
        if move():
            refresh()
            if rally != (list_.index, len(list_.rows)):
                jump("start")
            elif list_.current:
                player.limit = list_.current["end"]

    def keep_all(value):
        finish_rename()
        list_.keep(value)
        refresh()

    def chosen(_):
        picked = tree.selection()
        if picked and int(picked[0]) != list_.index and int(picked[0]) < len(list_.rows):
            list_.index = int(picked[0])
            refresh()
            jump("start")

    def clicked(event):
        item, column = tree.identify_row(event.y), tree.identify_column(event.x)
        finish_rename()
        if item and column == "#0":
            i = int(item)
            list_.keep(not list_.rows[i]["keep"], i)
            refresh()
            return "break"

    def doubled(event):
        item, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if item and column == "#1":
            rename()
        elif item and column != "#0":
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
        result[:] = list_.result()
        leave()

    def cancel():
        if list_.past and not messagebox.askyesno(tr("Review rallies"), tr(
                "Close without exporting? Your changes will be lost."), parent=win):
            return
        leave()

    button(transport, "Play rally", play_rally)
    button(transport, "Play", player.toggle, "play")
    for text, amount in (("\u2212 1 s", -1), ("+ 1 s", 1)):
        button(transport, text, lambda a=amount: step(a))
    button(transport, "Go to serve", lambda: jump("start"))
    button(transport, "Go to end", lambda: jump("end"))
    for text, action, help_ in (
            ("Set serve", "start", "The rally starts at the current position."),
            ("Set end", "end", "The rally ends at the current position."),
            ("Split", "split", "Cut the rally in two at the current position."),
            ("Add rally", "add", "Add a rally that was missed. Go to its start, between two rallies. "
                                 "It gets 5 seconds, then use Set end."),
            ("Merge next", "merge", "Join this rally and the next one."),
            ("Remove", "remove", "Take this rally off the list. Undo brings it back.")):
        look.tip(button(edits, text, lambda a=action: edit(a)), tr(help_))
    button(edits, "Undo", lambda: travel(list_.undo), "undo")
    button(edits, "Redo", lambda: travel(list_.redo), "redo")
    button(picks, "Select all", lambda: keep_all(True))
    button(picks, "Select none", lambda: keep_all(False))
    button(picks, "Rename", rename)
    ttk.Button(foot, text=tr("Cancel"), command=cancel, takefocus=False).pack(side="left")
    buttons["export"] = ttk.Button(foot, command=accept, style="Accent.TButton", takefocus=False)
    buttons["export"].pack(side="right")
    message.pack(side="left", padx=pad * 2)
    doubts, notes = sum(not row["sure"] and not row["first"] for row in list_.rows), []
    if any(row["first"] for row in list_.rows):
        notes.append(tr("The first rally is not selected, because it decides the serve."))
    if doubts:
        notes.append(tr("{0} unsure part is not selected. Tick what is a rally." if doubts == 1 else
                        "{0} unsure parts are not selected. Tick what is a rally.", doubts))
    message.config(text="  ".join(notes))
    ttk.Label(foot, style="Muted.TLabel", text=tr(
        "Space play/pause   Left/Right 1 s   Ctrl+Z undo   F2 rename")).pack(side="right", padx=pad * 2)

    def shortcut(action):
        def handler(event):
            if isinstance(event.widget, (tk.Entry, ttk.Entry)):
                return None
            action()
            return "break"
        return handler

    for target in (win, tree):
        for key, action in (("<space>", player.toggle), ("<Left>", lambda: step(-1)), ("<Right>", lambda: step(1)),
                            ("<Control-z>", lambda: travel(list_.undo)), ("<Control-y>", lambda: travel(list_.redo)),
                            ("<F2>", rename)):
            target.bind(key, shortcut(action))
    tree.bind("<<TreeviewSelect>>", chosen)
    tree.bind("<Button-1>", clicked)
    tree.bind("<Double-1>", doubled)
    name.trace_add("write", renamed)
    win.protocol("WM_DELETE_WINDOW", cancel)
    win.minsize(int(980 * scale), int(560 * scale))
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
            jump("start") if list_.rows else player.show(0)
            root.wait_window(win)
    finally:
        player.close()
        root.deiconify()
    return result, name.get(), list_.rows
