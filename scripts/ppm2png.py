#!/usr/bin/env python3
# ppm2png.py — QEMU's `screendump` writes PPM (P6); this turns it into a PNG
# with nothing but the standard library, so a screen can be looked at.
# Usage: ppm2png.py <screen.ppm> <screen.png> [scale]   (scale: 0.5 halves)
# Optional, a fourth argument: a text file; its lines are looked for in the
# image is not supported — this only converts.
import struct, sys, zlib

def main():
    src, dst = sys.argv[1], sys.argv[2]
    scale = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
    data = open(src, 'rb').read()
    # Header: "P6", whitespace, width, height, maxval, one whitespace byte
    parts = []
    pos = 0
    while len(parts) < 4:
        while pos < len(data) and data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b'#':
            while data[pos:pos + 1] not in (b'\n', b''):
                pos += 1
            continue
        start = pos
        while pos < len(data) and not data[pos:pos + 1].isspace():
            pos += 1
        parts.append(data[start:pos])
    width, height = int(parts[1]), int(parts[2])
    pos += 1
    pixels = data[pos:pos + width * height * 3]
    if scale != 1.0:
        w2, h2 = int(width * scale), int(height * scale)
        out = bytearray(w2 * h2 * 3)
        for y in range(h2):
            sy = min(height - 1, int(y / scale))
            row = sy * width * 3
            for x in range(w2):
                sx = min(width - 1, int(x / scale)) * 3
                o = (y * w2 + x) * 3
                out[o:o + 3] = pixels[row + sx:row + sx + 3]
        width, height, pixels = w2, h2, out
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xFFFFFFFF)

    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b'')
    open(dst, 'wb').write(png)
    print('%s: %dx%d' % (dst, width, height))

if __name__ == '__main__':
    main()
