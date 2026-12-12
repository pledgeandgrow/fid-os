#!/usr/bin/env python3
# mkfull.py — a FAT32 volume almost full, for scripts/qemu-regress.sh (the
# case fatfull): 40 MB, clusters of one sector, holding A.BIN (1 MB), S.BIN
# (200 clusters) and FILL.BIN, which takes every cluster but the 2248 last
# ones. Next to the image, <image>.sha: the SHA-256 of A.BIN and of S.BIN,
# a line each.
#
# Usage: mkfull.py <image>
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

TOTAL = 81920            # sectors: 40 MB, past the 65525 clusters FAT32 asks for
ROOM = 2248              # clusters left free: the 2048 of A.BIN and the 200 of S.BIN


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    image = sys.argv[1]
    volume = Fat32Volume(TOTAL, sectors_per_cluster=1)
    a = bytes((i * 7 + 3) & 0xFF for i in range(2048 * 512))
    s = bytes((i * 11 + 1) & 0xFF for i in range(200 * 512))
    # the root directory's cluster is taken
    fill = volume.clusters - 2 - 2048 - 200 - ROOM
    past = volume.spf * 128 - 2 - volume.clusters
    if fill < 0 or past <= 0:
        raise SystemExit('mkfull.py: the volume is not as the case needs it (%d to fill, %d entries past it)' % (fill, past))
    volume.add_file(volume.root, 'A.BIN', a)
    volume.add_file(volume.root, 'S.BIN', s)
    volume.add_file(volume.root, 'FILL.BIN', bytes(fill * 512))
    with open(image, 'wb') as f:
        f.write(volume.finish())
    with open(image + '.sha', 'w') as f:
        f.write(hashlib.sha256(a).hexdigest() + '\n' + hashlib.sha256(s).hexdigest() + '\n')
    print('%s: %d MB, FAT32, %d clusters, %d free at its end; the FAT has %d entries past the last cluster of the volume' % (
        image, TOTAL * 512 // (1 << 20), volume.clusters, ROOM, past))


main()
