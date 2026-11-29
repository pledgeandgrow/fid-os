#!/bin/sh
# mkext4.sh — a test disk with an ext4 volume on it, as mkfs.ext4 makes it
# with its defaults (a journal, extents, 64-bit feature, a hash index on
# large directories), holding files that exercise the kernel's reader.
# Usage (inside WSL): mkext4.sh <image> [size in MB] [a feature for -O]
#   (a feature the kernel's reader must refuse, such as inline_data)
set -e
img=$1
size=${2:-64}
feat=${3:-}
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
d=$root/vol
mkdir -p "$d/docs/deep" "$d/many"
printf 'Fides OS test disk (ext4, read-only)\n' > "$d/README.TXT"
printf 'one\n' > "$d/one.txt"
# A file of many blocks, each line saying which block it is in
python3 - "$d/big.txt" <<'EOF'
import sys
with open(sys.argv[1], 'w') as f:
    for i in range(4000):
        f.write('line %05d of the big file\n' % i)
EOF
# A file of three blocks: more than one, few enough to read out loud
python3 - "$d/mid.txt" <<'EOF'
import sys
with open(sys.argv[1], 'w') as f:
    for i in range(300):
        f.write('line %05d of the middle file\n' % i)
EOF
# A long name, upper-case letters, and a dot in the middle
printf 'long\n' > "$d/a-long-name-with-many-words.TXT"
printf 'deep\n' > "$d/docs/deep/nested.txt"
printf 'docs\n' > "$d/docs/intro.txt"
# Many entries: more than one block of a directory holds, so that the
# volume indexes it by hash
i=0
while [ $i -lt 600 ]; do
    printf '%s\n' "$i" > "$d/many/file$i.txt"
    i=$((i + 1))
done
# A file with a hole in the middle (bytes that were never written)
python3 - "$d/hole.bin" <<'EOF'
import sys
f = open(sys.argv[1], 'wb')
f.write(b'A' * 4096)          # block 0
f.seek(12288)                 # blocks 1 and 2 are a hole
f.write(b'Z' * 100)           # block 3
f.close()
EOF
rm -f "$img"
truncate -s "$size"M "$img"
mkfs.ext4 -q -F -L FIDES-EXT4 ${feat:+-O "$feat"} -d "$d" "$img"
echo "ext4 image: $img ($size MB)"
dumpe2fs -h "$img" 2>/dev/null | grep -E "Block size|Inode size|Filesystem features|Filesystem state" | sed 's/^/  /'
