#!/usr/bin/env python3
# wav_check.py — what a recording of the emulator's sound codec holds: the
# tones (their pitch, their length, their level), for the case `wav` of
# scripts/qemu-regress.sh. The recording is what QEMU's `wav` audio backend
# wrote (`-device hda-duplex,audiodev=wav0 -audiodev wav,id=wav0,path=...`,
# 48 kHz, 16 bits, two channels by default).
#
# Usage: wav_check.py <recording.wav> [expected=<Hz>:<seconds>[,<Hz>:<seconds>...]]
#   Prints each sound found (where the level rises above -40 dB and falls
#   back), its pitch as measured by its zero crossings, its length, its
#   level and the other channel's, and the silent gaps of 20 ms and more in
#   it; the first sounds are compared with the expectations given, each
#   said "ok" or "BAD" (and exit 1 when one is). It may run while QEMU
#   still writes the file: the last sounds may not be in it yet.
import math
import struct
import sys


def read_wav(path):
    d = open(path, 'rb').read()
    if d[0:4] != b'RIFF' or d[8:12] != b'WAVE':
        raise ValueError('not a RIFF/WAVE file')
    at = 12
    fmt = None
    data = None
    while at + 8 <= len(d):
        size = struct.unpack_from('<I', d, at + 4)[0]
        if d[at:at + 4] == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', d, at + 8)
        if d[at:at + 4] == b'data':
            # While QEMU still writes it, the sizes in the header are not
            # final: the data is what follows, to the end of the file
            data = d[at + 8:at + 8 + size] if 0 < size <= len(d) - at - 8 else d[at + 8:]
        at += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError('no fmt or no data chunk')
    rate, ch, bits = fmt[2], fmt[1], fmt[5]
    frames = len(data) // (ch * bits // 8)
    return rate, ch, bits, data[:frames * ch * (bits // 8)]


def samples(data, ch, bits, index):
    """The samples of a frame, signed"""
    out = []
    if bits == 16:
        for c in range(ch):
            v = struct.unpack_from('<h', data, (index * ch + c) * 2)[0]
            out.append(v)
    else:
        for c in range(ch):
            v = data[index * ch + c] - 128
            out.append(v << 8)
    return out


def pitch(data, ch, bits, start, end):
    """The pitch of a stretch, by its zero crossings; its level in dB"""
    left = [samples(data, ch, bits, i)[0] for i in range(start, end)]
    cross = 0
    peak = 0
    energy = 0
    for i in range(1, len(left)):
        if (left[i - 1] < 0) != (left[i] < 0):
            cross += 1
        a = abs(left[i])
        if a > peak:
            peak = a
        energy += left[i] * left[i]
    hz = cross / 2 / ((end - start) / RATE[0])
    db = 10 * math.log10(max(energy / len(left), 1) / (32768 * 32768))
    return hz, db, peak


RATE = [48000]


def main():
    rate, ch, bits, data = read_wav(sys.argv[1])
    RATE[0] = rate
    frames = len(data) // (ch * bits // 8)
    # Where the sound is (above -40 dB on the left, in windows of 10 ms)
    win = rate // 100
    loud = []
    for i in range(0, frames - win, win):
        e = 0
        for j in range(win):
            s = samples(data, ch, bits, i + j)[0]
            e += s * s
        db = 10 * math.log10(max(e / win, 1) / (32768 * 32768))
        loud.append(db > -40)
    sounds = []
    i = 0
    while i < len(loud):
        if loud[i]:
            j = i
            while j < len(loud) and loud[j]:
                j += 1
            sounds.append((i * win, j * win))
            i = j
        else:
            i += 1
    # Stretches of silence within a sound (a gap between two pages) are
    # told of: windows of 20 ms and more below the level
    print('recording: %d Hz, %d channels, %d bits, %.2f s; %d sound(s)' % (rate, ch, bits, frames / rate, len(sounds)))
    bad = 0
    expect = [a.split('=')[1] for a in sys.argv[2:] if a.startswith('expected')]
    # (The typer's line is a shell command: the expectations are one word, commas between)
    expectations = expect[0].replace(',', ' ').split() if expect else []
    for k, (s, e) in enumerate(sounds):
        hz, db, peak = pitch(data, ch, bits, s + rate // 50, e - rate // 50)
        # The other channel: the same level?
        right = 0
        n = 0
        for i in range(s + rate // 50, e - rate // 50, 7):
            r = samples(data, ch, bits, i)[-1]
            right += r * r
            n += 1
        rdb = 10 * math.log10(max(right / n, 1) / (32768 * 32768))
        gaps = 0
        run = 0
        for i in range(s // win, e // win):
            if loud[i]:
                run = 0
            else:
                run += 1
                if run == 2:
                    gaps += 1
        line = '  sound %d: from %.2f s, %.2f s long, about %d Hz, peak %d, %.1f dB (the other channel %.1f dB), %d silent gap(s)' % (
            k, s / rate, (e - s) / rate, round(hz), peak, db, rdb, gaps)
        verdict = ''
        if k < len(expectations):
            hz0, sec0 = expectations[k].split(':')
            hz0 = float(hz0)
            sec0 = float(sec0)
            okd = abs(hz - hz0) <= hz0 * 0.02
            okl = abs((e - s) / rate - sec0) <= 0.25
            okg = gaps == 0
            okr = abs(rdb - db) < 1.0
            verdict = ' %s' % ('ok' if (okd and okl and okg and okr) else 'BAD')
            if not (okd and okl and okg and okr):
                bad += 1
            line += ' (expected %g Hz for %g s)' % (hz0, sec0)
        print(line + verdict)
    if len(sounds) < len(expectations):
        print('  BAD: %d sound(s), %d expected' % (len(sounds), len(expectations)))
        bad += 1
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
