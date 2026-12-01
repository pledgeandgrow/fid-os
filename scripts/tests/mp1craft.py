#!/usr/bin/env python3
# mp1craft.py — a Layer I frame made by hand, to measure a decoder's
# synthesis filterbank
#
# Layer I carries subband samples as they are (no transform): a frame of one
# subband holding one sample and nothing else is, decoded, the impulse
# response of that subband's synthesis filter — the prototype window, each
# tap multiplied by a cosine of the subband's. The window of ISO 11172-3
# (Table C.3) is read from it: scripts/mp3tables.py does that with a
# decoder known to be right (ffmpeg).
#
# Frame: MPEG-1 Layer I, mono, 128 kb/s, 44.1 kHz; subband `sb` (below
# sblimit) gets the allocation 14 (15 bits a sample), scalefactor 0, and
# sample `value` (0..32766) at time `t`, zero (16384) elsewhere.
#
# Usage: mp1craft.py <out.mp1> <subband> <time> [value]

import sys


class Bits:
    def __init__(self):
        self.bits = []

    def put(self, value, n):
        for i in range(n - 1, -1, -1):
            self.bits.append((value >> i) & 1)

    def bytes(self, total):
        b = self.bits + [0] * ((-len(self.bits)) % 8)
        out = bytearray()
        for i in range(0, len(b), 8):
            v = 0
            for x in b[i:i + 8]:
                v = (v << 1) | x
            out.append(v)
        assert len(out) <= total, (len(out), total)
        return bytes(out) + bytes(total - len(out))


def frame(sb, t, value=32766, sblimit=27, bitrate_index=9, sampling_index=0):
    """The frame's bytes"""
    h = Bits()
    h.put(0x7FF, 11)
    h.put(3, 2)            # MPEG-1
    h.put(3, 2)            # Layer I
    h.put(1, 1)            # no CRC
    h.put(bitrate_index, 4)
    h.put(sampling_index, 2)
    h.put(0, 1)            # padding
    h.put(0, 1)
    h.put(3, 2)            # mono
    h.put(0, 2)
    h.put(0, 1)
    h.put(1, 1)
    h.put(0, 2)
    d = Bits()
    for s in range(sblimit):
        if s == sb:
            d.put(14, 4)   # 15 bits a sample
        else:
            d.put(0, 4)
    d.put(0, 6)            # scalefactor
    for s in range(12):
        d.put(value if s == t else 16384, 15)
    # Layer I's bit rates (kb/s): 32, 64, 96 ... 448
    bitrate = [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448][bitrate_index] * 1000
    rate = [44100, 48000, 32000][sampling_index]
    size = (384 * bitrate // rate // 32) * 4      # slots of 32 bits
    return h.bytes(4) + d.bytes(size - 4), size


if __name__ == '__main__':
    f, size = frame(int(sys.argv[2]), int(sys.argv[3]))
    open(sys.argv[1], 'wb').write(f)
    print(size, 'bytes')
