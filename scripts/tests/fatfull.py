#!/usr/bin/env python3
# fatfull.py - what the case fatfull left on its FAT32 volume
# (scripts/qemu-regress.sh, the volume made by scripts/mkfull.py). The volume
# was filled to its last cluster, a copy that did not fit was refused, a
# small file written into the room the refused one left, the first copy
# removed and another written in its place.
#
# Usage: fatfull.py <image> <file with the SHA-256 of A.BIN and of S.BIN>
#
# The volume is read as kernel/vfs.fd reads it (no partition table; the root
# directory is a cluster chain), and each finding is a line, "ok" or "not
# ok" to begin with:
#   - A.BIN, S.BIN and FILL.BIN are as they were made
#   - H.BIN is S.BIN and AGAIN.BIN is A.BIN, byte for byte; LAST.BIN and
#     OVER.BIN are not there, and no other file is
#   - no cluster lies in two files' chains, every chain ends as one must
#     (and does not go round), and no file says it is longer than its chain
#     holds
#   - no cluster is taken in the file allocation table that no file holds
#     (what the refused copy took was all given back), and the FAT's entries
#     past the last cluster of the volume are free
# Exit status: 0 when every line says ok.
import hashlib
import struct
import sys

EOC = 0x0FFFFFF8


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    image, shas = sys.argv[1], sys.argv[2]
    want = open(shas).read().split()
    disk = open(image, 'rb').read()
    bps = struct.unpack_from('<H', disk, 11)[0]
    spc = disk[13]
    reserved = struct.unpack_from('<H', disk, 14)[0]
    nfats = disk[16]
    fatsz = struct.unpack_from('<I', disk, 36)[0]
    root_cluster = struct.unpack_from('<I', disk, 44)[0]
    total = struct.unpack_from('<I', disk, 32)[0]
    fat = reserved * bps
    data = (reserved + nfats * fatsz) * bps
    cluster_bytes = bps * spc
    # the volume's last cluster: what lies past it in the FAT has no room
    last = (total * bps - data) // cluster_bytes + 1
    bad = 0

    def say(ok, text):
        nonlocal bad
        if not ok:
            bad += 1
        print(('ok ' if ok else 'not ok ') + text)

    def next_of(c):
        return struct.unpack_from('<I', disk, fat + c * 4)[0] & 0x0FFFFFFF

    def chain(first):
        # the clusters, or None when the chain is not one: it leaves the
        # volume's clusters, goes round, or ends in a free place
        out = []
        c = first
        while True:
            if not 2 <= c <= last or c in out:
                return None
            out.append(c)
            n = next_of(c)
            if n >= EOC:
                return out
            if n < 2:
                return None
            c = n

    def entries(cluster):
        # (the short name, the first cluster, the size, is a folder) of every
        # live entry of a folder, long names passed over
        out = []
        seen = set()
        while 2 <= cluster <= last and cluster not in seen:
            seen.add(cluster)
            base = data + (cluster - 2) * cluster_bytes
            for at in range(base, base + cluster_bytes, 32):
                if disk[at] == 0:
                    return out
                # a long name's part, or the volume's label
                if disk[at] == 0xE5 or disk[at + 11] & 0x08:
                    continue
                name = disk[at:at + 11].decode('ascii', 'replace')
                first = struct.unpack_from('<H', disk, at + 26)[0] | (struct.unpack_from('<H', disk, at + 20)[0] << 16)
                size = struct.unpack_from('<I', disk, at + 28)[0]
                out.append((name, first, size, disk[at + 11] & 0x10 != 0))
            cluster = next_of(cluster)
        return out

    files = {}
    owner = {}
    for name, first, size, folder in entries(root_cluster):
        # as the shell shows it: the name, a dot, the extension
        shown = (name[:8].rstrip() + '.' + name[8:].rstrip()).rstrip('.').upper()
        if folder or shown.startswith('.'):
            continue
        cl = chain(first) if first >= 2 else []
        files[shown] = (first, size, cl)
        for c in cl or []:
            if c in owner:
                say(False, 'cluster %d is in the chains of %s and of %s' % (c, owner[c], shown))
            owner[c] = shown
    for shown, (first, size, cl) in sorted(files.items()):
        if cl is None:
            say(False, 'the chain of %s does not end as one must, or goes round' % shown)
        elif size > len(cl) * cluster_bytes:
            say(False, '%s says it is %d bytes long; its chain holds %d' % (shown, size, len(cl) * cluster_bytes))
    if files and all(v[2] is None or v[1] <= len(v[2]) * cluster_bytes for v in files.values()):
        def body(shown):
            first, size, cl = files[shown]
            got = b''.join(disk[data + (c - 2) * cluster_bytes:data + (c - 1) * cluster_bytes] for c in cl) if cl else b''
            return got[:size]
        for shown, whole in (('H.BIN', 'S.BIN'), ('AGAIN.BIN', 'A.BIN')):
            if shown not in files:
                say(False, '%s is not there' % shown)
            elif whole in files:
                if files[shown][1] == files[whole][1] and body(shown) == body(whole):
                    say(True, '%s is %s, byte for byte (%d bytes)' % (shown, whole, files[shown][1]))
                else:
                    say(False, '%s is not %s (%d bytes against %d)' % (shown, whole, files[shown][1], files[whole][1]))
        for shown, k in (('A.BIN', 0), ('S.BIN', 1)):
            if shown in files:
                got = hashlib.sha256(body(shown)).hexdigest()
                say(got == want[k], '%s is as it was made (%d bytes)' % (shown, files[shown][1]))
        if 'FILL.BIN' in files:
            fill = body('FILL.BIN')
            say(files['FILL.BIN'][1] % cluster_bytes == 0 and not any(fill), 'FILL.BIN is as it was made (%d bytes, all zero)' % len(fill))
    for gone in ('LAST.BIN', 'OVER.BIN'):
        say(gone not in files, '%s is not there' % gone)
    keep = ('A.BIN', 'S.BIN', 'FILL.BIN', 'H.BIN', 'AGAIN.BIN')
    others = sorted(shown for shown in files if shown not in keep)
    say(not others and all(k in files for k in keep), 'the root directory holds %s' % ', '.join(sorted(files)))
    # clusters the file allocation table says are taken, and no file holds
    # (the root directory's own chain is not a file's)
    held = set(owner)
    held.update(chain(root_cluster) or [])
    lost = [c for c in range(2, last + 1) if next_of(c) != 0 and c not in held]
    say(not lost, 'no cluster is taken in the file allocation table that no file holds' if not lost else
        '%d clusters are taken in the file allocation table and belong to no file' % len(lost))
    # the copies of the FAT: their entries past the last cluster of the volume
    for copy in range(nfats):
        base = fat + copy * fatsz * bps
        taken = [c for c in range(last + 1, fatsz * 128) if struct.unpack_from('<I', disk, base + c * 4)[0] != 0]
        say(not taken, 'copy %d of the FAT: its entries past the last cluster of the volume are free' % copy if not taken else
            'copy %d of the FAT: %d entries past the last cluster of the volume are taken' % (copy, len(taken)))
    sys.exit(1 if bad else 0)


main()
