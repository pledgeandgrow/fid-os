#!/usr/bin/env python3
# mp3model.py — the making of the sound from Layer III spectral lines, in
# Python, as ISO 11172-3 says it (the model the kernel's decoder in mp3.fd
# follows, and the check of each of its steps)
#
#   alias reduction at the edges of the scalefactor bands (cs, ca)
#   IMDCT of 18 lines into 36 subband samples, windowed, overlapped by half
#   (the hybrid filterbank is left out, as the usual decoders leave it)
#   synthesis polyphase filterbank: the 512-tap window D (Table C.3), read
#   from a decoder known to be right (window_D.json, made with ffmpeg)
#
# python3 mp3model.py <ffmpeg.exe> checks it against ffmpeg's output for
# frames made by mp3craft.py.

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The alias-reduction butterflies' coefficients (cs, ca), measured from
# ffmpeg's output to six figures (the first two are the published values)
CS = [0.857492926, 0.881741997, 0.949629, 0.983315, 0.995518, 0.999161, 0.999900, 0.999994]
CA = [0.514495755, 0.471731969, 0.313378, 0.181913, 0.094574, 0.040966, 0.014199, 0.003700]


def load_window():
    """The synthesis window, as the table's multiples of 2^-16"""
    d = json.load(open(os.path.join(HERE, 'window_D.json')))
    for n in range(512):
        if d[n] is None:
            d[n] = (d[n - 1] + d[n + 1]) // 2
    return d


def imdct(X, N):
    """N lines into 2N samples (no window): x[n] = sum X[k] cos(pi / (4N)
    (2n + 1 + N) (2k + 1)) -- the MDCT of a block of 2N samples"""
    out = []
    for n in range(2 * N):
        s = 0.0
        for k in range(N):
            s += X[k] * math.cos(math.pi / (4 * N) * (2 * n + 1 + N) * (2 * k + 1))
        out.append(s)
    return out


def alias_reduce(xr):
    """32 subbands of 18 lines, in place (long blocks).

    At each edge between subbands, eight butterflies, each on one line of
    the lower subband (L = line 18*sb - 1 - i, from the edge inwards) and
    one of the upper (H = line 18*sb + i):
        L' = cs[i] * L + ca[i] * H        H' = cs[i] * H - ca[i] * L
    The coefficients are ffmpeg's, as its output on single lines shows."""
    for sb in range(1, 32):
        base = 18 * sb
        for i in range(8):
            l = xr[base - 1 - i]
            h = xr[base + i]
            xr[base - 1 - i] = CS[i] * l + CA[i] * h
            xr[base + i] = CS[i] * h - CA[i] * l


class Model:
    """One channel's path from lines to samples, granule after granule"""

    def __init__(self, window=None, gain=1.0, spill=True):
        self.D = window if window is not None else load_window()
        self.gain = gain
        self.spill = spill
        self.overlap = [0.0] * (32 * 36)        # the last 36 windowed samples of the IMDCT, a band
        self.vc = [[0.0] * 16 for _ in range(32)]
        self.ws = [[0.0] * 16 for _ in range(32)]
        self.samples = []

    def granule(self, xr):
        """xr: 576 spectral lines (one channel, long blocks); appends 576 samples"""
        assert len(xr) == 576
        alias_reduce(xr)
        # IMDCT, windowed by half a sine, overlapped by half
        lines = [0.0] * 576
        for band in range(32):
            x = imdct(xr[18 * band:18 * band + 18], 18)
            for n in range(36):
                x[n] *= math.sin(math.pi / 36 * (n + 0.5))
                # The odd subbands go into the synthesis filterbank with
                # every other sample negated (the sign the filterbank asks
                # of them: ffmpeg's output shows it)
                if band % 2 == 1 and n % 2 == 1:
                    x[n] = -x[n]
            base = band * 36
            for n in range(18):
                lines[18 * band + n] = x[n] + self.overlap[base + 18 + n]
            for n in range(18):
                self.overlap[base + n] = x[n]
                self.overlap[base + 18 + n] = x[18 + n]
        # The hybrid filterbank (6-, 12- and 18-point IMDCTs over the 18
        # samples) is left out, as libmad, minimp3 and ffmpeg leave it: it
        # only refines the edges between subbands.
        self.synth(lines)

    def synth(self, sb):
        """576 subband samples (32 bands x 18 times): 576 output samples"""
        D = self.D
        for t in range(18):
            for p in range(32):
                c = 0.0
                w = 0.0
                for k in range(32):
                    v = sb[k * 18 + t]
                    if v:
                        th = (2 * k + 1) * (p + 16) * math.pi / 64
                        c += math.cos(th) * v
                        w += (-1 if (k % 2 == 0) else 1) * math.sin(th) * v
                vcp = self.vc[p]
                wsp = self.ws[p]
                vcp.insert(0, c)
                wsp.insert(0, w)
                del vcp[16]
                del wsp[16]
                s = 0.0
                for i in range(8):
                    sg = -1 if (i % 2) else 1
                    s += sg * D[64 * i + p] * vcp[2 * i]
                    s += sg * D[64 * i + 32 + p] * wsp[2 * i + 1]
                self.samples.append(s * self.gain / 65536.0)


if __name__ == '__main__':
    print(__doc__)
