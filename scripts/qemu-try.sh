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
#   SETTLE (deciseconds of silence that end a command's output, default 15),
#   TOTAL (seconds before QEMU is closed, default 30),
#   NETLAB=1 to start the test servers of scripts/netlab.sh (an HTTP server,
#   an SMTP sink, an SMPP simulator, HTTPS servers for the TLS client) next to
#   QEMU and to append what they saw to the log,
#   START=desktop to let the kernel start in its desktop (the default asks it
#   for the text console, where the commands are typed),
#   WRITEBACK=1 to copy each disk image ARGS names back to WORK as the guest
#   left it (the default drops the guest's writes),
#   WORK (where the kernel image and the logs go, default build; BIN, default
#   WORK/kernel.bin). Another session may be building in build/ at the same
#   time: give each its own WORK.
#
# The QEMU side is scripts/qemu-typer.sh, piped in as `sh -s` with carriage
# returns stripped: nothing is passed as a quoted command string, which
# does not survive the trip from Windows into WSL intact.
set -u
cd "$(dirname "$0")/.." || exit 2

WORK="${WORK:-build}"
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
  mkdir -p "$WORK"
  # (scripts/fid-env.sh: what the compiler is told for the kernel)
  . scripts/fid-env.sh
  # The hole only shrinks: no module gains the memory grant (scripts/physmem-grants.txt)
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) PY="${PYTHON:-python}" ;; *) PY="${PYTHON:-python3}" ;; esac
  "$PY" -B scripts/capability-audit.py --check || { echo "error: the kernel was not built (the memory grant: scripts/physmem-grants.txt)"; exit 1; }
  "$PY" -B scripts/gen-service-program.py --check || { echo "error: the kernel was not built (a program in it is not of its sources)"; exit 1; }
  "$FID" emit kernel/shell.fd --boot --load 0x1000000 -o "$WORK/kernel.bin" > "$WORK/shell.build.log" 2>&1 \
    || { grep -v '^\[' "$WORK/shell.build.log" | head -20; exit 1; }
  # The image fits where it goes (scripts/kernel-size.sh)
  bash scripts/kernel-size.sh "$WORK/kernel.bin"
  echo "built $WORK/kernel.bin ($(wc -c < "$WORK/kernel.bin") bytes)"
fi

BIN="${BIN:-$WORK/kernel.bin}"
# UEFI=1: no kernel is handed to QEMU. Its UEFI firmware (OVMF, which
# scripts/qemu-typer.sh puts in) boots what ARGS name — a USB stick image
# from scripts/mkusb.sh:
#   UEFI=1 ARGS="-drive file=fides-os-usb.img,format=raw,if=none,id=stick \
#                -device usb-storage,drive=stick -netdev user,id=n0 \
#                -device e1000,netdev=n0" bash scripts/qemu-try.sh "help"
if [ "${UEFI:-0}" = 1 ]; then BIN=none; fi
LOG="$WORK/try.serial.log"
CMDS_FILE="$WORK/try.cmds"
ARGS="${ARGS:-}"
BOOT_Q=$(( ${BOOT:-30} * 4 ))
SETTLE_Q=${SETTLE:-15}
TOTAL_Q=$(( ${TOTAL:-30} * 4 ))
# (Another make may be cleaning build/ while this runs: recreate it)
mkdir -p "$WORK"
rm -f "$LOG"

# The commands, one per line, with Unix line endings
: > "$CMDS_FILE"
for c in "$@"; do
  printf '%s\n' "$c" >> "$CMDS_FILE"
done

export WRITEBACK="${WRITEBACK:-0}"
export START="${START:-text}"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows; export WSLENV="${WSLENV:+$WSLENV:}WRITEBACK:START" ;; *) HOST=other ;; esac
QEMU="${QEMU:-qemu-system-x86_64}"
QPRE=()
if [ "$HOST" = windows ] && ! command -v "$QEMU" > /dev/null 2>&1; then
  command -v wsl > /dev/null 2>&1 || { echo "error: no $QEMU and no WSL"; exit 2; }
  QPRE=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e)
fi
wslp() { local p d; p=$(cygpath -m -a "$1"); d=$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z'); echo "/mnt/$d${p:2}"; }
winp() { if [ "$1" = none ]; then echo none; else cygpath -m -a "$1"; fi; }
hostp() { if [ "$1" = none ]; then echo none; elif [ ${#QPRE[@]} -gt 0 ]; then wslp "$1"; else echo "$1"; fi; }

# One boot. In WSL the scripts go by their path (scripts/wsl-run.sh), not
# over standard input: that relay ended a run half-way, with no log, every so
# often. What comes out of the guest is in $LOG at the end.
run_once() {
  if [ "${NETLAB:-0}" = 1 ]; then
    # With the test servers of scripts/netlab.sh on the host side of QEMU
    case "$HOST" in
      windows) LAB=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e bash "$(wslp scripts/netlab.sh)")
               # (a network of its own: two runs at once do not share the ports)
               [ "${PRIVNET:-0}" = 1 ] && LAB=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e sh "$(wslp scripts/netns.sh)" bash "$(wslp scripts/netlab.sh)") ;;
      *)       LAB=(bash scripts/netlab.sh)
               [ "${PRIVNET:-0}" = 1 ] && LAB=(sh scripts/netns.sh bash scripts/netlab.sh) ;;
    esac
    # shellcheck disable=SC2086
    MSYS_NO_PATHCONV=1 "${LAB[@]}" "$(hostp "$BIN")" "$(hostp "$LOG")" "$BOOT_Q" "$SETTLE_Q" \
      "$(hostp "$CMDS_FILE")" "$TOTAL_Q" $ARGS
  elif [ ${#QPRE[@]} -gt 0 ]; then
    # shellcheck disable=SC2086
    MSYS_NO_PATHCONV=1 "${QPRE[@]}" sh "$(wslp scripts/wsl-run.sh)" "$(wslp scripts/qemu-typer.sh)" \
      "$(hostp "$BIN")" "$(hostp "$LOG")" "$BOOT_Q" "$SETTLE_Q" "$(hostp "$CMDS_FILE")" "$TOTAL_Q" $ARGS
  else
    # shellcheck disable=SC2086
    # (By whole names: the typer goes to the log's directory. Git Bash is not
    # to make names of what only looks like one to it in QEMU's arguments)
    if [ "$HOST" = windows ]; then
      tr -d '\r' < scripts/qemu-typer.sh | MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' sh -s -- \
        "$(winp "$BIN")" "$(winp "$LOG")" "$BOOT_Q" "$SETTLE_Q" "$(winp "$CMDS_FILE")" "$TOTAL_Q" $ARGS
    else
      tr -d '\r' < scripts/qemu-typer.sh | sh -s -- \
        "$BIN" "$LOG" "$BOOT_Q" "$SETTLE_Q" "$CMDS_FILE" "$TOTAL_Q" $ARGS
    fi
  fi
}

# The WSL side restarts itself when it is idle, and a boot right after that
# can fail before anything is written: up to three tries for a log
attempt=0
while :; do
  run_once
  attempt=$((attempt + 1))
  [ -s "$LOG" ] && break
  [ $attempt -ge 3 ] && break
  echo "qemu-try: no log from attempt $attempt; trying again" >&2
  sleep 3
done

if [ "${RAW:-0}" = 1 ]; then
  tr -d '\r' < "$LOG" 2>/dev/null
else
  tr -d '\r' < "$LOG" 2>/dev/null | sed -n '/^> /,$p'
fi
[ -s "$LOG" ] || sed 's/^/    qemu: /' "$LOG.qemu" 2>/dev/null | head -5
