"""Small flags for the choice of the language. Windows has no flag characters, so they are drawn here."""
import math

BLUE, RED, WHITE = (1, 33, 105), (200, 16, 46), (255, 255, 255)
CHINA_RED, YELLOW = (238, 28, 37), (255, 222, 0)


def star(cx, cy, radius, angle):
    """Corners of a five-pointed star. One point looks towards angle."""
    return [(cx + r * math.cos(angle + k * math.pi / 5), cy + r * math.sin(angle + k * math.pi / 5))
            for k in range(10) for r in [radius if k % 2 == 0 else radius * .382]]


STARS = [star(5, 5, 3, -math.pi / 2)] + [star(x, y, 1, math.atan2(5 - y, 5 - x))
                                        for x, y in ((10, 2), (12, 4), (12, 7), (10, 9))]


def inside(x, y, corners):
    hit = False
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def china(x, y):
    """Colour at a point of a 30 x 20 flag."""
    return YELLOW if x < 14 and y < 11 and any(inside(x, y, corners) for corners in STARS) else CHINA_RED


def britain(x, y):
    """Colour at a point of a 30 x 20 flag."""
    dx, dy = abs(x - 15), abs(y - 10)
    if dx < 2 or dy < 2:
        return RED
    if dx < 3.4 or dy < 3.4:
        return WHITE
    # Distance from the diagonal of this quarter, positive towards the top or bottom edge.
    side = (dy * 15 - dx * 10) / math.hypot(15, 10)
    if (x < 15) == (y < 10):
        side = -side
    return RED if 0 < side < 1.3 else WHITE if abs(side) < 2 else BLUE


def picture(root, colour, scale=1):
    """A 30 x 20 flag as a Tk image, with smooth edges."""
    import tkinter as tk
    w, h, fine = round(30 * scale), round(20 * scale), 4
    rows = []
    for row in range(h):
        line = []
        for column in range(w):
            dots = [colour((column + (i + .5) / fine) * 30 / w, (row + (j + .5) / fine) * 20 / h)
                    for i in range(fine) for j in range(fine)]
            line.append("#%02x%02x%02x" % tuple(round(sum(part) / len(dots)) for part in zip(*dots)))
        rows.append("{" + " ".join(line) + "}")
    image = tk.PhotoImage(master=root, width=w, height=h)
    image.put(" ".join(rows))
    return image
