#!/bin/bash
# build-user.sh — assemble the user programs (user/*.asm) and write their
# bytes into kernel/user_programs.fd, a Fid source file the kernel builds in.
#
# Needs NASM (NASM=<path>, or nasm on the PATH, or nasm.exe next to gcc) and
# Python. Run it after changing a program; the kernel build needs neither.
set -e
cd "$(dirname "$0")/.." || exit 2

NASM="${NASM:-}"
if [ -z "$NASM" ]; then
  NASM="$(command -v nasm || true)"
  if [ -z "$NASM" ] && command -v gcc > /dev/null 2>&1; then
    [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && NASM="$(dirname "$(command -v gcc)")/nasm.exe"
  fi
fi
[ -n "$NASM" ] || { echo "error: no NASM (set NASM=<path>)"; exit 1; }

mkdir -p build/user
for src in user/*.asm; do
  name=$(basename "$src" .asm)
  "$NASM" -f bin -o "build/user/$name.bin" "$src"
  echo "[user] $name: $(wc -c < "build/user/$name.bin") bytes"
done
PY="$(command -v python3 || command -v python)"
"$PY" scripts/gen-user-programs.py build/user kernel/user_programs.fd
