#!/usr/bin/env python3
# exfatls.py — read an exFAT volume with nothing but the specification
# (Microsoft's "exFAT file system specification", revision 1.00): the boot
# sector, the FAT, the allocation bitmap, the directories and every file's
# bytes, printed as
#
#   D <path>                          a folder
#   F <sha256> <size> <path>          a file
#   V <label>                         the volume's label
#
# so that what the kernel wrote (or scripts/mkexfat.py made) can be checked
# by something written from the specification and not from the kernel.
# Bad things met on the way are printed as lines starting with "!" and make
# the exit status 1 (2 when there were too many to print: at most forty).
#
# Usage: python3 exfatls.py <image>
import hashlib
import struct
import sys

MAX_PROBLEMS = 40


def safe(s):
    return s.encode('ascii', 'backslashreplace').decode('ascii')


def set_checksum(raw):
    chk = 0
    for i, b in enumerate(raw):
        if i in (2, 3):
            continue
        chk = (((chk << 15) | (chk >> 1)) + b) & 0xFFFF
    return chk


def boot_checksum(region):
    chk = 0
    for i, b in enumerate(region):
        if i in (106, 107, 112):
            continue
        chk = ((((chk << 31) | (chk >> 1)) & 0xFFFFFFFF) + b) & 0xFFFFFFFF
    return chk


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 exfatls.py <image>')
    data = open(sys.argv[1], 'rb').read()
    problems = [0]
    overflow = [False]

    def problem(text):
        if problems[0] >= MAX_PROBLEMS:
            overflow[0] = True
            return
        problems[0] += 1
        print('! ' + safe(text))

    boot = data[0:512]
    if boot[3:11] != b'EXFAT   ':
        sys.exit('not an exFAT volume (no EXFAT name at byte 3)')
    vol_len, = struct.unpack_from('<Q', boot, 72)
    fat_off, fat_len = struct.unpack_from('<II', boot, 80)
    heap_off, clusters, root = struct.unpack_from('<III', boot, 88)
    flags, = struct.unpack_from('<H', boot, 106)
    bps = 1 << boot[108]
    spc = 1 << boot[109]
    clu = bps * spc
    heap_bytes = clusters * clu
    if heap_off * bps + heap_bytes > len(data):
        sys.exit('the cluster heap runs past the image (%d bytes)' % len(data))
    print('# clusters of %d bytes, %d of them, the heap at sector %d, the root at cluster %d' % (
        clu, clusters, heap_off, root))
    if flags & 2:
        problem('the volume is marked dirty (VolumeFlags bit 1 is set)')
    if len(data) >= 12 * bps:
        want_chk = boot_checksum(data[0:11 * bps])
        got_chk, = struct.unpack_from('<I', data, 11 * bps)
        if got_chk != want_chk:
            problem('boot region checksum mismatch (got %08x, want %08x)' % (got_chk, want_chk))

    def cluster_bytes(c):
        if c < 2 or c >= clusters + 2:
            problem('cluster %d is outside the heap' % c)
            return b''
        at = heap_off * bps + (c - 2) * clu
        return data[at:at + clu]

    fat = data[fat_off * bps:(fat_off + fat_len) * bps]

    def fat_at(c):
        if c * 4 + 4 > len(fat):
            problem('cluster %d has no FAT entry' % c)
            return 0xFFFFFFFF
        return struct.unpack_from('<I', fat, c * 4)[0]

    bitmap = [None]
    claimed = {}

    def used(c):
        if bitmap[0] is None:
            return None
        bit = c - 2
        if (bit >> 3) >= len(bitmap[0]):
            return 0
        return (bitmap[0][bit >> 3] >> (bit & 7)) & 1

    def claim(c, owner):
        if c in claimed:
            problem('cluster %d claimed by both %s and %s' % (c, claimed[c], owner))
        else:
            claimed[c] = owner
        if used(c) == 0:
            problem('cluster %d is in %s but the bitmap says free' % (c, owner))

    def content(first, length, contiguous, owner):
        if length == 0:
            return b''
        if first < 2 or first >= clusters + 2:
            problem('%s: first cluster %d is outside the heap' % (owner, first))
            return b''
        if length > heap_bytes:
            problem('%s: length %d exceeds the whole heap' % (owner, length))
            return b''
        need = (length + clu - 1) // clu
        out = bytearray()
        if contiguous:
            if first + need > clusters + 2:
                problem('%s: run of %d clusters from %d leaves the heap' % (owner, need, first))
                return b''
            for i in range(need):
                out += cluster_bytes(first + i)
                claim(first + i, owner)
        else:
            c = first
            seen = set()
            while len(out) < length:
                if c < 2 or c >= clusters + 2:
                    problem('%s: chain leaves the heap at %d after %d bytes' % (owner, c, len(out)))
                    return b''
                if c in seen:
                    problem('%s: chain loops at cluster %d' % (owner, c))
                    return b''
                seen.add(c)
                out += cluster_bytes(c)
                claim(c, owner)
                if len(out) >= length:
                    nxt = fat_at(c)
                    if nxt < 0xFFFFFFF8:
                        problem('%s: chain continues past %d bytes (FAT[%d]=%08x)' % (owner, length, c, nxt))
                    break
                c = fat_at(c)
                if c >= 0xFFFFFFF8:
                    break
        return bytes(out[:length])

    def read_chain_unbounded(first, owner):
        out = bytearray()
        c = first
        seen = set()
        while 2 <= c < clusters + 2:
            if c in seen:
                problem('%s: chain loops at cluster %d' % (owner, c))
                break
            seen.add(c)
            out += cluster_bytes(c)
            if owner != '<root-pass1>':
                claim(c, owner)
            nxt = fat_at(c)
            if nxt >= 0xFFFFFFF8:
                break
            c = nxt
        return bytes(out)

    # Pass 1 on the root directory: locate the allocation bitmap (0x81) first
    # so every subsequent cluster read checks against it
    root_raw = read_chain_unbounded(root, '<root-pass1>')
    at = 0
    while at + 32 <= len(root_raw):
        e = root_raw[at:at + 32]
        at += 32
        if e[0] == 0x00:
            break
        if e[0] == 0x81 and (e[1] & 1) == (flags & 1):
            bfirst, blen = struct.unpack_from('<IQ', e, 20)
            bm = content(bfirst, blen, False, '<bitmap>')
            if len(bm) != blen:
                problem('the allocation bitmap cannot be read (%d of %d bytes)' % (len(bm), blen))
            else:
                bitmap[0] = bm
            break
    if bitmap[0] is None:
        problem('no allocation bitmap entry (0x81) found in root directory')
    else:
        # Claim root clusters now that bitmap is loaded
        c = root
        seen = set()
        while 2 <= c < clusters + 2 and c not in seen:
            seen.add(c)
            claim(c, '<root>')
            nxt = fat_at(c)
            if nxt >= 0xFFFFFFF8:
                break
            c = nxt

    def walk(dir_data, path):
        at = 0
        pending = None
        stream = None
        raw_set = bytearray()
        names = []
        while at + 32 <= len(dir_data):
            e = dir_data[at:at + 32]
            at += 32
            kind = e[0]
            if kind == 0x00:
                if pending is not None:
                    problem('%s: truncated entry set before end-of-directory' % path)
                return
            if kind & 0x80 == 0:
                # Deleted / unused entry
                if pending is not None:
                    problem('%s: deleted entry %02x inside an active entry set' % (path, kind))
                    pending = None
                    stream = None
                continue
            if kind == 0x81:
                if path != '':
                    problem('%s: allocation bitmap entry outside root' % path)
                continue
            if kind == 0x82:
                first, length = struct.unpack_from('<IQ', e, 20)
                table = content(first, length, False, '<upcase>')
                if len(table) != length:
                    problem('the up-case table cannot be read')
                continue
            if kind == 0x83:
                llen = e[1]
                if llen > 11:
                    problem('volume label length %d exceeds 11' % llen)
                    llen = 11
                lbl = e[2:2 + 2 * llen].decode('utf-16-le', 'replace')
                print('V ' + safe(lbl))
                continue
            if kind in (0xA0, 0xA1, 0xA2):
                continue
            if kind == 0x85:
                if pending is not None:
                    problem('%s: a file entry that never ended' % path)
                pending = e
                stream = None
                raw_set = bytearray(e)
                names = []
                continue
            if pending is None:
                problem('%s: secondary entry %02x with no file entry before it' % (path, kind))
                continue
            if kind == 0xC0:
                if stream is not None:
                    problem('%s: duplicate stream extension entry' % path)
                stream = e
                raw_set += e
                continue
            if kind == 0xC1:
                if stream is None:
                    problem('%s: a name entry with no stream entry' % path)
                    pending = None
                    continue
                if e[1] != 0:
                    problem('%s: FileName GeneralSecondaryFlags is %02x (spec requires 0)' % (path, e[1]))
                raw_set += e
                names.append(e[2:32].decode('utf-16-le', 'replace'))
                nlen = stream[3]
                want_names = (nlen + 14) // 15
                if len(names) < want_names:
                    continue
                name = ''.join(names)[:nlen]
                full = path + name
                want_sec = 1 + want_names
                if pending[1] != want_sec:
                    problem('%s: SecondaryCount is %d, expected %d' % (full, pending[1], want_sec))
                got_chk, = struct.unpack_from('<H', pending, 2)
                calc_chk = set_checksum(raw_set)
                if got_chk != calc_chk:
                    problem('%s: SetChecksum mismatch (got %04x, calc %04x)' % (full, got_chk, calc_chk))
                attrs, = struct.unpack_from('<H', pending, 4)
                cflags = stream[1]
                vdl, = struct.unpack_from('<Q', stream, 8)
                first, = struct.unpack_from('<I', stream, 20)
                dlen, = struct.unpack_from('<Q', stream, 24)
                if nlen == 0:
                    problem('%s: a file with no name' % path)
                if dlen > 0 and first == 0:
                    problem('%s: data (%d bytes) but no first cluster' % (full, dlen))
                if dlen == 0 and first != 0:
                    problem('%s: zero length but first cluster %d' % (full, first))
                if vdl > dlen:
                    problem('%s: ValidDataLength %d exceeds DataLength %d' % (full, vdl, dlen))
                if vdl != dlen:
                    problem('%s: %d bytes valid of %d' % (full, vdl, dlen))
                contiguous = bool(cflags & 2)
                if attrs & 0x10:
                    print('D ' + safe(full))
                    body = content(first, dlen, contiguous, full + '/')
                    if len(body) != dlen:
                        problem('%s: directory %d bytes said, %d read' % (full, dlen, len(body)))
                    walk(body, full + '/')
                else:
                    body = content(first, dlen, contiguous, full)
                    if len(body) != dlen:
                        problem('%s: %d bytes said, %d could be read' % (full, dlen, len(body)))
                    print('F %s %d %s' % (hashlib.sha256(body).hexdigest(), len(body), safe(full)))
                pending = None
                stream = None
                continue
            problem('%s: unexpected entry type %02x' % (path, kind))
        if pending is not None:
            problem('%s: a file entry at the end with no name' % path)

    walk(root_raw, '')
    if overflow[0]:
        print('! (more than %d problems: the rest are not printed)' % MAX_PROBLEMS)
        sys.exit(2)
    sys.exit(1 if problems[0] else 0)


if __name__ == '__main__':
    main()
