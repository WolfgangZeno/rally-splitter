import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

from pipeline import analyze, export, probe, Cancelled
from detector import detect, LEAD, COURT_LEAD
from court import choose_court
from review import review, score_total

BG, INK, SOFT, ACCENT = "#f4f7f6", "#122f34", "#51696c", "#006e59"


class App:
    def __init__(self, root):
        self.root = root
        root.title("Rally Splitter")
        root.configure(bg=BG, padx=30, pady=25)
        root.minsize(600, 470)
        root.columnconfigure(0, weight=1)
        self.events = queue.Queue()
        self.busy = self.closing = False
        self.folder = None
        self.stop = threading.Event()

        def label(row, text, size, color=INK, bold=False):
            item = tk.Label(root, text=text, fg=color, bg=BG, anchor="w",
                            font=("Segoe UI", size, "bold" if bold else "normal"))
            item.grid(row=row, column=0, sticky="ew", pady=3)
            return item

        label(0, "BADMINTON    /    TRAINING", 9, ACCENT, True)
        label(1, "Rally Splitter", 24, bold=True)
        label(2, "Choose a video to start. Clips are saved beside the original.", 11, SOFT)
        options = tk.Frame(root, bg=BG)
        options.grid(row=3, sticky="ew", pady=(16, 3))
        tk.Label(options, text="Game scores (optional)", font=("Segoe UI", 11, "bold"),
                 bg=BG, fg=INK).pack(side="left")
        self.score = ttk.Entry(options, width=24, font=("Segoe UI", 11))
        self.score.pack(side="right")
        label(4, "Example  21-18, 19-21, 21-16     |     Leave blank for partial footage.", 10, SOFT)
        self.check = tk.BooleanVar()
        self.toggle = tk.Checkbutton(root, variable=self.check, bg=BG, fg=INK,
            text="Review serves and point endings before export", font=("Segoe UI", 11))
        self.toggle.grid(row=5, sticky="w", pady=(5, 0))
        self.pick = tk.BooleanVar(value=True)
        self.court_box = tk.Checkbutton(root, variable=self.pick, bg=BG, fg=INK,
            text="Other courts are visible: let me mark mine first", font=("Segoe UI", 11))
        self.court_box.grid(row=6, sticky="w")
        self.fast = tk.BooleanVar(value=True)
        self.fast_box = tk.Checkbutton(root, variable=self.fast, bg=BG, fg=INK,
            text="Keep original quality (fast). Untick to convert to H.264", font=("Segoe UI", 11))
        self.fast_box.grid(row=7, sticky="w")
        self.inputs = [self.score, self.toggle, self.court_box, self.fast_box]
        self.corners = None
        self.choose = tk.Button(root, text="Choose video and split", command=self.select,
            font=("Segoe UI", 12, "bold"), bg=ACCENT, fg="white", relief="flat",
            activebackground=INK, activeforeground="white", pady=10, cursor="hand2")
        self.choose.grid(row=8, sticky="ew", pady=(19, 12))
        self.status = label(9, "Ready for MP4 or MOV", 11, bold=True)
        self.bar = ttk.Progressbar(root)
        self.bar.grid(row=10, sticky="ew", pady=8)
        self.open = ttk.Button(root, text="Open clips folder", state="disabled",
                               command=lambda: os.startfile(self.folder))
        self.open.grid(row=11, sticky="w")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def close(self):
        if self.busy:
            self.closing = True
            self.stop.set()
        else:
            self.root.destroy()

    def select(self):
        if self.busy:
            self.stop.set()
            self.choose.config(text="Stopping...", state="disabled")
            return
        path = filedialog.askopenfilename(filetypes=[("Videos", "*.mp4 *.mov *.mkv *.m4v"), ("All files", "*")])
        if path:
            self.start(path)

    def start(self, path):
        try:
            self.expected = score_total(self.score.get())
        except ValueError as exc:
            messagebox.showerror("Game scores", str(exc))
            return
        check, fast, court = self.check.get(), self.fast.get(), None
        if self.pick.get():
            try:
                duration = probe(Path(path), threading.Event())["duration"]
                court = choose_court(self.root, Path(path), duration, self.corners)
            except Exception as exc:
                messagebox.showerror("Rally Splitter", str(exc))
                return
            if court is None:
                return
            self.corners = court or self.corners
        for item in self.inputs:
            item.config(state="disabled")
        self.root.title("Rally Splitter  /  " + Path(path).name)
        self.busy = True
        self.stop.clear()
        self.choose.config(text="Cancel")
        self.open.config(state="disabled")

        def worker():
            try:
                def report(p, s):
                    self.events.put(("progress", p, s))
                motion, hits, duration = analyze(Path(path), self.stop, report, court)
                clips = detect(motion, hits, duration, COURT_LEAD if court else LEAD)
                if check or (self.expected and self.expected != len(clips)):
                    answer = queue.Queue()
                    self.events.put(("review", (Path(path), clips, duration), answer))
                    clips = answer.get()
                    if not clips:
                        raise Cancelled
                folder, clips = export(path, clips, self.stop, report, fast)
                self.events.put(("done", folder, len(clips)))
            except Cancelled:
                self.events.put(("cancel", None, None))
            except Exception as exc:
                self.events.put(("error", None, str(exc)))
        threading.Thread(target=worker).start()

    def poll(self):
        while not self.events.empty():
            kind, value, detail = self.events.get()
            if kind == "progress":
                self.status.config(text=detail)
                self.bar["value"] = min(100, value)
                continue
            if kind == "review":
                answer = []
                try:
                    if not self.stop.is_set():
                        self.status.config(text="Review rally boundaries")
                        answer = review(self.root, *value, self.expected)
                except Exception as exc:
                    messagebox.showerror("Review", str(exc))
                finally:
                    detail.put(answer)
                continue
            for item in self.inputs:
                item.config(state="normal")
            self.busy = False
            if self.closing:
                self.root.destroy()
                return
            self.choose.config(text="Choose video and split", state="normal")
            self.bar["value"] = 0
            if kind == "error":
                self.status.config(text="Could not finish processing")
                messagebox.showerror("Rally Splitter", detail)
            elif kind == "cancel":
                self.status.config(text="Stopped. Finished clips were kept.")
            elif value:
                self.folder = value
                self.open.config(state="normal")
                self.bar["value"] = 100
                note = f"  /  {self.expected} points expected" if self.expected else ""
                self.status.config(text=f"Saved {detail} clips{note} and rallies.csv")
            else:
                self.status.config(text="No sustained movement detected.")
        self.root.after(100, self.poll)


if __name__ == "__main__":
    window = tk.Tk()
    app = App(window)
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_file():
        window.after(100, app.start, sys.argv[1])
    window.mainloop()

