#!/usr/bin/env python3
"""mkfont.py — makes a small TrueType font of my own design, and knows the
outline it wrote well enough to rasterize it again (the oracle).

    python -I -B scripts/mkfont.py out.ttf [--short-loca]

The font: unitsPerEm 1000, a glyph for every printable ASCII character
(letters with real outlines: H o g A e s ...), Latin-1 accents as composite
glyphs (e.g. e + acute; one, A-ring, nested two levels), the Euro, Greek,
Cyrillic, one Arabic letter, two CJK characters and U+1F600 (so a cmap
format 12 subtable is needed next to the format 4 one). `loca` is the long
form by default (indexToLocFormat 1); --short-loca writes the short one.
Three glyphs at the end sit past hhea.numberOfHMetrics, on purpose: they
take the last stored advance. One composite (e-acute) sets USE_MY_METRICS
on its base, so its advance is the base's, not its own hmtx entry.

Everything is reproducible: no clock, no randomness.

The oracle (oracle_gid) rasterizes the same outlines independently: curves
kept as curves (flattened to fine chords, 24 to a piece) and a non-zero
winding fill by 8x8 supersampling of each pixel. It is compared against
the Fid module's masks by the host tests, pixel against pixel, tolerance
40/255 a pixel (the supersampling itself quantizes to about 4)."""
import sys
import struct
import math

UPEM = 1000

# ─── outline helpers ────────────────────────────────────────────────────────
# a contour is a list of (x, y, on); a glyph is a list of contours


def rect(x0, y0, x1, y1):
    """A filled rectangle, clockwise (TrueType's outer direction)."""
    return [(x0, y1, True), (x1, y1, True), (x1, y0, True), (x0, y0, True)]


def rectccw(x0, y0, x1, y1):
    """A rectangle wound the other way (a hole)."""
    return [(x0, y1, True), (x0, y0, True), (x1, y0, True), (x1, y1, True)]


def bar(x0, y0, x1, y1, w):
    """A stroke from (x0,y0) to (x1,y1) `w` wide: its rectangle."""
    if y0 == y1:
        return rect(x0, y0 - w // 2, x1, y0 + (w - w // 2))
    return rect(x0 - w // 2, y0, x1 + (w - w // 2), y1)


def elli(cx, cy, rx, ry, hole=False):
    """An ellipse of four quadratic quadrants (the control of each quadrant
    sits on the diagonal at 0.914 of the radius, so that the middle of each
    piece lies on the true ellipse). Clockwise when it is a shape,
    counterclockwise when it is a hole."""
    k = 0.914
    E = (round(cx + rx), round(cy), True)
    N = (round(cx), round(cy + ry), True)
    W = (round(cx - rx), round(cy), True)
    S = (round(cx), round(cy - ry), True)
    ne = (round(cx + k * rx), round(cy + k * ry), False)
    nw = (round(cx - k * rx), round(cy + k * ry), False)
    sw = (round(cx - k * rx), round(cy - k * ry), False)
    se = (round(cx + k * rx), round(cy - k * ry), False)
    pts = [E, se, S, sw, W, nw, N, ne]
    if hole:
        pts.reverse()
    return pts


def bowl_with_hole(cx, cy, rx, ry, hrx, hry):
    return [elli(cx, cy, rx, ry), elli(cx, cy + 5, hrx, hry, hole=True)]


# ─── the glyphs ─────────────────────────────────────────────────────────────
# Each entry: (code point, advance, contours) for drawn glyphs; composites
# come later. Glyph ids are assigned: 0 = .notdef, then every BMP character
# in ascending code point order, then the non-BMP ones.


def s_glyph():
    """An s of two arcs with thickness (one contour, quadratics)."""
    return [[
        (95, 455, True), (60, 560, False), (170, 590, True), (390, 605, False),
        (470, 470, True), (478, 375, False), (380, 320, True), (175, 235, True),
        (80, 185, False), (98, 85, True), (125, -18, False), (240, -32, True),
        (432, -8, False), (452, 92, True), (352, 138, True), (208, 185, False),
        (212, 240, True), (330, 330, True), (398, 378, False), (328, 452, True),
        (228, 505, False), (152, 468, True),
    ]]


def e_glyph():
    """An e: the round, the crossbar, the open bottom right."""
    return [
        [
            (150, 300, True), (66, 505, False), (280, 565, True), (498, 480, False),
            (532, 300, True), (505, 78, False), (330, 8, True), (120, 42, False),
            (42, 180, True),
        ],
        elli(280, 420, 160, 105, hole=True),
        [(150, 236, True), (150, 364, True), (448, 364, True), (448, 236, True)],
    ]


def g_glyph():
    """A g: bowl, hole, and a tail under the baseline."""
    return [
        [
            (30, 300, True), (52, 548, False), (280, 572, True), (508, 545, False),
            (530, 300, True), (530, -260, True), (498, -378, False), (280, -428, True),
            (92, -372, False), (60, -258, True),
        ],
        elli(280, 315, 132, 145, hole=True),
    ]


def a_glyph():
    """A single-storey a: bowl and stem."""
    return [
        rect(430, 0, 530, 540),
        elli(280, 270, 150, 270),
        elli(280, 275, 55, 90, hole=True),
    ]


def t_glyph():
    return [bar(30, 460, 520, 560, 100), bar(210, -10, 310, 560, 100)]


def f_glyph():
    return [
        bar(30, 460, 500, 560, 100),
        bar(200, -10, 300, 560, 100),
        [(300, 560, True), (300, 660, True), (360, 700, True), (430, 700, True),
         (430, 760, True), (340, 760, True), (240, 700, True), (200, 620, True), (200, 560, True)],
    ]


def r_glyph():
    return [
        bar(30, 0, 130, 540, 100),
        bar(130, 440, 380, 540, 100),
        elli(380, 330, 150, 100),
    ]


def y_glyph():
    return [
        [(30, 540, True), (130, 540, True), (280, 250, True)],
        [(530, 540, True), (430, 540, True), (130, -190, True), (130, -300, True),
         (180, -380, True), (270, -380, True), (270, -290, True), (230, -230, True), (230, -170, True)],
    ]


def x_glyph():
    return [
        [(30, 540, True), (150, 540, True), (530, 0, True), (410, 0, True)],
        [(410, 540, True), (530, 540, True), (150, 0, True), (30, 0, True)],
    ]


def w_glyph():
    return [
        [(20, 540, True), (130, 540, True), (250, 120, True), (370, 540, True),
         (480, 540, True), (620, 0, True), (500, 0, True), (410, 360, True),
         (300, 0, True), (160, 0, True)],
    ]


def m_glyph():
    return [
        bar(20, 0, 120, 540, 100),
        [(120, 540, True), (240, 540, True), (330, 200, True), (250, 200, True)],
        [(250, 200, True), (340, 200, True), (430, 540, True), (560, 540, True),
         (560, 0, True), (470, 0, True), (470, 330, True), (380, 330, True),
         (280, 330, True), (190, 0, True), (120, 0, True), (120, 540, True)],
    ]


def h_glyph():
    return [bar(30, -10, 130, 710, 100), bar(470, -10, 570, 710, 100), bar(130, 360, 470, 460, 100)]


def H_glyph():
    return [rect(100, -10, 230, 710), rect(470, -10, 600, 710), rect(230, 300, 470, 410)]


def A_glyph():
    return [
        [(340, 720, True), (620, -10, True), (60, -10, True)],
        [(340, 540, True), (250, 150, True), (430, 150, True)],
    ]


def A_glyph_cw():
    # same A, the counter wound the other way (still fills the same: non-zero)
    return [
        [(340, 720, True), (620, -10, True), (60, -10, True)],
        [(340, 540, True), (430, 150, True), (250, 150, True)],
    ]


def n_glyph():
    return [
        bar(30, 0, 130, 540, 100),
        bar(430, 0, 530, 540, 100),
        bar(130, 440, 430, 540, 100),
        elli(280, 270, 150, 180),
        elli(280, 270, 55, 85, hole=True),
    ]


def u_glyph():
    return [
        bar(30, 0, 130, 540, 100),
        bar(430, 0, 530, 540, 100),
        bar(130, 0, 430, 100, 100),
        elli(280, 270, 150, 180),
    ]


def p_glyph():
    return [
        bar(30, -210, 130, 540, 100),
        elli(280, 270, 150, 270),
        elli(280, 275, 55, 90, hole=True),
    ]


def b_glyph():
    return [
        bar(30, -10, 130, 710, 100),
        elli(280, 350, 150, 270),
        elli(280, 355, 55, 90, hole=True),
    ]


def d_glyph():
    return [
        bar(430, -10, 530, 710, 100),
        elli(280, 350, 150, 270),
        elli(280, 355, 55, 90, hole=True),
    ]


def q_glyph():
    return [
        bar(430, -210, 530, 540, 100),
        elli(280, 270, 150, 270),
        elli(280, 275, 55, 90, hole=True),
    ]


def c_glyph():
    return [
        [
            (530, 200, True), (480, 60, False), (300, 5, True), (110, 60, False),
            (30, 270, True), (110, 480, False), (300, 535, True), (480, 480, False),
            (530, 340, True),
        ],
        elli(280, 270, 120, 100, hole=True),
    ]


def v_glyph():
    return [[(20, 540, True), (140, 540, True), (280, 120, True), (420, 540, True), (540, 540, True), (330, 0, True), (230, 0, True)]]


def l_glyph():
    return [bar(60, -10, 160, 710, 100)]


def i_glyph():
    return [bar(50, 0, 150, 540, 100), rect(50, 610, 150, 710)]


def j_glyph():
    return [bar(60, 0, 160, 540, 100), rect(60, 610, 160, 710),
            [(160, 0, True), (160, -110, True), (210, -190, True), (300, -190, True),
             (300, -290, True), (180, -290, True), (60, -200, True), (60, 0, True)]]


def k_glyph():
    return [
        bar(30, -10, 130, 710, 100),
        [(130, 250, True), (400, 540, True), (540, 540, True), (240, 240, True), (540, -10, True), (400, -10, True), (130, 250, True)],
    ]


def z_glyph():
    return [[(60, 540, True), (470, 540, True), (470, 440, True), (200, 100, True), (480, 100, True), (480, 0, True), (50, 0, True), (50, 100, True), (330, 440, True), (60, 440, True)]]


def G_kap():
    """Greek capital Omega (Ω): a footed circle."""
    return [
        [
            (120, 0, True), (30, 120, False), (30, 300, True), (30, 560, False),
            (280, 660, True), (530, 560, False), (530, 300, True), (530, 120, False),
            (440, 0, True), (440, 100, True), (470, 160, False), (470, 300, True),
            (470, 480, False), (280, 560, True), (90, 480, False), (90, 300, True),
            (90, 160, False), (120, 100, True),
        ],
    ]


def G_lambda():
    return [
        [(30, -10, True), (140, -10, True), (280, 330, True), (420, -10, True), (530, -10, True), (340, 460, True), (340, 700, True), (230, 700, True), (230, 460, True)],
    ]


def G_alpha():
    return [
        [
            (530, -10, True), (430, -10, True), (398, 120, True), (320, 60, False),
            (200, 40, False), (40, 180, True), (40, 360, True), (170, 520, False),
            (330, 500, False), (398, 400, True), (430, 530, True), (530, 530, True),
            (530, 430, True), (470, 430, True), (470, 90, True), (530, 90, True),
        ],
        elli(255, 280, 105, 115, hole=True),
    ]


def G_mu():
    return [
        bar(40, -190, 120, 540, 80),
        bar(440, -190, 520, 540, 80),
        [(120, 540, True), (210, 540, True), (280, 220, True), (350, 540, True), (440, 540, True), (440, 460, True), (360, 460, True), (280, 100, True), (200, 460, True), (120, 460, True)],
    ]


def G_pi():
    return [bar(40, 460, 520, 540, 80), bar(120, -10, 200, 500, 80), bar(360, -10, 440, 500, 80)]


def G_delta():
    return [
        [(280, 620, True), (220, 520, False), (120, 400, False), (60, 250, True),
         (60, 90, False), (160, -10, True), (400, -10, True), (500, 90, False),
         (500, 250, True), (440, 400, False), (340, 520, False)],
        elli(280, 240, 100, 120, hole=True),
    ]


def G_sigma():
    return [
        [
            (540, 540, True), (120, 540, True), (30, 430, False), (30, 250, True),
            (110, 80, False), (280, 40, True), (400, 90, False), (460, 170, True),
            (370, 210, True), (330, 160, False), (270, 140, True), (180, 170, False),
            (120, 250, True), (120, 380, False), (170, 440, True), (540, 440, True),
        ],
    ]


def G_omega():
    return [
        [
            (40, -10, True), (130, -10, True), (160, 60, False), (230, 100, True),
            (330, 100, True), (400, 60, False), (430, -10, True), (520, -10, True),
            (540, 100, False), (500, 220, False), (430, 300, True), (500, 380, False),
            (540, 500, False), (520, 600, True), (430, 600, True), (400, 520, False),
            (350, 450, True), (210, 450, True), (160, 520, False), (130, 600, True),
            (40, 600, True), (20, 500, False), (60, 380, False), (130, 300, True),
            (60, 220, False), (20, 100, False),
        ],
    ]


def C_de():
    """Cyrillic д: a house with legs."""
    return [
        [(100, -190, True), (200, -190, True), (200, -60, True), (360, -60, True), (360, -190, True), (460, -190, True), (460, -60, True), (510, -60, True), (510, 40, True), (460, 40, True),
         (460, 300, True), (360, 480, True), (200, 480, True), (100, 300, True), (100, 40, True), (50, 40, True), (50, -60, True), (100, -60, True)],
        [(200, 90, True), (360, 90, True), (360, 270, True), (295, 380, True), (265, 380, True), (200, 270, True)],
    ]


def C_zhe():
    return [
        bar(230, 0, 330, 540, 90),
        [(120, 200, True), (230, 200, True), (230, 300, True), (120, 300, True)],
        [(120, 440, True), (210, 270, True), (290, 310, True), (200, 480, True), (120, 540, True)],
        [(120, 0, True), (200, 60, True), (290, 230, True), (210, 270, True), (120, 100, True)],
        [(330, 200, True), (440, 200, True), (440, 300, True), (330, 300, True)],
        [(350, 270, True), (440, 100, True), (440, 0, True), (350, 230, True)],
        [(350, 310, True), (440, 440, True), (440, 540, True), (350, 310, True)],
    ]


def C_ya():
    return [
        bar(60, 0, 160, 540, 100),
        [(160, 250, True), (300, 540, True), (420, 540, True), (250, 250, True), (420, 0, True), (300, 0, True)],
        elli(220, 130, 90, 130),
    ]


def C_be():
    return [
        bar(60, 0, 160, 710, 100),
        bar(160, 610, 380, 710, 100),
        elli(280, 240, 160, 150),
        elli(280, 240, 60, 55, hole=True),
    ]


def A_el():
    return [bar(60, 0, 160, 540, 100), [(160, 0, True), (260, 0, True), (260, 240, True), (380, 0, True), (480, 0, True), (330, 270, True), (480, 540, True), (380, 540, True), (260, 300, True), (260, 540, True), (160, 540, True)]]


def C_i():
    return [bar(60, 0, 160, 540, 100), bar(400, 0, 500, 540, 100), bar(160, 220, 400, 320, 90)]


def C_en():
    return [bar(60, 0, 160, 540, 100), bar(400, 0, 500, 540, 100), bar(160, 0, 400, 100, 90)]


def ar_ba():
    """Arabic ب isolated: a shallow bowl and its dot below."""
    return [
        [(30, 180, True), (60, 60, False), (180, 20, True), (380, 20, True),
         (470, 60, False), (500, 150, True), (430, 240, False), (300, 270, True),
         (120, 260, False), (30, 180, True)],
        elli(265, 150, 150, 60, hole=True),
        elli(265, 40, 45, 45),
    ]


def cjk_zhong():
    """中: a hollow box with a vertical stroke through it."""
    return [
        rect(150, 180, 810, 720),
        rectccw(250, 290, 710, 610),
        bar(435, -40, 565, 940, 130),
    ]


def cjk_wen():
    """文: strokes."""
    return [
        [(60, 540, True), (140, 620, True), (500, 620, True), (560, 540, True), (680, 540, True), (600, 700, True), (120, 700, True)],
        [(300, 620, True), (400, 620, True), (400, 900, True), (300, 900, True)],
        [(120, 40, True), (170, -60, False), (300, -60, True), (520, 180, False), (700, 520, True), (610, 560, True), (450, 260, False), (300, 60, False), (200, 60, True), (140, 140, True)],
    ]


def smile():
    """U+1F600: a round face, two eyes, a smiling mouth."""
    return [
        elli(500, 500, 430, 430),
        elli(360, 620, 60, 90, hole=True),
        elli(640, 620, 60, 90, hole=True),
        [
            (250, 400, True), (290, 300, False), (390, 250, False), (500, 230, True),
            (610, 250, False), (710, 300, False), (750, 400, True), (690, 430, True),
            (630, 350, False), (500, 330, True), (370, 350, False), (310, 430, True),
        ],
        elli(500, 420, 200, 80, hole=True),
    ]


def euro():
    return [
        [(560, 150, True), (470, 40, False), (320, 10, True), (170, 40, False), (80, 160, True), (40, 300, True), (80, 440, False), (170, 560, False), (320, 590, True), (470, 560, False), (560, 450, True),
         (450, 450, True), (380, 500, False), (310, 500, True), (200, 460, False), (150, 370, True), (430, 370, True), (430, 260, True), (150, 260, True), (200, 140, False), (310, 100, True),
         (380, 100, False), (450, 150, True)],
    ]


def ss():
    """ß."""
    return [
        [
            (60, 0, True), (160, 0, True), (160, 380, True), (160, 500, False),
            (270, 560, True), (350, 600, False), (350, 660, True), (300, 700, False),
            (220, 660, False), (180, 590, True), (120, 640, False), (140, 720, True),
            (60, 740, True),
        ],
        [
            (160, 200, True), (300, 260, False), (400, 320, True), (480, 380, False),
            (480, 460, True), (430, 520, False), (330, 540, True), (330, 440, True),
            (390, 420, False), (390, 350, True), (300, 290, False), (160, 300, True),
        ],
    ]


# ─── the character set ──────────────────────────────────────────────────────

DRAWN = {}
COMPOSITE = {}
ADV = {}


def add(cp, adv, contours):
    DRAWN[cp] = contours
    ADV[cp] = adv


def addc(cp, adv, parts, use_my_metrics=False):
    """A composite: parts = [(base cp, dx, dy, scale or None)]."""
    COMPOSITE[cp] = (parts, use_my_metrics)
    ADV[cp] = adv


# ASCII: letters with the real outlines, the rest from strokes
add(32, 280, [])
add(33, 300, [bar(100, 0, 200, 520, 100), rect(100, 610, 200, 710)])
add(34, 340, [bar(60, 560, 120, 720, 60), bar(220, 560, 280, 720, 60)])
add(35, 600, [bar(90, -20, 190, 740, 90), bar(410, -20, 510, 740, 90), bar(30, 180, 570, 270, 90), bar(30, 450, 570, 540, 90)])
add(36, 600, [bar(60, 130, 540, 220, 90), bar(60, 400, 540, 490, 90),
              [(80, 220, True), (180, 220, True), (180, 600, True), (500, 600, True), (500, 700, True), (400, 700, True), (400, 760, True), (300, 760, True), (300, 700, True), (80, 700, True)],
              [(400, 220, True), (500, 220, True), (500, 120, True), (400, 120, True)],
              [(200, -60, True), (300, -60, True), (300, 0, True), (400, 0, True), (400, 100, True), (200, 100, True)]])
add(37, 700, [elli(140, 560, 90, 90), elli(140, 560, 30, 30, hole=True),
              elli(560, 130, 90, 90), elli(560, 130, 30, 30, hole=True),
              [(40, 0, True), (140, 0, True), (660, 690, True), (560, 690, True)]])
add(38, 640, [[(600, 0, True), (480, 300, True), (300, 430, False), (230, 500, True), (250, 560, True),
               (320, 590, True), (390, 540, False), (380, 460, True), (320, 300, False), (600, 0, True), (700, 0, True),
               (430, 350, True), (560, 550, False), (500, 680, True), (380, 710, True), (230, 680, True), (150, 550, True),
               (190, 440, False), (300, 370, True), (430, 260, False), (480, 180, True), (430, 90, True), (340, 60, True),
               (250, 100, False), (200, 190, True), (290, 230, True), (390, 190, False), (520, 60, True), (620, 0, True)]])
add(39, 240, [bar(70, 560, 130, 720, 60)])
add(40, 340, [[(240, 740, True), (110, 620, False), (60, 450, True), (60, 260, True), (110, 90, False), (240, -30, True), (240, 80, True), (160, 180, False), (130, 300, True), (130, 410, True), (160, 530, False), (240, 630, True)]])
add(41, 340, [[(100, 740, True), (230, 620, False), (280, 450, True), (280, 260, True), (230, 90, False), (100, -30, True), (100, 80, True), (180, 180, False), (210, 300, True), (210, 410, True), (180, 530, False), (100, 630, True)]])
add(42, 500, [[(70, 380, True), (250, 380, True), (180, 200, True), (320, 200, True), (250, 380, True), (430, 380, True), (430, 480, True), (320, 480, True), (390, 660, True), (250, 660, True), (180, 480, True), (70, 480, True)]])
add(43, 600, [bar(50, 270, 550, 370, 100), bar(250, 70, 350, 570, 100)])
add(44, 300, [[(190, 150, True), (190, 20, True), (100, -140, True), (210, -140, True), (290, 20, True), (290, 150, True)]])
add(45, 400, [bar(60, 270, 340, 370, 100)])
add(46, 300, [rect(100, 0, 200, 100)])
add(47, 500, [[(400, -20, True), (500, -20, True), (100, 740, True), (0, 740, True)]])
add(48, 600, [elli(300, 350, 210, 360), elli(300, 350, 90, 170, hole=True)])
add(49, 600, [[(110, 470, True), (330, 350, True), (430, 350, True), (430, -10, True), (530, -10, True), (530, 710, True), (430, 710, True), (430, 450, True), (160, 590, True), (110, 590, True)]])
add(50, 600, [[(110, 500, True), (160, 590, False), (280, 620, True), (400, 590, False), (450, 490, True), (450, 420, True), (400, 330, True), (110, 0, True), (460, 0, True), (460, 100, True), (230, 100, True), (390, 270, True), (480, 340, True), (550, 450, True), (550, 520, True), (470, 660, False), (280, 710, True), (100, 660, False), (10, 520, True)]])
add(51, 600, [[(90, 480, True), (170, 590, False), (300, 620, True), (420, 590, False), (490, 490, True), (490, 400, True), (430, 310, True), (360, 280, True), (450, 240, True), (510, 160, True), (510, 70, True), (430, -60, False), (300, -100, True), (170, -60, False), (100, 70, True), (190, 130, True), (240, 60, False), (300, 30, True), (380, 60, False), (410, 120, True), (410, 180, True), (350, 230, True), (200, 280, True), (200, 330, True), (300, 350, True), (390, 420, True), (390, 470, True), (340, 520, True), (280, 530, True), (210, 500, True), (180, 440, True)]])
add(52, 600, [[(330, 0, True), (430, 0, True), (430, 160, True), (540, 160, True), (540, 260, True), (430, 260, True), (430, 710, True), (320, 710, True), (60, 300, True), (60, 210, True), (330, 210, True)],
              [(330, 210, True), (330, 560, True), (120, 210, True)]])
add(53, 600, [[(110, 500, True), (180, 610, False), (300, 640, True), (410, 600, False), (470, 500, True), (470, 420, True), (420, 330, True), (340, 300, True), (420, 260, True), (470, 170, True), (470, 80, True), (400, -50, False), (280, -90, True), (160, -50, False), (100, 70, True), (190, 130, True), (230, 50, False), (290, 20, True), (360, 50, False), (380, 110, True), (380, 180, True), (330, 230, True), (180, 280, True), (110, 400, True)],
              [(110, 500, True), (200, 530, True), (350, 380, True), (360, 430, True), (400, 480, True), (380, 560, True), (280, 540, True), (170, 560, True)]])
add(54, 600, [[(90, 120, True), (150, -50, False), (300, -100, True), (450, -50, False), (510, 120, True), (510, 240, True), (440, 350, True), (510, 440, True), (510, 540, True), (440, 660, False), (300, 700, True), (160, 660, False), (90, 540, True), (190, 470, True), (240, 550, False), (300, 600, True), (370, 550, False), (410, 460, True), (360, 360, True), (270, 310, True), (90, 310, True)],
              [(190, 210, True), (190, 130, True), (240, 40, False), (300, 10, True), (360, 40, False), (410, 130, True), (410, 210, True), (360, 300, False), (300, 330, True), (240, 300, False)]])
add(55, 600, [[(60, 710, True), (60, 610, True), (390, 100, True), (390, -10, True), (490, -10, True), (490, 90, True), (170, 610, True), (540, 610, True), (540, 710, True)]])
add(56, 600, [[(140, 480, True), (180, 570, False), (300, 610, True), (420, 570, False), (460, 480, True), (460, 410, True), (400, 320, True), (350, 300, True), (410, 270, True), (460, 180, True), (460, 110, True), (420, 20, False), (300, -20, True), (180, 20, False), (140, 110, True), (140, 180, True), (190, 270, True), (250, 290, True), (190, 320, True), (140, 410, True)],
              [(240, 450, True), (240, 400, True), (280, 350, True), (320, 350, True), (360, 400, True), (360, 450, True), (320, 520, True), (280, 520, True)],
              [(240, 170, True), (240, 110, True), (280, 60, True), (320, 60, True), (360, 110, True), (360, 170, True), (320, 240, True), (280, 240, True)]])
add(57, 600, [[(90, 520, True), (150, 650, False), (300, 690, True), (450, 650, False), (510, 480, True), (510, 350, True), (440, 240, True), (510, 150, True), (510, 40, True), (450, -80, False), (300, -120, True), (150, -80, False), (90, 40, True), (190, 110, True), (240, 30, False), (300, 0, True), (360, 30, False), (410, 110, True), (360, 200, True), (270, 250, True), (90, 250, True)],
              [(190, 470, True), (240, 560, False), (300, 590, True), (360, 560, False), (410, 470, True), (410, 390, True), (360, 300, False), (300, 270, True), (240, 300, False), (190, 390, True)]])
add(58, 300, [rect(100, 300, 200, 400), rect(100, 0, 200, 100)])
add(59, 300, [[(190, 150, True), (190, 20, True), (100, -140, True), (210, -140, True), (290, 20, True), (290, 150, True)], rect(100, 300, 200, 400)])
add(60, 600, [[(540, 620, True), (160, 620, True), (160, 520, True), (400, 350, True), (160, 180, True), (160, 80, True), (540, 80, True), (540, 180, True), (310, 350, True), (540, 520, True)]])
add(61, 600, [bar(60, 200, 540, 290, 90), bar(60, 450, 540, 540, 90)])
add(62, 600, [[(60, 620, True), (440, 620, True), (440, 520, True), (200, 350, True), (440, 180, True), (440, 80, True), (60, 80, True), (60, 180, True), (290, 350, True), (60, 520, True)]])
add(63, 500, [[(90, 520, True), (150, 620, False), (250, 670, True), (380, 630, False), (420, 530, True), (420, 470, True), (360, 420, True), (310, 380, True), (310, 260, True), (200, 260, True), (200, 400, True), (250, 450, True), (310, 490, True), (300, 540, True), (240, 570, True), (170, 540, True), (150, 480, True)],
              rect(200, 60, 310, 160)])
add(64, 700, [elli(360, 330, 280, 280), elli(360, 330, 190, 190, hole=True),
              [(170, 620, True), (170, 200, True), (270, 200, True), (270, 620, True), (390, 570, True), (450, 470, True), (450, 200, True), (550, 200, True), (550, 480, True), (470, 620, True)]])
add(65, 680, A_glyph())
add(66, 660, [bar(60, 0, 160, 710, 100), bar(160, 610, 470, 710, 100), elli(400, 580, 130, 130), elli(400, 580, 40, 30, hole=True),
              bar(160, 310, 440, 410, 100), elli(390, 140, 140, 140), elli(390, 140, 45, 40, hole=True)])
add(67, 660, [[(600, 160, True), (530, 30, False), (340, -10, True), (140, 30, False), (60, 200, True), (60, 500, True), (140, 680, False), (340, 710, True), (530, 670, False), (600, 550, True), (500, 550, True), (450, 610, False), (340, 610, True), (220, 580, False), (160, 460, True), (160, 250, True), (220, 130, False), (340, 100, True), (450, 100, False), (500, 160, True)]])
add(68, 700, [bar(60, 0, 160, 710, 100), elli(360, 350, 200, 360), elli(360, 350, 100, 260, hole=True)])
add(69, 620, [bar(60, 0, 560, 100, 100), bar(60, 610, 560, 710, 100), bar(60, 0, 160, 710, 100), bar(60, 300, 480, 400, 100)])
add(70, 580, [bar(60, 610, 540, 710, 100), bar(60, 0, 160, 710, 100), bar(60, 300, 460, 400, 100)])
add(71, 700, [elli(360, 350, 240, 360), elli(360, 350, 140, 260, hole=True), bar(360, 300, 600, 400, 100)])
add(72, 720, H_glyph())
add(73, 300, [bar(90, 0, 210, 710, 120)])
add(74, 420, [bar(180, 0, 280, 710, 100), [(280, 0, True), (280, -110, True), (340, -200, True), (450, -200, True), (450, -290, True), (300, -290, True), (180, -200, True), (180, 0, True)]])
add(75, 680, [bar(60, -10, 160, 710, 100),
              [(160, 250, True), (430, 710, True), (560, 710, True), (270, 240, True), (560, -10, True), (430, -10, True), (160, 250, True)]])
add(76, 580, [bar(60, 0, 160, 710, 100), bar(60, 0, 500, 100, 100)])
add(77, 860, [bar(60, -10, 160, 710, 100), bar(700, -10, 800, 710, 100),
              [(160, 710, True), (280, 710, True), (430, 220, True), (580, 710, True), (700, 710, True), (700, 610, True), (600, 610, True), (480, 120, True), (380, 120, True), (260, 610, True), (160, 610, True)]])
add(78, 700, [bar(60, -10, 160, 710, 100), bar(540, -10, 640, 710, 100),
              [(160, 710, True), (280, 710, True), (540, 120, True), (540, 710, True), (640, 710, True), (640, -10, True), (520, -10, True), (260, 580, True), (260, -10, True), (160, -10, True)]])
add(79, 720, [elli(360, 350, 250, 360)])
add(80, 600, [bar(60, 0, 160, 710, 100), bar(160, 610, 500, 710, 100), elli(400, 480, 150, 130)])
add(81, 720, [elli(360, 350, 250, 360), [(260, -190, True), (360, -190, True), (360, -60, True), (460, 40, True), (360, 110, True), (260, 0, True)]])
add(82, 640, [bar(60, 0, 160, 710, 100), bar(160, 610, 480, 710, 100), elli(390, 470, 160, 140),
              [(160, 350, True), (300, 350, True), (480, 90, True), (480, 0, True), (350, 0, True), (160, 260, True)]])
add(83, 600, s_glyph())
add(84, 620, [bar(30, 610, 590, 710, 100), bar(260, 0, 360, 660, 100)])
add(85, 700, [bar(60, -10, 160, 710, 100), bar(540, -10, 640, 710, 100), elli(350, 350, 190, 360)])
add(86, 680, [[(20, 710, True), (140, 710, True), (340, 160, True), (540, 710, True), (660, 710, True), (400, -10, True), (280, -10, True)]])
add(87, 940, w_glyph())
add(88, 640, x_glyph())
add(89, 620, y_glyph())
add(90, 600, z_glyph())
add(91, 340, [[(240, 740, True), (60, 740, True), (60, -30, True), (240, -30, True), (240, 80, True), (170, 80, True), (170, 630, True), (240, 630, True)]])
add(92, 500, [[(100, -20, True), (0, -20, True), (400, 740, True), (500, 740, True)]])
add(93, 340, [[(100, 740, True), (280, 740, True), (280, -30, True), (100, -30, True), (100, 80, True), (170, 80, True), (170, 630, True), (100, 630, True)]])
add(94, 500, [[(250, 740, True), (80, 520, True), (180, 520, True), (250, 620, True), (320, 520, True), (420, 520, True)]])
add(95, 500, [bar(20, -140, 480, -60, 80)])
add(96, 320, [[(200, 540, True), (100, 720, True), (200, 720, True), (250, 600, True), (250, 540, True)]])
add(97, 560, a_glyph())
add(98, 560, b_glyph())
add(99, 520, c_glyph())
add(100, 560, d_glyph())
add(101, 560, e_glyph())
add(102, 360, f_glyph())
add(103, 560, g_glyph())
add(104, 560, h_glyph())
add(105, 280, i_glyph())
add(106, 300, j_glyph())
add(107, 540, k_glyph())
add(108, 280, l_glyph())
add(109, 860, m_glyph())
add(110, 560, n_glyph())
add(111, 560, bowl_with_hole(280, 280, 250, 270, 130, 150))
add(112, 560, p_glyph())
add(113, 560, q_glyph())
add(114, 380, r_glyph())
add(115, 520, s_glyph())
add(116, 360, t_glyph())
add(117, 560, u_glyph())
add(118, 520, v_glyph())
add(119, 760, w_glyph())
add(120, 520, x_glyph())
add(121, 520, y_glyph())
add(122, 520, z_glyph())
add(123, 340, [[(240, 740, True), (140, 660, True), (140, 400, True), (60, 350, True), (140, 300, True), (140, 40, True), (240, -30, True), (240, 70, True), (180, 130, True), (180, 340, True), (260, 400, True), (260, 300, True), (240, 350, True), (240, 680, True)]])
add(124, 280, [bar(110, -140, 190, 740, 80)])
add(125, 340, [[(100, 740, True), (200, 660, True), (200, 400, True), (280, 350, True), (200, 300, True), (200, 40, True), (100, -30, True), (100, 70, True), (160, 130, True), (160, 340, True), (80, 400, True), (80, 300, True), (100, 350, True), (100, 680, True)]])
add(126, 500, [[(40, 430, True), (100, 380, False), (250, 300, True), (400, 220, True), (460, 150, True), (460, 210, True), (380, 280, False), (250, 360, True), (120, 440, False), (40, 490, True)]])

# Latin-1 and friends: composites over the ASCII bases
addc(0xC0, 680, [(65, 0, 0, None), (96, 120, 0, None)])          # À
addc(0xC1, 680, [(65, 0, 0, None), (39, 120, 0, None)])          # Á
addc(0xC2, 680, [(65, 0, 0, None), (94, 60, 0, None)])           # Â
addc(0xC3, 680, [(65, 0, 0, None), (126, 40, 420, None)])        # Ã
addc(0xC4, 680, [(65, 0, 0, None), (0xA8, 70, 0, None)])         # Ä
addc(0xC5, 680, [(65, 0, 0, None), (0xDA, 190, 300, 0x3666)])    # Å (ring, scaled 0.85)
addc(0xC7, 660, [(67, 0, 0, None), (0xB8, 140, -20, None)])      # Ç
addc(0xC8, 620, [(69, 0, 0, None), (96, 180, 0, None)])          # È
addc(0xC9, 620, [(69, 0, 0, None), (39, 180, 0, None)])          # É
addc(0xCA, 620, [(69, 0, 0, None), (94, 120, 0, None)])          # Ê
addc(0xCB, 620, [(69, 0, 0, None), (0xA8, 130, 0, None)])        # Ë
addc(0xCC, 300, [(73, 0, 0, None), (96, -30, 0, None)])          # Ì
addc(0xCD, 300, [(73, 0, 0, None), (39, -30, 0, None)])          # Í
addc(0xCE, 300, [(73, 0, 0, None), (94, -80, 0, None)])          # Î
addc(0xCF, 300, [(73, 0, 0, None), (0xA8, -30, 0, None)])        # Ï
addc(0xD1, 700, [(78, 0, 0, None), (126, 90, 0, None)])          # Ñ
addc(0xD2, 720, [(79, 0, 0, None), (96, 160, 0, None)])          # Ò
addc(0xD3, 720, [(79, 0, 0, None), (39, 160, 0, None)])          # Ó
addc(0xD4, 720, [(79, 0, 0, None), (94, 100, 0, None)])          # Ô
addc(0xD5, 720, [(79, 0, 0, None), (126, 80, 420, None)])        # Õ
addc(0xD6, 720, [(79, 0, 0, None), (0xA8, 110, 0, None)])        # Ö
addc(0xD9, 700, [(85, 0, 0, None), (96, 170, 0, None)])          # Ù
addc(0xDA, 700, [(85, 0, 0, None), (39, 170, 0, None)])          # Ú
addc(0xDB, 700, [(85, 0, 0, None), (94, 110, 0, None)])          # Û
addc(0xDC, 700, [(85, 0, 0, None), (0xA8, 120, 0, None)])        # Ü
addc(0xDD, 620, [(89, 0, 0, None), (39, 110, 0, None)])          # Ý
add(0xDF, 600, ss())                                             # ß (drawn)
addc(0xE0, 560, [(97, 0, 0, None), (96, 90, 0, None)])           # à
addc(0xE1, 560, [(97, 0, 0, None), (39, 90, 0, None)])           # á
addc(0xE2, 560, [(97, 0, 0, None), (94, 40, 0, None)])           # â
addc(0xE3, 560, [(97, 0, 0, None), (126, 20, 430, None)])        # ã
addc(0xE4, 560, [(97, 0, 0, None), (0xA8, 50, 0, None)])         # ä
addc(0xE7, 520, [(99, 0, 0, None), (0xB8, 100, -20, None)])      # ç
addc(0xE8, 560, [(101, 0, 0, None), (96, 90, 0, None)])          # è
addc(0xE9, 999, [(101, 0, 0, None), (39, 90, 0, None)], use_my_metrics=True)  # é (its own advance is a decoy: USE_MY_METRICS gives the base's)
addc(0xEA, 560, [(101, 0, 0, None), (94, 40, 0, None)])          # ê
addc(0xEB, 560, [(101, 0, 0, None), (0xA8, 50, 0, None)])        # ë
addc(0xEC, 280, [(105, 0, 0, None), (96, -20, 0, None)])         # ì
addc(0xED, 280, [(105, 0, 0, None), (39, -20, 0, None)])         # í
addc(0xEE, 280, [(105, 0, 0, None), (94, -70, 0, None)])         # î
addc(0xEF, 280, [(105, 0, 0, None), (0xA8, -20, 0, None)])       # ï
addc(0xF1, 560, [(110, 0, 0, None), (126, 70, 430, None)])       # ñ
addc(0xF2, 560, [(111, 0, 0, None), (96, 90, 0, None)])          # ò
addc(0xF3, 560, [(111, 0, 0, None), (39, 90, 0, None)])          # ó
addc(0xF4, 560, [(111, 0, 0, None), (94, 40, 0, None)])          # ô
addc(0xF5, 560, [(111, 0, 0, None), (126, 20, 430, None)])       # õ
addc(0xF6, 560, [(111, 0, 0, None), (0xA8, 50, 0, None)])        # ö
addc(0xF9, 560, [(117, 0, 0, None), (96, 90, 0, None)])          # ù
addc(0xFA, 560, [(117, 0, 0, None), (39, 90, 0, None)])          # ú
addc(0xFB, 560, [(117, 0, 0, None), (94, 40, 0, None)])          # û
addc(0xFC, 560, [(117, 0, 0, None), (0xA8, 50, 0, None)])        # ü
addc(0xFD, 520, [(121, 0, 0, None), (39, 60, 0, None)])          # ý
addc(0xFF, 520, [(121, 0, 0, None), (0xA8, 20, 0, None)])        # ÿ

# the accent glyphs themselves (drawn, small advances)
add(39, 240, DRAWN[39])
add(0xA8, 340, [bar(50, 620, 130, 700, 60), bar(210, 620, 290, 700, 60)])       # ¨
add(0xB8, 340, [[(230, -10, True), (140, -60, False), (100, -150, True), (100, -210, True), (190, -210, True), (190, -140, True), (230, -80, False), (290, -10, True)]])  # ¸
add(0xDA, 340, [[(170, 560, True), (100, 750, True), (210, 750, True), (270, 640, True), (270, 560, True)]])  # ˚ ring
add(126, 500, DRAWN[126])
add(0x20AC, 600, euro())

# Greek
add(0x3B1, 560, G_alpha())
add(0x3B4, 560, G_delta())
add(0x3BB, 560, G_lambda())
add(0x3BC, 600, G_mu())
add(0x3C0, 600, G_pi())
add(0x3C3, 560, G_sigma())
add(0x3C9, 600, G_omega())
add(0x3A9, 640, G_kap())

# Cyrillic
add(0x430, 560, A_el())
add(0x431, 560, C_be())
add(0x438, 560, C_i())
add(0x43D, 560, C_en())
add(0x434, 600, C_de())
add(0x436, 680, C_zhe())
add(0x44F, 600, C_ya())

# Arabic
add(0x628, 560, ar_ba())

# CJK
add(0x4E2D, 1000, cjk_zhong())
add(0x6587, 1000, cjk_wen())

# outside the BMP
add(0x1F600, 1000, smile())

COMPOSITE_PTS = {}
COMPOSITE_USEMETRICS = {}

# accented composite definitions live in COMPOSITE (cp -> (parts, flag));
# Ǻ (U+01FA) is the nested one: Å (itself a composite) plus an acute
addc(0x1FA, 680, [(0xC5, 0, 0, None), (39, 240, 340, None)])     # Ǻ

# ─── glyph ids, resolution ──────────────────────────────────────────────────

BMP_CPS = sorted([cp for cp in list(DRAWN) + list(COMPOSITE) if cp <= 0xFFFF])
SMP_CPS = sorted([cp for cp in list(DRAWN) if cp > 0xFFFF])
ORDER = [0] + BMP_CPS + SMP_CPS           # gid 0 = .notdef
GID = {cp: i for i, cp in enumerate(ORDER)}
NUM_GLYPHS = len(ORDER)
NHM = NUM_GLYPHS - 3                      # the last three take a shared advance
KERN_PAIRS = [(GID[65], GID[86], -90), (GID[65], GID[87], -70), (GID[86], GID[65], -90),
              (GID[87], GID[65], -70), (GID[80], GID[101], -40), (GID[84], GID[111], -70),
              (GID[89], GID[101], -50), (GID[70], GID[44], -60), (GID[118], GID[97], -40),
              (GID[65], GID[118], -30)]


def advance_of(cp):
    """The advance a reader sees: glyphs from NHM on share the entry of
    glyph NHM-1 (the hmtx tail), e-acute takes its base's (USE_MY_METRICS)."""
    if cp == 0:
        return 300
    gid = GID[cp]
    if cp == 0xE9:
        return ADV[101]
    if gid >= NHM:
        base_cp = ORDER[NHM - 1]
        return ADV[base_cp]
    return ADV[cp]


def lsb_of(cp):
    if cp == 0 or cp in COMPOSITE:
        return 0
    cs = DRAWN[cp]
    if not cs:
        return 0
    return min(p[0] for c in cs for p in c)


def resolve_contours(cp, m=(1.0, 0.0, 0.0, 1.0), dx=0, dy=0, depth=0):
    """The glyph's whole outline in font units: composites unfolded, each
    component's transform composed (the offset is in the parent's units and
    is not scaled by the component's own transform, as the default goes)."""
    out = []
    if depth > 16 or (cp not in DRAWN and cp not in COMPOSITE):
        return out
    if cp in COMPOSITE:
        parts, _ = COMPOSITE[cp]
        for (bcp, pdx, pdy, scale) in parts:
            if scale is None:
                sm = (1.0, 0.0, 0.0, 1.0)
            else:
                s = scale / 16384.0
                sm = (s, 0.0, 0.0, s)
            a, b, c, d = m
            na = a * sm[0] + b * sm[2]
            nb = a * sm[1] + b * sm[3]
            nc = c * sm[0] + d * sm[2]
            nd = c * sm[1] + d * sm[3]
            ndx = a * pdx + b * pdy + dx
            ndy = c * pdx + d * pdy + dy
            out += resolve_contours(bcp, (na, nb, nc, nd), ndx, ndy, depth + 1)
        return out
    for cont in DRAWN[cp]:
        nc = []
        for (x, y, on) in cont:
            a, b, cc, d = m
            nc.append((round(a * x + b * y + dx), round(cc * x + d * y + dy), on))
        out.append(nc)
    return out


# ─── the TrueType file ──────────────────────────────────────────────────────

def u16(v):
    return struct.pack(">H", v & 0xFFFF)


def s16(v):
    return struct.pack(">h", v)


def u32(v):
    return struct.pack(">I", v & 0xFFFFFFFF)


def pad4(b):
    return b + b"\0" * ((4 - len(b) % 4) % 4)


def checksum(b):
    b = pad4(b)
    s = 0
    for i in range(0, len(b), 4):
        s = (s + struct.unpack(">I", b[i:i + 4])[0]) & 0xFFFFFFFF
    return s


def encode_simple(contours):
    """A simple glyph: two-byte coordinate deltas, no instructions."""
    pts = [p for c in contours for p in c]
    if not pts:
        return b""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0 = min(xs), min(ys)
    out = s16(len(contours)) + s16(x0) + s16(min(ys)) + s16(max(xs)) + s16(max(ys))
    end = 0
    for c in contours:
        end += len(c)
        out += u16(end - 1)
    out += u16(0)                                    # instructionLength
    for p in pts:
        out += bytes((1 if p[2] else 0,))            # flags: one byte each
    lx = 0
    ly = 0
    for p in pts:
        out += s16(p[0] - lx)
        lx = p[0]
    for p in pts:
        out += s16(p[1] - ly)
        ly = p[1]
    return out


def encode_composite(cp):
    parts, umm = COMPOSITE[cp]
    n = len(parts)
    out = s16(-1) + s16(0) + s16(0) + s16(1000) + s16(1000)
    for i, (bcp, pdx, pdy, scale) in enumerate(parts):
        flags = 0x0002 | 0x0001                      # XY values, words
        if i < n - 1:
            flags |= 0x0020                          # MORE_COMPONENTS
        if scale is not None:
            flags |= 0x0008
        if umm and i == 0:
            flags |= 0x0200                          # USE_MY_METRICS
        out += u16(flags) + u16(GID[bcp]) + s16(pdx) + s16(pdy)
        if scale is not None:
            out += s16(scale)
    return out


def glyph_bytes(cp):
    if cp in COMPOSITE:
        return encode_composite(cp)
    if cp not in DRAWN or not DRAWN[cp]:
        return b""
    return encode_simple(DRAWN[cp])


def runs(cps):
    """Contiguous code point runs, each ascending."""
    out = []
    for cp in sorted(cps):
        if out and cp == out[-1][1] + 1:
            out[-1][1] = cp
        else:
            out.append([cp, cp])
    return out


def cmap_sub4():
    segs = []
    for a, b in runs(BMP_CPS):
        dv = (GID[a] - a) & 0xFFFF
        if dv > 32767:
            dv -= 65536
        segs.append((a, b, dv, 0))
    segs.append((0xFFFF, 0xFFFF, 1, 0))              # the last, to .notdef
    n = len(segs)
    sc2 = n * 2
    es = max(0, n.bit_length() - 1)
    sr = 16 * (1 << es)
    head = u16(4) + u16(0) + u16(0) + u16(sc2) + u16(sr) + u16(es) + u16(sc2 - sr)
    body = b""
    for (a, b, dv, ro) in segs:
        body += u16(b)
    body += u16(0)
    for (a, b, dv, ro) in segs:
        body += u16(a)
    for (a, b, dv, ro) in segs:
        body += s16(dv)
    for (a, b, dv, ro) in segs:
        body += u16(ro)
    t = head + body
    t = t[:2] + u16(len(t)) + t[4:]
    return t


def cmap_sub12():
    gs = []
    for a, b in runs(BMP_CPS + SMP_CPS):
        gs.append((a, b, GID[a]))
    body = b""
    for (a, b, g) in gs:
        body += u32(a) + u32(b) + u32(g)
    t = u16(12) + u16(0) + u32(0) + u32(0) + u32(len(gs)) + body
    t = t[:4] + u32(len(t)) + t[8:]
    return t


def build_font(short_loca=False):
    glyf = b""
    offs = []
    for cp in ORDER:
        offs.append(len(glyf))
        glyf += pad4(glyph_bytes(cp))
    offs.append(len(glyf))
    if short_loca:
        loca = b"".join(u16(o // 2) for o in offs)
    else:
        loca = b"".join(u32(o) for o in offs)
    hmtx = b""
    for i, cp in enumerate(ORDER):
        if i < NHM:
            hmtx += u16(advance_of(cp)) + s16(lsb_of(cp))
        else:
            hmtx += s16(lsb_of(cp))
    cmap = u16(0) + u16(3)
    subs = [cmap_sub4(), cmap_sub12()]
    recs = [(3, 1, subs[0]), (3, 10, subs[1]), (0, 4, subs[1])]
    body = b""
    off0 = 4 + 3 * 8
    placed = []
    for (p, e, t) in recs:
        placed.append((p, e, off0 + len(body)))
        body += t
    for (p, e, o) in placed:
        cmap += u16(p) + u16(e) + u32(o)
    cmap += body
    npair = len(KERN_PAIRS)
    kern_pairs = b"".join(u16(a) + u16(b) + s16(v) for (a, b, v) in sorted(KERN_PAIRS))
    kes = max(0, npair.bit_length() - 1)
    ksr = 6 * (1 << kes)
    sub = (u16(0) + u16(14 + 6 * npair) + u16(0x0001) + u16(npair) + u16(ksr) +
           u16(kes) + u16(npair * 6 - ksr) + kern_pairs)
    kern = u16(0) + u16(1) + sub
    maxp_pts = 0
    maxp_ctr = 0
    maxp_cpts = 0
    maxp_cctr = 0
    maxp_depth = 0
    for cp in ORDER:
        if cp in COMPOSITE:
            tot = 0
            ctr = 0
            depth = 0
            stack = [(cp, 1)]
            while stack:
                (x, d) = stack.pop()
                if x in COMPOSITE:
                    depth = max(depth, d)
                    for (bcp, _, _, _) in COMPOSITE[x][0]:
                        stack.append((bcp, d + 1))
                else:
                    tot += sum(len(c) for c in DRAWN[x])
                    ctr += len(DRAWN[x])
            maxp_cpts = max(maxp_cpts, tot)
            maxp_cctr = max(maxp_cctr, ctr)
            maxp_depth = max(maxp_depth, depth)
        else:
            cs = DRAWN.get(cp, [])
            maxp_pts = max(maxp_pts, sum(len(c) for c in cs))
            maxp_ctr = max(maxp_ctr, len(cs))
    # The bounds of every glyph's on-curve points (composites unfolded), as
    # head declares them. (Until December 17, 2026 the four fields were
    # written as xMin 0, yMin 0, xMax 1400, yMax -430: numbers in the wrong
    # order, and not measured.)
    gpts = [p for cp in ORDER for c in resolve_contours(cp) for p in c if p[2]]
    gx = [p[0] for p in gpts]
    gy = [p[1] for p in gpts]
    head = (u32(65536) + u32(65536) + u32(0) + u32(0x5F0F3CF5) + u16(0) + u16(UPEM) +
            b"\0" * 16 + s16(min(gx)) + s16(min(gy)) + s16(max(gx)) + s16(max(gy)) +
            u16(0) + u16(8) + s16(2) + s16(1 if not short_loca else 0) + s16(0))
    advmax = max(advance_of(cp) for cp in ORDER)
    hhea = (u32(65536) + s16(750) + s16(-250) + s16(90) + u16(advmax) +
            s16(0) + s16(0) + s16(1000) + s16(1) + s16(0) + s16(0) +
            s16(0) + s16(0) + s16(0) + s16(0) + s16(0) + u16(NHM))
    maxp = (u32(65536) + u16(NUM_GLYPHS) + u16(maxp_pts) + u16(maxp_ctr) +
            u16(maxp_cpts) + u16(maxp_cctr) + u16(2) + u16(0) + u16(0) + u16(0) +
            u16(0) + u16(0) + u16(0) + u16(0) + u16(0) + u16(maxp_depth))
    name_recs = [(3, 1, 0x409, 1, "Fides Test Sans"), (3, 1, 0x409, 2, "Regular"),
                 (3, 1, 0x409, 4, "Fides Test Sans Regular")]
    nbody = b""
    noff = 6 + 12 * len(name_recs)
    strs = b""
    for (p, e, l, nid, s) in name_recs:
        b = s.encode("utf-16-be")
        nbody += u16(p) + u16(e) + u16(l) + u16(nid) + u16(len(b)) + u16(noff + len(strs))
        strs += b
    name = u16(0) + u16(len(name_recs)) + u16(noff) + nbody + strs
    post = u32(0x00030000) + u32(0) + s16(0) + s16(0) + u32(0) + u32(0) + s16(0) + s16(0)
    tabs = {
        "cmap": cmap, "glyf": glyf, "head": head, "hhea": hhea, "hmtx": hmtx,
        "kern": kern, "loca": loca, "maxp": maxp, "name": name, "post": post,
    }
    tags = sorted(tabs)
    n = len(tags)
    es = max(0, n.bit_length() - 1)
    sr = 16 * (1 << es)
    dir0 = u32(65536) + u16(n) + u16(sr) + u16(es) + u16(n * 16 - sr)
    off = 12 + 16 * n
    place = {}
    body2 = b""
    for t in tags:
        d = pad4(tabs[t])
        place[t] = off + len(body2)
        body2 += d
    dirent = b""
    for t in tags:
        dirent += t.encode("ascii") + u32(checksum(tabs[t])) + u32(place[t]) + u32(len(tabs[t]))
    file0 = dir0 + dirent + body2
    adj = (0xB1B0AFBA - checksum(file0)) & 0xFFFFFFFF
    i = file0.index(head) + 8
    file1 = file0[:i] + u32(adj) + file0[i + 4:]
    return file1


# ─── the oracle ─────────────────────────────────────────────────────────────

SUB = 8            # 8x8 samples a pixel


def _flatten(contours, scale):
    """Contours of (x, y, on) font-unit points to closed polylines of float
    pixel coordinates: on-curve points as they are, quadratic pieces cut in
    24 chords (finer than the module's cut, so the comparison is honest)."""
    polys = []
    for cont in contours:
        n = len(cont)
        if n < 2:
            continue
        pts = [(x * scale, -y * scale, on) for (x, y, on) in cont]
        # find an on-curve point to start at
        first = -1
        for i, p in enumerate(pts):
            if p[2]:
                first = i
                break
        poly = []
        if first < 0:
            px, py = pts[-1][0], pts[-1][1]
            qx, qy = pts[0][0], pts[0][1]
            cur = ((px + qx) / 2, (py + qy) / 2)
            start = cur
            poly = [start]
            for i in range(n):
                cx, cy = pts[i][0], pts[i][1]
                nx = pts[(i + 1) % n][0]
                ny = pts[(i + 1) % n][1]
                nxt = ((cx + nx) / 2, (cy + ny) / 2) if i < n - 1 else start
                _quad_into(poly, cur, (cx, cy), nxt)
                cur = nxt
        else:
            cur = (pts[first][0], pts[first][1])
            start = cur
            poly = [start]
            i = 1
            while i <= n:
                j = (first + i) % n
                p = pts[j]
                if p[2]:
                    cur = (p[0], p[1])
                    poly.append(cur)
                    i += 1
                else:
                    k = (first + i + 1) % n
                    q = pts[k]
                    if q[2]:
                        _quad_into(poly, cur, (p[0], p[1]), (q[0], q[1]))
                        cur = (q[0], q[1])
                        i += 2
                    else:
                        mx = (p[0] + q[0]) / 2
                        my = (p[1] + q[1]) / 2
                        _quad_into(poly, cur, (p[0], p[1]), (mx, my))
                        cur = (mx, my)
                        i += 1
        if poly[-1] != start:
            poly.append(start)
        polys.append(poly)
    return polys


def _quad_into(poly, p0, c, p2):
    for i in range(1, 25):
        t = i / 24
        u = 1 - t
        poly.append((u * u * p0[0] + 2 * t * u * c[0] + t * t * p2[0],
                     u * u * p0[1] + 2 * t * u * c[1] + t * t * p2[1]))


def oracle_gid(gid, ppem):
    """(w, h, left, top, pixels) — an independent rasterization of the
    glyph: curves as curves, 8x8 samples a pixel, the non-zero rule."""
    cp = ORDER[gid]
    conts = resolve_contours(cp)
    scale = ppem / UPEM
    if not conts:
        return (0, 0, 0, 0, [])
    polys = _flatten(conts, scale)
    # the box comes from the outline's points, off-curve controls included
    # (the control box, as the module's loaded-point box goes), not from
    # the flattened chords
    xs = [x * scale for c in conts for (x, y, on) in c]
    ys = [-y * scale for c in conts for (x, y, on) in c]
    left = math.floor(min(xs))
    right = math.ceil(max(xs))
    top = math.ceil(-min(ys))
    bot = math.ceil(max(ys))
    w = right - left
    h = top + bot
    if w <= 0 or h <= 0:
        return (0, 0, 0, 0, [])
    pixels = [0] * (w * h)
    for j in range(h):
        acc = [0] * w
        # one pixel row: 8 sample rows, each walked with sorted crossings
        for s in range(SUB):
            sy = -(top - j) + (s + 0.5) / SUB
            cross = []
            for poly in polys:
                m = len(poly)
                for i in range(m):
                    x0, y0 = poly[i]
                    x1, y1 = poly[(i + 1) % m]
                    if y0 == y1:
                        continue
                    if (y0 <= sy < y1) or (y1 <= sy < y0):
                        t = (sy - y0) / (y1 - y0)
                        cross.append((x0 + (x1 - x0) * t, 1 if y1 > y0 else -1))
            if not cross:
                continue
            cross.sort()
            k = 0
            wind = 0
            for i in range(w):
                # samples at pixel i: left + i + (t+0.5)/SUB
                lo = left + i
                while k < len(cross) and cross[k][0] < lo + 0.5 / SUB:
                    wind += cross[k][1]
                    k += 1
                cnt = 0
                for s2 in range(SUB):
                    sx = lo + (s2 + 0.5) / SUB
                    while k < len(cross) and cross[k][0] < sx:
                        wind += cross[k][1]
                        k += 1
                    if wind != 0:
                        cnt += 1
                if cnt:
                    v = cnt * (256 // SUB)
                    if v > 255:
                        v = 255
                    acc[i] += v
        for i in range(w):
            pixels[j * w + i] = min(255, acc[i] // SUB)
    return (w, h, left, top, pixels)


def main():
    out = "testfont.ttf"
    short = False
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--short-loca":
            short = True
        else:
            out = args[i]
        i += 1
    b = build_font(short_loca=short)
    with open(out, "wb") as f:
        f.write(b)
    print("wrote %s: %d bytes, %d glyphs, nhm %d, short-loca %s" %
          (out, len(b), NUM_GLYPHS, NHM, short))


if __name__ == "__main__":
    main()
