"""Writes mod/icon.png (256 x 256): a mouse with its wheel lit, arrows above and below. Stdlib only."""
import os
import struct
import zlib

BG, BODY, LINE, LIT = (28, 30, 27), (150, 156, 146), (70, 76, 70), (214, 178, 84)


def pixel(x, y):
    if abs(x - 128) <= 7 and 84 <= y < 128:
        return LIT
    for tip, way in ((14, 1), (242, -1)):
        d = (y - tip) * way
        if 0 <= d < 24 and abs(x - 128) <= d:
            return LIT
    cy = min(max(y, 104), 152)
    if (x - 128) ** 2 + (y - cy) ** 2 < 56 ** 2:
        return LINE if abs(y - 134) <= 1 or (abs(x - 128) <= 1 and y < 134) else BODY
    return BG


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


raw = b"".join(b"\0" + bytes(c for x in range(256) for c in pixel(x, y)) for y in range(256))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(root, "mod", "icon.png"), "wb") as f:
    f.write(png)
