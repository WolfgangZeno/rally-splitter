"""Mark the court to follow, for recordings that also show other courts."""
import contextlib
import math
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor

from language import tr
from pipeline import court_volume
from review import look, preview

START = [(.3, .55), (.7, .55), (.92, .95), (.08, .95)]  # On the floor: far left, far right, near right, near left.
TALL = .31  # Height of a player with the arm up, 1.9 m, in widths of a court, 6.1 m.


def choose_court(root, path, duration, box=None):
    """Mark the space above the court as a box: four corners on the floor, and the height at the far and the near end.

    Returns (outline, box). outline is a polygon in fractions of the picture, [] for the whole picture, None if
    cancelled. box is the marked one, to begin with it the next time."""
    win = tk.Toplevel(root)
    win.title(tr("Which court?"))
    win.transient(root)
    win.resizable(False, False)
    scale = min(win.winfo_fpixels("1i") / 96, win.winfo_screenwidth() * .9 / 896, win.winfo_screenheight() * .72 / 504)
    WIDTH, HEIGHT = int(896 * scale) // 2 * 2, int(504 * scale) // 2 * 2
    points = [list(p) for p in (box[0] if box else START)]
    heights = list(box[1] if box else (TALL, TALL))
    result = [None, box]
    pool = ThreadPoolExecutor(max_workers=1)
    panel = ttk.Frame(win, padding=round(16 * scale))
    panel.pack()
    ttk.Label(panel, text=tr("Drag the yellow points to the corners of your court on the floor"),
              font=look.SUBTITLE).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(panel, style="Muted.TLabel", text=tr(
        "Then pull the white points up until the box holds the players up to their heads. "
        "Only movement inside the box counts.")).grid(
        row=1, column=0, columnspan=3, sticky="w", pady=(2, 8))
    canvas = tk.Canvas(panel, width=WIDTH, height=HEIGHT, bg="black", highlightthickness=0)
    canvas.grid(row=2, column=0, columnspan=3)
    image = canvas.create_image(0, 0, anchor="nw")
    note = canvas.create_text(WIDTH/2, 20, fill="white", font=("Segoe UI", 11), text=tr("Loading picture..."))
    edges = [canvas.create_line(0, 0, 0, 0, fill="white", width=2) for _ in range(8)]  # Four upright, four on top.
    floor = canvas.create_polygon(0, 0, 0, 0, 0, 0, fill="", outline="#ffd400", width=3)
    dots = [canvas.create_oval(0, 0, 0, 0, fill="white" if i < 4 else "#ffd400", outline="#122f34", width=2)
            for i in range(8)]  # First the upper points, so that the corners lie above them.
    frame = [0, 0, WIDTH, HEIGHT]  # Where the picture lies on the canvas.
    held = None

    def length(end):
        """Length of the far (0) or near (1) end on the canvas."""
        (x1, y1), (x2, y2) = points[2*end:2*end + 2]
        return max(1, math.hypot((x2 - x1) * frame[2], (y2 - y1) * frame[3]))

    def spots():
        """The upper points and the corners on the canvas."""
        x0, y0, w, h = frame
        low = [(x0 + x*w, y0 + y*h) for x, y in points]
        return [(x, y - heights[i // 2] * length(i // 2)) for i, (x, y) in enumerate(low)] + low

    def draw():
        places = spots()
        top, low = places[:4], places[4:]
        canvas.coords(floor, *[value for spot in low for value in spot])
        for edge, (a, b) in zip(edges, [*zip(low, top), *zip(top, top[1:] + top[:1])]):
            canvas.coords(edge, *a, *b)
        for dot, (x, y) in zip(dots, places):
            y = max(y, frame[1] + 9)  # Within reach also if the box ends above the picture.
            canvas.coords(dot, x-9, y-9, x+9, y+9)

    def press(event):
        nonlocal held
        gaps = [(x - event.x)**2 + (max(y, frame[1] + 9) - event.y)**2 for x, y in spots()]
        held = gaps.index(min(gaps)) if min(gaps) < 60**2 else None

    def drag(event):
        if held is None:
            return
        x0, y0, w, h = frame
        x, y = min(1, max(0, (event.x - x0) / w)), min(1, max(0, (event.y - y0) / h))
        if held < 4:  # Both points of this end, and never so low that they vanish behind the corners.
            heights[held // 2] = max(20, (points[held][1] - y) * h) / length(held // 2)
        else:
            points[held - 4][:] = [x, y]
        draw()

    def picture():
        """A court does not move, so one picture is enough. Another one only if that place is damaged."""
        for share in (.3, .5, .1, 0):
            with contextlib.suppress(Exception):
                data = preview(path, duration * share, WIDTH, HEIGHT, False)
                if data:  # Without a picture at that time FFmpeg reports no error.
                    return data
        raise ValueError("no picture")

    def show():
        if not task.done():
            win.after(40, show)
            return
        try:
            canvas.photo = tk.PhotoImage(data=task.result(), format="png")
            w, h = canvas.photo.width(), canvas.photo.height()
            frame[:] = [(WIDTH - w) / 2, (HEIGHT - h) / 2, w, h]
            canvas.coords(image, frame[0], frame[1])
            canvas.itemconfigure(image, image=canvas.photo)
            canvas.itemconfigure(note, text="")
        except Exception:
            canvas.itemconfigure(note, text=tr("No picture of this video is available."))
        draw()

    def finish(whole=False):
        result[:] = [] if whole else court_volume(points, heights, frame[2] / frame[3]), (points, heights)
        win.destroy()

    canvas.bind("<Button-1>", press)
    canvas.bind("<B1-Motion>", drag)
    panel.rowconfigure(3, minsize=round(12 * scale))
    ttk.Button(panel, text=tr("Cancel"), command=win.destroy).grid(row=4, column=0, sticky="w")
    ttk.Button(panel, text=tr("Only one court: use whole picture"), command=lambda: finish(whole=True)).grid(
        row=4, column=1, sticky="e", padx=8)
    ttk.Button(panel, text=tr("Follow this court"), style="Accent.TButton",
               command=finish).grid(row=4, column=2, sticky="e")
    panel.columnconfigure(0, weight=1)
    draw()
    task = pool.submit(picture)
    show()
    win.grab_set()
    root.wait_window(win)
    canvas.photo = None  # Here, not by chance in another thread, which Tk does not allow.
    pool.shutdown(wait=False, cancel_futures=True)
    return tuple(result)
