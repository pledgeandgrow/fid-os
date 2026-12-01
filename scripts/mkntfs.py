#!/usr/bin/env python3
# mkntfs.py — a test disk with an NTFS volume on it, laid out as the file
# system is (as Linux's ntfs3 headers have it): a boot sector with its
# backup, an MFT of 1 KB records with their fix-ups, the system files
# ($MFT, $MFTMirr, $LogFile, $Volume, $AttrDef, the root, $Bitmap, $Boot,
# $BadClus, $Secure, $UpCase, $Extend), and files that exercise a reader:
#
#   files whose bytes are in their record (resident), a file of single
#   clusters, one with so many extents that its $DATA needs an
#   $ATTRIBUTE_LIST and other records (one with no part of its $DATA in its
#   own record), a sparse file, compressed files
#   (LZNT1: one with a whole unit of zeros in the middle), long names, a
#   name outside ASCII, a file with a DOS name as well, folders nested,
#   folders whose index is a B-tree of INDX blocks (one of them two
#   levels deep, one whose blocks are in a record of its own), an empty file.
#
# Every file's digest is printed as the kernel's `sha256` prints it.
# With --check, the image is read back by a parser written from the
# specification's tables (a second implementation), and every digest
# compared.
#
# Usage: python3 mkntfs.py <image> [size in MB] [--check]
import hashlib
import struct
import sys

SECT = 512
CLU = 4096
REC = 1024
INDX = 4096
UNIT = 16                      # clusters in a compression unit (c_unit 4)
CHUNK = 4096
MFT_CLUSTERS = 128             # 512 records of 1 KB
FT = 134000000000000000        # a FILETIME
SEQ = 1
ROOT = 5


# ─── LZNT1 (as Linux's lznt.c has it) ──────────────────────────────────────

S_MAX_LEN = [0x1002, 0x802, 0x402, 0x202, 0x102, 0x82, 0x42, 0x22, 0x12]
S_MAX_OFF = [0x10, 0x20, 0x40, 0x80, 0x100, 0x200, 0x400, 0x800, 0x1000]


def make_pair(offset, length, index):
    return ((offset - 1) << (12 - index)) | ((length - 3) & ((1 << (12 - index)) - 1))


def parse_pair(pair, index):
    return 1 + (pair >> (12 - index)), 3 + (pair & ((1 << (12 - index)) - 1))


def compress_chunk(unc):
    """A chunk (up to 4096 bytes) as stored: a flag byte for each 8 items,
    a literal byte or an (offset, length) pair whose packing depends on how
    far into the chunk we are. None when it does not shrink."""
    out = bytearray()
    pos = 0
    flag_pos = 0
    bit = 8
    while pos < len(unc):
        if bit == 8:
            flag_pos = len(out)
            out.append(0)
            bit = 0
        index = 0
        while index < 8 and S_MAX_OFF[index] < pos:
            index += 1
        max_len = min(S_MAX_LEN[index], len(unc) - pos)
        best_len = 0
        best_off = 0
        if max_len >= 3 and pos > 0:
            for off in range(1, min(pos, S_MAX_OFF[index]) + 1):
                ln = 0
                src = pos - off
                while ln < max_len and unc[src + ln] == unc[pos + ln]:
                    ln += 1
                if ln > best_len:
                    best_len = ln
                    best_off = off
        if best_len >= 3:
            out[flag_pos] |= 1 << bit
            out += struct.pack('<H', make_pair(best_off, best_len, index))
            pos += best_len
        else:
            out.append(unc[pos])
            pos += 1
        bit += 1
    if len(out) + 2 >= len(unc):
        return None
    return bytes(out)


def compress_unit(data):
    """A compression unit as stored: chunk by chunk (a chunk that does not
    shrink is kept as it is, behind 0x3FFF); when that ends exactly on a
    cluster's edge, one more small chunk, so that the end of the stored
    bytes is never mistaken for the end of the unit."""
    out = bytearray()
    for at in range(0, len(data), CHUNK):
        piece = data[at:at + CHUNK]
        c = compress_chunk(piece)
        if c is None:
            out += b'\xff\x3f' + piece
        else:
            out += struct.pack('<H', (len(c) - 1) | 0xB000) + c
    if len(out) % CLU == 0:
        out += struct.pack('<H', 1 | 0xB000) + b'\x00\x41'      # a flag byte and one literal, "A"
    return bytes(out)


def decompress_lznt(cmpr, unc_size):
    """The other way round (the check's own reader)"""
    out = bytearray()
    at = 0
    while at + 2 <= len(cmpr) and len(out) < unc_size:
        hdr = struct.unpack_from('<H', cmpr, at)[0]
        if (hdr & 0xF000) == 0x3000:
            out += cmpr[at + 2:at + 2 + CHUNK]
            at += 2 + CHUNK
            continue
        end = at + (hdr & 0x0FFF) + 3
        cp = at + 2
        start = len(out)
        ch = cmpr[cp]
        cp += 1
        bit = 0
        while cp < end and len(out) < unc_size and len(out) - start < CHUNK:
            pos = len(out) - start
            index = 0
            while index < 8 and S_MAX_OFF[index] < pos:
                index += 1
            if not (ch & (1 << bit)):
                out.append(cmpr[cp])
                cp += 1
            else:
                if cp + 1 >= end:
                    raise ValueError('a pair cut short')
                offset, length = parse_pair(cmpr[cp] | (cmpr[cp + 1] << 8), index)
                cp += 2
                if offset > pos:
                    raise ValueError('a pair before the chunk')
                length = min(length, unc_size - len(out), CHUNK - pos)
                for _ in range(length):
                    out.append(out[-offset])
            bit = (bit + 1) & 7
            if bit == 0:
                if cp >= end:
                    break
                ch = cmpr[cp]
                cp += 1
        at = end
    return bytes(out[:unc_size])


# ─── Records and attributes ────────────────────────────────────────────────

def fixups(buf, usa_off, usn=7):
    """The update sequence array at usa_off: its number, then what the last
    two bytes of every 512-byte sector were; and that number in their place"""
    n = len(buf) // SECT
    struct.pack_into('<H', buf, usa_off, usn)
    # every sector's end, the first's too (i = 1 .. n)
    for i in range(1, n + 1):
        at = i * SECT - 2
        struct.pack_into('<H', buf, usa_off + 2 * i, struct.unpack_from('<H', buf, at)[0])
        struct.pack_into('<H', buf, at, usn)


def attr_resident(kind, data, name='', flags=0, attr_id=0, indexed=0):
    n = name.encode('utf-16-le')
    data_off = (0x18 + len(n) + 7) & ~7
    size = (data_off + len(data) + 7) & ~7
    a = bytearray(size)
    struct.pack_into('<IIBBHHH', a, 0, kind, size, 0, len(name), 0x18, flags, attr_id)
    struct.pack_into('<IHBB', a, 0x10, len(data), data_off, indexed, 0)
    a[0x18:0x18 + len(n)] = n
    a[data_off:data_off + len(data)] = data
    return bytes(a)


def pack_runs(runs):
    """[(lcn, or None for a sparse run; clusters)] as mapping pairs"""
    out = bytearray()
    lcn = 0
    for r_lcn, count in runs:
        len_b = count.to_bytes(max(1, (count.bit_length() + 7) // 8), 'little')
        if r_lcn is None:
            out.append(len(len_b))
            out += len_b
            continue
        off = r_lcn - lcn
        lcn = r_lcn
        size = max(1, (off.bit_length() + 8) // 8) if off >= 0 else max(1, ((~off).bit_length() + 8) // 8)
        out.append(len(len_b) | (size << 4))
        out += len_b
        out += (off & ((1 << (8 * size)) - 1)).to_bytes(size, 'little')
    out.append(0)
    return bytes(out)


def attr_nonresident(kind, runs, alloc, data, valid, name='', flags=0, attr_id=0, c_unit=0, svcn=0, evcn=None):
    n = name.encode('utf-16-le')
    hdr = 0x48 if flags & 1 else 0x40
    run_off = (hdr + len(n) + 7) & ~7
    r = pack_runs(runs)
    size = (run_off + len(r) + 7) & ~7
    a = bytearray(size)
    struct.pack_into('<IIBBHHH', a, 0, kind, size, 1, len(name), hdr, flags, attr_id)
    last = evcn if evcn is not None else svcn + sum(c for _, c in runs) - 1
    struct.pack_into('<QQH', a, 0x10, svcn, last, run_off)
    a[0x22] = c_unit
    struct.pack_into('<QQQ', a, 0x28, alloc, data, valid)
    if flags & 1:
        struct.pack_into('<Q', a, 0x40, alloc)        # total_size
    a[hdr:hdr + len(n)] = n
    a[run_off:run_off + len(r)] = r
    return bytes(a)


def std_info(fa=0x20):
    return struct.pack('<QQQQI', FT, FT, FT, FT, fa) + bytes(0x48 - 0x24)


def file_name(parent, name, size=0, alloc=0, fa=0x20, name_type=1):
    """The value of a $FILE_NAME attribute"""
    dup = struct.pack('<QQQQQQIHH', 0, FT, FT, FT, alloc, size, fa, 0, 0)
    return struct.pack('<Q', parent | (SEQ << 48)) + dup + bytes([len(name), name_type]) + name.encode('utf-16-le')


def list_entry(kind, name, svcn, rec, aid):
    """One $ATTRIBUTE_LIST entry: the attribute's type, size and name (where
    its name is, at 0x18), the VCN its part starts at, the record it lies in
    (with the sequence number above it), its id there, and the
    name after it (at 26)"""
    n = name.encode('utf-16-le')
    size = (26 + len(n) + 7) & ~7
    e = bytearray(size)
    struct.pack_into('<IHBBQIHHH', e, 0, kind, size, len(name), 0x1a if name else 0, svcn, rec, 0, SEQ, aid)
    e[26:26 + len(n)] = n
    return bytes(e)


def mft_record(n, in_use, is_dir, parent, attrs, system=False):
    rec = bytearray(REC)
    rec[0:4] = b'FILE'
    struct.pack_into('<HHQ', rec, 4, 0x30, REC // SECT + 1, 0x1000 + n)
    flags = (1 if in_use else 0) | (2 if is_dir else 0) | (4 if system else 0)
    attr_off = 0x38
    body = b''.join(attrs)
    used = attr_off + len(body) + 8
    assert used <= REC - 2 * (REC // SECT) + 2, 'record %d is too full (%d bytes)' % (n, used)
    struct.pack_into('<HH', rec, 16, SEQ, 1)
    struct.pack_into('<HHII', rec, 20, attr_off, flags, used, REC)
    struct.pack_into('<IHH', rec, 32, parent & 0xFFFFFFFF, (parent >> 32) & 0xFFFF, SEQ)
    struct.pack_into('<HHI', rec, 40, 0, 0, n)
    rec[attr_off:attr_off + len(body)] = body
    struct.pack_into('<I', rec, attr_off + len(body), 0xFFFFFFFF)
    fixups(rec, 0x30)
    return bytes(rec)


def index_entry(ref, key, flags, vcn=None):
    size = 16 + len(key) + (8 if vcn is not None else 0)
    e = bytearray(size)
    struct.pack_into('<IHH', e, 0, ref, SEQ, 0)
    struct.pack_into('<HHHH', e, 8, size, len(key), flags, 0)
    e[16:16 + len(key)] = key
    if vcn is not None:
        struct.pack_into('<Q', e, size - 8, vcn)
    return bytes(e)


def index_root(entries):
    """A resident $INDEX_ROOT (of $I30): its header, an index header, the entries"""
    hdr = struct.pack('<IIIB', 0x30, 1, INDX, 1) + bytes(3)
    ihdr = struct.pack('<IIIB', 16, 16 + len(entries), 16 + len(entries), 0) + bytes(3)
    return attr_resident(0x90, hdr + ihdr + entries, name='$I30')


def indx_block(vcn, entries):
    """An INDX block: the fix-ups where Windows puts them (at 0x28), the
    entries from 0x40"""
    b = bytearray(INDX)
    b[0:4] = b'INDX'
    struct.pack_into('<HHQ', b, 4, 0x28, INDX // SECT + 1, 0)
    struct.pack_into('<Q', b, 16, vcn)
    struct.pack_into('<IIIB', b, 0x18, 0x28, 0x28 + len(entries), INDX - 0x18 - 2 * (INDX // SECT), 0)
    b[0x40:0x40 + len(entries)] = entries
    fixups(b, 0x28, usn=9)
    return bytes(b)


def leaf_entries(keys):
    body = b''.join(index_entry(rec, key, 0) for name, rec, key in keys)
    return body + index_entry(0, b'', 2)


def build_index(keys, root_room):
    """A directory's index over `keys` (sorted (name, record, $FILE_NAME)):
    (the root's entries, the INDX blocks as one run of bytes). A small one
    lives in the root alone; a bigger one is a B-tree: the leaves are INDX
    blocks, and the key between two leaves stands in the node above them."""
    body = leaf_entries(keys)
    if len(body) <= root_room:
        return body, b''
    # How many entries a block holds
    room = INDX - 0x40 - 2 * (INDX // SECT) - 16
    cap = 0
    used = 0
    for name, rec, key in keys:
        if used + 16 + len(key) > room:
            break
        used += 16 + len(key)
        cap += 1
    cap = max(1, cap)
    leaves = []
    seps = []                    # the key between leaf i and leaf i + 1
    at = 0
    while at < len(keys):
        leaves.append(keys[at:at + cap])
        at += cap
        if at < len(keys):
            seps.append(keys[at])
            at += 1
    blocks = [indx_block(i, leaf_entries(leaf)) for i, leaf in enumerate(leaves)]
    children = list(range(len(leaves)))      # the blocks' VCNs
    # Above the leaves: nodes of a few entries, until the root has few enough
    while len(children) > 3:
        new_children = []
        new_seps = []
        for gi in range(0, len(children), 4):
            group = children[gi:gi + 4]
            ents = b''
            for ci, vcn in enumerate(group):
                last = ci == len(group) - 1
                key = b'' if last else seps[gi + ci][2]
                ents += index_entry(0 if last else seps[gi + ci][1], key, 1 | (2 if last else 0), vcn=vcn)
            vcn = len(blocks)
            blocks.append(indx_block(vcn, ents))
            new_children.append(vcn)
            if gi + 4 < len(children):
                new_seps.append(seps[gi + 3])
        children = new_children
        seps = new_seps
    root = b''
    for ci, vcn in enumerate(children):
        last = ci == len(children) - 1
        key = b'' if last else seps[ci][2]
        root += index_entry(0 if last else seps[ci][1], key, 1 | (2 if last else 0), vcn=vcn)
    return root, b''.join(blocks)


# ─── The volume ────────────────────────────────────────────────────────────

class Vol:
    def __init__(self, size_mb):
        self.nclusters = size_mb * 1024 * 1024 // CLU
        self.data = bytearray(self.nclusters * CLU)
        self.used = [False] * self.nclusters
        self.next = 1
        self.records = {}
        self.manifest = []
        self.nrec = 16

    def alloc(self, n, first=None):
        if n == 0:
            return 0
        if first is None:
            while self.next + n <= self.nclusters and any(self.used[self.next:self.next + n]):
                self.next += 1
            first = self.next
            self.next += n
        assert first + n <= self.nclusters, 'the volume is full'
        for i in range(n):
            self.used[first + i] = True
        return first

    def write(self, lcn, content):
        at = lcn * CLU
        self.data[at:at + len(content)] = content

    def store(self, content, single=False):
        """content in clusters: its run list (single=True: one cluster a run)"""
        n = (len(content) + CLU - 1) // CLU
        runs = []
        if single:
            for i in range(n):
                lcn = self.alloc(1)
                self.write(lcn, content[i * CLU:(i + 1) * CLU])
                runs.append((lcn, 1))
            return runs
        lcn = self.alloc(n)
        self.write(lcn, content)
        return [(lcn, n)]


def make(img, size_mb, check):
    v = Vol(size_mb)
    mft_lcn = v.alloc(MFT_CLUSTERS, first=1)         # LCN 0 is $Boot's
    mirr_lcn = v.alloc(1)
    log_lcn = v.alloc(2)
    attrdef_lcn = v.alloc(1)
    upcase_lcn = v.alloc(32)
    bitmap_lcn = v.alloc(1)

    upcase = b''.join(struct.pack('<H', ord(ch) if len(ch := chr(c).upper()) == 1 else c) for c in range(0x10000))
    v.write(upcase_lcn, upcase)
    uc = 0
    for b in upcase:
        uc = (((uc << 31) | (uc >> 1)) & 0xFFFFFFFF) + b
        uc &= 0xFFFFFFFF
    v.write(attrdef_lcn, bytes(2560))
    v.write(log_lcn, bytes(2 * CLU))

    boot = bytearray(SECT)
    boot[0:3] = b'\xEBR\x90'
    boot[3:11] = b'NTFS    '
    struct.pack_into('<H', boot, 11, SECT)
    boot[13] = CLU // SECT
    boot[21] = 0xF8
    struct.pack_into('<HHI', boot, 24, 63, 255, 0)
    boot[36] = 0x80
    struct.pack_into('<QQQ', boot, 40, v.nclusters * CLU // SECT, mft_lcn, mirr_lcn)
    boot[64] = 256 - 10                              # records of 2^10 bytes
    boot[68] = 1                                     # index blocks of 1 cluster
    struct.pack_into('<Q', boot, 72, 0x2026112911223344)
    chk = sum(struct.unpack_from('<I', boot, i)[0] for i in range(0, 80, 4)) & 0xFFFFFFFF
    struct.pack_into('<I', boot, 80, chk)
    boot[510:512] = b'\x55\xAA'
    v.used[0] = True
    v.data[0:SECT] = boot
    v.data[6 * SECT:7 * SECT] = boot                # the backup

    recs = v.records
    paths = {ROOT: ''}
    entries = {ROOT: []}            # a directory's children: (name, record, key)

    def new_record():
        n = v.nrec
        v.nrec += 1
        assert n < MFT_CLUSTERS * CLU // REC, 'the MFT is full'
        return n

    def add_file(parent, name, content, resident=True, dos=None, fa=0x20, runs=None, flags=0, c_unit=0, split=0,
                 outside=False):
        """A file: $STANDARD_INFORMATION, $FILE_NAME (+ a DOS one), and $DATA —
        resident when `resident` and it fits; else over `runs` (made
        contiguous when not given). `split`: the stream in parts of so many
        runs, each in a record of its own but the first (in this one), with
        an $ATTRIBUTE_LIST naming every attribute; `outside`: the first part
        in a record of its own too."""
        n = new_record()
        if runs is None:
            runs = v.store(content)
        alloc = sum(c for _, c in runs) * CLU if runs else 0
        if flags & 1:
            alloc = ((len(content) + UNIT * CLU - 1) // (UNIT * CLU)) * UNIT * CLU
        attrs = [attr_resident(0x10, std_info(fa), attr_id=0),
                 attr_resident(0x30, file_name(parent, name, len(content), alloc, fa), attr_id=1)]
        if dos:
            attrs.append(attr_resident(0x30, file_name(parent, dos, len(content), alloc, fa, name_type=2), attr_id=2))
        if resident and len(content) <= 600:
            attrs.append(attr_resident(0x80, content, attr_id=3))
        elif split > 0:
            parts = [runs[i:i + split] for i in range(0, len(runs), split)]
            lst = list_entry(0x10, '', 0, n, 0) + list_entry(0x30, '', 0, n, 1)
            if dos:
                lst += list_entry(0x30, '', 0, n, 2)
            data = None
            vcn = 0
            for pi, part in enumerate(parts):
                if pi == 0 and not outside:
                    rec, aid = n, 3
                    data = attr_nonresident(0x80, part, alloc, len(content), len(content), attr_id=aid, svcn=vcn)
                else:
                    rec, aid = new_record(), 0
                    recs[rec] = mft_record(rec, True, False, n, [attr_nonresident(0x80, part, alloc, len(content), len(content),
                                                                                  attr_id=0, svcn=vcn)])
                lst += list_entry(0x80, '', vcn, rec, aid)
                vcn += sum(c for _, c in part)
            attrs.insert(1, attr_resident(0x20, lst, attr_id=4))
            if data:
                attrs.append(data)
        else:
            attrs.append(attr_nonresident(0x80, runs, alloc, len(content), len(content), flags=flags, attr_id=3, c_unit=c_unit))
        recs[n] = mft_record(n, True, False, parent, attrs)
        v.manifest.append((paths[parent] + name, len(content), hashlib.sha256(content).hexdigest()))
        entries[parent].append((name, n, file_name(parent, name, len(content), alloc, fa)))
        return n

    def add_compressed(parent, name, content):
        """A compressed file: unit by unit, each as the clusters its stored
        form takes; the rest of every unit's range but the last is a
        sparse run (the last unit's tail is simply left out)"""
        n = new_record()
        units = (len(content) + UNIT * CLU - 1) // (UNIT * CLU)
        runs = []
        for u in range(units):
            stored = compress_unit(content[u * UNIT * CLU:(u + 1) * UNIT * CLU])
            ncl = (len(stored) + CLU - 1) // CLU
            lcn = v.alloc(ncl)
            v.write(lcn, stored)
            runs.append((lcn, ncl))
            if u + 1 < units:
                runs.append((None, UNIT - ncl))
        alloc = units * UNIT * CLU
        recs[n] = mft_record(n, True, False, parent,
                             [attr_resident(0x10, std_info(0x20 | 0x800), attr_id=0),
                              attr_resident(0x30, file_name(parent, name, len(content), alloc, 0x20 | 0x800), attr_id=1),
                              attr_nonresident(0x80, runs, alloc, len(content), len(content), flags=0x0001, attr_id=3, c_unit=4)])
        v.manifest.append((paths[parent] + name, len(content), hashlib.sha256(content).hexdigest()))
        entries[parent].append((name, n, file_name(parent, name, len(content), alloc, 0x20 | 0x800)))
        return n

    def add_dir(parent, name):
        n = new_record()
        paths[n] = paths[parent] + name + '/'
        entries[n] = []
        if name:
            entries[parent].append((name, n, file_name(parent, name, INDX, INDX, 0x10)))
        return n

    def close_dir(n, parent, name, outside=False):
        """`outside`: the index's blocks and their bitmap in a record of their
        own, named by an $ATTRIBUTE_LIST (as a big folder's are)"""
        keys = sorted(entries[n], key=lambda e: e[0].upper())
        root, blocks = build_index(keys, root_room=520)
        attrs = [attr_resident(0x10, std_info(0x10 | (0x200000 if n == ROOT else 0)), attr_id=0),
                 attr_resident(0x30, file_name(parent, name, max(len(blocks), INDX), max(len(blocks), INDX), 0x10,
                                               name_type=3 if n == ROOT else 1), attr_id=1)]
        if blocks and outside:
            ext = new_record()
            recs[ext] = mft_record(ext, True, False, n,
                                   [attr_nonresident(0xA0, v.store(blocks), len(blocks), len(blocks), len(blocks), name='$I30', attr_id=0),
                                    attr_resident(0xB0, bytes([0xFF] * (len(blocks) // INDX)), name='$I30', attr_id=1)])
            attrs.insert(1, attr_resident(0x20, list_entry(0x10, '', 0, n, 0) + list_entry(0x30, '', 0, n, 1)
                                          + list_entry(0x90, '$I30', 0, n, 2) + list_entry(0xA0, '$I30', 0, ext, 0)
                                          + list_entry(0xB0, '$I30', 0, ext, 1), attr_id=3))
            attrs.append(attr_resident(0x90, index_root(root)[0x20:], name='$I30', attr_id=2))
            recs[n] = mft_record(n, True, True, parent, attrs, system=(n == ROOT))
            return
        attrs.append(index_root(root))
        if blocks:
            attrs.append(attr_nonresident(0xA0, v.store(blocks), len(blocks), len(blocks), len(blocks), name='$I30', attr_id=3))
            attrs.append(attr_resident(0xB0, bytes([0xFF] * (len(blocks) // INDX)), name='$I30', attr_id=4))
        attrs.append(attr_resident(0x80, b'', attr_id=5))
        recs[n] = mft_record(n, True, True, parent, attrs, system=(n == ROOT))

    # ── the files ──
    text = b''.join(b'line %05d: the quick brown fox jumps over the lazy dog %s\n' % (i, bytes([65 + i % 26]) * (i % 7)) for i in range(3000))
    add_file(ROOT, 'README.TXT', b'Fides OS test disk (NTFS, read-only)\n\nMade by scripts/mkntfs.py, as the file system is laid out.\n')
    add_file(ROOT, 'one.txt', b'one\n')
    add_file(ROOT, 'empty.txt', b'')
    add_file(ROOT, 'contiguous.bin', bytes(range(256)) * 160, resident=False)
    add_file(ROOT, 'frag.txt', b''.join(b'line %05d of a fragmented file\n' % i for i in range(600)), resident=False,
             runs=v.store(b''.join(b'line %05d of a fragmented file\n' % i for i in range(600)), single=True))
    add_file(ROOT, 'MixedCase.TXT', b'mixed case\n')
    add_file(ROOT, 'CAF\xc9.TXT', b'cafe\n')
    add_file(ROOT, 'a-long-name-with-many-words-that-needs-more-than-one-name-entry-to-hold-it-all.TXT', b'long\n')
    add_file(ROOT, 'x' * 200 + '.TXT', b'very long\n')
    add_file(ROOT, 'A DOS name too.txt', b'dos\n', dos='ADOSNA~1.TXT')
    # Sparse: 36 KB, a hole of 64 KB, 28 KB
    head = bytes(range(256)) * 16 * 9                  # 9 clusters
    tail = bytes(range(255, -1, -1)) * 16 * 7            # 7 clusters
    sparse = head + bytes(64 * 1024) + tail
    add_file(ROOT, 'sparse.bin', sparse, resident=False, fa=0x20 | 0x200, flags=0xC000,
             runs=v.store(head) + [(None, 16)] + v.store(tail))
    add_compressed(ROOT, 'compressed.txt', text[:100000])
    add_compressed(ROOT, 'zeros-in-the-middle.txt', text[:65536] + bytes(65536) + text[65536:140000])
    # Many extents: 64 single-cluster runs, more than a record lists
    many = b''.join(b'%08x' % i for i in range(32768))
    add_file(ROOT, 'many-extents.bin', many, resident=False, runs=v.store(many, single=True), split=20)
    # In records of its own entirely: the base record has no $DATA at all
    add_file(ROOT, 'elsewhere.bin', bytes(range(255, -1, -1)) * 80, resident=False, split=2, outside=True)

    docs = add_dir(ROOT, 'docs')
    add_file(docs, 'intro.txt', b'docs\n')
    deep = add_dir(docs, 'deep')
    add_file(deep, 'nested.txt', b'deep\n', resident=False, runs=v.store(b'deep\n', single=True))
    deeper = add_dir(deep, 'deeper')
    add_file(deeper, 'bottom.txt', b'bottom\n')
    manyd = add_dir(ROOT, 'many')
    for i in range(300):
        add_file(manyd, 'file%03d.txt' % i, b'%d\n' % i)
    bigd = add_dir(ROOT, 'big')
    for i in range(40):
        add_file(bigd, 'entry%02d.txt' % i, b'%d\n' % i)
    close_dir(deeper, deep, 'deeper')
    close_dir(deep, docs, 'deep')
    close_dir(docs, ROOT, 'docs')
    close_dir(manyd, ROOT, 'many', outside=True)
    close_dir(bigd, ROOT, 'big')
    close_dir(ROOT, ROOT, '.')

    # ── the system files ──
    mft_size = MFT_CLUSTERS * CLU
    nb = (v.nclusters + 7) // 8
    sysrec = [
        (0, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$MFT', mft_size, mft_size, 0x2000, 3), attr_id=1),
                    attr_nonresident(0x80, [(mft_lcn, MFT_CLUSTERS)], mft_size, mft_size, mft_size, attr_id=2)]),
        (1, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$MFTMirr', 4 * REC, 4 * REC, 0x2000, 3), attr_id=1),
                    attr_nonresident(0x80, [(mirr_lcn, 1)], 4 * REC, 4 * REC, 4 * REC, attr_id=2)]),
        (2, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$LogFile', 2 * CLU, 2 * CLU, 0x2000, 3), attr_id=1),
                    attr_nonresident(0x80, [(log_lcn, 2)], 2 * CLU, 2 * CLU, 2 * CLU, attr_id=2)]),
        (3, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$Volume', 0, 0, 0x2000, 3), attr_id=1),
                    attr_resident(0x70, bytes(8) + bytes([3, 1, 0]) + bytes(5), attr_id=2), attr_resident(0x60, 'FIDES-NTFS'.encode('utf-16-le'), attr_id=3)]),
        (4, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$AttrDef', 2560, 2560, 0x2000, 3), attr_id=1),
                    attr_nonresident(0x80, [(attrdef_lcn, 1)], CLU, 2560, 2560, attr_id=2)]),
        (7, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$Boot', CLU, CLU, 0x2000, 3), attr_id=1),
                    attr_nonresident(0x80, [(0, 1)], CLU, CLU, CLU, attr_id=2)]),
        (8, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$BadClus', 0, 0, 0x2000, 3), attr_id=1),
                    attr_resident(0x80, b'', attr_id=2),
                    attr_nonresident(0x80, [(None, v.nclusters)], v.nclusters * CLU, 0, 0, name='$Bad', attr_id=3, flags=0x8000)]),
        (9, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$Secure', 0, 0, 0x2000, 3), attr_id=1),
                    attr_resident(0x80, bytes(0x30), name='$SDS', attr_id=2),
                    attr_resident(0x90, struct.pack('<IIIB', 0x30, 0x10, INDX, 1) + bytes(3) + struct.pack('<IIIB', 16, 32, 32, 0) + bytes(3) + index_entry(0, b'', 2), name='$SII', attr_id=3),
                    attr_resident(0x90, struct.pack('<IIIB', 0x30, 0x10, INDX, 1) + bytes(3) + struct.pack('<IIIB', 16, 32, 32, 0) + bytes(3) + index_entry(0, b'', 2), name='$SDH', attr_id=4)]),
        (10, False, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$UpCase', 131072, 131072, 0x2000, 3), attr_id=1),
                     attr_nonresident(0x80, [(upcase_lcn, 32)], 32 * CLU, 131072, 131072, attr_id=2),
                     attr_resident(0x80, bytes(8) + struct.pack('<I', uc) + bytes(4), name='$Info', attr_id=3)]),
        (11, True, [attr_resident(0x10, std_info(0x10 | 0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$Extend', INDX, INDX, 0x10 | 0x2000, 3), attr_id=1),
                    index_root(index_entry(0, b'', 2)), attr_resident(0x80, b'', attr_id=3)]),
    ]
    for n, is_dir, attrs in sysrec:
        recs[n] = mft_record(n, True, is_dir, ROOT, attrs, system=True)
    recs[6] = mft_record(6, True, False, ROOT, [attr_resident(0x10, std_info(0x2000), attr_id=0), attr_resident(0x30, file_name(ROOT, '$Bitmap', nb, CLU, 0x2000, 3), attr_id=1),
                                                attr_nonresident(0x80, [(bitmap_lcn, 1)], CLU, nb, nb, attr_id=2)], system=True)
    for r in (12, 13, 14, 15):
        recs[r] = mft_record(r, False, False, ROOT, [])

    # The MFT: the records in their places, the rest blank
    mft = bytearray(mft_size)
    for r, data in recs.items():
        mft[r * REC:(r + 1) * REC] = data
    v.write(mft_lcn, bytes(mft))
    v.write(mirr_lcn, bytes(mft[:4 * REC]))
    bitmap = bytearray((v.nclusters + 7) // 8)
    for i in range(v.nclusters):
        if v.used[i]:
            bitmap[i // 8] |= 1 << (i % 8)
    v.write(bitmap_lcn, bytes(bitmap))

    with open(img, 'wb') as f:
        f.write(v.data)
    print('NTFS image: %s (%d MB, clusters of %d bytes, records of %d, %d records used)' % (img, size_mb, CLU, REC, v.nrec))
    for path, size, digest in v.manifest:
        print('%s  %s' % (digest, path))
    if check:
        return Reader(v.data).check(v.manifest)
    return 0


# ─── The check: a reader of its own ────────────────────────────────────────

class Reader:
    def __init__(self, img):
        self.img = img
        bs = img[:SECT]
        assert bs[3:11] == b'NTFS    ' and bs[510:512] == b'\x55\xAA', 'not NTFS'
        self.cluster = struct.unpack_from('<H', bs, 11)[0] * bs[13]
        self.rec_size = 1 << (256 - bs[64])
        # clusters per index block: the number, or (from 0x80 on) a power of two in bytes
        self.indx_size = bs[68] * self.cluster if bs[68] < 0x80 else 1 << (256 - bs[68])
        rec0 = self.first_record(struct.unpack_from('<Q', bs, 48)[0])
        data0 = [a for a in self.attributes(rec0) if struct.unpack_from('<I', a, 0)[0] == 0x80 and a[9] == 0][0]
        self.mft = self.runs_of(data0, 0)

    def first_record(self, mft_lcn):
        at = mft_lcn * self.cluster
        return self.fixups(bytearray(self.img[at:at + self.rec_size]))

    def fixups(self, buf):
        off, num = struct.unpack_from('<HH', buf, 4)
        usn = struct.unpack_from('<H', buf, off)[0]
        for i in range(1, len(buf) // SECT + 1):
            at = i * SECT - 2
            assert struct.unpack_from('<H', buf, at)[0] == usn, 'the fix-up sequence'
            struct.pack_into('<H', buf, at, struct.unpack_from('<H', buf, off + 2 * i)[0])
        return buf

    def runs_of(self, attr, vcn0):
        off = struct.unpack_from('<H', attr, 32)[0]
        runs = []
        vcn = struct.unpack_from('<Q', attr, 16)[0]
        lcn = 0
        at = off
        while attr[at]:
            h = attr[at]
            at += 1
            ls, os_ = h & 0xF, h >> 4
            count = int.from_bytes(attr[at:at + ls], 'little')
            at += ls
            if os_:
                lcn += int.from_bytes(attr[at:at + os_], 'little', signed=True)
                at += os_
                runs.append((vcn, lcn, count))
            else:
                runs.append((vcn, None, count))
            vcn += count
        return runs

    def lcn_of(self, runs, vcn):
        for start, lcn, count in runs:
            if start <= vcn < start + count:
                return None if lcn is None else lcn + (vcn - start)
        return None

    def record(self, n):
        off = n * self.rec_size
        vcn = off // self.cluster
        lcn = self.lcn_of(self.mft, vcn)
        at = lcn * self.cluster + off % self.cluster
        return self.fixups(bytearray(self.img[at:at + self.rec_size]))

    def attributes(self, rec):
        off = struct.unpack_from('<H', rec, 20)[0]
        out = []
        while off + 8 <= self.rec_size:
            kind, size = struct.unpack_from('<II', rec, off)
            if kind == 0xFFFFFFFF or size == 0:
                break
            out.append(bytes(rec[off:off + size]))
            off += size
        return out

    def data_of(self, n, attr):
        """The bytes of one attribute of record n"""
        if attr[8] == 0:
            size, off = struct.unpack_from('<IH', attr, 16)
            return attr[off:off + size]
        runs = self.runs_of(attr, 0)
        base = struct.unpack_from('<Q', attr, 16)[0]
        size, valid = struct.unpack_from('<QQ', attr, 48)
        flags = struct.unpack_from('<H', attr, 12)[0]
        if not flags & 1:
            out = bytearray()
            for i in range((size + self.cluster - 1) // self.cluster):
                lcn = self.lcn_of(runs, base + i)
                out += bytes(self.cluster) if lcn is None else self.img[lcn * self.cluster:(lcn + 1) * self.cluster]
            return bytes(out[:size])
        per_unit = 1 << attr[34]
        out = bytearray()
        for u in range((size + per_unit * self.cluster - 1) // (per_unit * self.cluster)):
            stored = bytearray()
            for i in range(per_unit):
                lcn = self.lcn_of(runs, base + u * per_unit + i)
                if lcn is not None:
                    stored += self.img[lcn * self.cluster:(lcn + 1) * self.cluster]
            want = min(per_unit * self.cluster, size - len(out))
            piece = decompress_lznt(bytes(stored), want) if stored else b''
            out += piece.ljust(want, b'\0')
        return bytes(out[:size])

    def all_attributes(self, n):
        """A file's attributes, those in other records through its $ATTRIBUTE_LIST included"""
        attrs = self.attributes(self.record(n))
        for lst in [a for a in attrs if struct.unpack_from('<I', a, 0)[0] == 0x20]:
            data = self.data_of(n, lst)
            at = 0
            while at + 26 <= len(data):
                kind, size = struct.unpack_from('<IH', data, at)
                ref = struct.unpack_from('<I', data, at + 16)[0]
                aid = struct.unpack_from('<H', data, at + 24)[0]
                at += size
                for a in self.attributes(self.record(ref)):
                    if struct.unpack_from('<I', a, 0)[0] == kind and struct.unpack_from('<H', a, 14)[0] == aid and a not in attrs:
                        attrs.append(a)
        return attrs

    def file_bytes(self, n):
        attrs = self.all_attributes(n)
        datas = [a for a in attrs if struct.unpack_from('<I', a, 0)[0] == 0x80 and a[9] == 0]
        if not datas:
            return b''
        if datas[0][8] == 0:
            return self.data_of(n, datas[0])
        # All the segments of the stream, in the order of their VCNs
        segs = sorted(datas, key=lambda a: struct.unpack_from('<Q', a, 16)[0])
        out = bytearray()
        for a in segs:
            if struct.unpack_from('<H', a, 12)[0] & 1:
                return self.data_of(n, a)
            runs = self.runs_of(a, 0)
            base = struct.unpack_from('<Q', a, 16)[0]
            for i in range(struct.unpack_from('<Q', a, 24)[0] - base + 1):
                lcn = self.lcn_of(runs, base + i)
                out += bytes(self.cluster) if lcn is None else self.img[lcn * self.cluster:(lcn + 1) * self.cluster]
        return bytes(out[:struct.unpack_from('<Q', segs[0], 48)[0]])

    def walk(self, vcn_of_blocks, entries, visit, sub):
        """An index node's entries: a subnode's keys before the entry's own"""
        at = 0
        while at + 16 <= len(entries):
            size, key_size, flags = struct.unpack_from('<HHH', entries, at + 8)
            if size < 16:
                break
            e = entries[at:at + size]
            if flags & 1:
                vcn = struct.unpack_from('<Q', e, size - 8)[0]
                sub(vcn)
            if key_size >= 0x42:
                visit(e[16:16 + key_size], struct.unpack_from('<I', e, 0)[0])
            if flags & 2:
                break
            at += size

    def check(self, manifest):
        root = 5
        found = {}

        def list_dir(n, path):
            attrs = self.all_attributes(n)
            iroot = [a for a in attrs if struct.unpack_from('<I', a, 0)[0] == 0x90][0]
            ialloc = [a for a in attrs if struct.unpack_from('<I', a, 0)[0] == 0xA0]
            blocks = self.data_of(n, ialloc[0]) if ialloc else b''
            visited = []

            def visit(key, ref):
                name_len = key[64]
                name = key[66:66 + 2 * name_len].decode('utf-16-le')
                fa = struct.unpack_from('<I', key, 56)[0]
                visited.append((name, ref, fa))

            def sub(vcn):
                at = vcn * self.indx_size
                blk = self.fixups(bytearray(blocks[at:at + self.indx_size]))
                assert blk[0:4] == b'INDX', 'an INDX block'
                de_off, used = struct.unpack_from('<II', blk, 0x18)
                start = 0x18 + de_off
                self.walk(None, blk[start:0x18 + used], visit, sub)

            rdata = self.data_of(n, iroot)
            de_off, used = struct.unpack_from('<II', rdata, 16)
            self.walk(None, rdata[16 + de_off:16 + used], visit, sub)
            for name, ref, fa in visited:
                if fa & 0x10:
                    list_dir(ref, path + name + '/')
                else:
                    found[path + name] = (ref, self.file_bytes(ref))

        list_dir(root, '')
        bad = 0
        for path, size, digest in manifest:
            if path not in found:
                print('MISSING:', repr(path))
                bad += 1
            elif len(found[path][1]) != size or hashlib.sha256(found[path][1]).hexdigest() != digest:
                print('DIFFERENT:', repr(path), len(found[path][1]), 'bytes against', size)
                bad += 1
        extra = [p for p in found if p not in dict((p, 1) for p, s, d in manifest)]
        for p in extra:
            print('NOT IN THE MANIFEST:', repr(p))
            bad += 1
        print('read back through the index trees: %d files; the manifest: %d; problems: %d' % (len(found), len(manifest), bad))
        return 1 if bad else 0


if __name__ == '__main__':
    img = sys.argv[1]
    size_mb = 24
    for a in sys.argv[2:]:
        if a.isdigit():
            size_mb = int(a)
    sys.exit(make(img, size_mb, '--check' in sys.argv))
