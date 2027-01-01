import ctypes
import os
from pathlib import Path
import queue
import sys
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

try:
    import win11_style as look
except ImportError:  # From source it lies in the folder that all tools share.
    sys.path.append(str(Path(__file__).resolve().parent.parent / "00_shared files"))
    import win11_style as look
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:  # The button still works without it.
    TkinterDnD = None

from pipeline import analyze, awake, export, probe, shortage, writable, Cancelled
from detector import find
from court import choose_court
import feedback
import flags
import language
from language import tr
import updates
from version import VERSION
from rallies import clean_name, clip_names, Rallies
from review import review, score_total
from settings import keep_place, load_settings, save_settings

READY = "Ready for MP4 or MOV. You can also drop the video here."
VIDEOS = ".mp4", ".mov", ".mkv", ".m4v"


def soon(check, wait=.7):
    """The answer of a question about a file, or False if a sleeping or missing disk does not answer quickly."""
    answer = []
    thread = threading.Thread(target=lambda: answer.append(check()), daemon=True)
    thread.start()
    thread.join(wait)
    return bool(answer and answer[0])


class App:
    def __init__(self, root):
        self.root = root
        root.title("Rally Splitter")
        try:
            root.iconbitmap(default=sys.executable if getattr(sys, "frozen", False)
                            else str(Path(__file__).parent / "packaging" / "RallySplitter.ico"))
        except tk.TclError:
            pass
        self.scale = look.setup(root)
        self.events = queue.Queue()
        self.busy = self.closing = False
        self.folder = self.box = self.update = None
        saved = load_settings()
        self.name = tk.StringVar(value=clean_name(str(saved.get("name", "Rally"))))
        self.games = tk.StringVar()
        self.check, self.pick, self.fast = (tk.BooleanVar(value=True) for _ in range(3))
        self.manual = tk.BooleanVar(value=saved.get("manual") is True)
        self.manual.trace_add("write", lambda *_: (save_settings(manual=self.manual.get()), self.ready()))
        self.share = tk.BooleanVar(value=saved.get("share") is not False)
        self.share.trace_add("write", lambda *_: save_settings(share=self.share.get()))
        self.stop = threading.Event()
        self.page = None
        self.flags = {"en": flags.picture(root, flags.britain, self.scale), "zh": flags.picture(root, flags.china, self.scale)}
        self.build()
        keep_place(root, "window")
        updates.clean()
        self.search(quiet=True)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def build(self):
        """The contents of the window, again after a change of the language."""
        root, gap = self.root, round(8 * self.scale)
        if self.page:
            self.page.destroy()
        page = self.page = ttk.Frame(root, padding=gap * 3)
        page.pack(fill="both", expand=True)
        page.columnconfigure(0, weight=1)

        top = ttk.Frame(page)
        top.grid(sticky="ew")
        ttk.Label(top, text="Rally Splitter", font=look.TITLE).pack(side="left")
        for code in reversed(language.NAMES):  # The blue frame marks the language in use.
            edge = look.ACCENT if code == language.current else look.PAGE
            flag = tk.Label(top, image=self.flags[code], bd=0, padx=2, pady=2, bg=look.PAGE, cursor="hand2", takefocus=True,
                            highlightthickness=round(2 * self.scale), highlightbackground=edge, highlightcolor=edge)
            flag.pack(side="right", padx=(gap // 2, 0))
            look.tip(flag, language.NAMES[code])
            for event in ("<Button-1>", "<Return>", "<space>"):
                flag.bind(event, lambda _, code=code: root.after_idle(self.speak, code), add="+")
        ttk.Label(page, text=tr("Cuts a badminton video into one clip per rally."),
                  foreground=look.MUTED).grid(sticky="w", pady=(0, gap * 2))

        def card():
            box = ttk.Frame(page, style="Card.TFrame", padding=gap * 2)
            box.grid(sticky="ew", pady=(0, gap))
            box.columnconfigure(0, weight=1)
            return box

        def field(box, row, title, **options):
            ttk.Label(box, text=title, font=look.STRONG).grid(row=row, column=0, sticky="w")
            note = ttk.Label(box, style="Muted.TLabel")
            note.grid(row=row + 1, column=0, sticky="w", pady=(0, gap if row == 0 else 0))
            entry = ttk.Entry(box, width=26, **options)
            entry.grid(row=row, column=1, rowspan=2, padx=(gap * 3, 0), pady=(0, gap if row == 0 else 0))
            return entry, note

        names = card()
        self.name_box, example = field(names, 0, tr("Clip name"), textvariable=self.name)
        self.score, note = field(names, 2, tr("Game scores (optional)"), textvariable=self.games)
        note.config(text=tr("For example 21-18, 19-21. Leave blank for partial footage."))
        show = lambda *_: example.config(text=tr("Saved as {0}.mp4, {1}.mp4 ...", *clip_names(self.name.get(), 2)))
        for _, trace in self.name.trace_info():
            self.name.trace_remove("write", trace)
        self.name.trace_add("write", show)
        show()

        ttk.Label(names, text=tr("Save clips to"), font=look.STRONG).grid(row=4, column=0, sticky="w", pady=(gap, 0))
        self.where = ttk.Label(names, style="Muted.TLabel")
        self.where.grid(row=5, column=0, sticky="w")
        buttons = ttk.Frame(names, style="Plain.TFrame")
        buttons.grid(row=4, column=1, rowspan=2, sticky="e", pady=(gap, 0))
        self.beside = ttk.Button(buttons, text=tr("Beside the video"), command=lambda: self.save_to(None))
        self.other = ttk.Button(buttons, text=tr("Change..."), command=self.choose_folder)
        self.other.pack(side="right")

        options = card()
        self.inputs = [self.score, self.name_box, self.beside, self.other]
        self.automatic = []  # Switches without a meaning in manual mode.
        for variable, title, detail in (
                (self.manual, "Manual mode", "No search. You mark every rally yourself while you watch the video."),
                (self.check, "Review before export", "Play, select, correct and name the rallies."),
                (self.pick, "Mark my court", "For videos that also show other courts."),
                (self.fast, "Keep original quality", "Fast. Turn off to convert the clips to H.264."),
                (self.share, "Help improve the detection", "You are asked whether to share your corrections.")):
            row = options.grid_size()[1]
            space = (gap if row else 0, 0)
            ttk.Label(options, text=tr(title), font=look.STRONG).grid(row=row, column=0, sticky="w", pady=space)
            ttk.Label(options, text=tr(detail), style="Muted.TLabel").grid(row=row + 1, column=0, sticky="w")
            switch = ttk.Checkbutton(options, variable=variable, style="Switch.TCheckbutton")
            switch.grid(row=row, column=1, rowspan=2, sticky="e", pady=space)
            self.inputs.append(switch)
            if variable in (self.check, self.pick):
                self.automatic.append(switch)
        if feedback.sent():  # Withdrawing must be as easy as agreeing.
            self.forget = ttk.Button(options, text=tr("Delete shared corrections"), command=self.delete_sent)
            self.forget.grid(row=options.grid_size()[1], column=0, sticky="w", pady=(gap, 0))
            self.inputs.append(self.forget)
        self.ready()

        self.choose = ttk.Button(page, text=tr("Choose video and split"), command=self.select, style="Accent.TButton")
        self.choose.grid(sticky="ew", pady=gap, ipady=gap // 2)
        self.status = ttk.Label(page, text=tr(READY))
        self.status.grid(sticky="ew", pady=(gap, 0))
        self.bar = ttk.Progressbar(page)
        self.bar.grid(sticky="ew", pady=gap)
        foot = ttk.Frame(page)
        foot.grid(sticky="ew", pady=(gap, 0))
        self.open = ttk.Button(foot, text=tr("Open clips folder"), state="normal" if self.folder else "disabled",
                               command=lambda: threading.Thread(
                                   target=os.startfile, args=(self.folder,), daemon=True).start())
        self.open.pack(side="left")
        self.renew = ttk.Button(foot, text=tr("Update to {0}", self.update["version"]) if self.update else
                                tr("Check for updates"), command=self.upgrade)
        self.renew.pack(side="right")
        ttk.Label(foot, text=tr("Version {0}", VERSION), style="Muted.TLabel").pack(side="right", padx=gap)
        saved = load_settings().get("folder")
        self.save_to(saved if isinstance(saved, str) and saved else None)
        root.update_idletasks()
        root.minsize(page.winfo_reqwidth(), page.winfo_reqheight())
        try:
            TkinterDnD.require(root)
            page.drop_target_register(DND_FILES)
            page.dnd_bind("<<Drop>>", self.drop)
        except (AttributeError, RuntimeError, tk.TclError):
            self.status.config(text=tr("Ready for MP4 or MOV"))

    def ready(self):
        """Everything can be changed again, except what the manual mode does not use."""
        for item in self.inputs:
            item.config(state="disabled" if self.busy or self.manual.get() and item in self.automatic else "normal")

    def speak(self, code):
        """A flag was chosen. Not while a video is processed."""
        if code != language.current and not self.busy:
            save_settings(language=code)
            language.use(code)
            self.build()

    def search(self, quiet):
        """Ask GitHub for a newer version in the background."""
        def task():
            try:
                self.events.put(("update", updates.newer(), quiet))
            except Exception:
                self.events.put(("update", False, quiet))
        threading.Thread(target=task, daemon=True).start()

    def upgrade(self):
        if self.busy:
            return
        if not self.update:
            self.search(quiet=False)
        elif not updates.installed():
            webbrowser.open(updates.PAGE)
        elif messagebox.askokcancel("Rally Splitter", tr(
                "Install version {0} now?\n\nRally Splitter closes and starts again. Your clips and settings are kept.",
                self.update["version"])):
            self.busy = True
            self.stop.clear()
            for item in (*self.inputs, self.choose, self.renew):
                item.config(state="disabled")

            def progress(share):
                if self.stop.is_set():
                    raise Cancelled
                self.events.put(("progress", 100 * share, tr("Downloading the new version")))

            def task():
                try:
                    self.events.put(("setup", updates.download(self.update, progress), None))
                except Cancelled:
                    self.events.put(("cancel", None, None))
                except Exception as exc:
                    self.events.put(("error", None, tr("The update failed. {0}", exc)))
            threading.Thread(target=task, daemon=True).start()

    def close(self):
        review_window = next((w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)), None)
        if review_window:  # Its own buttons decide, otherwise the corrections would be lost.
            review_window.deiconify()
            review_window.lift()
            review_window.focus_force()
        elif self.busy:
            self.closing = True
            self.stop.set()
            self.status.config(text=tr("Stopping..."))
            self.choose.config(text=tr("Stopping..."), state="disabled")
            self.root.after(8000, self.give_up)
        else:
            self.root.destroy()

    def give_up(self):
        """A disk or driver does not answer. Windows then ends FFmpeg together with this program."""
        self.root.destroy()
        os._exit(1)

    def delete_sent(self):
        self.forget.config(state="disabled")
        feedback.delete_sent(self.root, self.refresh)

    def refresh(self):
        """Show a changed setting."""
        self.share.set(load_settings().get("share") is not False)
        if not self.busy:
            status = self.status["text"]
            self.build()
            self.status.config(text=status)

    def working(self, on):
        """A moving bar as long as the share that is done is unknown."""
        self.bar.stop()
        self.bar.config(mode="indeterminate" if on else "determinate", value=0)
        if on:
            self.bar.start(15)

    def save_to(self, folder):
        self.target = folder
        save_settings(folder=folder)
        if folder:
            self.where.config(text=folder if len(folder) < 44 else folder[:3] + "..." + folder[-37:])
            self.beside.pack(side="right", padx=(0, 6))
        else:
            self.where.config(text=tr("A new folder beside the video"))
            self.beside.pack_forget()

    def choose_folder(self):
        start = self.target or Path(str(load_settings().get("video", ""))).parent
        folder = filedialog.askdirectory(title=tr("Save clips to"), mustexist=True,
                                         **({"initialdir": str(start)} if Path(start).is_absolute() else {}))
        if folder and not self.busy:
            self.save_to(str(Path(folder)))

    def select(self):
        if self.busy:
            self.stop.set()
            self.choose.config(text=tr("Stopping..."), state="disabled")
            return
        last = Path(str(load_settings().get("video", "")))
        start = {}
        if last.name and soon(last.parent.is_dir):
            start["initialdir"] = str(last.parent)
            if soon(last.is_file):
                start["initialfile"] = last.name
        path = filedialog.askopenfilename(**start, filetypes=[(tr("Videos"), " ".join("*" + kind for kind in VIDEOS)), (tr("All files"), "*")])
        if path and not self.busy:
            self.start(path)

    def drop(self, event):
        """A video dropped onto the window counts as chosen."""
        files = [Path(name) for name in self.root.tk.splitlist(event.data)]
        # A file window or message disables this window. The court window is a Toplevel.
        if (self.busy or any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children())
                or not ctypes.windll.user32.IsWindowEnabled(int(self.root.frame(), 16))):
            return "refuse_drop"
        if len(files) != 1 or not soon(files[0].is_file) or files[0].suffix.lower() not in VIDEOS:
            self.status.config(text=tr("Drop one MP4 or MOV video."))
            return "refuse_drop"
        self.root.after(50, self.start, str(files[0]))  # Explorer waits until this function returns.
        return event.action

    def start(self, path):
        save_settings(video=str(Path(path).absolute()))
        try:
            self.expected = score_total(self.games.get())
        except ValueError as exc:
            messagebox.showerror(tr("Game scores"), str(exc))
            return
        target = self.target or str(Path(path).absolute().parent)
        base = self.name.get()
        save_settings(name=base)
        check, fast, pick, expected, manual = (self.check.get(), self.fast.get(), self.pick.get(), self.expected,
                                               self.manual.get())

        def task():
            if not writable(target):  # Before the work, not after it: the disk may be missing or read-only.
                raise OSError(tr("Clips cannot be saved in\n{0}\n\nChoose another folder with the button beside "
                                 "\"Save clips to\".", target))
            info, court, message, left_out, mine = probe(Path(path), self.stop), None, None, [], None
            duration = info["duration"]
            if manual:
                video = [Path(path).name, Path(path).stat().st_size, round(duration, 1)]
                clips, rows = self.ask("review", (Path(path), [], info, base, video))
                if not clips:
                    self.events.put(("idle", None, tr("Your marks are kept. Choose the video again to continue.")
                                     if rows else None))
                    return
                mine = Path(path), info, rows
            else:
                if pick:
                    court = self.ask("court", (Path(path), duration))
                    if court is None:
                        self.events.put(("idle", None, None))
                        return
                cues = {}
                motion, hits, duration = analyze(Path(path), self.stop, self.report, court, info, cues)
                clips = find(motion, hits, duration, court, cues)
                if check or (expected and expected != sum(clip[2] for clip in clips)):
                    detected = [tuple(clip) for clip in clips]
                    clips, rows = self.ask("review", (Path(path), clips, info, base, None))
                    if not clips:
                        raise Cancelled
                    if any(feedback.changes(detected, rows).values()):
                        message = feedback.report(motion, hits, duration, court, detected, rows)
                else:
                    unsure = sum(not clip[2] for clip in clips)
                    if unsure:
                        left_out.append(tr("{0} unsure parts left out, turn on the review to see them", unsure))
                    clips = [clip[:2] for clip in clips if clip[2]]
                    clips = [(a, b, name) for (a, b), name in zip(clips, clip_names(base, len(clips)))]
            names = [name for start, end, name in clips]
            clips = [(start, end) for start, end, name in clips]
            where = target
            while fast and clips and (lack := shortage(path, clips, duration, where)):
                other = self.ask("space", lack)  # The corrections must not be lost for this.
                if not other:
                    break  # As many as fit.
                if writable(other):
                    where = other
            folder, clips = export(path, clips, self.stop, self.report, fast, names, where, info)
            self.events.put(("done", folder, (len(clips), left_out, message, mine)))
        self.run(task)

    def run(self, task):
        """Work in the background. Everything that reads the disk happens there, so the window always answers."""
        self.busy = True
        self.ready()
        self.renew.config(state="disabled")
        self.stop.clear()
        self.choose.config(text=tr("Cancel"))
        self.open.config(state="disabled")
        self.status.config(text=tr("Reading video details"))
        self.working(True)

        def worker():
            try:
                awake(True)
                task()
            except Cancelled as exc:
                self.events.put(("cancel", *exc.saved))
            except Exception as exc:
                self.events.put(("error", None, str(exc)))
        threading.Thread(target=worker).start()

    def report(self, percent, text):
        self.events.put(("progress", percent, text))

    def ask(self, kind, value):
        """Called by the background work: let the user decide in the window. The PC may sleep meanwhile."""
        answer = queue.Queue()
        self.events.put((kind, value, answer))
        awake(False)
        value = answer.get()
        awake(True)
        return value

    def measure(self, path, info, rows):
        """After manual mode: marks help the developer only together with the movement in the video."""
        saved = self.status["text"]

        def task():
            data, note = None, saved
            try:
                court = self.ask("court", (path, info["duration"]))
                if court is not None:
                    cues = {}
                    motion, hits, duration = analyze(path, self.stop, self.report, court, info, cues)
                    found = [tuple(clip) for clip in find(motion, hits, duration, court, cues)]
                    data = feedback.report(motion, hits, duration, court, found, rows, manual=True)
            except Cancelled:
                pass
            except Exception as exc:  # The clips are saved all the same.
                note = f"{saved}  /  {exc}"
            self.events.put(("share", data, note))
        self.run(task)

    @staticmethod
    def kept_marks():
        kept = load_settings().get("marks")
        return [k for k in kept if isinstance(k, dict) and {"video", "rows"} <= set(k)] if isinstance(kept, list) else []

    def keep_marks(self, video, rows):
        """The last ten videos that were marked by hand."""
        others = [kept for kept in self.kept_marks() if kept["video"] != video]
        save_settings(marks=[{"video": video, "rows": rows}, *others[:9]])

    def marks(self, video):
        """The rallies that were marked by hand in this video before, if the user wants to go on with them."""
        rows = next((kept["rows"] for kept in self.kept_marks() if kept["video"] == video), None)
        if (isinstance(rows, list) and rows and all(isinstance(r, dict) and set(r) == set(Rallies.row(0, 1)) for r in rows)
                and messagebox.askyesno("Rally Splitter", tr(
                    "You marked rallies in this video before: {0}.\n\nContinue with them? With No you start with an empty "
                    "list.", len(rows)))):
            return rows
        return []

    def poll(self):
        while not self.events.empty():
            kind, value, detail = self.events.get()
            if kind == "progress":
                if str(self.bar["mode"]) != "determinate":
                    self.working(False)
                self.status.config(text=detail)
                self.bar["value"] = min(100, value)
                continue
            if kind == "court":
                court = None
                self.working(False)
                try:
                    if not self.stop.is_set():
                        court, self.box = choose_court(self.root, *value, self.box)
                        self.status.config(text=tr("Watching the court"))
                except Exception as exc:
                    messagebox.showerror("Rally Splitter", str(exc))
                finally:
                    detail.put(court)
                continue
            if kind == "update":
                if value:
                    self.update = value
                    self.renew.config(text=tr("Update to {0}", value["version"]))
                elif not detail:
                    messagebox.showinfo("Rally Splitter", tr("GitHub cannot be reached. Try again later.")
                                        if value is False else tr("Version {0} is the newest version.", VERSION))
                continue
            if kind == "setup" and self.closing:
                kind = "cancel"
            if kind == "setup":
                try:
                    updates.install(value)
                    self.root.destroy()
                    return
                except OSError as exc:
                    kind, detail = "error", tr("The update failed. {0}", exc)
            if kind == "space":
                other = None
                try:
                    if not self.stop.is_set() and messagebox.askyesno("Rally Splitter", tr(
                            "The clips need about {0} GB, but only {1} GB are free.\n\nChoose another folder? "
                            "With No, as many clips as fit are saved.", *value)):
                        other = filedialog.askdirectory(title=tr("Save clips to"), mustexist=True)
                finally:
                    detail.put(other)
                continue
            if kind == "review":
                answer, rows = [], []
                try:
                    if not self.stop.is_set():
                        self.status.config(text=tr("Review rally boundaries"))
                        path, clips, info, base, video = value
                        if video:
                            clips = self.marks(video)
                        answer, base, rows = review(self.root, path, clips, info, self.expected, base, video and (
                            lambda rows: self.keep_marks(video, rows)))
                        if answer:
                            self.name.set(base)
                            save_settings(name=base)
                except Exception as exc:
                    messagebox.showerror(tr("Review"), str(exc))
                finally:
                    detail.put((answer, rows))
                continue
            self.busy = False
            self.ready()
            if self.closing:
                self.root.destroy()
                return
            self.choose.config(text=tr("Choose video and split"), state="normal")
            self.renew.config(state="normal")
            self.working(False)
            if kind == "idle":
                self.status.config(text=detail or tr(READY))
            elif kind == "share":
                self.status.config(text=detail)
                if value:
                    feedback.ask(self.root, value, self.refresh)
            elif kind == "error":
                self.status.config(text=tr("Could not finish processing"))
                messagebox.showerror("Rally Splitter", detail)
            elif kind == "cancel":
                if detail:
                    self.folder = value
                    self.status.config(text=tr("Stopped. Clips already saved: {0}. They stay in the folder.", detail))
                else:
                    self.status.config(text=tr("Stopped. No clips were saved."))
            elif value:
                self.folder = value
                self.bar["value"] = 100
                notes = [tr("{0} points expected", self.expected)] if self.expected else []
                self.status.config(text="  /  ".join([tr("Saved {0} clips", detail[0]), *notes, *detail[1]]))
                if detail[2] and self.share.get():
                    feedback.ask(self.root, detail[2], self.refresh)
                elif detail[3] and self.share.get() and messagebox.askyesno(tr("Share your rallies?"), tr(
                        "You marked the rallies by hand. The developer can use this to find rallies better.\n\nFor this "
                        "the app has to measure the movement in the video now. That takes as long as the automatic search. "
                        "Nothing is sent yet: afterwards you see what would be sent and decide.\n\nMeasure now?")):
                    self.measure(*detail[3])
            else:
                self.status.config(text=tr("No sustained movement detected."))
            self.open.config(state="normal" if self.folder and not self.busy else "disabled")
        self.root.after(100, self.poll)


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Sharp picture on scaled screens.
    except (AttributeError, OSError):
        pass
    window = tk.Tk()
    app = App(window)
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_file():
        window.after(100, app.start, sys.argv[1])
    window.mainloop()

