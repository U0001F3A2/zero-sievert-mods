"""Writes mod/icon.png (256 x 256): three crates dropping into a locker. Stdlib only."""
import os
import struct
import zlib

BG, WOOD, DARK, STEEL, LIT = (28, 30, 27), (150, 112, 70), (96, 70, 44), (110, 120, 112), (214, 178, 84)


def pixel(x, y):
    for cx in (56, 128, 200):                       # crates
        dx, dy = abs(x - cx), abs(y - 48)
        if dx < 28 and dy < 24:
            return DARK if dx > 22 or dy > 18 or dy < 3 else WOOD
        if abs(x - (cx + (128 - cx) * (y - 84) // 80)) < 5 and 84 <= y < 132 and y // 8 % 2 == 0:
            return LIT                              # their way down
    if 132 <= y < 156 and abs(x - 128) <= 156 - y:
        return LIT
    if 164 <= y < 236 and 48 <= x < 208:            # the locker
        if y < 172 or y >= 228 or x < 56 or x >= 200 or 124 <= x < 132:
            return (70, 78, 72)
        return LIT if 192 <= y < 206 and (112 <= x < 118 or 138 <= x < 144) else STEEL
    return BG


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


raw = b"".join(b"\0" + bytes(c for x in range(256) for c in pixel(x, y)) for y in range(256))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(root, "mod", "icon.png"), "wb") as f:
    f.write(png)
