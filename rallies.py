"""The list of rallies in the review window: edits, selection, names and undo. No GUI."""
import copy
import re

from language import tr

NEW = 5  # Seconds of a rally that was added, until its end is set.
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10))}


def time_text(seconds, short=False):
    """83.46 -> 1 min 23 s. short leaves out 0 min."""
    minutes, rest = divmod(round(seconds), 60)
    return tr("{0} s", rest) if short and not minutes else tr("{0} min {1} s", minutes, rest)


def clean_name(text, fallback="Rally"):
    """A file name that Windows accepts, without extension."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")[:80].strip(" .")
    if text.split(".")[0].strip().upper() in RESERVED:
        text = "_" + text
    return text or fallback


def clip_names(base, count, own=()):
    """Names for count clips. own holds a name or None per clip. No name occurs twice."""
    base, width = clean_name(base), max(3, len(str(count)))
    names, used = [], set()
    for i in range(count):
        wanted = own[i] if i < len(own) and own[i] else f"{base}_{i+1:0{width}d}"
        name, n = wanted, 2
        while name.casefold() in used:
            name, n = f"{wanted} ({n})", n + 1
        used.add(name.casefold())
        names.append(name)
    return names


class Rallies:
    def __init__(self, clips, duration, base="Rally", manual=False):
        """clips are [start, end, sure], or in manual mode the rows of an earlier review."""
        self.duration, self.base, self.manual = duration, base, manual
        # What is probably not a rally is listed but not selected.
        self.rows = [dict(row) for row in clips] if manual else [
            self.row(a, b, keep=all(sure), sure=all(sure)) for a, b, *sure in clips]
        self.index = next((i for i, row in enumerate(self.rows) if row["keep"]), 0)
        self.past, self.future = [], []

    @staticmethod
    def row(start, end, name=None, keep=True, sure=True):
        return {"start": start, "end": end, "name": name, "keep": keep, "sure": sure,
                "a_set": False, "b_set": False}  # Start and end chosen by the user, for the feedback.

    @property
    def current(self):
        return self.rows[self.index] if self.rows else None

    def follow(self, t):
        """The rally at time t becomes the current one. Between two rallies the last one stays. True if it changed."""
        row = self.current
        if row and row["start"] - .02 <= t <= row["end"] + .02:
            return False  # Also at its very end, where the next one may begin.
        hit = next((i for i, r in enumerate(self.rows) if r["start"] <= t < r["end"]), self.index)
        changed, self.index = hit != self.index, hit
        return changed

    def remember(self):
        self.past.append((copy.deepcopy(self.rows), self.index))
        self.future.clear()

    def undo(self):
        return self.travel(self.past, self.future)

    def redo(self):
        return self.travel(self.future, self.past)

    def travel(self, source, target):
        if not source:
            return False
        target.append((self.rows, self.index))
        self.rows, self.index = source.pop()
        return True

    def keep(self, value, i=None):
        """Select or deselect one rally, or all of them."""
        rows = self.rows if i is None else [self.rows[i]]
        if any(row["keep"] != value for row in rows):
            self.remember()
            for row in self.rows if i is None else [self.rows[i]]:
                row["keep"] = value

    def rename(self, i, text):
        """Give one clip its own name. An empty text returns to the numbered name."""
        name = clean_name(text) if text.strip() else None
        if name != self.rows[i]["name"]:
            self.remember()
            self.rows[i]["name"] = name

    def can(self, action, t):
        """Whether edit() is possible at time t. Rallies stay in order and never overlap."""
        i, row, rows = self.index, self.current, self.rows
        if action == "add":
            return t + .1 <= self.duration and all(t >= r["end"] or t + .1 <= r["start"] for r in rows)
        if action == "start":
            return self.served(t) is not None
        if not row:
            return False
        if action == "end":
            return row["start"] + .1 <= t <= (rows[i+1]["start"] if i+1 < len(rows) else self.duration)
        if action == "split":
            return row["start"] + .1 <= t <= row["end"] - .1
        return action == "remove" or action == "merge" and i+1 < len(rows)

    def served(self, t):
        """Index of the rally whose serve can be set at time t, None if there is none.

        Between two rallies that is the next one. In manual mode a serve there begins a new rally (index -1), but up to
        5 s before a rally it is the better start of that one."""
        i, row, rows = self.index, self.current, self.rows
        if all(t >= r["end"] or t <= r["start"] for r in rows):
            after = next((k for k, r in enumerate(rows) if t <= r["start"]), None)
            if self.manual and (after is None or rows[after]["start"] >= t + NEW):
                return -1 if self.can("add", t) else None
            return after
        return i if (rows[i-1]["end"] if i else 0) <= t <= row["end"] - .1 else None

    def one_key(self, t):
        """(index, action) for the key that sets both the serve and the end, None if there is nothing to set.

        Manual mode: first the serve, then the end of that rally. Otherwise what is nearer to time t."""
        row, rows = self.current, self.rows
        if self.manual:
            if row and self.open(row) and self.can("end", t):
                return self.index, "end"
            if self.served(t) is not None and not any(r["start"] < t < r["end"] for r in rows):
                return self.index, "start"  # Also a new rally.
        edges = []  # Only what is possible: two rallies may touch, and then both edges are equally near.
        for i, r in enumerate(rows):
            if (rows[i-1]["end"] if i else 0) <= t <= r["end"] - .1:
                edges.append((abs(t - r["start"]), i, "start"))
            if r["start"] + .1 <= t <= (rows[i+1]["start"] if i+1 < len(rows) else self.duration):
                edges.append((abs(t - r["end"]), i, "end"))
        return min(edges)[1:] if edges else None

    def open(self, row):
        """Manual mode: the end of this rally was not set yet."""
        return self.manual and not row["b_set"]

    def edit(self, action, t):
        """Change the current rally at time t. False if this is not possible there."""
        if not self.can(action, t):
            return False
        self.remember()
        if action == "start":
            served = self.served(t)
            self.index, action = (self.index, "add") if served < 0 else (served, action)
        i, row, rows = self.index, self.current, self.rows
        if action == "start":
            row.update(start=t, a_set=True)
            if self.open(row):
                row["end"] = min(t + NEW, rows[i+1]["start"] if i+1 < len(rows) else self.duration)
        elif action == "end":
            row.update(end=t, b_set=True)
        elif action == "split":
            rows[i:i+1] = [{**row, "end": t, "b_set": True}, {**row, "start": t, "a_set": True, "name": None}]
            self.index = i + 1
        elif action == "merge":
            rows[i:i+2] = [{**row, "end": rows[i+1]["end"], "b_set": rows[i+1]["b_set"], "keep": True, "sure": True}]
        elif action == "remove":
            rows.pop(i)
            self.index = max(0, min(i, len(rows) - 1))
        elif action == "add":
            i = sum(r["end"] <= t for r in rows)
            end = min(t + NEW, rows[i]["start"] if i < len(rows) else self.duration)
            rows.insert(i, {**self.row(t, end), "a_set": True})
            self.index = i
        return True

    def names(self):
        """The file name of every row, None for rows that are not exported."""
        kept = [row for row in self.rows if row["keep"]]
        names = iter(clip_names(self.base, len(kept), [row["name"] for row in kept]))
        return [next(names) if row["keep"] else None for row in self.rows]

    def result(self):
        return [(row["start"], row["end"], name) for row, name in zip(self.rows, self.names()) if name]
