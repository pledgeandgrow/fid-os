#!/bin/bash
# wsl-run.sh — run a script of this tree inside WSL by its path, whatever its
# line endings: the copy with carriage returns stripped is made in WSL's own
# filesystem and run from there.
#
# scripts/qemu-try.sh (on Windows) uses it instead of feeding the script to
# `sh -s` over standard input: that relay was not reliable — a run would end
# half-way, with no log, every so often.
#
#   wsl -e sh /mnt/c/.../scripts/wsl-run.sh /mnt/c/.../scripts/qemu-typer.sh [arguments...]
script=$1; shift
[ -r "$script" ] || { echo "wsl-run: cannot read $script" >&2; exit 2; }
copy=/tmp/fides-run-$$.sh
trap 'rm -f "$copy"' EXIT
tr -d '\r' < "$script" > "$copy" || exit 2
exec sh "$copy" "$@"
