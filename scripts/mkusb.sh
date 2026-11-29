#!/bin/bash
# mkusb.sh — a USB stick image of Fides OS that boots through UEFI:
# build/fides-os-usb.img. Written to a stick as it is (balenaEtcher, Rufus
# in DD mode, dd), it starts on a UEFI PC with Secure Boot off.
#
#   bash scripts/mkusb.sh                 # builds the kernel first
#   KERNEL=... OUT=... bash scripts/mkusb.sh
#
# Needs the self-hosted compiler fid (to build the kernel), the x86-64 gcc on
# the PATH (the loader), and Python. No downloads.
set -e
cd "$(dirname "$0")/.." || exit 2

OUT="${OUT:-build}"
KERNEL="${KERNEL:-}"
if [ -z "$KERNEL" ]; then
  FID="${FID:-}"
  if [ -z "$FID" ]; then
    for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
      if [ -x "$f" ]; then FID="$f"; break; fi
    done
  fi
  [ -n "$FID" ] || { echo "error: no fid (set FID)"; exit 2; }
  mkdir -p "$OUT"
  KERNEL="$OUT/kernel.bin"
  "$FID" emit kernel/shell.fd --boot --load 0x1000000 -o "$KERNEL" > "$OUT/shell.build.log" 2>&1 \
    || { grep -v '^\[' "$OUT/shell.build.log" | head -20; exit 1; }
  echo "[usb] kernel.bin: $(wc -c < "$KERNEL") bytes"
fi
mkdir -p "$OUT"
OUT="$OUT" bash scripts/build-efi.sh

PY="$(command -v python3 || command -v python)"
"$PY" scripts/mkusb.py "$OUT/fides-os-usb.img" "$OUT/BOOTX64.EFI" "$KERNEL" "$@"
