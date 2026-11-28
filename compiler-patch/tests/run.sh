#!/bin/bash
# run.sh — check a Fid compiler for the hardware capabilities of the patch
# in ../0001-hardware-capabilities.patch.
#
# Usage: bash compiler-patch/tests/run.sh <fid>
# Each case is compiled with `fid emit <case>.fd --boot`: a file named
# build_* must compile, one named refuse_* must be refused with a
# capability error. With a compiler that lacks the patch, every case
# compiles, so the refuse_* cases fail.
set -u
FID="${1:-${FID:-}}"
[ -n "$FID" ] || { echo "usage: bash compiler-patch/tests/run.sh <fid>"; exit 2; }
command -v "$FID" > /dev/null 2>&1 || [ -f "$FID" ] || { echo "no compiler at $FID"; exit 2; }
# a relative path would not survive the cd below
case "$FID" in /*|[A-Za-z]:*|*) FID=$(cd "$(dirname "$FID")" 2>/dev/null && pwd)/$(basename "$FID") ;; esac
cd "$(dirname "$0")" || exit 2
out=$(mktemp -d)
pass=0; fail=0
for f in build_*.fd refuse_*.fd; do
  name=${f%.fd}
  log="$out/$name.log"
  "$FID" emit "$f" --boot -o "$out/$name.bin" > "$log" 2>&1
  rc=$?
  errors=$(grep -c 'Capability error' "$log")
  case "$name" in
    build_*) [ $rc -eq 0 ] && [ "$errors" -eq 0 ] && ok=1 || ok=0 ;;
    refuse_*) [ $rc -ne 0 ] && [ "$errors" -gt 0 ] && ok=1 || ok=0 ;;
  esac
  if [ $ok -eq 1 ]; then
    pass=$((pass + 1))
    printf 'ok    %s\n' "$name"
  else
    fail=$((fail + 1))
    printf 'FAIL  %s (exit %s, %s capability errors)\n' "$name" "$rc" "$errors"
    grep -E 'Capability error|error' "$log" | sort -u | head -2 | sed 's/^/        /'
  fi
done
rm -rf "$out"
echo "hardware-capability tests: $pass passed, $fail failed"
[ $fail -eq 0 ]
