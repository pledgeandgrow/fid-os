#!/usr/bin/env python3
# jpegref.py — a baseline JPEG decoder written from the specification
# (ITU T.81), the oracle for the picture reader's (`services/pictures/jpeg.fd`): it reads a
# JPEG file the way the kernel does — the same integer inverse cosine
# transform, the same upsampling by repetition, the same colour change —
# and prints the digest of the pixels it makes, as the kernel's `view`
# prints it. A second file (ffmpeg's rawvideo rgb24 of the same image) can
# be given to say how far the two are from each other.
#
# Usage: jpegref.py <file.jpg> [<file.rgb> <width>x<height>]
import hashlib
import struct
import sys


def cos_basis():
    """b[u][x] = round(C(u) cos((2x+1) u pi / 16) * 65536), C(0) = 1/sqrt(2)"""
    import math
    b = []
    for u in range(8):
        cu = 1.0 / math.sqrt(2) if u == 0 else 1.0
        b.append([int(round(cu * math.cos((2 * x + 1) * u * math.pi / 16) * 65536)) for x in range(8)])
    return b


BASIS = cos_basis()
ZIGZAG = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7,
          14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39,
          46, 53, 60, 61, 54, 47, 55, 62, 63]


class Bits:
    """The entropy-coded data: bytes with 0xFF 0x00 unstuffed"""

    def __init__(self, data, pos, end):
        self.d = data
        self.p = pos
        self.end = end
        self.cur = 0
        self.left = 0

    def bit(self):
        if self.left == 0:
            if self.p >= self.end:
                raise ValueError('the data ends early')
            b = self.d[self.p]
            self.p += 1
            if b == 0xFF:
                n = self.d[self.p] if self.p < self.end else 0
                if n == 0:
                    self.p += 1
                else:
                    # A marker: nothing more is data (the caller reads it)
                    self.p -= 1
                    raise _Marker()
            self.cur = b
            self.left = 8
        self.left -= 1
        return (self.cur >> self.left) & 1

    def align(self):
        self.left = 0

    def at_marker(self):
        """At a restart marker: taken and reset; None when the data simply ends"""
        self.align()
        if self.p + 1 < self.end and self.d[self.p] == 0xFF and 0xD0 <= self.d[self.p + 1] <= 0xD7:
            m = self.d[self.p + 1]
            self.p += 2
            self.left = 0
            return m
        return None


class _Marker(Exception):
    pass


class Huff:
    def __init__(self, counts, values):
        self.mincode = [0] * 17
        self.maxcode = [-1] * 17
        self.valptr = [0] * 17
        code = 0
        k = 0
        for l in range(1, 17):
            self.mincode[l] = code
            self.maxcode[l] = code + counts[l] - 1
            self.valptr[l] = k
            code = (code + counts[l]) << 1
            k += counts[l]
        self.values = values

    def decode(self, bits):
        code = bits.bit()
        l = 1
        while code > self.maxcode[l]:
            code = (code << 1) | bits.bit()
            l += 1
            if l > 16:
                raise ValueError('a code that is not in the table')
        return self.values[self.valptr[l] + code - self.mincode[l]]


def receive(bits, s):
    v = 0
    for _ in range(s):
        v = (v << 1) | bits.bit()
    if s > 0 and v < (1 << (s - 1)):
        v += (-1 << s) + 1
    return v


def idct(f):
    """64 dequantized coefficients -> 64 samples, as the kernel does it"""
    # F(u, v) is at [v * 8 + u]: u the column (a horizontal frequency)
    g = [[0] * 8 for _ in range(8)]
    for u in range(8):
        for y in range(8):
            acc = 0
            for v in range(8):
                acc += BASIS[v][y] * f[v * 8 + u]
            g[u][y] = (acc + 0x8000) >> 16
    out = [0] * 64
    for y in range(8):
        for x in range(8):
            acc = 0
            for u in range(8):
                acc += BASIS[u][x] * g[u][y]
            # S is 65536 times four times the sample (0.25 of the two sums)
            out[y * 8 + x] = clamp(((acc + 0x20000) >> 18) + 128)
    return out


def clamp(v):
    return 255 if v > 255 else (0 if v < 0 else v)


def decode(data):
    pos = 0
    qt = [None] * 4
    huff = {}
    w = h = 0
    comps = []
    dri = 0
    while True:
        if pos + 1 >= len(data) or data[pos] != 0xFF:
            raise ValueError('a marker was expected')
        while data[pos] == 0xFF and data[pos + 1] == 0xFF:
            pos += 1
        m = data[pos + 1]
        pos += 2
        if m == 0xD9:
            raise ValueError('the scan never came')
        if m == 0xD8:
            continue
        if m in (0x01,) or 0xD0 <= m <= 0xD7:
            continue
        seglen = struct.unpack_from('>H', data, pos)[0]
        if m == 0xDB:
            p = pos + 2
            while p < pos + seglen:
                pq = data[p] >> 4
                tq = data[p] & 15
                if pq != 0:
                    raise ValueError('a quantization table of 16 bits')
                # In the file in zigzag order: kept in natural order
                q = [0] * 64
                for i in range(64):
                    q[ZIGZAG[i]] = data[p + 1 + i]
                qt[tq] = q
                p += 65
        elif m == 0xC4:
            p = pos + 2
            while p < pos + seglen:
                tc = data[p] >> 4
                th = data[p] & 15
                counts = [0] + list(data[p + 1:p + 17])
                n = sum(counts)
                huff[(tc, th)] = Huff(counts, list(data[p + 17:p + 17 + n]))
                p += 17 + n
        elif m == 0xDD:
            dri = struct.unpack_from('>H', data, pos + 2)[0]
        elif m in (0xC0, 0xC1):
            prec = data[pos + 2]
            h, w = struct.unpack_from('>HH', data, pos + 3)
            nc = data[pos + 7]
            if prec != 8:
                raise ValueError('a precision other than 8 bits')
            comps = []
            for i in range(nc):
                c = data[pos + 8 + i * 3]
                hv = data[pos + 9 + i * 3]
                tq = data[pos + 10 + i * 3]
                comps.append({'id': c, 'h': hv >> 4, 'v': hv & 15, 'tq': tq, 'pred': 0})
        elif m == 0xDA:
            ns = data[pos + 2]
            order = []
            for i in range(ns):
                cid = data[pos + 3 + i * 2]
                ta = data[pos + 4 + i * 2]
                comp = [c for c in comps if c['id'] == cid][0]
                comp['dc'] = huff[(0, ta >> 4)]
                comp['ac'] = huff[(1, ta & 15)] if ns > 1 or True else None
                if ns == 1:
                    # Grey: the tables of a single-component scan are indexed from 0
                    comp['dc'] = huff.get((0, ta >> 4)) or huff[(0, 0)]
                    comp['ac'] = huff.get((1, ta & 15)) or huff[(1, 0)]
                order.append(comp)
            pos += seglen
            break
        pos += seglen
    hmax = max(c['h'] for c in comps)
    vmax = max(c['v'] for c in comps)
    mcux = (w + 8 * hmax - 1) // (8 * hmax)
    mcuy = (h + 8 * vmax - 1) // (8 * vmax)
    planes = []
    for c in comps:
        c['stride'] = mcux * 8 * c['h']
        planes.append(bytearray(c['stride'] * mcuy * 8 * c['v']))
    bits = Bits(data, pos, len(data))
    # The end of the data: the marker after it is not read
    for my in range(mcuy):
        for mx in range(mcux):
            for ci, c in enumerate(comps):
                for by in range(c['v']):
                    for bx in range(c['h']):
                        f = [0] * 64
                        try:
                            s = c['dc'].decode(bits)
                            diff = receive(bits, s)
                            c['pred'] += diff
                            f[0] = c['pred'] * qt[c['tq']][0]
                            k = 1
                            while k < 64:
                                rs = c['ac'].decode(bits)
                                r, s = rs >> 4, rs & 15
                                if s == 0:
                                    if r == 15:
                                        k += 16
                                        continue
                                    break
                                k += r
                                if k > 63:
                                    raise ValueError('a coefficient past the block')
                                f[ZIGZAG[k]] = receive(bits, s) * qt[c['tq']][ZIGZAG[k]]
                                k += 1
                        except _Marker:
                            f = [0] * 64
                        samples = idct(f)
                        # The block's place in its plane
                        px = (mx * c['h'] + bx) * 8
                        py = (my * c['v'] + by) * 8
                        for y in range(8):
                            row = (py + y) * c['stride'] + px
                            planes[ci][row:row + 8] = bytes(clamp(s) for s in samples[y * 8:y * 8 + 8])
            if dri and (my * mcux + mx + 1) % dri == 0 and not (mx == mcux - 1 and my == mcuy - 1):
                bits.at_marker()
                for c in comps:
                    c['pred'] = 0
    # The pixels: every component sampled where it lies, colours from them
    out = bytearray()
    nc = len(comps)
    for y in range(h):
        for x in range(w):
            s = []
            for ci, c in enumerate(comps):
                sx = x * c['h'] // hmax
                sy = y * c['v'] // vmax
                s.append(planes[ci][sy * c['stride'] + sx])
            if nc >= 3:
                yy, cb, cr = s[0], s[1] - 128, s[2] - 128
                out += bytes((clamp(yy + ((91881 * cr) >> 16)),
                              clamp(yy - ((22554 * cb + 46802 * cr) >> 16)),
                              clamp(yy + ((116130 * cb) >> 16))))
            else:
                out += bytes((s[0], s[0], s[0]))
    return w, h, bytes(out)


def main():
    data = open(sys.argv[1], 'rb').read()
    w, h, rgb = decode(data)
    print('%s  %dx%d' % (hashlib.sha256(rgb).hexdigest(), w, h))
    if len(sys.argv) > 3:
        fw, fh = (int(v) for v in sys.argv[3].split('x'))
        ref = open(sys.argv[2], 'rb').read()
        tot = 0
        worst = 0
        n = min(len(ref), len(rgb), fw * fh * 3)
        for i in range(n):
            d = abs(ref[i] - rgb[i])
            tot += d
            worst = max(worst, d)
        print('against the other decoder: mean %+.3f, worst %d (of %d samples)' % (tot / n, worst, n))


if __name__ == '__main__':
    main()
