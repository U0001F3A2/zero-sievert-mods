"""Writes mod/icon.png (256 x 256): a stash grid shared by two players. Pure Python, no packages."""
import os
import struct
import zlib

W = H = 256
BG = (24, 27, 25)
FRAME = (85, 99, 79)
CELL = (31, 42, 35)
LINE = (43, 50, 45)
ITEM_A = (111, 166, 90)
ITEM_B = (201, 162, 58)
ARROW = (242, 230, 200)

px = [[BG for _ in range(W)] for _ in range(H)]


def rect(x1, y1, x2, y2, c):
    for y in range(max(0, y1), min(H, y2)):
        row = px[y]
        for x in range(max(0, x1), min(W, x2)):
            row[x] = c


# outer frame and the 8 x 11 grid, scaled to 20 px cells (160 x 220), centred
rect(8, 8, 248, 248, FRAME)
rect(14, 14, 242, 242, BG)
gx, gy, c = 48, 18, 20
rect(gx, gy, gx + 8 * c, gy + 11 * c, CELL)
for i in range(9):
    rect(gx + i * c, gy, gx + i * c + 1, gy + 11 * c, LINE)
for j in range(12):
    rect(gx, gy + j * c, gx + 8 * c, gy + j * c + 1, LINE)
# items: a rifle (4 x 2), a vest (3 x 3), small things
rect(gx + 1 * c + 2, gy + 1 * c + 2, gx + 5 * c - 2, gy + 3 * c - 2, ITEM_A)
rect(gx + 5 * c + 2, gy + 4 * c + 2, gx + 8 * c - 2, gy + 7 * c - 2, ITEM_B)
for (cx, cy) in ((0, 5), (1, 5), (0, 6), (2, 8), (3, 8), (6, 1)):
    rect(gx + cx * c + 3, gy + cy * c + 3, gx + (cx + 1) * c - 3, gy + (cy + 1) * c - 3, ITEM_A if (cx + cy) % 2 else ITEM_B)
# two-way arrow at the bottom: shared
y0 = 214
rect(60, y0, 196, y0 + 8, ARROW)
for k in range(12):
    rect(48 + k, y0 + 4 - k, 49 + k, y0 + 5 + k, ARROW)
    rect(207 - k, y0 + 4 - k, 208 - k, y0 + 5 + k, ARROW)

raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mod", "icon.png")
with open(out, "wb") as f:
    f.write(png)
print(out, len(png), "bytes")
