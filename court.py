"""Mark the court to follow, for recordings that also show other courts."""
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor

from language import tr
from review import look, preview

START = [(.25, .25), (.75, .25), (.92, .95), (.08, .95)]


def choose_court(root, path, duration, corners=None):
    """Corner points as fractions of the picture, [] for the whole picture, None if cancelled."""
    win = tk.Toplevel(root)
    win.title(tr("Which court?"))
    win.transient(root)
    win.resizable(False, False)
    scale = min(win.winfo_fpixels("1i") / 96, win.winfo_screenwidth() * .9 / 896, win.winfo_screenheight() * .72 / 504)
    WIDTH, HEIGHT = int(896 * scale) // 2 * 2, int(504 * scale) // 2 * 2
    points = [list(p) for p in (corners or START)]
    result = [None]
    pool = ThreadPoolExecutor(max_workers=1)
    panel = ttk.Frame(win, padding=round(16 * scale))
    panel.pack()
    ttk.Label(panel, text=tr("Drag the four corners around your court"),
              font=look.SUBTITLE).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(panel, style="Muted.TLabel", text=tr(
        "Include the players at the far end up to their heads, and leave other courts outside. "
        "Only movement inside the outline counts.")).grid(
        row=1, column=0, columnspan=3, sticky="w", pady=(2, 8))
    canvas = tk.Canvas(panel, width=WIDTH, height=HEIGHT, bg="black", highlightthickness=0)
    canvas.grid(row=2, column=0, columnspan=3)
    image = canvas.create_image(0, 0, anchor="nw")
    note = canvas.create_text(WIDTH/2, 20, fill="white", font=("Segoe UI", 11), text=tr("Loading picture..."))
    outline = canvas.create_polygon(0, 0, 0, 0, 0, 0, fill="", outline="#ffd400", width=3)
    dots = [canvas.create_oval(0, 0, 0, 0, fill="#ffd400", outline="#122f34", width=2) for _ in points]
    frame = [0, 0, WIDTH, HEIGHT]  # Where the picture lies on the canvas.
    held = None
    job = waiting = None
    generation = 0

    def draw():
        x0, y0, w, h = frame
        spots = [(x0 + x*w, y0 + y*h) for x, y in points]
        canvas.coords(outline, *[value for spot in spots for value in spot])
        for dot, (x, y) in zip(dots, spots):
            canvas.coords(dot, x-9, y-9, x+9, y+9)

    def press(event):
        nonlocal held
        x0, y0, w, h = frame
        gaps = [(x0 + x*w - event.x)**2 + (y0 + y*h - event.y)**2 for x, y in points]
        held = gaps.index(min(gaps)) if min(gaps) < 60**2 else None
        drag(event)

    def drag(event):
        if held is not None:
            x0, y0, w, h = frame
            points[held][:] = [min(1, max(0, (event.x - x0) / w)), min(1, max(0, (event.y - y0) / h))]
            draw()

    def show(task, token):
        if token != generation:
            return
        if not task.done():
            win.after(40, show, task, token)
            return
        try:
            canvas.photo = tk.PhotoImage(data=task.result(), format="png")
            w, h = canvas.photo.width(), canvas.photo.height()
            frame[:] = [(WIDTH - w) / 2, (HEIGHT - h) / 2, w, h]
            canvas.coords(image, frame[0], frame[1])
            canvas.itemconfigure(image, image=canvas.photo)
            canvas.itemconfigure(note, text="")
        except Exception:
            canvas.itemconfigure(note, text=tr("Picture unavailable here. Move the slider."))
        draw()

    def fetch():
        nonlocal waiting
        if waiting:
            waiting.cancel()  # Only the newest picture counts, large videos need time for each.
        waiting = pool.submit(preview, path, seek.get(), WIDTH, HEIGHT, False)
        canvas.itemconfigure(note, text=tr("Loading picture..."))
        show(waiting, generation)

    def moved(*_):
        nonlocal job, generation
        generation += 1
        if job:
            win.after_cancel(job)
        job = win.after(150, fetch)

    def finish(value):
        result[0] = value
        win.destroy()

    canvas.bind("<Button-1>", press)
    canvas.bind("<B1-Motion>", drag)
    seek = ttk.Scale(panel, from_=0, to=max(0, duration - .5), command=moved)
    seek.set(duration * .3)
    seek.grid(row=3, column=0, columnspan=3, sticky="ew", pady=10)
    ttk.Button(panel, text=tr("Cancel"), command=win.destroy).grid(row=4, column=0, sticky="w")
    ttk.Button(panel, text=tr("Only one court: use whole picture"), command=lambda: finish([])).grid(
        row=4, column=1, sticky="e", padx=8)
    ttk.Button(panel, text=tr("Follow this court"), style="Accent.TButton",
               command=lambda: finish([tuple(p) for p in points])).grid(row=4, column=2, sticky="e")
    panel.columnconfigure(0, weight=1)
    draw()
    moved()
    win.grab_set()
    root.wait_window(win)
    pool.shutdown(wait=False, cancel_futures=True)
    return result[0]
