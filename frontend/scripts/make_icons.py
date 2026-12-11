"""Generate Venxr PWA icons from the supplied curved mark with the Python standard library.

Run: python scripts/make_icons.py
"""
import struct
import zlib
from pathlib import Path

WHITE = (255, 255, 255)
PUBLIC = Path(__file__).resolve().parent.parent / "public"
SOURCE = PUBLIC / "venxr-logo.png"
OUT = PUBLIC / "icons"


def png(path: Path, size: int, pixels) -> None:
    raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in pixels)
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(data)


def read_rgba(path: Path) -> tuple:
    data = path.read_bytes()
    position = 8
    compressed = bytearray()
    width = height = bit_depth = color_type = None
    while position < len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        chunk = data[position + 8:position + 8 + length]
        position += length + 12
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6):
        raise ValueError(f"Unsupported logo PNG format: {bit_depth}-bit color type {color_type}")

    source_bpp = 4 if color_type == 6 else 3
    stride = width * source_bpp
    raw = zlib.decompress(compressed)
    previous = bytearray(stride)
    pixels = []
    offset = 0
    for _ in range(height):
        filter_type = raw[offset]
        scanline = bytearray(raw[offset + 1:offset + 1 + stride])
        offset += stride + 1
        for index in range(stride):
            left = scanline[index - source_bpp] if index >= source_bpp else 0
            above = previous[index]
            upper_left = previous[index - source_bpp] if index >= source_bpp else 0
            if filter_type == 1:
                scanline[index] = (scanline[index] + left) & 255
            elif filter_type == 2:
                scanline[index] = (scanline[index] + above) & 255
            elif filter_type == 3:
                scanline[index] = (scanline[index] + (left + above) // 2) & 255
            elif filter_type == 4:
                estimate = left + above - upper_left
                distances = (abs(estimate - left), abs(estimate - above), abs(estimate - upper_left))
                predictor = left if distances[0] <= distances[1] and distances[0] <= distances[2] else (
                    above if distances[1] <= distances[2] else upper_left
                )
                scanline[index] = (scanline[index] + predictor) & 255
            elif filter_type != 0:
                raise ValueError(f"Unsupported PNG filter: {filter_type}")
        for index in range(0, stride, source_bpp):
            pixel = tuple(scanline[index:index + 3])
            pixels.append(pixel + ((scanline[index + 3],) if source_bpp == 4 else (255,)))
        previous = scanline
    return width, height, pixels


def render(size: int, scale: float, source: tuple) -> list:
    """Scale and composite the original curved mark while preserving its safe zone."""
    source_width, source_height, source_pixels = source
    draw_size = size * scale
    offset = (size - draw_size) / 2
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            local_x, local_y = x + 0.5 - offset, y + 0.5 - offset
            if local_x < 0 or local_y < 0 or local_x >= draw_size or local_y >= draw_size:
                row.append(WHITE)
                continue
            source_x = max(0, min(source_width - 1, local_x / draw_size * source_width - 0.5))
            source_y = max(0, min(source_height - 1, local_y / draw_size * source_height - 0.5))
            x0, y0 = int(source_x), int(source_y)
            x1, y1 = min(source_width - 1, x0 + 1), min(source_height - 1, y0 + 1)
            fx, fy = source_x - x0, source_y - y0
            colors = []
            for channel in range(4):
                top = source_pixels[y0 * source_width + x0][channel] * (1 - fx) \
                    + source_pixels[y0 * source_width + x1][channel] * fx
                bottom = source_pixels[y1 * source_width + x0][channel] * (1 - fx) \
                    + source_pixels[y1 * source_width + x1][channel] * fx
                colors.append(top * (1 - fy) + bottom * fy)
            alpha = colors[3] / 255
            row.append(tuple(round(colors[channel] * alpha + WHITE[channel] * (1 - alpha)) for channel in range(3)))
        rows.append(row)
    return rows


if __name__ == "__main__":
    source = read_rgba(SOURCE)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, scale in [("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0),
                              ("maskable-512.png", 512, 0.72), ("apple-touch-icon.png", 180, 0.9)]:
        png(OUT / name, size, render(size, scale, source))
        print("wrote", name)
