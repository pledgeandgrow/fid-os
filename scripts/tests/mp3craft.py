#!/usr/bin/env python3
# mp3craft.py — a Layer III frame made by hand, for a decoder's tests
#
# One MPEG-1 Layer III frame, mono, 128 kb/s, 44.1 kHz, with one granule
# holding only what the test asks for: a few Huffman codes of a chosen
# table (the big values), then nothing. Every other spectral line is zero,
# and the second granule is silent. Decoded, the frame is the sound of
# those lines alone: which line a code filled is heard (counted) in the
# output.
#
# Usage (as a module): craft(bigvalues_bits, ...) returns the frame's bytes.

SYNC = 0x7FF               # 11 bits; the version's two follow


class Bits:
    def __init__(self):
        self.bits = []

    def put(self, value, n):
        for i in range(n - 1, -1, -1):
            self.bits.append((value >> i) & 1)

    def nbits(self):
        return len(self.bits)

    def bytes(self, total=None):
        b = self.bits + [0] * ((-len(self.bits)) % 8)
        out = bytearray()
        for i in range(0, len(b), 8):
            v = 0
            for x in b[i:i + 8]:
                v = (v << 1) | x
            out.append(v)
        if total is None:
            return bytes(out)
        assert len(out) <= total, (len(out), total)
        return bytes(out) + bytes(total - len(out))


def frame(main_bits, big_values, table_select, global_gain=200, count1_table=0,
          bitrate_index=8, sampling_index=0, padding=0, region0_count=0, region1_count=0,
          scalefac_compress=0, scalefac_bits=(), preflag=0, scalefac_scale=0,
          block_type=0, mixed_block=0, granule1=None):
    """A frame whose first granule, channel 0, holds `main_bits` (a list of
    bits): the Huffman codes of `big_values` pairs in region 0, read with
    `table_select`, the count1 region empty (part2_3_length is exactly the
    bits given)."""
    # MPEG-1 Layer III, no CRC, mono
    header = Bits()
    header.put(SYNC, 11)
    header.put(3, 2)            # MPEG-1
    header.put(1, 2)            # Layer III
    header.put(1, 1)            # no CRC
    header.put(bitrate_index, 4)
    header.put(sampling_index, 2)
    header.put(padding, 1)
    header.put(0, 1)            # private
    header.put(3, 2)            # single channel (mono)
    header.put(0, 2)            # mode extension
    header.put(0, 1)
    header.put(1, 1)            # original
    header.put(0, 2)
    side = Bits()
    side.put(0, 9)              # main_data_begin
    side.put(0, 5)              # private bits (mono)
    side.put(0, 4)              # scfsi
    for gr in range(2):
        if gr == 0:
            p23 = len(main_bits) + len(scalefac_bits)
            bv = big_values
        elif granule1 is not None:
            p23 = len(granule1[2]) + len(granule1[1])
            bv = granule1[0]
        else:
            p23 = 0
            bv = 0
        side.put(p23, 12)
        side.put(bv, 9)
        side.put(global_gain, 8)
        # scalefac_compress 0: no scalefactor bits
        side.put(scalefac_compress if gr == 0 else 0, 4)
        side.put(scalefac_compress if gr == 0 else 0, 4)
        if gr == 0 and block_type != 0:
            # Window switching (59 bits too): the block type, the mixed
            # flag, three tables, the two region counts (2 and 3 bits for
            # short blocks), no preflag
            side.put(1, 1)      # windows_switching_flag
            side.put(block_type, 2)
            side.put(mixed_block, 1)
            ts0, ts1, ts2 = (table_select if isinstance(table_select, (tuple, list))
                             else (table_select, table_select, table_select))
            side.put(ts0, 5)
            side.put(ts1, 5)
            side.put(ts2, 5)
            side.put(region0_count, 2)
            side.put(region1_count, 3)
        else:
            # No window switching (the second granule always): three
            # tables, the two region counts, the preflag (59 bits)
            side.put(0, 1)      # windows_switching_flag
            if gr == 0:
                ts0, ts1, ts2 = (table_select if isinstance(table_select, (tuple, list))
                                 else (table_select, table_select, table_select))
            else:
                ts0 = ts1 = ts2 = 0
            side.put(ts0, 5)
            side.put(ts1, 5)
            side.put(ts2, 5)
            side.put(region0_count if gr == 0 else 0, 4)
            side.put(region1_count if gr == 0 else 0, 3)
            side.put(preflag if gr == 0 else 0, 1)
        side.put(scalefac_scale if gr == 0 else 0, 1)
        side.put(count1_table if gr == 0 else 0, 1)
    bitrate = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320][bitrate_index] * 1000
    rate = [44100, 48000, 32000][sampling_index]
    size = int(144 * bitrate / rate) + padding
    # The scalefactors of the first granule come before its Huffman data,
    # then the second granule's (bits, scalefactors, data) when it has them
    main = Bits()
    main.bits = list(scalefac_bits) + list(main_bits)
    if granule1 is not None:
        main.bits = main.bits + list(granule1[1]) + list(granule1[2])
    # The side information ends on a byte
    side_len = (side.nbits() + 7) // 8
    out = header.bytes() + side.bytes() + main.bytes(size - 4 - side_len)
    assert len(out) == size, (len(out), size)
    return out


def code_bits(code, length):
    """A Huffman code word's bits, the first bit first"""
    return [(code >> i) & 1 for i in range(length - 1, -1, -1)]


class Granule:
    """What one granule, channel 0, holds"""
    def __init__(self, bits=(), big_values=0, tables=8, gain=200, compress=0,
                 scalefacs=(), block_type=0, mixed=0, region0=0, region1=0,
                 preflag=0, scalefac_scale=0, count1_table=0, region0_bits=2):
        self.bits = list(bits)
        self.big_values = big_values
        self.tables = tables
        self.gain = gain
        self.compress = compress
        self.scalefacs = list(scalefacs)
        self.block_type = block_type
        self.mixed = mixed
        self.region0 = region0
        self.region1 = region1
        self.preflag = preflag
        self.scalefac_scale = scalefac_scale
        self.count1_table = count1_table
        self.region0_bits = region0_bits

    def nbits(self):
        return len(self.bits) + len(self.scalefacs)


def frame_g(g0, g1, bitrate_index=8, sampling_index=0, padding=0):
    """A mono frame holding granules g0 and g1 (Granule objects)"""
    header = Bits()
    header.put(0x7FF, 11)
    header.put(3, 2)            # MPEG-1
    header.put(1, 2)            # Layer III
    header.put(1, 1)            # no CRC
    header.put(bitrate_index, 4)
    header.put(sampling_index, 2)
    header.put(padding, 1)
    header.put(0, 1)
    header.put(3, 2)            # single channel (mono)
    header.put(0, 2)
    header.put(0, 1)
    header.put(1, 1)
    header.put(0, 2)
    side = Bits()
    side.put(0, 9)              # main_data_begin
    side.put(0, 5)              # private bits (mono)
    side.put(0, 4)              # scfsi
    for g in (g0, g1):
        side.put(g.nbits(), 12)
        side.put(g.big_values, 9)
        side.put(g.gain, 8)
        side.put(g.compress, 4)
        ts = g.tables if isinstance(g.tables, (tuple, list)) else (g.tables, g.tables, g.tables)
        if g.block_type == 0:
            # 59 bits: the flag, three tables, two region counts (4 and 3
            # bits), preflag
            side.put(0, 1)      # windows_switching_flag
            for t in ts:
                side.put(t, 5)
            side.put(g.region0, 4)
            side.put(g.region1, 3)
            side.put(g.preflag, 1)
        else:
            # 59 bits too, as ffmpeg reads them: the flag, the block type,
            # the mixed flag, three tables, two region counts (2 and 3 bits
            # for short blocks), no preflag
            side.put(1, 1)
            side.put(g.block_type, 2)
            side.put(g.mixed, 1)
            for t in ts:
                side.put(t, 5)
            side.put(g.region0, g.region0_bits)
            side.put(g.region1, 3)
        side.put(g.scalefac_scale, 1)
        side.put(g.count1_table, 1)
        assert (side.nbits() - 18) % 59 == 0, side.nbits()
    bitrate = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320][bitrate_index] * 1000
    rate = [44100, 48000, 32000][sampling_index]
    size = int(144 * bitrate / rate) + padding
    main = Bits()
    main.bits = g0.scalefacs + g0.bits + g1.scalefacs + g1.bits
    side_len = (side.nbits() + 7) // 8
    assert side_len == 17, side_len
    out = header.bytes() + side.bytes() + main.bytes(size - 4 - side_len)
    assert len(out) == size, (len(out), size)
    return out


if __name__ == '__main__':
    import sys
    sys.stdout.write(__doc__)