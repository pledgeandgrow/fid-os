#!/bin/bash
# repro-build.sh — one revision built twice, in two directories of its own,
# and compared byte for byte
#
#   scripts/repro-build.sh [REVISION] [files for the stick, as mkusb.sh takes them]
#   scripts/repro-build.sh WORKTREE [files for the stick]
#   env FID, CC, EFISIGN, SOURCE_DATE_EPOCH   as mkusb.sh and sign-efi.py
#   env KEEP=1   the two directories are kept (their place is said)
#
# What it shows: that REVISION (HEAD unless said), built twice on this
# machine with this compiler, is the same bytes each time — the kernel
# (kernel.bin), the boot loader (BOOTX64.EFI) and the stick image. Each
# build is from a copy of the revision exactly as the repository keeps it
# (git archive with no conversion of line ends), in a directory of its own:
# nothing in the working tree that is not committed can enter it, and
# nothing built before is reused.
#
# WORKTREE is the working tree as it is on the disk, committed or not (the
# files git lists, with the line ends it has here): to see that a tree is
# the same twice before it is committed. Only a revision can be compared
# with another machine.
#
# What it does not show: that another machine gives the same bytes. That
# needs the same build of the compiler (fid says its own) and the same gcc,
# and is shown by running this there and comparing the sums printed here,
# on both. docs/reproducible-builds.md says what else a release needs.
set -u
cd "$(dirname "$0")/.." || exit 2
REVISION="${1:-HEAD}"
OTHER=()
if [ $# -gt 0 ]; then
  shift
  OTHER=("$@")
fi
if [ "$REVISION" = WORKTREE ]; then
  rev=WORKTREE
  epoch_of=$(git log -1 --format=%ct HEAD)
else
  rev=$(git rev-parse --verify --quiet "$REVISION^{commit}") || { echo "repro-build: no such revision: $REVISION" >&2; exit 2; }
  epoch_of=$rev
fi

# The compiler: given, or where the tree's scripts look for it
FID="${FID:-}"
if [ -z "$FID" ]; then
  for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
    if [ -x "$f" ]; then FID="$f"; break; fi
  done
fi
[ -n "$FID" ] || { echo "repro-build: no fid (set FID)" >&2; exit 2; }
FID="$(cd "$(dirname "$FID")" && pwd)/$(basename "$FID")"
CC="${CC:-gcc}"
PY="$(command -v python3 || command -v python)"
[ -n "$PY" ] || { echo "repro-build: no python" >&2; exit 2; }

# A signed stick keeps time stamps of its own: those of the revision, unless said
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$epoch_of}"

tmp=$(mktemp -d) || exit 2
for side in a b; do
  mkdir "$tmp/$side" || exit 2
  if [ "$rev" = WORKTREE ]; then
    git ls-files -z -c -o --exclude-standard | tar -c --null -T - -f - | tar -x -C "$tmp/$side" || { echo "repro-build: the working tree could not be copied" >&2; exit 2; }
  else
    git -c core.autocrlf=false archive "$rev" | tar -x -C "$tmp/$side" || { echo "repro-build: the revision could not be copied" >&2; exit 2; }
  fi
done

if [ "$rev" = WORKTREE ]; then
  echo "the working tree as it is (not committed), built twice with:"
else
  echo "revision $rev, built twice with:"
fi
echo "  $("$FID" --version 2>&1 | head -n 1)"
echo "  $("$CC" --version 2>&1 | head -n 1)"
echo "  $("$PY" -c 'import sys; print("python %d.%d.%d" % sys.version_info[:3])')"
for side in a b; do
  echo "building in $tmp/$side ..."
  ( cd "$tmp/$side" && FID="$FID" CC="$CC" OUT="$tmp/$side/build" PY="$PY" \
      bash scripts/mkusb.sh ${OTHER[@]+"${OTHER[@]}"} ) > "$tmp/$side.log" 2>&1
  rc=$?
  if [ $rc -ne 0 ] || [ ! -s "$tmp/$side/build/fides-os-usb.img" ]; then
    echo "repro-build: the build in $tmp/$side failed (rc $rc):" >&2
    grep -v '^\[' "$tmp/$side.log" | tail -n 12 >&2
    exit 1
  fi
done

# The boot loader is where the revision's build put it (build/BOOTX64.EFI
# until December 2026, then build/efi/); a file a build did not make is a
# failure, never "the same"
loader=""
for f in build/efi/BOOTX64.EFI build/BOOTX64.EFI; do
  if [ -s "$tmp/a/$f" ] && [ -s "$tmp/b/$f" ]; then loader="$f"; break; fi
done
[ -n "$loader" ] || { echo "repro-build: the boot loader was not built (see $tmp/a.log)" >&2; rm -rf "$tmp"; exit 1; }
bad=0
for f in build/kernel.bin "$loader" build/fides-os-usb.img; do
  if [ ! -s "$tmp/a/$f" ] || [ ! -s "$tmp/b/$f" ]; then
    echo "$f: MISSING from a build" >&2
    bad=1
    continue
  fi
  a=$(sha256sum "$tmp/a/$f" | cut -d' ' -f1)
  b=$(sha256sum "$tmp/b/$f" | cut -d' ' -f1)
  size=$(wc -c < "$tmp/a/$f")
  if [ "$a" = "$b" ]; then verdict="the same"; else verdict="DIFFERENT"; bad=1; fi
  printf '%-28s %9d bytes  %s  %s\n' "$f" "$size" "$a" "$verdict"
done
if [ $bad -eq 0 ]; then
  if [ "$rev" = WORKTREE ]; then echo "The two builds are the same bytes: this tree builds the same way twice on this machine."
  else echo "The two builds are the same bytes: this revision builds the same way twice on this machine."; fi
  echo "(Another machine is shown to agree by these sums, compared with what it prints.)"
else
  echo "The two builds differ: the build is not the same twice." >&2
  echo "Where the images differ (byte, first build, second build; octal):" >&2
  cmp -l "$tmp/a/build/fides-os-usb.img" "$tmp/b/build/fides-os-usb.img" 2>/dev/null | head -n 20 >&2
fi
if [ "${KEEP:-0}" = 1 ]; then
  echo "kept: $tmp"
else
  rm -rf "$tmp"
fi
exit $bad
