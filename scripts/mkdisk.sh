#!/bin/bash
# mkdisk.sh — a test disk for QEMU with user programs on it, as files: an ELF
# executable and a flat binary, and a README. For the FAT32 commands (`ls`,
# `cat README.TXT`, `touch`, `rm`), `elf PROG.ELF` and `run HELLO.BIN`:
#
#   bash scripts/mkdisk.sh                 # build/disk.img
#   OUT=/tmp/disk.img bash scripts/mkdisk.sh
#   ARGS="-drive file=build/disk.img,format=raw,if=ide" bash scripts/qemu-try.sh "ls"
#
# Needs NASM (as scripts/build-user.sh finds it) and Python.
set -e
cd "$(dirname "$0")/.." || exit 2

OUT="${OUT:-build/disk.img}"
NASM="${NASM:-}"
if [ -z "$NASM" ]; then
  NASM="$(command -v nasm || true)"
  if [ -z "$NASM" ] && command -v gcc > /dev/null 2>&1; then
    [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && NASM="$(dirname "$(command -v gcc)")/nasm.exe"
  fi
fi
[ -n "$NASM" ] || { echo "error: no NASM (set NASM=<path>)"; exit 1; }
PY="$(command -v python3 || command -v python)"

mkdir -p "$(dirname "$OUT")" build/user
"$NASM" -f bin -o build/user/elfhello.bin user/elfhello.asm
"$NASM" -f bin -o build/user/hello.bin user/hello.asm
"$NASM" -f bin -o build/user/elfhigh.bin user/elfhigh.asm
"$PY" scripts/mkdisk.py "$OUT" \
  build/user/elfhello.bin=PROG.ELF build/user/elfhigh.bin=HIGH.ELF build/user/hello.bin=HELLO.BIN
