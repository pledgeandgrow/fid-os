#!/bin/bash
# qemu-boot-test.sh — build the kernels with fid and boot them under QEMU.
#
# `fid emit <kernel> --boot` writes a Multiboot kernel (Multiboot 1 and 2
# headers, the switch to long mode, page tables, GDT, IDT: the compiler's
# boot code), which `qemu-system-x86_64 -kernel` boots directly, no GRUB.
# Each kernel's COM1 output must contain its line within TIMEOUT seconds.
#
# Usage:   FID=../p-lang/release/fid bash scripts/qemu-boot-test.sh [minimal|shell]...
# Environment: FID (default ../p-lang/release/fid, then fid on PATH),
#   QEMU (qemu-system-x86_64), TIMEOUT (seconds, default 60), BUILD=0 to
#   boot build/<name>.bin as it is, RUN=0 to build only.
set -u
cd "$(dirname "$0")/.." || exit 2

FID="${FID:-}"
if [ -z "$FID" ]; then
  for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
    if [ -x "$f" ]; then FID="$f"; break; fi
  done
  [ -z "$FID" ] && FID="$(command -v fid || true)"
fi
QEMU="${QEMU:-qemu-system-x86_64}"
TIMEOUT="${TIMEOUT:-60}"
BUILD="${BUILD:-1}"
RUN="${RUN:-1}"
# The kernel image goes at 16 MB: fides-os keeps its tables at 0x150000-
# 0x36FFFF and 0x810000-0x8FFFFF (docs/architecture.md, "Memory Layout")
LOAD="${LOAD:-0x1000000}"
mkdir -p build

KERNELS=("$@")
[ ${#KERNELS[@]} = 0 ] && KERNELS=(minimal shell)

expect_of() {
  case "$1" in
    minimal) echo "Hello from Fides OS!" ;;
    shell)   echo "Fides OS v0.1" ;;
    *)       echo "" ;;
  esac
}

fail=0
for k in "${KERNELS[@]}"; do
  bin="build/$k.bin"
  if [ "$BUILD" = 1 ]; then
    if [ -z "$FID" ]; then echo "error: no fid (set FID)"; exit 2; fi
    echo "[build] $FID emit kernel/$k.fd --boot --load $LOAD -o $bin"
    if ! "$FID" emit "kernel/$k.fd" --boot --load "$LOAD" -o "$bin" > "build/$k.build.log" 2>&1; then
      echo "FAIL $k: build"; grep -v '^\[' "build/$k.build.log" | head -20 | sed 's/^/    /'
      fail=$((fail + 1)); continue
    fi
    grep '^Emitted' "build/$k.build.log"
  fi
  [ "$RUN" = 1 ] || continue
  want="$(expect_of "$k")"
  rm -f "build/$k.serial.log"
  # -kernel: QEMU's Multiboot 1 loader; the kernel never ends, so QEMU is
  # stopped once the line is there (or at the timeout)
  "$QEMU" -kernel "$bin" -m 256 -display none -no-reboot -monitor none \
      -serial "file:build/$k.serial.log" \
      -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
      < /dev/null > "build/$k.qemu.log" 2>&1 &
  qpid=$!
  ok=0
  for _ in $(seq 1 $((TIMEOUT * 2))); do
    if [ -f "build/$k.serial.log" ] && grep -qa "$want" "build/$k.serial.log"; then ok=1; break; fi
    kill -0 $qpid 2>/dev/null || break
    sleep 0.5
  done
  kill $qpid 2>/dev/null; wait $qpid 2>/dev/null
  echo "--- $k: COM1 ---"
  head -c 4000 "build/$k.serial.log" 2>/dev/null | tr -d '\r'
  echo
  echo "---"
  if [ $ok = 1 ]; then
    echo "ok   $k: printed \"$want\""
  else
    echo "FAIL $k: no \"$want\" on COM1 within ${TIMEOUT}s"
    sed 's/^/    qemu: /' "build/$k.qemu.log" | head -5
    fail=$((fail + 1))
  fi
done
[ $fail = 0 ]
