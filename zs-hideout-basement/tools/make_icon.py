"""Writes mod/icon.png (256 x 256): a floor hatch with a ladder going down, and 8 module tiles. Stdlib only."""
import os
import struct
import zlib

W = H = 256
BG = (28, 30, 27)
FLOOR = (64, 66, 58)
RIM = (122, 108, 74)
HOLE = (12, 12, 11)
LADDER = (176, 146, 86)
TILE = (88, 120, 84)
TILE_EDGE = (150, 190, 120)

px = [[BG for _ in range(W)] for _ in range(H)]


def rect(x1, y1, x2, y2, c):
    for y in range(max(0, y1), min(H, y2)):
        row = px[y]
        for x in range(max(0, x1), min(W, x2)):
            row[x] = c


# floor band
rect(16, 16, 240, 132, FLOOR)
# hatch: rim, dark hole, ladder rails and rungs
rect(76, 28, 180, 124, RIM)
rect(86, 38, 170, 124, HOLE)
rect(104, 38, 112, 124, LADDER)
rect(144, 38, 152, 124, LADDER)
for y in range(48, 124, 18):
    rect(104, y, 152, y + 6, LADDER)
# the basement: 2 rows of 4 module slots
for row in range(2):
    for col in range(4):
        x = 26 + col * 54
        y = 146 + row * 52
        rect(x, y, x + 46, y + 44, TILE_EDGE)
        rect(x + 4, y + 4, x + 42, y + 40, TILE)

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
