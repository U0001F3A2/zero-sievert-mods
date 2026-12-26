"""Writes mod/icon.png (256 x 256): a green and a crimson shield side by side, linked. Stdlib only."""
import os, struct, zlib
W = 256
def shield(x, y, cx):
    if y < 60 or y > 206: return False
    half = 48 if y < 130 else 48 * (1 - ((y - 130) / 76) ** 2)
    return abs(x - cx) <= half
def pixel(x, y):
    for cx, c, e in ((78, (74, 112, 62), (150, 190, 120)), (178, (142, 34, 40), (220, 110, 104))):
        if shield(x, y, cx):
            inner = all(shield(x + dx, y + dy, cx) for dx, dy in ((6, 0), (-6, 0), (0, 6), (0, -6)))
            return c if inner else e
    return (28, 30, 27)
def link(x, y): return 108 <= x <= 148 and 112 <= y <= 124
raw = b"".join(b"\0" + bytes(v for x in range(W) for v in ((222, 190, 110) if link(x, y) else pixel(x, y))) for y in range(W))
def chunk(k, d): return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mod", "icon.png"), "wb").write(png)
