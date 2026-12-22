#!/bin/bash
# release.sh — what a release is made of: a revision built twice, compared,
# and gathered with a list of its sums
#
#   scripts/release.sh [REVISION] [files for the stick, as mkusb.sh takes them]
#   scripts/release.sh WORKTREE [files for the stick]
#   env RELEASE=<label>   the name of the directory (the revision's short
#                         name by default; worktree-<date>-<time> for the
#                         working tree)
#   env EFISIGN, FID, CC, SOURCE_DATE_EPOCH   as repro-build.sh and mkusb.sh
#
# It runs scripts/repro-build.sh — the revision built twice on this machine
# and compared byte for byte — and, when the two builds are the same, it
# gathers into build/release/<label>/:
#
#   kernel.bin            the kernel
#   BOOTX64.EFI           the loader that verifies and starts it
#   ENROLL.EFI            the program that tells a firmware's Secure Boot of
#                         the key (it goes on a signed stick)
#   fides-os-usb.img      the stick image
#   FIDES.CER, FIDES.PK   with a signed stick: the certificate, which is
#                         public. The key never leaves where it is kept
#   SHA256SUMS            the sums of the files above
#   RELEASE.txt           what was built, from what, with what, and what is
#                         not shown by it
#
# What it does not do, and RELEASE.txt says: build on a second machine (the
# sums are there to be compared with another machine's run of
# scripts/repro-build.sh on the same revision), run the regression, publish
# anything, touch a key. The line of the whole regression's result in
# RELEASE.txt is empty: the person who releases writes it, from the runs
# made on this tree, before anything is published.
#
# Needs what mkusb.sh needs: the compiler fid, the x86-64 gcc on the PATH
# (the loader), Python. No downloads.
set -u
cd "$(dirname "$0")/.." || exit 2

WHAT="${1:-HEAD}"
if [ $# -gt 0 ]; then shift; fi

tmp=$(mktemp -d) || exit 2
echo "release: scripts/repro-build.sh $WHAT ${*:+(with files for the stick)} ..."
KEEP=1 bash scripts/repro-build.sh "$WHAT" "$@" > "$tmp/repro.out" 2>&1
rc=$?
cat "$tmp/repro.out"
[ $rc -eq 0 ] || { echo "release: the two builds are not the same, or a build failed (rc $rc): nothing is gathered" >&2; rm -rf "$tmp"; exit 1; }
kept=$(sed -n 's/^kept: //p' "$tmp/repro.out" | head -n 1)
[ -n "$kept" ] && [ -d "$kept/a/build" ] || { echo "release: the builds were not kept" >&2; rm -rf "$kept" "$tmp"; exit 1; }

# The label
case "$WHAT" in
  WORKTREE)
    rev=$(git rev-parse HEAD); base=$(git log -1 --format='%cI' HEAD)
    what="the working tree as it was on the disk, not committed (over $rev)"
    default="worktree-$(date '+%Y%m%d-%H%M')" ;;
  *)
    rev=$(git rev-parse --verify --quiet "$WHAT^{commit}") || rev=unknown
    base=$(git log -1 --format='%cI' "$rev" 2>/dev/null)
    what="revision $rev"
    default=$(git rev-parse --short "$rev" 2>/dev/null || echo revision) ;;
esac
label="${RELEASE:-$default}"
case "$label" in *[!A-Za-z0-9._-]*) echo "release: RELEASE may hold letters, digits, dot, dash and underscore only" >&2; rm -rf "$tmp"; exit 2;; esac
out="build/release/$label"
rm -rf "$out"; mkdir -p "$out" || exit 2

# The compiler and the loader's compiler, named as repro-build.sh names them
FID="${FID:-}"
if [ -z "$FID" ]; then
  for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
    if [ -x "$f" ]; then FID="$f"; break; fi
  done
fi
CC="${CC:-gcc}"
fidline=$("$FID" --version 2>&1 | head -n 1)
fidsum=$(sha256sum "$FID" | cut -d' ' -f1)

# The files: where the first build put them
A="$kept/a/build"
loader=""
for f in efi/BOOTX64.EFI BOOTX64.EFI; do [ -s "$A/$f" ] && { loader="$f"; break; }; done
[ -n "$loader" ] || { echo "release: no boot loader in the build" >&2; rm -rf "$kept" "$tmp"; exit 1; }
files="kernel.bin $loader fides-os-usb.img"
enroll=""
for f in efi/ENROLL.EFI ENROLL.EFI; do [ -s "$A/$f" ] && { enroll="$f"; files="$files $enroll"; break; }; done
for f in FIDES.CER FIDES.PK; do [ -s "$A/$f" ] && files="$files $f"; done
names=""
for f in $files; do
  cp "$A/$f" "$out/$(basename "$f")" || exit 1
  names="$names $(basename "$f")"
done
( cd "$out" && sha256sum $names > SHA256SUMS ) || exit 1

{
  echo "Fides OS — $label"
  echo
  echo "Built $(date '+%Y-%m-%d %H:%M %z') on one machine, twice: the same bytes."
  echo "Source: $what; the commit is dated $base."
  echo "Compiler: $fidline"
  echo "  its SHA-256: $fidsum"
  echo "Loader's compiler: $("$CC" --version 2>&1 | head -n 1)"
  echo "Python: $(python -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>&1 | head -n 1)"
  echo
  echo "Files (SHA256SUMS holds the sums in a form sha256sum -c reads):"
  sed 's/^/  /' "$out/SHA256SUMS"
  echo
  echo "Signed: $([ -s "$out/FIDES.PK" ] && echo 'yes, with the key given to EFISIGN (the key is not in these files)' || echo 'no. The stick starts only with Secure Boot switched off in the firmware')"
  echo
  echo "Not shown by this:"
  echo "  - that another machine gives the same bytes. No second machine has built it."
  echo "    To show it: run scripts/repro-build.sh on the same source there and compare"
  echo "    the sums; docs/reproducible-builds.md says what must be the same."
  echo "  - that any of it runs on hardware other than QEMU. Nothing ever has."
  echo "  - that no one outside the project has read the code."
  echo "  - the whole regression on this tree:"
  echo "      result: "
  echo "      (two whole runs of scripts/stable-check.sh on a frozen copy of this"
  echo "       source; write their result here before publishing)"
} > "$out/RELEASE.txt"

rm -rf "$kept" "$tmp"
echo
echo "release: gathered in $out:"
( cd "$out" && ls -la | cut -c1-100 )
echo
cat "$out/RELEASE.txt"
