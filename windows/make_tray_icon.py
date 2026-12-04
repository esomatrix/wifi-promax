"""Makes the pictures next to the clock. Runs on any system:
    python3 windows/make_tray_icon.py

They are the app's own Wi-Fi sign, taken from WifiProMax.ico and enlarged, with nothing behind it,
like the other signs on the taskbar: white for a dark taskbar (WifiProMaxTray.ico) and dark for a
light one (WifiProMaxTrayLight.ico). Run again if the app's picture changes.
"""
import os
import struct

from make_icon import HERE, bitmap, read_png

SIZES = [16, 20, 24, 32, 40, 48, 64]
FILL = 0.96             # how much of the width the sign takes
FILES = {"WifiProMaxTray.ico": (255, 255, 255), "WifiProMaxTrayLight.ico": (26, 26, 26)}
SMOOTH = 8              # points tried across each pixel, for smooth edges


def app_sign():
    """From the largest picture in the app's icon: (background colour, how white each point is,
    the box around the sign as left, top, right, bottom)."""
    with open(os.path.join(HERE, "WifiProMax.ico"), "rb") as f:
        data = f.read()
    at = data.index(b"\x89PNG\r\n\x1a\n")
    width, height, rows = read_png(data[at:])
    middle = rows[height // 2]
    blue = tuple(middle[(width // 5) * 4:(width // 5) * 4 + 3])        # beside the sign, inside the square
    white = [[0.0] * width for _ in range(height)]
    xs, ys = [], []
    for y, row in enumerate(rows):
        for x in range(width):
            r, a = row[x * 4], row[x * 4 + 3]
            if a == 255:
                share = max(0.0, min(1.0, (r - blue[0]) / (255 - blue[0])))
                white[y][x] = share
                if share > 0.5:
                    xs.append(x)
                    ys.append(y)
    return blue, white, (min(xs), min(ys), max(xs) + 1, max(ys) + 1)


def draw(size, sign, colour):
    """Rows of RGBA bytes: the sign in this colour, everything else see-through."""
    _, white, (left, top, right, bottom) = sign
    span = max(right - left, bottom - top) / FILL                  # source points across the new picture
    x0, y0 = (left + right - span) / 2, (top + bottom - span) / 2
    rows = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            light = 0.0
            for j in range(SMOOTH):
                for i in range(SMOOTH):
                    sx = int(x0 + (px + (i + 0.5) / SMOOTH) / size * span)
                    sy = int(y0 + (py + (j + 0.5) / SMOOTH) / size * span)
                    if 0 <= sy < len(white) and 0 <= sx < len(white[0]):
                        light += white[sy][sx]
            row += bytes(colour) + bytes([round(255 * light / SMOOTH ** 2)])
        rows.append(bytes(row))
    return rows


def main():
    sign = app_sign()
    for name, colour in FILES.items():
        images = [(size, bitmap(size, size, draw(size, sign, colour))) for size in SIZES]
        out = struct.pack("<HHH", 0, 1, len(images))
        at = 6 + 16 * len(images)
        for size, data in images:
            out += struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), at)
            at += len(data)
        with open(os.path.join(HERE, name), "wb") as f:
            f.write(out + b"".join(data for _, data in images))
        print("%s: %d sizes, %d bytes" % (name, len(images), at))


if __name__ == "__main__":
    main()
