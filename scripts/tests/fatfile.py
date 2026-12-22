#!/usr/bin/env python3
# fatfile.py - a file of a FAT32 volume as the kernel left it, read as
# kernel/vfs.fd reads it (no partition table; the root directory is a
# cluster chain), for a case of scripts/qemu-regress.sh whose disk was
# given back by QEMU (WRITEBACK=1: `_keep`).
#
# Usage: fatfile.py <image> <name>
# Prints "<name>: <bytes> bytes, sha256 <hex>" and ends with 0 when the
# file is there whole (its chain holds its size, and lies in no other
# file's chain); says why not and ends with 1 otherwise.
import hashlib
import struct
import sys

EOC = 0x0FFFFFFF


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    image, want = sys.argv[1], sys.argv[2].upper()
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

    def next_of(c):
        return struct.unpack_from('<I', disk, fat + c * 4)[0] & 0x0FFFFFFF

    def chain(first):
        out = []
        c = first
        while 2 <= c <= max_cluster and c not in out:
            out.append(c)
            n = next_of(c)
            if n >= EOC:
                return out
            if n < 2:
                break
            c = n
        return None

    def entries(cluster):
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
        shown = (name[:8].rstrip() + '.' + name[8:].rstrip()).rstrip('.').upper()
        files[shown] = (first, size, chain(first) if first >= 2 else [])
        for c in files[shown][2] or []:
            owner.setdefault(c, shown)
    if want not in files:
        print('%s is not in the root directory' % want)
        return 1
    first, size, cl = files[want]
    if cl is None:
        print('the chain of %s does not end as one must' % want)
        return 1
    shared = sorted(set(c for c in cl if owner.get(c) != want))
    if shared:
        print('clusters of %s lie in other files\' chains: %s' % (want, shared[:8]))
        return 1
    if size > len(cl) * cluster_bytes:
        print('%s says it is %d bytes long; its chain holds %d' % (want, size, len(cl) * cluster_bytes))
        return 1
    body = b''.join(disk[data + (c - 2) * cluster_bytes:data + (c - 1) * cluster_bytes] for c in cl)
    body = body[:size]
    print('%s: %d bytes, sha256 %s' % (want, size, hashlib.sha256(body).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
