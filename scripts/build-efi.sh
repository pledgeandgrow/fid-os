#!/bin/bash
# build-efi.sh — build the UEFI boot loader (boot/efi/loader.c) into
# build/efi/BOOTX64.EFI with the x86-64 gcc on the PATH (a Windows one:
# MinGW, whose calling convention is UEFI's). Needs nothing installed beyond
# gcc and Python: no headers, no libraries, no downloads.
#
# The program is linked as a relocatable PE image of subsystem 10 (an EFI
# application) with efi_main as its entry, and no run-time library: the two
# functions gcc may call are in the source.
set -e
cd "$(dirname "$0")/.." || exit 2

CC="${CC:-gcc}"
OUT="${OUT:-build/efi}"
mkdir -p "$OUT"

# (Python, for the image makers (on a Windows host, the Store's python3 is a
# stub that only opens the shop: `python` is the one that was installed))
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) PY="${PY:-${PYTHON:-python}}" ;; *) PY="${PY:-${PYTHON:-python3}}" ;; esac

# The kernel's own memory, as its table says (kernel/boot.fd): the loader
# asks of it whether the kernel's image fits where it goes, and whether the
# firmware keeps any of that memory. The loader is not compiled without what
# this writes.
"$PY" -B scripts/kernel-map.py header "$OUT/kmap.h"

CFLAGS="-std=c11 -O2 -Wall -Wextra -ffreestanding -fno-stack-protector -fno-stack-check -fno-builtin \
  -mno-red-zone -maccumulate-outgoing-args -fshort-wchar -Iboot/efi -I$OUT"
# -fshort-wchar: UEFI strings are UTF-16
# --no-insert-timestamp: the linker puts no time of day in the image's
# header, so that two builds of one tree are the same bytes (December 7,
# 2026; scripts/repro-build.sh compares them)
LDFLAGS="-nostdlib -Wl,-dll -shared -Wl,--subsystem,10 -Wl,--entry,efi_main -Wl,--image-base,0 \
  -Wl,--exclude-all-symbols -Wl,--strip-all -Wl,--no-insert-timestamp"

# (No per-function sections and no --gc-sections: the linker cannot see what
# the inline assembly refers to, and would throw it away)
"$CC" $CFLAGS -c boot/efi/loader.c -o "$OUT/loader.obj"
# The loader's check of the kernel's signature (boot/efi/verify.c)
"$CC" $CFLAGS -c boot/efi/verify.c -o "$OUT/verify.obj"
"$CC" $CFLAGS $LDFLAGS "$OUT/loader.obj" "$OUT/verify.obj" -o "$OUT/BOOTX64.EFI"
# The program that tells a firmware's Secure Boot of our own key
# (boot/efi/enroll.c); it goes on the stick signed when the loader is
"$CC" $CFLAGS -c boot/efi/enroll.c -o "$OUT/enroll.obj"
"$CC" $CFLAGS $LDFLAGS "$OUT/enroll.obj" -o "$OUT/ENROLL.EFI"

echo "[efi] $OUT/BOOTX64.EFI: $(wc -c < "$OUT/BOOTX64.EFI") bytes; ENROLL.EFI: $(wc -c < "$OUT/ENROLL.EFI") bytes"
