#!/usr/bin/env python3
# fatcut.py - what a power cut in the middle of a write left on a FAT32
# volume (scripts/qemu-regress.sh: the cases cutwrite and cutboot).
#
# Usage: fatcut.py <image> <kept file> <its sha256> <file the cut found> [incomplete]
#
# The volume is read as kernel/vfs.fd reads it (no partition table; the
# root directory is a cluster chain), and each finding is a line, "ok" or
# "not ok" to begin with:
#   - the file that was not being written (`kept file`) is byte for byte
#     what it was: its SHA-256 is the one given
#   - the file the cut found is not there, or shorter than it was to be
#     (with `incomplete`: it must be one of the two; without: it may be whole
#     as well)
#   - no cluster lies in two files' chains, every chain ends as one must
#     (and does not go round), and no file says it is longer than its chain
#     holds
# Exit status: 0 when every line says ok.
import hashlib
import struct
import sys

EOC = 0x0FFFFFF8


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    image, kept, want, cut = sys.argv[1:5]
    incomplete = len(sys.argv) > 5 and sys.argv[5] == 'incomplete'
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
    max_cluster = (total * bps - data) // cluster_bytes + 1
    bad = 0

    def say(ok, text):
        nonlocal bad
        if not ok:
            bad += 1
        print(('ok ' if ok else 'not ok ') + text)

    def next_of(c):
        return struct.unpack_from('<I', disk, fat + c * 4)[0] & 0x0FFFFFFF

    def chain(first):
        # (the clusters, or None when the chain is not one: it leaves the
        # volume's clusters, goes round, or ends in a free place)
        out = []
        c = first
        while True:
            if not 2 <= c <= max_cluster or c in out:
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
        while 2 <= cluster <= max_cluster and cluster not in seen:
            seen.add(cluster)
            base = data + (cluster - 2) * cluster_bytes
            for at in range(base, base + cluster_bytes, 32):
                if disk[at] == 0:
                    return out
                if disk[at] == 0xE5 or disk[at + 11] == 0x0F:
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
        if folder:
            continue
        # as the shell shows it: the name, a dot, the extension
        shown = (name[:8].rstrip() + '.' + name[8:].rstrip()).rstrip('.')
        cl = chain(first) if first >= 2 else []
        files[shown.upper()] = (first, size, cl)
        for c in cl or []:
            if c in owner:
                say(False, 'cluster %d is in the chains of %s and of %s' % (c, owner[c], shown))
            owner[c] = shown
    for shown, (first, size, cl) in sorted(files.items()):
        if cl is None:
            say(False, 'the chain of %s does not end as one must, or goes round' % shown)
        elif size > len(cl) * cluster_bytes:
            say(False, '%s says it is %d bytes long; its chain holds %d' % (shown, size, len(cl) * cluster_bytes))
    if kept.upper() not in files:
        say(False, '%s is not in the root directory any more' % kept)
    else:
        first, size, cl = files[kept.upper()]
        body = b''.join(disk[data + (c - 2) * cluster_bytes:data + (c - 1) * cluster_bytes] for c in cl) if cl else b''
        got = hashlib.sha256(body[:size]).hexdigest()
        if got == want.lower():
            say(True, '%s is as it was (%d bytes, its SHA-256 is the one given)' % (kept, size))
        else:
            say(False, '%s is not as it was: %d bytes, SHA-256 %s' % (kept, size, got))
    whole = files[kept.upper()][1] if kept.upper() in files else None
    # clusters the file allocation table says are taken, and no file holds
    # (the root directory's own chain is not a file's)
    held = set(owner)
    held.update(chain(root_cluster) or [])
    lost = [c for c in range(2, max_cluster + 1) if next_of(c) != 0 and c not in held]
    cutu = cut.upper()
    partly = cutu in files and whole is not None and files[cutu][1] < whole
    if cutu not in files:
        text = '%s is not there' % cut
    else:
        first, size, cl = files[cutu]
        text = '%s is %d bytes long in a chain of %d clusters' % (cut, size, len(cl) if cl else 0)
    if lost:
        text += '; %d clusters are taken in the file allocation table and belong to no file' % len(lost)
    if not incomplete:
        print('ok ' + text)
    else:
        # the cut must have found the write under way: the file shorter than it
        # was to be, or clusters given to it that no file names any more
        if partly or lost:
            how = 'the cut found it being written'
        elif cutu in files and whole is not None and files[cutu][1] >= whole:
            how = 'the copy had ended before the cut: the cut came too late'
        else:
            how = 'nothing was written yet: the cut came too early'
        say(partly or bool(lost), text + ' (' + how + ')')
    sys.exit(1 if bad else 0)


main()
