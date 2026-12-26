"""Writes mod/icon.png (256 x 256): a module tile with three rising chevrons. Stdlib only."""
import os
import struct
import zlib

W = H = 256
BG = (28, 30, 27)
TILE = (88, 120, 84)
TILE_EDGE = (150, 190, 120)
CHEVRON = (224, 186, 96)

px = [[BG for _ in range(W)] for _ in range(H)]


def rect(x1, y1, x2, y2, c):
    for y in range(max(0, y1), min(H, y2)):
        row = px[y]
        for x in range(max(0, x1), min(W, x2)):
            row[x] = c


rect(40, 40, 216, 216, TILE_EDGE)
rect(50, 50, 206, 206, TILE)
# three chevrons pointing up, each a little smaller (diminishing returns)
for k, (cy, half, thick) in enumerate([(184, 64, 14), (138, 52, 12), (100, 40, 10)]):
    for i in range(half):
        y = cy - i // 2
        rect(128 - half + i, y, 128 - half + i + thick, y + thick, CHEVRON)
        rect(128 + half - i - thick, y, 128 + half - i, y + thick, CHEVRON)

raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)


def chunk(kind, data):
    c = struct.pack(">I", len(data)) + kind + data
    return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mod", "icon.png")
with open(out, "wb") as f:
    f.write(png)
print(out, len(png))
