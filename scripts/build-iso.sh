#!/bin/bash
# build-iso.sh — build the kernel and a bootable ISO, without make
#
# Needs the self-hosted Fides compiler (fid) and, for the ISO,
# grub-mkrescue + xorriso (Debian/Ubuntu: apt install grub-common xorriso).
#
# Usage:
#   bash scripts/build-iso.sh                 # kernel + ISO
#   bash scripts/build-iso.sh --kernel-only   # kernel only (no grub needed)
# Environment: FIDES (compiler; default ../p-lang/release/fid, then fid on
#   PATH), LOAD (kernel load address, default 0x1000000)
set -e

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# The self-hosted compiler fid: $FIDES, else ../p-lang/release/fid, else
# fid on PATH
if [ -z "${FIDES:-}" ]; then
    for f in "$ROOT_DIR/../p-lang/release/fid" "$ROOT_DIR/../p-lang/release/fid.exe"; do
        if [ -x "$f" ]; then FIDES="$f"; break; fi
    done
    [ -z "${FIDES:-}" ] && FIDES="$(command -v fid || true)"
fi
LOAD="${LOAD:-0x1000000}"
BUILD_DIR="$ROOT_DIR/build"
# The ISO tree is staged under build/ (git-ignored); the tracked iso/ only
# holds the grub.cfg template
ISO_TREE="$BUILD_DIR/iso"
GRUB_CFG="$ROOT_DIR/iso/boot/grub/grub.cfg"
KERNEL="$BUILD_DIR/kernel.bin"
ISO="$BUILD_DIR/fides-os.iso"

if [ -z "${FIDES:-}" ] || [ ! -f "$FIDES" ]; then
    echo "Error: no Fides compiler. Set FIDES=/path/to/fid" >&2
    exit 1
fi

mkdir -p "$BUILD_DIR"

# 1. Build the kernel (kernel/shell.fd is the entry point)
echo "[build] Compiling kernel/shell.fd..."
"$FIDES" emit "$ROOT_DIR/kernel/shell.fd" --boot --load "$LOAD" -o "$KERNEL"
# The image fits where it goes, between its load address and the screen's
# back buffer (scripts/kernel-size.sh)
bash "$ROOT_DIR/scripts/kernel-size.sh" "$KERNEL"
echo "[build] Kernel: $KERNEL ($(wc -c < "$KERNEL") bytes)"

if [ "${1:-}" = "--kernel-only" ]; then
    echo "[build] Kernel only. Boot it with:"
    echo "  qemu-system-x86_64 -kernel $KERNEL -m 256 -serial stdio -no-reboot"
    exit 0
fi

# 2. Build the ISO
command -v grub-mkrescue > /dev/null || {
    echo "Error: grub-mkrescue not found. Install grub-common + xorriso," >&2
    echo "       or pass --kernel-only" >&2
    exit 1
}
echo "[iso] Building ISO..."
rm -rf "$ISO_TREE"
mkdir -p "$ISO_TREE/boot/grub"
cp "$GRUB_CFG" "$ISO_TREE/boot/grub/grub.cfg"
cp "$KERNEL" "$ISO_TREE/boot/kernel.bin"
grub-mkrescue -o "$ISO" "$ISO_TREE" 2>/dev/null
echo "[iso] ISO: $ISO ($(wc -c < "$ISO") bytes)"

# 3. How to run it
echo ""
echo "To boot it in QEMU:"
echo "  qemu-system-x86_64 -cdrom $ISO -m 256 -serial stdio -no-reboot"
echo ""
echo "The shell prompt \"> \" appears on the serial port after the banner."
