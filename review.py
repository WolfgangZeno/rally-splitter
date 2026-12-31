"""Optional visual correction of predicted timestamps before rendering."""
import re
import subprocess as sp
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor
from pipeline import binary


def score_total(text):
    if not text.strip():
        return None
    total = 0
    for game in text.split(","):
        match = re.fullmatch(r"\s*(\d{1,3})\s*[-:]\s*(\d{1,3})\s*", game)
        if not match:
            raise ValueError("Enter each game as 21-18 or 21-18, 19-21, 21-16.")
        total += sum(map(int, match.groups()))
    if not total:
        raise ValueError("Enter a completed score or leave it blank.")
    return total


def preview(path, t, width=560, height=316, pad=True):
    size = f"scale={width}:{height}:force_original_aspect_ratio=decrease"
    if pad:
        size += f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    return sp.check_output([str(binary()), "-v", "error", "-ss", str(t), "-i",
        str(path), "-map", "0:V:0", "-frames:v", "1", "-vf", size,
        "-c:v", "png", "-f", "image2pipe", "-"], stderr=sp.DEVNULL,
        creationflags=getattr(sp, "CREATE_NO_WINDOW", 0), timeout=12)


def review(root, path, clips, duration, expected):
    win = tk.Toplevel(root)
    win.title("Review rallies  /  " + path.name)
    win.transient(root)
    win.grab_set()
    rows = [list(pair) for pair in clips] or [[0, duration]]
    result = []
    pool = ThreadPoolExecutor(max_workers=1)
    panel = ttk.Frame(win, padding=12)
    panel.pack()
    summary = ttk.Label(panel, font=("Segoe UI", 11, "bold"))
    summary.grid(row=0, columnspan=6, sticky="w", pady=5)
    box = tk.Listbox(panel, width=28, height=17, exportselection=False,
                     font=("Consolas", 10), activestyle="none")
    box.grid(row=1, column=0, sticky="ns")
    scroll = ttk.Scrollbar(panel, command=box.yview)
    scroll.grid(row=1, column=1, sticky="ns")
    box.configure(yscrollcommand=scroll.set)
    canvas = tk.Canvas(panel, width=560, height=316, bg="black", highlightthickness=0)
    canvas.grid(row=1, column=2, columnspan=4, padx=(10, 0))
    image = canvas.create_image(0, 0, anchor="nw")
    clock = ttk.Label(panel, anchor="center")
    clock.grid(row=2, column=0)
    warning = ttk.Label(panel, foreground="#ae4000")
    warning.grid(row=5, columnspan=6, sticky="w", pady=4)
    job = None
    future = None
    generation = 0

    def show(task, token):
        if token != generation:
            return
        if not task.done():
            win.after(40, show, task, token)
            return
        try:
            canvas.photo = tk.PhotoImage(data=task.result(), format="png")
            canvas.itemconfigure(image, image=canvas.photo, state="normal")
        except Exception:
            warning.config(text="Frame unavailable. Try moving slightly earlier.")

    def fetch():
        nonlocal future
        future = pool.submit(preview, path, min(seek.get(), max(0, duration-.06)))
        show(future, generation)

    def update(*args):
        nonlocal job, generation
        generation += 1
        if future:
            future.cancel()
        if job:
            win.after_cancel(job)
        canvas.itemconfigure(image, state="hidden")
        clock.config(text=f"Position   {seek.get():.2f} s")
        job = win.after(120, fetch)

    seek = tk.Scale(panel, from_=0, to=duration, orient="horizontal",
                    resolution=.01, showvalue=False, command=update)
    seek.grid(row=2, column=2, columnspan=4, sticky="ew")

    def index():
        return (box.curselection() or (0,))[0]

    def jump(side):
        seek.set(rows[index()][side])
        update()

    def refresh(i, side=0):
        box.delete(0, "end")
        for n, (a, b) in enumerate(rows, 1):
            box.insert("end", f"{n:03}  {a:8.2f} - {b:8.2f}")
        box.selection_set(i)
        box.see(i)
        count = f"{len(rows)} clips"
        if expected:
            count += f"  /  {expected} scoring rallies expected"
            if expected != len(rows):
                count += "  (check count)"
        summary.config(text=count + "     Times in seconds")
        warning.config(text="Check the serve and the end of each point before saving.")
        jump(side)

    def edit(action):
        i, t = index(), seek.get()
        a, b = rows[i]
        lower = rows[i-1][1] if i else 0
        upper = rows[i+1][0] if i+1 < len(rows) else duration
        if action == "start" and lower <= t <= b-.1:
            rows[i][0] = t
        elif action == "end" and a+.1 <= t <= upper:
            rows[i][1] = t
        elif action == "split" and a+.1 <= t <= b-.1:
            rows[i:i+1] = [[a, t], [t, b]]
            i += 1
        elif action == "merge" and i+1 < len(rows):
            rows[i:i+2] = [[a, rows[i+1][1]]]
        elif action == "remove" and len(rows) > 1:
            rows.pop(i)
            i = min(i, len(rows)-1)
        elif action == "add" and all(t >= y or t+.1 <= x for x, y in rows) and t+.1 <= duration:
            i = sum(y <= t for x, y in rows)
            rows.insert(i, [t, min(t+3, rows[i][0] if i < len(rows) else duration)])
        else:
            warning.config(text="Check the cursor position. Clips must be ordered and cannot overlap.")
            return
        refresh(i, int(action == "end"))

    def accept():
        result.extend(rows)
        win.destroy()

    box.bind("<<ListboxSelect>>", lambda e: jump(0))
    for line, items in enumerate([
        [("Go to serve", lambda: jump(0)), ("-1 s", lambda: seek.set(seek.get()-1)),
         ("-0.05 s", lambda: seek.set(seek.get()-.05)), ("+0.05 s", lambda: seek.set(seek.get()+.05)),
         ("+1 s", lambda: seek.set(seek.get()+1)), ("Go to end", lambda: jump(1))],
        [("Set serve", "start"), ("Split", "split"), ("Add in gap", "add"),
         ("Merge next", "merge"), ("Remove", "remove"), ("Set end", "end")]
    ], 3):
        bar = ttk.Frame(panel)
        bar.grid(row=line, columnspan=6, sticky="ew", pady=3)
        for label, fn in items:
            ttk.Button(bar, text=label, command=fn if callable(fn) else lambda f=fn: edit(f)).pack(
                side="left", fill="x", expand=True, padx=2)
    ttk.Button(panel, text="Cancel", command=win.destroy).grid(row=6, column=0, sticky="w")
    ttk.Button(panel, text="Export reviewed clips", command=accept).grid(row=6, column=5, sticky="e")
    refresh(0)
    root.wait_window(win)
    pool.shutdown(wait=False, cancel_futures=True)
    return result
