"""Draw the app icon: RallySplitter.ico for Windows and PNGs for the iPhone web app."""
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).parent


def draw(size):
    big = 1024
    image = Image.new("RGB", (big, big), "#006e59")
    pen = ImageDraw.Draw(image)
    # Shuttlecock: feathers, bands and cork.
    pen.polygon([(250, 200), (774, 200), (600, 660), (424, 660)], fill="white")
    for x in (381, 512, 643):
        pen.line([(x, 200), (512 + (x - 512) * .34, 660)], fill="#006e59", width=22)
    pen.line([(318, 390), (706, 390)], fill="#006e59", width=22)
    pen.pieslice([412, 590, 612, 850], 0, 180, fill="#ffd400")
    pen.rectangle([412, 676, 612, 722], fill="#ffd400")
    return image.resize((size, size), Image.LANCZOS)


draw(256).save(HERE / "RallySplitter.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
for size in (180, 192, 512):
    draw(size).save(HERE.parent / "web" / f"icon-{size}.png")
