#!/usr/bin/env python3
# fuzzreplay.py — the bytes the kernel's `fuzzread` gives a reader in one
# round, made here again: the same generator and the same changes as
# kernel/fuzzer.fd. A round that broke the kernel is turned into a file with
# this, to keep and to play again.
#
#   python scripts/fuzzreplay.py <container> <round> [more rounds...]
#   python scripts/fuzzreplay.py <container> --out <file> <round> [more...]
#   python scripts/fuzzreplay.py <container> --list
#
# The container is the seed file of `fuzzread`: records of a four-byte
# length (big-endian) and that many bytes. Prints, for each round, the seed
# taken, how long the changed input is, a small sum of it (what the kernel
# prints with `v`), and what was done to it. With --out, writes the changed
# bytes of one round to <file>, or of several rounds to <file>.<round>.

import struct
import sys

M63 = (1 << 63) - 1
FZ_MAX = 262144
FZ_SLACK = 256
BYTES8 = [0, 0xFF, 1, 0x7F, 0x80, 0x81, 0xC0, 0xFE]
NUMS = [0, 1, 2, 0x7F, 0x80, 0xFF, 0x100, 0x7FFF, 0x8000, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]


class Gen:
    def __init__(self, round_):
        self.s = (round_ + 0x5DEECE66126) & M63
        self.notes = []
        for _ in range(8):
            self.rand()

    def rand(self):
        self.s = (self.s ^ ((self.s << 13) & M63)) & M63
        self.s = self.s ^ (self.s >> 7)
        self.s = (self.s ^ ((self.s << 17) & M63)) & M63
        return self.s


def pos(g, n):
    if n <= 1:
        return 0
    r = g.rand()
    if n > 64 and (r & 1) == 1:
        return (r >> 8) & 63
    return ((r >> 8) & 0xFFFFFFFF) % n


def mutate(g, b):
    b = bytearray(b)
    k = 1 + (g.rand() & 7)
    while k > 0:
        r = g.rand()
        op = (r >> 48) & 7
        n = len(b)
        if op == 0:
            p = pos(g, n)
            bit = g.rand() & 7
            b[p] ^= 1 << bit
            g.notes.append('bit %d at %d' % (bit, p))
        elif op in (1, 4):
            p = pos(g, n)
            v = BYTES8[g.rand() & 7]
            b[p] = v
            g.notes.append('byte %02x at %d' % (v, p))
        elif op in (2, 5):
            if n >= 4:
                wide = 2 + ((g.rand() & 1) * 2)
                p = pos(g, n)
                if p + wide > n:
                    p = n - wide
                v = NUMS[((g.rand() >> 4) & 15) % 14]
                big = g.rand() & 1
                raw = (v & ((1 << (8 * wide)) - 1)).to_bytes(wide, 'big' if big else 'little')
                b[p:p + wide] = raw
                g.notes.append('number %x (%d bytes, %s) at %d' % (v, wide, 'big' if big else 'little', p))
        elif op == 3:
            if n >= 4:
                r = g.rand()
                dst = ((r >> 8) & 0xFFFFFFFF) % n
                src = ((g.rand() >> 8) & 0xFFFFFFFF) % n
                ln = 1 + (g.rand() & 31)
                room = n - dst
                if src > dst:
                    room = n - src
                if ln > room:
                    ln = room
                for i in range(ln):
                    b[dst + i] = b[src + i]
                g.notes.append('block %d: %d to %d' % (ln, src, dst))
        else:
            ln = 1 + (g.rand() & 15)
            r = g.rand()
            if (r & 1) == 1 or n + ln > FZ_MAX + FZ_SLACK:
                if n > ln + 1:
                    p = ((r >> 8) & 0xFFFFFFFF) % (n - ln)
                    b = b[:p] + b[p + ln:]
                    g.notes.append('cut %d at %d' % (ln, p))
            else:
                q = ((r >> 8) & 0xFFFFFFFF) % n
                fill = 0xFF if ((r >> 40) & 1) == 1 else 0
                b = b[:q] + bytes([fill]) * ln + b[q:]
                g.notes.append('put %d of %02x at %d' % (ln, fill, q))
        k -= 1
    return bytes(b)


def fsum(b):
    x = 0
    for c in b:
        x = ((x ^ c) & 0xFFFF) + 0x9E37
    return x


def main():
    data = open(sys.argv[1], 'rb').read()
    seeds = []
    at = 0
    while at + 4 <= len(data) and len(seeds) < 64:
        l = struct.unpack('>I', data[at:at + 4])[0]
        if l < 1 or l > FZ_MAX or at + 4 + l > len(data):
            break
        seeds.append(data[at + 4:at + 4 + l])
        at += 4 + l
    args = sys.argv[2:]
    out = None
    if args and args[0] == '--list':
        for i, s in enumerate(seeds):
            print('seed %d: %d bytes' % (i + 1, len(s)))
        return
    if args and args[0] == '--out':
        out = args[1]
        args = args[2:]
    for arg in args:
        rnd = int(arg)
        g = Gen(rnd)
        i = ((g.rand() >> 8) & 0xFFFFFFFF) % len(seeds)
        changed = mutate(g, seeds[i])
        print('round %d: seed %d (%d bytes) -> %d bytes 0x%x: %s' % (rnd, i + 1, len(seeds[i]), len(changed), fsum(changed), '; '.join(g.notes)))
        if out:
            path = out if len(args) == 1 else '%s.%d' % (out, rnd)
            open(path, 'wb').write(changed)
            print('  written to', path)


if __name__ == '__main__':
    main()
