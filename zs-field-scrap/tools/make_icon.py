"""Writes mod/icon.png (256 x 256): a rifle above an arrow and a pile of scrap. Stdlib only."""
import os
import struct
import zlib

W = H = 256
BG = (28, 30, 27)
GUN = (150, 156, 146)
WOOD = (132, 98, 60)
ARROW = (214, 178, 84)
SCRAP = [(122, 128, 118), (96, 104, 98), (168, 150, 112)]

px = [[BG for _ in range(W)] for _ in range(H)]


def rect(x1, y1, x2, y2, c):
    for y in range(max(0, y1), min(H, y2)):
        row = px[y]
        for x in range(max(0, x1), min(W, x2)):
            row[x] = c


# a rifle: stock, body, barrel, magazine, grip, scope
rect(24, 52, 74, 76, WOOD)
rect(74, 46, 164, 74, GUN)
rect(164, 54, 232, 62, GUN)
rect(120, 74, 136, 106, GUN)
rect(90, 74, 102, 98, WOOD)
rect(96, 34, 140, 44, GUN)
# an arrow down
rect(118, 116, 138, 150, ARROW)
for i in range(18):
    rect(110 + i, 150 + i, 146 - i, 151 + i, ARROW)
# a pile of scrap
pieces = [(52, 204, 30, 18), (84, 196, 26, 26), (112, 210, 34, 16), (148, 198, 22, 28), (172, 206, 32, 18),
          (70, 182, 22, 16), (100, 178, 28, 18), (134, 184, 24, 14), (160, 180, 18, 18), (118, 166, 20, 14)]
for i, (x, y, w, h) in enumerate(pieces):
    rect(x, y, x + w, y + h, SCRAP[i % 3])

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
