"""Generate the home-screen PNG icons into frontend/public/icons/.

Standard library only (no Pillow). Run from anywhere:
    python frontend/scripts/make-icons.py

The design is the favicon's box drawn full-bleed on the brand blue, with the
box kept inside the central safe zone so Android's maskable crop never cuts it.
"""
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "public" / "icons"

BG = (0x2F, 0x6F, 0xDE)
BODY = (0xFF, 0xFF, 0xFF)
LID = (0xDB, 0xE6, 0xFB)
HANDLE = (0x2F, 0x6F, 0xDE)

# Shapes in a 0..1 coordinate space: (x, y, w, h, corner radius, colour).
# Same proportions as favicon.svg, scaled into the middle ~56% of the icon.
SHAPES = [
    (0.22, 0.30, 0.56, 0.46, 0.06, BODY),
    (0.22, 0.25, 0.56, 0.15, 0.045, LID),
    (0.41, 0.48, 0.18, 0.07, 0.035, HANDLE),
]
SS = 4  # supersamples per axis, for smooth edges


def inside(px, py, x, y, w, h, r):
    if px < x or px > x + w or py < y or py > y + h:
        return False
    cx = min(max(px, x + r), x + w - r)
    cy = min(max(py, y + r), y + h - r)
    return (px - cx) ** 2 + (py - cy) ** 2 <= r * r


def render(size):
    rows = []
    for j in range(size):
        row = bytearray([0])  # PNG filter type: none
        for i in range(size):
            acc = [0, 0, 0]
            for sj in range(SS):
                for si in range(SS):
                    px = (i + (si + 0.5) / SS) / size
                    py = (j + (sj + 0.5) / SS) / size
                    col = BG
                    for (x, y, w, h, r, c) in SHAPES:
                        if inside(px, py, x, y, w, h, r):
                            col = c
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]
            n = SS * SS
            row += bytes((acc[0] // n, acc[1] // n, acc[2] // n))
        rows.append(bytes(row))
    return b"".join(rows)


def png(size):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(render(size), 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size in (("icon-192.png", 192), ("icon-512.png", 512), ("apple-touch-icon.png", 180)):
        (OUT / name).write_bytes(png(size))
        print("wrote", OUT / name)
