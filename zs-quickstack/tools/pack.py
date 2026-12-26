"""Render the Quick Stack icon and build the installable ZIP. Standard library only."""

import argparse
import configparser
from pathlib import Path
import re
import struct
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod"
FILES = ("init.script", "meta.ini", "icon.png")


def icon():
    # Draw on a 64-pixel grid for sharp edges at both menu and thumbnail sizes.
    grid = [["152021"] * 64 for _ in range(64)]

    def rect(x, y, w, h, color):
        for row in grid[y:y + h]:
            row[x:x + w] = [color] * w

    ink, dark, green, light = "091214", "253e34", "47664a", "88a46a"
    bronze, gold, shine = "c06624", "ffb334", "ffeb8c"
    rect(6, 55, 52, 3, ink)
    # Recessed opening, raised rim and folded steel front.
    for i in range(7):
        rect(11 - i, 27 + i, 42 + 2 * i, 1, ink)
    for i in range(6):
        rect(13 - i, 28 + i, 38 + 2 * i, 1, light)
    for i in range(5):
        rect(15 - i, 29 + i, 34 + 2 * i, 1, dark)
    for i in range(4):
        rect(16 - i, 30 + i, 32 + 2 * i, 1, ink)
    rect(7, 34, 50, 22, ink)
    rect(9, 38, 46, 16, dark)
    rect(10, 41, 43, 11, green)
    rect(5, 34, 54, 6, ink)
    rect(7, 35, 50, 3, green)
    rect(7, 35, 50, 1, light)
    for x in (12, 46):
        rect(x - 1, 35, 8, 20, ink)
        rect(x, 35, 6, 19, dark)
        rect(x, 35, 5, 17, green)
        rect(x, 35, 5, 1, "bfcb86")
        rect(x, 36, 1, 16, light)
        for y in (37, 49):
            rect(x + 2, y, 2, 2, ink)
            rect(x + 2, y, 1, 1, light)
    for y in (43, 47):
        rect(22, y, 20, 2, dark)
        rect(22, y + 2, 20, 1, light)
    rect(27, 36, 10, 10, ink)
    rect(29, 37, 6, 7, bronze)
    rect(29, 37, 6, 5, gold)
    rect(29, 37, 6, 1, shine)
    rect(31, 40, 2, 2, ink)

    # Segmented gold arrow dropping into the open crate.
    for y, height in ((5, 3), (10, 10)):
        rect(26, y, 12, height, bronze)
        rect(26, y, 10, height - 1, gold)
        rect(26, y, 2, height - 1, shine)
        rect(26, y, 10, 1, shine)
    for i in range(14):
        x, w = 18 + i, 28 - 2 * i
        rect(x - 1, 18 + i, w + 2, 3, ink)
        rect(x, 18 + i, w, 1, bronze)
        if w > 4:
            rect(x, 18 + i, w - 3, 1, gold)
            rect(x, 18 + i, 2, 1, shine)
    rect(18, 18, 8, 1, shine)
    rect(38, 18, 8, 1, shine)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = (b"".join(bytes.fromhex(c) * 4 for c in row) for row in grid)
    raw = b"".join((b"\0" + row) * 4 for row in rows)
    header = struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def package():
    meta = configparser.ConfigParser(interpolation=None)
    meta.read(MOD / "meta.ini", encoding="utf-8-sig")
    version = meta["mod"]["version"].strip('"')
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", version):
        raise ValueError(f"Unexpected mod version {version!r}")
    output = ROOT / "dist" / f"Quick-Stack-v{version.removeprefix('v')}.zip"
    entries = {name: (MOD / name).read_bytes() for name in FILES}
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in entries.items():
            # Fixed timestamps and Unix file mode, independent of the build host.
            entry = zipfile.ZipInfo(f"Quick Stack/{name}")
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icon-only", action="store_true", help="skip ZIP creation")
    args = parser.parse_args()
    (MOD / "icon.png").write_bytes(icon())
    print(MOD / "icon.png" if args.icon_only else package())
