#!/bin/bash
# mkusb.sh — a USB stick image of Fides OS that boots through UEFI:
# build/fides-os-usb.img. Written to a stick as it is (balenaEtcher, Rufus
# in DD mode, dd), it starts on a UEFI PC.
#
#   bash scripts/mkusb.sh                 # builds the kernel first
#   KERNEL=... OUT=... bash scripts/mkusb.sh
#   FIRSTBOOT=1 bash scripts/mkusb.sh     # a stick for a machine that is new:
#                                         # at its start the machine's report
#                                         # is written to the stick (sysreport,
#                                         # acpidump)
#   EFISIGN="<key.pem> <cert.pem>" bash scripts/mkusb.sh
#                                         # the loader signed, for a PC that
#                                         # keeps Secure Boot on. The key is
#                                         # made by scripts/sign-efi.py keygen;
#                                         # it is secret, and stays out of the
#                                         # tree and of the stick
#   NOASSETS=1 bash scripts/mkusb.sh     # without ROOTS.PEM and FONT.TTF
#   bash scripts/mkusb.sh src=ROOTS.PEM  # another file in the place of one
#
# With the stick go the two files it works on its own with (assets/):
# ROOTS.PEM, the certificates trusted for https (the stores every browser
# trusts by default), and FONT.TTF, the font pages are shown in (Roboto).
# Without them every https page is refused and the kernel's own font is
# shown; `install` copies both onto the disk it makes.
#
# Without a signature the stick starts only with Secure Boot switched off in
# the firmware's setup. With one, it starts where the firmware knows the key
# of Fides OS; where the firmware's lists of keys are open (no key of the
# platform is set: Setup Mode), the loader's menu puts that key in (E). Both
# were run in the emulator only.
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
  . scripts/fid-env.sh
  # The hole only shrinks: no module gains the memory grant (scripts/physmem-grants.txt)
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) PY="${PYTHON:-python}" ;; *) PY="${PYTHON:-python3}" ;; esac
  "$PY" -B scripts/capability-audit.py --check || { echo "[usb] the kernel was not built (the memory grant: scripts/physmem-grants.txt)"; exit 1; }
  "$PY" -B scripts/gen-service-program.py --check || { echo "[usb] the kernel was not built (a program in it is not of its sources)"; exit 1; }
  "$FID" emit kernel/shell.fd --boot --load 0x1000000 -o "$KERNEL" > "$OUT/shell.build.log" 2>&1 \
    || { grep -v '^\[' "$OUT/shell.build.log" | head -20; exit 1; }
  echo "[usb] kernel.bin: $(wc -c < "$KERNEL") bytes"
fi
# The image fits where it goes, between its load address and the screen's
# back buffer (scripts/kernel-size.sh); the loader asks again before it
# starts the kernel
bash scripts/kernel-size.sh "$KERNEL"
mkdir -p "$OUT"
OUT="$OUT" bash scripts/build-efi.sh

# (-B: no bytecode cache written into the tree)
PY="$(command -v python3 || command -v python)"
"$PY" -B scripts/mkusb.py "$OUT/fides-os-usb.img" "$OUT/BOOTX64.EFI" "$KERNEL" "$@"
