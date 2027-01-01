"""Corrections from the review for the developer, only after the user agreed for this video.

The report holds the listed values and nothing else: no video, picture, sound, name or path."""
import json
from pathlib import Path
import re
import secrets
import subprocess as sp
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import urllib.error
import urllib.request

try:
    import win11_style as look
except ImportError:  # From source it lies in the folder that all tools share.
    sys.path.append(str(Path(__file__).resolve().parent.parent / "00_shared files"))
    import win11_style as look

from language import tr
from settings import load_settings, save_settings
from version import VERSION

ADDRESS = "https://rally-reports.rally-splitter.workers.dev"  # Receives the reports, see evaluation/receiver.js.
CONSENT = 2  # Number of the consent text. Raise it when the text or the contents change.


def changes(detected, rows):
    """What the user corrected, worked out from the lists before and after the review."""
    inside = lambda a, b: min(a[1], b[1]) - max(a[0], b[0]) > .5 * min(a[1] - a[0], b[1] - b[0])
    spans = [(row["start"], row["end"]) for row in rows]
    sources = [[d for d in detected if inside(d, s)] for s in spans]
    parts = [[s for s in spans if inside(d, s)] for d in detected]
    return {"merged": sum(len(s) > 1 for s in sources), "split": sum(len(p) > 1 for p in parts),
            "added": sum(not s for s in sources), "removed": sum(not p for p in parts),
            "moved": sum(len(s) == 1 and any(len(p) == 1 and p[0] == span for p in parts) and (row["a_set"] or row["b_set"])
                         for row, span, s in zip(rows, spans, sources)),
            "selected": sum(row["keep"] != row["sure"] for row in rows)}


def report(motion, hits, duration, court, detected, rows, manual=False):
    """The only place that decides what is sent. Never copy rows, settings or error texts into it."""
    number = lambda value: round(float(value), 2)
    return {"format": 1, "id": secrets.token_hex(16), "consent": CONSENT, "app": VERSION,
            "platform": "windows manual" if manual else "windows",
            "duration": number(duration), "court": bool(court),
            "motion": [number(v) for v in motion], "hits": [] if court else [number(v) for v in hits],
            "detected": [[number(a), number(b), bool(sure)] for a, b, sure in detected],
            "final": [{"start": number(r["start"]), "end": number(r["end"]), "selected": bool(r["keep"]),
                       "start_set": bool(r["a_set"]), "end_set": bool(r["b_set"])} for r in rows],
            "changes": changes(detected, rows), "complete": False}


def packed(data):
    return json.dumps(data, separators=(",", ":")).encode()


def request(method, number, body=None):
    asked = urllib.request.Request(f"{ADDRESS.rstrip('/')}/{number}", body, method=method,
                                   headers={"User-Agent": "RallySplitter", "Content-Type": "application/json"})
    with urllib.request.urlopen(asked, timeout=20) as reply:
        reply.read(1000)


def sent():
    """Numbers of the reports that were sent from this PC."""
    found = load_settings().get("reports")
    return [n for n in found if isinstance(n, str) and re.fullmatch("[0-9a-f]{32}", n)] if isinstance(found, list) else []


def background(widget, task, done):
    """Run task in a thread, then done(error or None) in the window."""
    result = []

    def work():
        try:
            task()
            result.append(None)
        except Exception as exc:
            result.append(exc)

    def check():
        if result:
            done(result[0])
        else:
            widget.after(100, check)
    threading.Thread(target=work, daemon=True).start()
    check()


def delete_sent(root, done):
    """Withdraw the consent: delete everything that was sent from this PC."""
    def task():
        for number in sent():
            request("DELETE", number)
            save_settings(reports=[n for n in sent() if n != number])

    def finished(error):
        messagebox.showinfo("Rally Splitter", tr("The sent corrections could not be deleted. Try again later.")
                            if error else tr("The sent corrections were deleted."))
        done()
    background(root, task, finished)


def save_file(data):
    """Write the report to the Downloads folder and show it there."""
    folder = Path.home() / "Downloads"
    path = (folder if folder.is_dir() else Path.home()) / f"rally-report-{data['id'][:8]}.json"
    path.write_bytes(packed(data))
    sp.Popen(f'explorer /select,"{path}"')
    return path


def show(parent, data):
    """Everything that is in the report, as it is sent."""
    win = tk.Toplevel(parent)
    win.title(tr("What is sent"))
    scale = win.winfo_fpixels("1i") / 96
    win.geometry(f"{int(640 * scale)}x{int(560 * scale)}")
    text = tk.Text(win, wrap="word", font=("Consolas", 10), relief="flat", padx=12, pady=12)
    bar = ttk.Scrollbar(win, command=text.yview)
    text.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    text.insert("1.0", "{\n" + ",\n".join(f'"{key}": {json.dumps(value)}' for key, value in data.items()) + "\n}")
    text.configure(state="disabled")
    win.transient(parent)
    win.grab_set()
    win.bind("<Escape>", lambda e: win.destroy())
    parent.wait_window(win)
    if parent.winfo_exists():
        parent.grab_set()


def ask(root, data, done=lambda: None):
    """Ask whether the corrections may be shared. Nothing leaves the PC before the button is pressed."""
    win = tk.Toplevel(root)
    win.title("Rally Splitter")
    win.resizable(False, False)
    win.transient(root)
    scale = win.winfo_fpixels("1i") / 96
    gap = round(8 * scale)
    page = ttk.Frame(win, padding=gap * 3)
    page.pack()
    wide = round(470 * scale)
    manual = data["platform"] == "windows manual"
    ttk.Label(page, text=tr("Share your rallies?" if manual else "Share your corrections?"), font=look.SUBTITLE).pack(anchor="w")
    names = {"merged": "{0} merged", "split": "{0} split", "added": "{0} added", "removed": "{0} removed",
             "moved": "{0} with a new start or end", "selected": "{0} selected or deselected"}
    done_ = ", ".join(tr(text, data["changes"][key]) for key, text in names.items() if data["changes"][key])
    for text, style in (
            (tr("You marked {0} rallies by hand. The developer can use this to find rallies better.", len(data["final"]))
             if manual else
             tr("You corrected the rallies: {0}. The developer can use this to find rallies better.", done_), "TLabel"),
            (tr("Shared: how much moved on the court (5 numbers per second), the times of racket hits, the length of the "
                "video, whether a court was marked, the rallies that the app finds itself, the rallies you marked, your answer "
                "below, the version of the app and a random number." if manual else
                "Shared: how much moved on the court (5 numbers per second), the times of racket hits, the length of the "
                "video, whether a court was marked, the rallies found, your corrections, your answer below, the version of the "
                "app and a random number.") + "\n" +
             tr("Not shared: the video, pictures, sound, names of files or clips, or anything about you."), "Muted.TLabel"),
            (tr("It is voluntary and used only to improve the app. It is stored for the developer at Cloudflare in the EU, "
                "for two years at most. You can delete it earlier in the main window."), "Muted.TLabel")):
        ttk.Label(page, text=text, style=style, wraplength=wide, justify="left").pack(anchor="w", pady=(gap, 0))
    whole, never = tk.BooleanVar(win, False), tk.BooleanVar(win, False)
    for variable, text in ((whole, "I checked the whole video: every rally is selected, and nothing else."),
                           (never, "Do not ask again")):
        ttk.Checkbutton(page, text=tr(text), variable=variable).pack(anchor="w", pady=(gap, 0))
    note = ttk.Label(page, foreground=look.WARNING, wraplength=wide, justify="left")
    note.pack(anchor="w", pady=(gap, 0))
    foot = ttk.Frame(page)
    foot.pack(fill="x", pady=(gap, 0))

    def filled():
        return {**data, "complete": whole.get()}

    def leave():
        if never.get():
            save_settings(share=False)
        win.destroy()
        done()

    def save():
        try:
            save_file(filled())
        except OSError as exc:
            note.config(text=str(exc))
            return
        leave()

    def send():
        for item in buttons:
            item.config(state="disabled")
        note.config(text=tr("Sending..."))
        body = filled()

        def finished(error):
            if not win.winfo_exists():
                return
            if error is None:
                messagebox.showinfo("Rally Splitter", tr("Thank you. The data was sent."), parent=win)
                leave()
                return
            for item in buttons:
                item.config(state="normal")
            note.config(text=tr("Sending did not work. Try again, or save a file and give it to the person who gave you the app."))
            if len(buttons) == 3:
                buttons.append(ttk.Button(foot, text=tr("Save as a file"), command=save))
                buttons[3].pack(side="right", padx=(gap, 0))
        # Kept before sending: if only the answer gets lost, the report can still be deleted.
        if body["id"] not in sent():
            save_settings(reports=sent() + [body["id"]])

        def put():
            try:
                request("PUT", body["id"], packed(body))
            except urllib.error.HTTPError as exc:
                if exc.code != 409:  # It is there already, from an attempt whose answer got lost.
                    raise
        background(root, put, finished)

    buttons = [ttk.Button(foot, text=tr("Send"), command=send),
               ttk.Button(foot, text=tr("No, thanks"), command=leave),
               ttk.Button(foot, text=tr("Show what is sent"), command=lambda: show(win, filled()))]
    for item, side in zip(buttons, ("right", "right", "left")):
        item.pack(side=side, padx=(gap, 0) if side == "right" else 0)
    win.protocol("WM_DELETE_WINDOW", leave)
    win.bind("<Escape>", lambda e: leave())
    win.update_idletasks()
    win.geometry(f"+{max(0, root.winfo_rootx() + (root.winfo_width() - win.winfo_reqwidth()) // 2)}"
                 f"+{max(0, root.winfo_rooty() + gap * 6)}")
    win.grab_set()
    return win
