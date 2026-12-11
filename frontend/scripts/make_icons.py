"""Generate Venxr PWA icons with only the Python standard library.

Run: python scripts/make_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

NAVY = (5, 5, 69)
WHITE = (255, 255, 255)
OUT = Path(__file__).resolve().parent.parent / "public" / "icons"


def png(path: Path, size: int, pixels) -> None:
    raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in pixels)
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(data)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render(size: int, scale: float) -> list:
    """Render the supplied eight-ray mark; `scale` preserves the maskable safe zone."""
    c = size / 2
    unit = size / 200 * scale
    thick = size * 0.075 * scale
    rays = [
        (120, 60, 141, 2), (84, 60, 68, 27), (60, 78, 3, 56), (79, 113, 28, 134),
        (80, 140, 57, 194), (118, 126, 140, 176), (142, 118, 198, 145), (122, 82, 176, 62),
    ]
    rays = [
        (c + (x1 - 100) * unit, c + (y1 - 100) * unit,
         c + (x2 - 100) * unit, c + (y2 - 100) * unit)
        for x1, y1, x2, y2 in rays
    ]
    ss = 3
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            hits = 0
            for sy in range(ss):
                for sx in range(ss):
                    px, py = x + (sx + 0.5) / ss, y + (sy + 0.5) / ss
                    if any(seg_dist(px, py, *ray) <= thick / 2 for ray in rays):
                        hits += 1
            n = ss * ss
            coverage = hits / n
            row.append(tuple(round(WHITE[i] * (1 - coverage) + NAVY[i] * coverage) for i in range(3)))
        rows.append(row)
    return rows


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, scale in [("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0),
                              ("maskable-512.png", 512, 0.72), ("apple-touch-icon.png", 180, 0.9)]:
        png(OUT / name, size, render(size, scale))
        print("wrote", name)
