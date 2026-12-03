"""Makes windows/WifiProMax.ico from the Mac app's picture. Run on a Mac, only when the picture changes:
    python3 windows/make_icon.py

A Windows icon file holds the picture at several sizes. The small ones are stored as plain
bitmaps, which every Windows tool reads, and the large one as PNG.
"""
import os
import struct
import subprocess
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "mac", "AppIcon.icns")
SIZES = [16, 20, 24, 32, 40, 48, 64, 256]


def read_png(data):
    """Returns (width, height, rows of RGBA bytes) for a plain 8-bit PNG."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, packed = 8, b""
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and colour in (2, 6) and interlace == 0, "unexpected kind of PNG"
        elif kind == b"IDAT":
            packed += body
        at += 12 + length
    step = 4 if colour == 6 else 3
    raw, stride = zlib.decompress(packed), width * step
    rows, before = [], bytearray(stride)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):                         # undo the PNG line filter
            left = line[i - step] if i >= step else 0
            up, corner = before[i], before[i - step] if i >= step else 0
            if kind == 1:
                line[i] = (line[i] + left) & 255
            elif kind == 2:
                line[i] = (line[i] + up) & 255
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind == 4:
                p = left + up - corner
                nearest = min((abs(p - left), 0, left), (abs(p - up), 1, up), (abs(p - corner), 2, corner))[2]
                line[i] = (line[i] + nearest) & 255
        before = line
        rows.append(bytes(line) if step == 4 else b"".join(line[i:i + 3] + b"\xff" for i in range(0, stride, 3)))
    return width, height, rows


def bitmap(width, height, rows):
    """The picture the way an icon file stores a bitmap: bottom line first, then a see-through mask."""
    header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = b"".join(bytes(b for i in range(0, width * 4, 4) for b in (row[i + 2], row[i + 1], row[i], row[i + 3]))
                      for row in reversed(rows))
    mask_line = (width + 31) // 32 * 4
    mask = b""
    for row in reversed(rows):
        bits = bytearray(mask_line)
        for x in range(width):
            if row[x * 4 + 3] == 0:
                bits[x // 8] |= 0x80 >> (x % 8)
        mask += bytes(bits)
    return header + pixels + mask


def main():
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["iconutil", "--convert", "iconset", "--output", os.path.join(tmp, "a.iconset"), SOURCE], check=True)
        big = os.path.join(tmp, "a.iconset", "icon_512x512@2x.png")
        images = []
        for size in SIZES:
            small = os.path.join(tmp, "%d.png" % size)
            subprocess.run(["sips", "-z", str(size), str(size), big, "--out", small], check=True, capture_output=True)
            with open(small, "rb") as f:
                png = f.read()
            images.append((size, png if size == 256 else bitmap(*read_png(png))))
    out = struct.pack("<HHH", 0, 1, len(images))
    at = 6 + 16 * len(images)
    for size, data in images:
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    with open(os.path.join(HERE, "WifiProMax.ico"), "wb") as f:
        f.write(out + b"".join(data for _, data in images))
    print("WifiProMax.ico: %d sizes, %d bytes" % (len(images), at))


if __name__ == "__main__":
    main()
