#!/bin/bash
# Boot check via WSL qemu (run: wsl -d kali-linux bash scripts/boot-check.sh)
ROOT="${1:-/mnt/c/Users/pledg/png/fid/fides-os}"
cd "$ROOT" || exit 2
for k in minimal kernel; do
  want="Hello from Fides OS!"
  if [ "$k" = kernel ]; then want="Fides OS v0.1"; fi
  rm -f "/tmp/$k.serial.log"
  qemu-system-x86_64 -kernel "build/$k.bin" -m 256 -display none -no-reboot -monitor none \
    -serial "file:/tmp/$k.serial.log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
    < /dev/null > "/tmp/$k.qemu.log" 2>&1 &
  qpid=$!
  ok=0
  for i in $(seq 1 120); do
    if grep -qa "$want" "/tmp/$k.serial.log" 2>/dev/null; then ok=1; break; fi
    kill -0 "$qpid" 2>/dev/null || break
    sleep 0.5
  done
  kill "$qpid" 2>/dev/null
  wait "$qpid" 2>/dev/null
  echo "=== $k (want: $want) ok=$ok ==="
  tr -d '\r' < "/tmp/$k.serial.log" 2>/dev/null | head -40
  echo "--- qemu log ---"
  head -5 "/tmp/$k.qemu.log"
  echo
done
