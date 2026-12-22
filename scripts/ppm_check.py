#!/usr/bin/env python3
# ppm_check.py — inspect QEMU screendumps (PPM P6) for the boot tests.
#
#   size                  print "WIDTH HEIGHT"
#   px X Y                print the pixel at X,Y as rrggbb
#   count RRGGBB          count pixels of exactly that colour
#   count RRGGBB X0 Y0 X1 Y1  the same, in that rectangle (X1, Y1 not counted)
#   bbox RRGGBB           print "x0 y0 x1 y1" of the colour's bounding box,
#                         or "none" when absent
#   has RRGGBB            exit 0 when the colour exists, 1 otherwise
#   mixed X0 Y0 X1 Y1 A B  count the pixels of the rectangle (X1, Y1 not
#                         counted) that are neither colour A nor colour B:
#                         writing drawn from outlines blends its edges with
#                         the ground, the kernel's bitmap font has the two
#                         alone
#   png OUT.png           convert to PNG (zlib only, no dependencies)
#
# Colours are hex without '#':  ff0000 is red. QEMU writes P6 with a
# whitespace-separated header; the parse is tolerant of extra whitespace.

import sys
import zlib
import struct


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"P6"):
        raise SystemExit(f"{path}: not a P6 ppm")
    # header: P6, width, height, maxval — whitespace separated, then one
    # whitespace byte and the raw pixels
    tokens = []
    i = 2
    while len(tokens) < 3:
        while i < len(data) and data[i] in b" \t\r\n":
            i += 1
        if data[i:i+1] == b"#":
            while i < len(data) and data[i] not in b"\r\n":
                i += 1
            continue
        start = i
        while i < len(data) and data[i] not in b" \t\r\n":
            i += 1
        tokens.append(int(data[start:i]))
    i += 1  # the single whitespace after maxval
    w, h, maxval = tokens
    raw = data[i:i + w * h * 3]
    if len(raw) < w * h * 3:
        raise SystemExit(f"{path}: truncated pixels ({len(raw)} of {w*h*3})")
    return w, h, raw


def px_at(w, raw, x, y):
    o = (y * w + x) * 3
    return raw[o], raw[o + 1], raw[o + 2]


def to_rgb(s):
    s = s.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def write_png(path, w, h, raw):
    scan = bytearray()
    stride = w * 3
    for y in range(h):
        scan.append(0)
        scan += raw[y * stride:(y + 1) * stride]

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        c += struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(scan), 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    path, cmd = sys.argv[1], sys.argv[2]
    w, h, raw = read_ppm(path)

    if cmd == "size":
        print(w, h)
        return
    if cmd == "px":
        x, y = int(sys.argv[3]), int(sys.argv[4])
        r, g, b = px_at(w, raw, x, y)
        print(f"{r:02x}{g:02x}{b:02x}")
        return
    if cmd in ("count", "bbox", "has"):
        tr, tg, tb = to_rgb(sys.argv[3])
        n = 0
        x0, y0, x1, y1 = w, h, -1, -1
        stride = w * 3
        for y in range(h):
            row = y * stride
            for x in range(w):
                o = row + x * 3
                if raw[o] == tr and raw[o + 1] == tg and raw[o + 2] == tb:
                    n += 1
                    if x < x0:
                        x0 = x
                    if x > x1:
                        x1 = x
                    if y < y0:
                        y0 = y
                    if y > y1:
                        y1 = y
        if cmd == "count":
            if len(sys.argv) >= 8:
                # only in a rectangle
                rx0, ry0, rx1, ry1 = (int(v) for v in sys.argv[4:8])
                c, n = bytes(to_rgb(sys.argv[3])), 0
                for y in range(max(0, ry0), min(h, ry1)):
                    for x in range(max(0, rx0), min(w, rx1)):
                        o = (y * w + x) * 3
                        n += raw[o:o + 3] == c
            print(n)
        elif cmd == "has":
            sys.exit(0 if n > 0 else 1)
        else:
            print(f"{x0} {y0} {x1} {y1}" if n else "none")
        return
    if cmd == "mixed":
        x0, y0, x1, y1 = (int(v) for v in sys.argv[3:7])
        a, b = to_rgb(sys.argv[7]), to_rgb(sys.argv[8])
        n = 0
        stride = w * 3
        for y in range(max(0, y0), min(h, y1)):
            row = y * stride
            for x in range(max(0, x0), min(w, x1)):
                o = row + x * 3
                c = (raw[o], raw[o + 1], raw[o + 2])
                if c != a and c != b:
                    n += 1
        print(n)
        return
    if cmd == "png":
        write_png(sys.argv[3], w, h, raw)
        print(f"wrote {sys.argv[3]}")
        return
    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
