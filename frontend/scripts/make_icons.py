"""Generate placeholder PWA icons (navy tile + white starburst) with only the standard library.

Replace public/icons/*.png with the official Venxr logo files when the mentor shares them.
Run: python scripts/make_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

NAVY = (5, 5, 69)
WHITE = (255, 255, 255)
SKY = (131, 194, 248)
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
    """`scale` shrinks the mark for maskable icons (safe zone)."""
    c = size / 2
    r = size * 0.30 * scale
    thick = size * 0.055 * scale
    spokes = []
    for k in range(4):  # 8-point starburst like the Venxr mark
        a = math.pi * k / 4
        spokes.append((c - r * math.cos(a), c - r * math.sin(a), c + r * math.cos(a), c + r * math.sin(a)))
    ss = 3
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            hits = 0
            sky = 0
            for sy in range(ss):
                for sx in range(ss):
                    px, py = x + (sx + 0.5) / ss, y + (sy + 0.5) / ss
                    if any(seg_dist(px, py, *s) <= thick / 2 for s in spokes):
                        hits += 1
                    elif math.hypot(px - c, py - c) <= thick * 0.9:
                        sky += 1
            n = ss * ss
            col = []
            for i in range(3):
                v = (NAVY[i] * (n - hits - sky) + WHITE[i] * hits + SKY[i] * sky) / n
                col.append(int(round(v)))
            row.append(tuple(col))
        rows.append(row)
    return rows


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, scale in [("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0),
                              ("maskable-512.png", 512, 0.72), ("apple-touch-icon.png", 180, 0.9)]:
        png(OUT / name, size, render(size, scale))
        print("wrote", name)
