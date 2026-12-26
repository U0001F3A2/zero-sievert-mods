"""Writes mod/icon.png (256 x 256): a crate, an arrow and a coin. Standard library only."""
import os
import struct
import zlib

BG, DARK, WOOD, EDGE, GOLD, SHINE = (28, 30, 27), (12, 14, 12), (120, 92, 58), (160, 126, 82), (229, 176, 48), (255, 224, 130)
px = [[BG] * 64 for _ in range(64)]


def rect(x, y, w, h, c):
    for r in px[y:y + h]:
        r[x:x + w] = [c] * w


rect(5, 25, 26, 28, DARK)
rect(7, 27, 22, 24, WOOD)
for y in (27, 38, 49):
    rect(7, y, 22, 2, EDGE)
rect(7, 27, 2, 24, EDGE)
rect(27, 27, 2, 24, EDGE)
rect(26, 13, 16, 5, GOLD)
for i in range(7):
    rect(42 + i, 9 + i, 1, 13 - 2 * i, GOLD)
for y in range(-10, 11):
    w = int((100 - y * y) ** .5)
    rect(46 - w, 41 + y, 2 * w + 1, 1, DARK)
for y in range(-8, 9):
    w = int((64 - y * y) ** .5)
    rect(46 - w, 41 + y, 2 * w + 1, 1, GOLD)
rect(41, 36, 3, 5, SHINE)
rect(45, 36, 3, 11, DARK)
raw = b"".join((b"\0" + b"".join(bytes(c) * 4 for c in row)) * 4 for row in px)


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mod", "icon.png")
with open(out, "wb") as f:
    f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
