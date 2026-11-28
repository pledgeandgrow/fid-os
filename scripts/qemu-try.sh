#!/bin/bash
# qemu-try.sh — boot the kernel in QEMU, type commands at its shell, and
# print what comes out on COM1. A development aid for trying things by
# hand; qemu-boot-test.sh is the test.
#
# Usage:   bash scripts/qemu-try.sh "cmd1" "cmd2 with args" ...
#          bash scripts/qemu-try.sh                 # just boot
#          RAW=1 bash scripts/qemu-try.sh "cmd"     # the whole log, not
#                                                   # only what follows the
#                                                   # first prompt
# Environment: QEMU (default qemu-system-x86_64; in WSL on a Windows host
#   without it), ARGS (extra QEMU arguments, e.g. ARGS="-smp 2"),
#   BUILD=1 to compile kernel/shell.fd first (FID selects the compiler),
#   BOOT (seconds to wait for the prompt, default 30),
#   SETTLE (deciseconds of silence that end a command's output, default 15).
#
# The QEMU side is scripts/qemu-typer.sh, piped in as `sh -s` with carriage
# returns stripped: nothing is passed as a quoted command string, which
# does not survive the trip from Windows into WSL intact.
set -u
cd "$(dirname "$0")/.." || exit 2

BUILD="${BUILD:-0}"
if [ "$BUILD" = 1 ]; then
  FID="${FID:-}"
  if [ -z "$FID" ]; then
    for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
      if [ -x "$f" ]; then FID="$f"; break; fi
    done
    [ -z "$FID" ] && FID="$(command -v fid || true)"
  fi
  [ -n "$FID" ] || { echo "error: no fid (set FID)"; exit 2; }
  "$FID" emit kernel/shell.fd --boot --load 0x1000000 -o build/kernel.bin > build/shell.build.log 2>&1 \
    || { grep -v '^\[' build/shell.build.log | head -20; exit 1; }
  echo "built kernel.bin ($(wc -c < build/kernel.bin) bytes)"
fi

BIN="${BIN:-build/kernel.bin}"
LOG="build/try.serial.log"
CMDS_FILE="build/try.cmds"
ARGS="${ARGS:-}"
BOOT_Q=$(( ${BOOT:-30} * 4 ))
SETTLE_Q=${SETTLE:-15}
rm -f "$LOG"

# The commands, one per line, with Unix line endings
: > "$CMDS_FILE"
for c in "$@"; do
  printf '%s\n' "$c" >> "$CMDS_FILE"
done

case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows ;; *) HOST=other ;; esac
QEMU="${QEMU:-qemu-system-x86_64}"
QPRE=()
if [ "$HOST" = windows ] && ! command -v "$QEMU" > /dev/null 2>&1; then
  command -v wsl > /dev/null 2>&1 || { echo "error: no $QEMU and no WSL"; exit 2; }
  QPRE=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e)
fi
wslp() { local p d; p=$(cygpath -m -a "$1"); d=$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z'); echo "/mnt/$d${p:2}"; }
hostp() { if [ ${#QPRE[@]} -gt 0 ]; then wslp "$1"; else echo "$1"; fi; }

# shellcheck disable=SC2086
tr -d '\r' < scripts/qemu-typer.sh | MSYS_NO_PATHCONV=1 "${QPRE[@]}" sh -s -- \
  "$(hostp "$BIN")" "$(hostp "$LOG")" "$BOOT_Q" "$SETTLE_Q" "$(hostp "$CMDS_FILE")" $ARGS

if [ "${RAW:-0}" = 1 ]; then
  tr -d '\r' < "$LOG" 2>/dev/null
else
  tr -d '\r' < "$LOG" 2>/dev/null | sed -n '/^> /,$p'
fi
[ -s "$LOG" ] || sed 's/^/    qemu: /' "$LOG.qemu" 2>/dev/null | head -5
