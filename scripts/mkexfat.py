#!/usr/bin/env python3
# mkexfat.py — a test disk with an exFAT volume on it, laid out as
# Microsoft's specification says (and Linux's exfat_raw.h has it): the boot
# region and its backup with their checksums, one FAT, the cluster heap
# with the allocation bitmap, the up-case table and the root directory;
# files contiguous and fragmented (a FAT chain), long names, a name
# outside ASCII, folders nested (one of them a chain, one contiguous), a
# folder of more entries than one cluster holds, an empty file.
#
# Every file's digest is printed as the kernel's `sha256` prints it
# ("<digest>  <name>"), so that a test can compare them.
#
# Usage: python3 mkexfat.py <image> [size in MB]
#   (inside WSL, or anywhere with Python 3: nothing else is needed)
import hashlib
import struct
import sys

SECT = 512
SPC = 8                      # sectors a cluster: 4 KB clusters
CLU = SECT * SPC


def upcase_table():
    """The default up-case table: every unit that has an upper form of its
    own, as far as the last of them"""
    table = bytearray()
    last = 0
    for cp in range(0x10000):
        up = chr(cp).upper()
        v = ord(up) if len(up) == 1 else cp
        if v != cp:
            last = cp + 1
        table += struct.pack('<I', v)
    return bytes(table[:last * 4])


def checksum32(data, skip=()):
    """A 32-bit turn left and a byte, over `data` but the bytes `skip`
    names (offsets): the boot region's and the up-case table's checksum"""
    chk = 0
    for i, b in enumerate(data):
        if i in skip:
            continue
        chk = (((chk << 31) | (chk >> 1)) & 0xFFFFFFFF) + b
        chk &= 0xFFFFFFFF
    return chk


def set_checksum(data):
    """An entry set's: a 16-bit turn left and a byte, over the whole set
    but its checksum's own two bytes"""
    chk = 0
    for i, b in enumerate(data):
        if i in (2, 3):
            continue
        chk = (((chk << 15) | (chk >> 1)) + b) & 0xFFFF
    return chk


def name_hash(name):
    h = 0
    for ch in name.upper():
        if len(ch) != 1:
            continue
        c = ord(ch)
        h = ((h << 15) | (h >> 1)) & 0xFFFF
        h ^= c & 0xFF
        h = ((h << 15) | (h >> 1)) & 0xFFFF
        h ^= c >> 8
    return h


def dos_time(y, mo, d, h, mi, s):
    return ((mo << 5) | d) | ((y - 1980) << 9), (h << 11) | (mi << 5) | (s // 2)


def file_set(name, attrs, first, size, nofat):
    """A file's entry set: the file entry, the stream one, the name's"""
    units = [ord(c) for c in name]
    date, tm = dos_time(2026, 11, 29, 12, 34, 56)
    n_entries = 2 + (len(units) + 14) // 15
    f = bytearray(32)
    f[0] = 0x85
    f[1] = n_entries - 1
    struct.pack_into('<H', f, 4, attrs)
    struct.pack_into('<HHHHHH', f, 8, tm, date, tm, date, tm, date)
    f[22] = f[23] = f[24] = 0x80                 # the times are UTC
    s = bytearray(32)
    s[0] = 0xC0
    s[1] = 1 | (2 if nofat else 0)               # allocation possible; no FAT chain
    s[3] = len(units)
    struct.pack_into('<H', s, 4, name_hash(name))
    struct.pack_into('<Q', s, 8, size)
    struct.pack_into('<I', s, 20, first)
    struct.pack_into('<Q', s, 24, size)
    data = bytearray(f + s)
    if True:
        for k in range(n_entries - 2):
            ne = bytearray(32)
            ne[0] = 0xC1
            ne[1] = 0
            for j in range(15):
                i = k * 15 + j
                struct.pack_into('<H', ne, 2 + 2 * j, units[i] if i < len(units) else 0)
            data += ne
    struct.pack_into('<H', data, 2, set_checksum(data))
    return bytes(data)


def label_set(label):
    e = bytearray(32)
    e[0] = 0x83
    e[1] = len(label)
    for i, ch in enumerate(label):
        struct.pack_into('<H', e, 2 + 2 * i, ord(ch))
    return bytes(e)


def system_set(kind, first, size, checksum=None):
    """The allocation bitmap (0x81) or the up-case table (0x82)"""
    e = bytearray(32)
    e[0] = kind
    if checksum is not None:
        struct.pack_into('<I', e, 4, checksum)
    struct.pack_into('<I', e, 20, first)
    struct.pack_into('<Q', e, 24, size)
    return bytes(e)


class Vol:
    def __init__(self, total_sectors):
        self.total = total_sectors
        self.fat_off = 24
        c = (total_sectors - self.fat_off - 1) // SPC
        while True:
            f = (c * 4 + SECT - 1) // SECT
            if self.fat_off + f + c * SPC <= total_sectors:
                break
            c -= 1
        self.fat_len = f
        self.heap_off = self.fat_off + f
        self.clusters = c
        self.data = bytearray(c * CLU)
        self.fat = [0] * c             # the entry of cluster n is fat[n - 2]
        self.bitmap = bytearray((c + 7) // 8)
        self.free = 0                  # the next free cluster of the heap (from 0)
        self.manifest = []

    def alloc(self, n, step):
        need = n * step - (step - 1)
        if self.free + need > self.clusters:
            raise MemoryError('the volume is full')
        first = self.free
        self.free += need
        for i in range(need):
            self.bitmap[(first + i) // 8] |= 1 << ((first + i) % 8)
        return first + 2

    def put_chain(self, data, fragmented):
        """`data` as a cluster chain: (the first cluster, the contiguous flag).
        A fragmented one takes every other cluster, the ones between being
        taken too (so the chain has to be followed through the FAT)."""
        if len(data) == 0:
            return 0, 1
        n = (len(data) + CLU - 1) // CLU
        step = 2 if fragmented else 1
        first = self.alloc(n, step)
        chain = [first + i * step for i in range(n)]
        for i, c in enumerate(chain):
            at = (c - 2) * CLU
            self.data[at:at + CLU] = data[i * CLU:(i + 1) * CLU].ljust(CLU, b'\0')
            self.fat[c - 2] = 0xFFFFFFFF if i == n - 1 else chain[i + 1]
        if fragmented:
            for i in range(n - 1):
                self.fat[chain[i] - 1] = 0xFFFFFFFF
        return first, 0 if fragmented else 1


def build_dir(v, path, children, prefix=b''):
    """A directory: its children made first (their clusters before its),
    then its own chain, its entries after `prefix` (the root's system
    entries): (the first cluster, the contiguous flag, its size)"""
    entries = prefix
    for child in children:
        if child[0] == 'file':
            _, name, content, fragmented = child
            first, nofat = v.put_chain(content, fragmented)
            entries += file_set(name, 0x20, first, len(content), nofat)
            v.manifest.append((path + name, len(content), hashlib.sha256(content).hexdigest()))
        else:
            _, name, fragmented, sub = child
            dfirst, dnofat, dsize = build_dir(v, path + name + '/', sub)
            entries += file_set(name, 0x10, dfirst, dsize, dnofat)
    first, nofat = v.put_chain(entries, False)
    return first, nofat, ((len(entries) + CLU - 1) // CLU) * CLU


def main():
    img = sys.argv[1]
    size_mb = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    v = Vol(size_mb * 1024 * 1024 // SECT)

    # The system's own: the allocation bitmap, the up-case table
    upcase = upcase_table()
    bitmap_first, _ = v.put_chain(bytes(v.bitmap), False)
    upcase_first, _ = v.put_chain(upcase, False)

    pattern = bytes(range(256))
    tree = [
        ('file', 'README.TXT', b'Fides OS test disk (exFAT, read-only)\n\nMade by scripts/mkexfat.py, as the specification lays an exFAT volume out.\n', False),
        ('file', 'one.txt', b'one\n', False),
        ('file', 'contiguous.bin', pattern * 40, False),
        ('file', 'frag.txt', b''.join(b'line %05d of a fragmented file\n' % i for i in range(400)), True),
        ('file', 'empty.txt', b'', False),
        ('file', 'MixedCase.TXT', b'mixed case\n', False),
        ('file', 'CAF\xc9.TXT', b'cafe\n', False),
        ('file', 'a-long-name-with-many-words-that-needs-more-than-one-name-entry-to-hold-it-all.TXT', b'long\n', False),
        ('file', 'x' * 200 + '.TXT', b'very long\n', False),
        ('dir', 'docs', True, [
            ('file', 'intro.txt', b'docs\n', False),
            ('dir', 'deep', False, [
                ('file', 'nested.txt', b'deep\n', True),
                ('dir', 'deeper', False, [
                    ('file', 'bottom.txt', b'bottom\n', False),
                ]),
            ]),
        ]),
        ('dir', 'many', False, [('file', 'file%03d.txt' % i, b'%d\n' % i, i % 3 == 0) for i in range(300)]),
    ]
    # The root's entries: the system's, the volume's name, then the tree's
    root_entries = system_set(0x81, bitmap_first, len(v.bitmap))
    root_entries += system_set(0x82, upcase_first, len(upcase), checksum32(upcase))
    root_entries += label_set('FIDES-EXFAT')
    root_first, _, root_size = build_dir(v, '', tree, root_entries)

    # The bitmap as it is now that everything is placed
    v.data[(bitmap_first - 2) * CLU:(bitmap_first - 2) * CLU + len(v.bitmap)] = bytes(v.bitmap)

    # The boot region: the main one and its backup
    def boot_region():
        bs = bytearray(SECT)
        bs[0:3] = b'\xEB\x76\x90'
        bs[3:11] = b'EXFAT   '
        struct.pack_into('<Q', bs, 64, 0)                  # PartitionOffset
        struct.pack_into('<Q', bs, 72, v.total)            # VolumeLength
        struct.pack_into('<I', bs, 80, v.fat_off)          # FatOffset
        struct.pack_into('<I', bs, 84, v.fat_len)          # FatLength
        struct.pack_into('<I', bs, 88, v.heap_off)         # ClusterHeapOffset
        struct.pack_into('<I', bs, 92, v.clusters)         # ClusterCount
        struct.pack_into('<I', bs, 96, root_first)         # FirstClusterOfRootDirectory
        struct.pack_into('<I', bs, 100, 0x20261129)        # VolumeSerialNumber
        struct.pack_into('<H', bs, 104, 0x0100)            # FileSystemRevision 1.00
        struct.pack_into('<H', bs, 106, 0)                 # VolumeFlags: clean, the first FAT
        bs[108] = 9                                        # BytesPerSectorShift
        bs[109] = 3                                        # SectorsPerClusterShift
        bs[110] = 1                                        # NumberOfFats
        bs[111] = 0x80                                     # DriveSelect
        bs[112] = 0xFF                                     # PercentInUse: not said
        bs[510:512] = b'\x55\xAA'
        sectors = [bytes(bs)]
        for _ in range(8):                                 # extended boot sectors
            s = bytearray(SECT)
            s[510:512] = b'\x55\xAA'
            sectors.append(bytes(s))
        sectors.append(bytes(SECT))                        # OEM parameters (none)
        sectors.append(bytes(SECT))                        # reserved
        chk = checksum32(b''.join(sectors), skip=(106, 107, 112))
        csum = bytearray(SECT)
        for i in range(0, SECT, 4):
            struct.pack_into('<I', csum, i, chk)
        sectors.append(bytes(csum))
        return sectors

    region = boot_region()
    image = bytearray(v.total * SECT)
    at = 0
    for s in region + region:
        image[at:at + SECT] = s
        at += SECT
    fat = b''.join(struct.pack('<I', e) for e in [0xFFFFFFF8, 0xFFFFFFFF] + v.fat)
    image[v.fat_off * SECT:v.fat_off * SECT + len(fat)] = fat
    image[v.heap_off * SECT:v.heap_off * SECT + len(v.data)] = v.data
    with open(img, 'wb') as f:
        f.write(image)
    print('exFAT image: %s (%d MB, clusters of %d bytes, %d of them)' % (img, size_mb, CLU, v.clusters))
    for path, size, digest in v.manifest:
        # (a name outside ASCII is shown with its code, as Python prints it)
        print('%s  %s' % (digest, path.encode('ascii', 'backslashreplace').decode('ascii')))


if __name__ == '__main__':
    main()
