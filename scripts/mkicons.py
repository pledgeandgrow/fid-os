#!/usr/bin/env python3
"""mkicons.py — draws the desktop's icons and writes kernel/icons.fd.

    python -I -B scripts/mkicons.py [kernel/icons.fd] [--sheet out.pgm]

Every picture here is our own, drawn below from lines, circles and boxes on a
grid of 24 by 24. Each is sampled 8 by 8 to a pixel and kept as a mask: one
character a pixel, '0' (nothing) to '?' (whole), sixteen steps. The desktop
blends one colour through the mask, so an icon has no colour of its own.
Nothing random and no clock: the same file every time."""
import sys
from math import hypot, cos, sin, pi

SS = 8


def seg(x0, y0, x1, y1, w=2.0):
    """A line with round ends, w wide."""
    dx, dy = x1 - x0, y1 - y0
    d2 = dx * dx + dy * dy or 1e-9

    def f(x, y):
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / d2))
        return hypot(x - x0 - t * dx, y - y0 - t * dy) <= w / 2
    return f


def path(pts, w=2.0, close=False):
    if close:
        pts = pts + pts[:1]
    return any_of(*[seg(*a, *b, w) for a, b in zip(pts, pts[1:])])


def disc(cx, cy, r):
    return lambda x, y: hypot(x - cx, y - cy) <= r


def ring(cx, cy, r, w=2.0):
    return lambda x, y: abs(hypot(x - cx, y - cy) - r) <= w / 2


def oval(cx, cy, rx, ry, w=2.0):
    def f(x, y):
        o = hypot((x - cx) / (rx + w / 2), (y - cy) / (ry + w / 2)) <= 1
        i = hypot((x - cx) / (rx - w / 2), (y - cy) / (ry - w / 2)) < 1
        return o and not i
    return f


def box(x0, y0, x1, y1, r=0.0):
    def f(x, y):
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        dx = max(x0 + r - x, 0, x - (x1 - r))
        dy = max(y0 + r - y, 0, y - (y1 - r))
        return hypot(dx, dy) <= r or r == 0
    return f


def frame(x0, y0, x1, y1, r=2.0, w=2.0):
    a = box(x0 - w / 2, y0 - w / 2, x1 + w / 2, y1 + w / 2, r + w / 2)
    b = box(x0 + w / 2, y0 + w / 2, x1 - w / 2, y1 - w / 2, max(r - w / 2, 0.01))
    return lambda x, y: a(x, y) and not b(x, y)


def poly(pts):
    def f(x, y):
        c = False
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                c = not c
        return c
    return f


def any_of(*fs):
    return lambda x, y: any(f(x, y) for f in fs)


def but(a, *fs):
    return lambda x, y: a(x, y) and not any(f(x, y) for f in fs)


def arc(cx, cy, r, a0, a1, w=2.0):
    n = 12
    pts = [(cx + r * cos((a0 + (a1 - a0) * i / n) * pi / 180),
            cy + r * sin((a0 + (a1 - a0) * i / n) * pi / 180)) for i in range(n + 1)]
    return path(pts, w)


ARROW = [(2, 1.5), (2, 18.5), (6.2, 14.7), (9.1, 21.0), (12.2, 19.6), (9.4, 13.5), (15, 13.2)]
SHIELD = [(12, 2.5), (20, 5.5), (20, 12), (17.5, 17), (12, 21.5), (6.5, 17), (4, 12), (4, 5.5)]
SPEAKER = poly([(3, 9), (7, 9), (12, 4.5), (12, 19.5), (7, 15), (3, 15)])

BIG = {   # 24 by 24: the dock's
    "FILES": path([(3, 18), (3, 6), (9, 6), (11.5, 9), (21, 9), (21, 19), (3, 19)], 2, True),
    "WEB": any_of(ring(12, 12, 9), oval(12, 12, 4, 9), seg(3.5, 12, 20.5, 12)),
    "NOTES": any_of(path([(12, 4), (4, 4), (4, 20), (20, 20), (20, 12)]),
                    path([(9, 15), (9.6, 11.8), (18, 3.4), (20.6, 6), (12.2, 14.4)], 1.8, True)),
    "TERM": any_of(frame(3, 4, 21, 20, 3), path([(7.5, 9), (10.5, 12), (7.5, 15)]), seg(12.5, 15.5, 16.5, 15.5)),
    "SET": any_of(seg(3, 6, 21, 6), seg(3, 12, 21, 12), seg(3, 18, 21, 18),
                  disc(15, 6, 3), disc(8, 12, 3), disc(17, 18, 3)),
    "INFO": any_of(ring(12, 12, 9), seg(12, 11, 12, 16.5), disc(12, 7.6, 1.4)),
    "KEYS": any_of(frame(2.5, 6, 21.5, 18, 2.5), seg(8, 14.8, 16, 14.8, 1.8),
                   *[disc(x, 10, 1.15) for x in (6.5, 10.2, 13.8, 17.5)]),
    "PTR_FILL": poly(ARROW),
    "PTR_EDGE": any_of(poly(ARROW), path(ARROW, 2.6, True)),
}
W = 2.6
WIRES = any_of(box(8.5, 2.5, 15.5, 9, 1), box(2, 15, 9, 21.5, 1), box(15, 15, 22, 21.5, 1),
               path([(5.5, 15), (5.5, 12), (18.5, 12), (18.5, 15)], 2.2), seg(12, 9, 12, 12, 2.2))
SMALL = {  # 16 by 16, from the same grid with wider lines: the bar's, the lists', the buttons'
    "S_FOLDER": poly([(2, 5), (9.5, 5), (12, 8), (22, 8), (22, 20), (2, 20)]),
    "S_FILE": path([(5.5, 3), (14, 3), (19, 8), (19, 21), (5.5, 21)], 2.2, True),
    # (Wired: there is no Wi-Fi here to draw waves for)
    "S_NET": WIRES,
    "S_NETOFF": any_of(but(WIRES, seg(2, 4, 22, 21, 5.5)), seg(3, 4.5, 21, 20.5, 2.2)),
    "S_VOL": any_of(SPEAKER, arc(12, 12, 5, -50, 50, W), arc(12, 12, 9.5, -50, 50, W)),
    "S_MUTE": any_of(SPEAKER, seg(15, 9.5, 21, 15.5, W), seg(21, 9.5, 15, 15.5, W)),
    "S_BAT": any_of(frame(2.5, 7, 19, 17, 2, 2.2), box(20.5, 10, 22.5, 14), box(5, 9.5, 13, 14.5)),
    "S_SHIELD": any_of(poly(SHIELD), path(SHIELD, 1.5, True)),
    "S_TILE": any_of(frame(3, 4, 21, 20, 2, 2.2), seg(12, 4, 12, 20, 2.2)),
    "S_FLOAT": any_of(frame(3, 3.5, 15, 13, 2, 2.2), but(frame(9, 9.5, 21, 20.5, 2, 2.2), box(4, 4, 14, 12))),
    "S_CLOSE": any_of(seg(6, 6, 18, 18, W), seg(18, 6, 6, 18, W)),
    "S_MIN": seg(5.5, 13, 18.5, 13, W),
    "S_MAX": frame(6, 6, 18, 18, 1.5, 2.4),
    # The mark: a leaf cut in two, our own
    "S_MARK": but(any_of(poly([(12, 1.5), (20.5, 9), (12, 22.5), (3.5, 9)])), seg(12, 6, 12, 24, 2)),
}


def mask(f, n):
    s = 24.0 / n
    out = []
    for py in range(n):
        for px in range(n):
            c = sum(f((px + (i + .5) / SS) * s, (py + (j + .5) / SS) * s)
                    for j in range(SS) for i in range(SS))
            out.append((c * 15 + SS * SS // 2) // (SS * SS))
    return out


def main():
    args = sys.argv[1:]
    sheet = None
    if "--sheet" in args:
        i = args.index("--sheet")
        sheet = args[i + 1]
        del args[i:i + 2]
    out = args[0] if args else "kernel/icons.fd"
    pics = [(n, 24, mask(f, 24)) for n, f in BIG.items()] + [(n, 16, mask(f, 16)) for n, f in SMALL.items()]
    t = ["// kernel/icons.fd — the desktop's icons: masks, one character a pixel",
         "//",
         "// Written by scripts/mkicons.py, which draws them: change them there.",
         "// ic_mask(n): where the mask is; ic_size(n): how wide and high (24 or 16).",
         "// A character less 48 is how much of the pixel the icon covers, 0 to 15.",
         "", "module icons;", ""]
    for i, (n, _, _) in enumerate(pics):
        t.append(f"pub const IC_{n}: i64 = {i};")
    t += ["", "pub fn ic_size(n: i64) -> i64 {", f"    if n < {len(BIG)} {{ return 24; }}", "    return 16;", "}", "",
          "pub fn ic_mask(n: i64) -> i64 {"]
    for i, (n, _, m) in enumerate(pics):
        t.append(f'    if n == {i} {{ return "{"".join(chr(48 + v) for v in m)}" as i64; }}')
    t += ["    return 0;", "}", ""]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(t))
    if sheet:
        w = 26 * len(pics)
        rows = [[0] * w for _ in range(26)]
        for k, (_, n, m) in enumerate(pics):
            for j in range(n):
                for i in range(n):
                    rows[j + 1][k * 26 + i + 1] = m[j * n + i] * 17
        with open(sheet, "wb") as f:
            f.write(b"P5 %d 26 255\n" % w + bytes(v for r in rows for v in r))


main()
