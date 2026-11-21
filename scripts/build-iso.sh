#!/bin/bash
# build-iso.sh — Build a bootable Fides OS ISO without requiring make
#
# This script builds the kernel binary and creates a bootable ISO.
# It requires:
#   - The self-hosted Fides compiler fid (../p-lang/release/fid)
#   - grub-mkrescue + xorriso (for ISO creation)
#
# Usage:
#   ./build-iso.sh              # Build kernel + ISO
#   ./build-iso.sh --kernel-only # Build just the kernel binary

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
# The self-hosted compiler fid: $FIDES, else ../p-lang/release/fid, else
# fid on PATH
if [ -z "${FIDES:-}" ]; then
    for f in "$ROOT_DIR/../p-lang/release/fid" "$ROOT_DIR/../p-lang/release/fid.exe"; do
        if [ -x "$f" ]; then FIDES="$f"; break; fi
    done
    [ -z "${FIDES:-}" ] && FIDES="$(command -v fid || true)"
fi
# Kernel load address (the kernel's tables use 0x150000-0x8FFFFF)
LOAD="${LOAD:-0x1000000}"
BUILD_DIR="$ROOT_DIR/build"
ISO_DIR="$ROOT_DIR/iso"
KERNEL="$BUILD_DIR/kernel.bin"
ISO="$BUILD_DIR/fides-os.iso"
KERNEL_SRC="$ROOT_DIR/kernel/minimal.fd"

# Check prerequisites
if [ ! -f "$FIDES" ]; then
    echo "Error: Fides compiler not found at $FIDES"
    echo "Set FIDES env var to point to the compiler."
    exit 1
fi

if ! command -v grub-mkrescue &>/dev/null; then
    echo "Error: grub-mkrescue not found. Install: sudo apt install grub-common xorriso"
    exit 1
fi

mkdir -p "$BUILD_DIR"

# 1. Build kernel
echo "[build] Compiling kernel..."
"$FIDES" emit "$KERNEL_SRC" --boot --load "$LOAD" -o "$KERNEL"
echo "[build] Kernel: $KERNEL ($(wc -c < "$KERNEL") bytes)"

if [ "${1:-}" = "--kernel-only" ]; then
    echo "[build] Kernel-only mode. Done."
    exit 0
fi

# 2. Build ISO
echo "[iso] Building ISO..."
rm -rf "$ISO_DIR"
mkdir -p "$ISO_DIR/boot/grub"
cp "$KERNEL" "$ISO_DIR/boot/kernel.bin"

cat > "$ISO_DIR/boot/grub/grub.cfg" << 'GRUBCFG'
set timeout=0
set default=0

menuentry "Fides OS" {
    multiboot2 /boot/kernel.bin
    boot
}
GRUBCFG

grub-mkrescue -o "$ISO" "$ISO_DIR" 2>/dev/null
echo "[iso] ISO: $ISO ($(wc -c < "$ISO") bytes)"

# 3. Print run instructions
echo ""
echo "To boot in QEMU:"
echo "  qemu-system-x86_64 -cdrom $ISO -m 256 -serial stdio -no-reboot"
echo ""
echo "Expected output on serial:"
echo "  Hello from Fides OS!"
