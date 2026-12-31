"""Draw the icons of the installers from the app's own icon, and write them beside this file.

    pip install pillow
    python apps/desktop/packaging/make_icons.py

It reads ``polanon_desktop/static/icon.svg``, made of a rounded square, two open lines and a bar,
and draws those shapes itself, so no SVG library is needed. Run it when that file changes.
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "polanon_desktop" / "static" / "icon.svg"
#: Drawn this many times larger and then reduced, which smooths the edges.
OVERSAMPLING = 4


def _lines(path: str) -> list[list[tuple[float, float]]]:
    """Read the lines of a path that has only M, L, m and l, with or without their letters."""
    if set(re.findall(r"[a-zA-Z]", path)) - set("MLml"):
        sys.exit(f"the icon has a shape this script does not draw: {path}")
    lines: list[list[tuple[float, float]]] = []
    x = y = 0.0
    for letter, rest in re.findall(r"([MmLl])([^MmLl]*)", path):
        numbers = [float(number) for number in re.findall(r"-?\d*\.?\d+", rest)]
        for index in range(0, len(numbers), 2):
            dx, dy = numbers[index : index + 2]
            x, y = (x + dx, y + dy) if letter.islower() else (dx, dy)
            if letter in "Mm" and index == 0:
                lines.append([])
            lines[-1].append((x, y))
    return lines


def draw(size: int, margin: float = 0.0) -> Image.Image:
    """Draw the icon `size` pixels wide, with `margin` of that width left empty on each side."""
    root = ElementTree.parse(SOURCE).getroot()  # noqa: S314 - our own file
    whole = size * OVERSAMPLING
    offset = whole * margin
    scale = (whole - 2 * offset) / float(root.attrib["viewBox"].split()[2])
    image = Image.new("RGBA", (whole, whole), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)

    def at(x: float, y: float) -> tuple[float, float]:
        return offset + x * scale, offset + y * scale

    for shape in root:
        kind = shape.tag.rsplit("}", 1)[-1]
        a = shape.attrib
        if kind == "rect":
            x, y = float(a.get("x", 0)), float(a.get("y", 0))
            corner = at(x + float(a["width"]), y + float(a["height"]))
            pen.rounded_rectangle((*at(x, y), *corner), float(a["rx"]) * scale, fill=a["fill"])
        elif kind == "path":
            radius = float(a["stroke-width"]) * scale / 2
            for line in _lines(a["d"]):
                points = [at(*point) for point in line]
                pen.line(points, fill=a["stroke"], width=round(radius * 2))
                for px, py in points:  # the round ends and corners
                    box = (px - radius, py - radius, px + radius, py + radius)
                    pen.ellipse(box, fill=a["stroke"])
        else:
            sys.exit(f"the icon has a shape this script does not draw: {kind}")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    """Write icon.ico, icon.icns and icon.png."""
    sizes = (16, 24, 32, 48, 64, 128, 256)
    icons = [draw(size) for size in sizes]
    icons[-1].save(
        HERE / "icon.ico", sizes=[(size, size) for size in sizes], append_images=icons[:-1]
    )
    draw(512).save(HERE / "icon.png", optimize=True)
    # macOS leaves room around the square, a tenth of the width on each side.
    draw(1024, margin=0.1).save(HERE / "icon.icns")


if __name__ == "__main__":
    main()
