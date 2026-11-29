#!/usr/bin/env python3
# mkdisk.py — a test disk for QEMU: a FAT32 volume with no partition table,
# as kernel/vfs.fd wants it, holding the files given on the command line.
#
# Usage: mkdisk.py <image> [<source>=<NAME.EXT> ...]
#   Each source becomes a file of the root directory under that 8.3 name.
#   A README.TXT is made when none is given.
# With it in QEMU (scripts/mkdisk.sh assembles the programs first):
#   ARGS="-drive file=build/disk.img,format=raw,if=ide" bash scripts/qemu-try.sh "ls"
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

TOTAL = 131072          # sectors: 64 MB, past the 65525 clusters FAT32 asks for


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    image = sys.argv[1]
    # Clusters of one sector: 64 MB is then past the 65525 clusters a FAT32
    # needs. The root directory is its first cluster: 16 entries.
    volume = Fat32Volume(TOTAL, sectors_per_cluster=1)
    files = []
    for arg in sys.argv[2:]:
        source, _, name = arg.partition('=')
        files.append((open(source, 'rb').read(), name))
    if not any(name.upper() == 'README.TXT' for _, name in files):
        # The first line is what user/files.asm reads back (48 bytes)
        files.append((b"Fides OS test disk (FAT32, no partition table)\n"
                      b"\n"
                      b"Made by scripts/mkdisk.py: no partition table, one FAT.\n"
                      b"The kernel reads and writes its root directory.\n",
                      'README.TXT'))
    for content, name in files:
        volume.add_file(volume.root, name, content)
    with open(image, 'wb') as f:
        f.write(volume.finish())
    print('%s: %d MB, FAT32, %d clusters; %s' % (
        image, TOTAL * 512 // (1 << 20), volume.clusters,
        ', '.join('%s (%d bytes)' % (n, len(c)) for c, n in files)))


if __name__ == '__main__':
    main()
