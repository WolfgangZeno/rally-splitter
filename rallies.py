"""The list of rallies in the review window: edits, selection, names and undo. No GUI."""
import copy
import re

from language import tr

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
    def __init__(self, clips, duration, base="Rally"):
        self.duration, self.base = duration, base
        # A clip may carry a third value: False if it is probably not a rally, "first" if it is the rally
        # that only decides who serves. Both are listed but not selected.
        self.rows = [self.row(a, b, keep=kind == [True], sure=kind == [True], first=kind == ["first"])
                     for a, b, kind in ([a, b, kind or [True]] for a, b, *kind in clips)]
        self.index = next((i for i, row in enumerate(self.rows) if row["keep"]), 0)
        self.past, self.future = [], []

    @staticmethod
    def row(start, end, name=None, keep=True, sure=True, first=False):
        return {"start": start, "end": end, "name": name, "keep": keep, "sure": sure, "first": first,
                "a_set": False, "b_set": False}  # Start and end chosen by the user, for the feedback.

    @property
    def current(self):
        return self.rows[self.index] if self.rows else None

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

    def edit(self, action, t):
        """Change the current rally at time t. False if this is not possible there."""
        i, row, rows = self.index, self.current, self.rows
        lower = rows[i-1]["end"] if i else 0
        upper = rows[i+1]["start"] if i+1 < len(rows) else self.duration
        if action == "start" and row and lower <= t <= row["end"] - .1:
            self.remember()
            self.current.update(start=t, a_set=True)
        elif action == "end" and row and row["start"] + .1 <= t <= upper:
            self.remember()
            self.current.update(end=t, b_set=True)
        elif action == "split" and row and row["start"] + .1 <= t <= row["end"] - .1:
            self.remember()
            self.rows[i:i+1] = [{**row, "end": t, "b_set": True}, {**row, "start": t, "a_set": True, "name": None}]
            self.index = i + 1
        elif action == "merge" and i+1 < len(rows):
            self.remember()
            self.rows[i:i+2] = [{**row, "end": rows[i+1]["end"], "b_set": rows[i+1]["b_set"], "keep": True, "sure": True, "first": False}]
        elif action == "remove" and row:
            self.remember()
            self.rows.pop(i)
            self.index = max(0, min(i, len(self.rows) - 1))
        elif (action == "add" and t + .1 <= self.duration
              and all(t >= r["end"] or t + .1 <= r["start"] for r in rows)):
            self.remember()
            i = sum(r["end"] <= t for r in rows)
            end = min(t + 5, rows[i]["start"] if i < len(rows) else self.duration)
            self.rows.insert(i, {**self.row(t, end), "a_set": True})
            self.index = i
        else:
            return False
        return True

    def names(self):
        """The file name of every row, None for rows that are not exported."""
        kept = [row for row in self.rows if row["keep"]]
        names = iter(clip_names(self.base, len(kept), [row["name"] for row in kept]))
        return [next(names) if row["keep"] else None for row in self.rows]

    def result(self):
        return [(row["start"], row["end"], name) for row, name in zip(self.rows, self.names()) if name]
