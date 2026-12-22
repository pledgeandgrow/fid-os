#!/bin/bash
# qemu-gfx-probe.sh — boot the kernel in QEMU, drive it by script, take
# screendumps of the emulated screen.
#
# The guest keyboard is typed at through the QEMU monitor on a FIFO
# (sendkey), the serial port goes to a log, and `shot` lines capture the
# screen as PPM images. With `-display none` the card still renders; the
# screendump reads the emulated framebuffer either way.
#
# Usage:   bash scripts/qemu-gfx-probe.sh <kernel.bin> <outdir> <script> [timeout]
# Environment: QEMU (default qemu-system-x86_64; inside WSL on a Windows
#   host without it on the PATH), WSL_DISTRO picks the distribution.
#
# The script file is one instruction a line (# comments and empty lines
# are skipped):
#   prompt          wait until the serial log ends with the shell prompt "> "
#   settle          wait until the serial log has stopped growing for 2 s
#   type <text>     type the text at the keyboard, then Enter
#   key <name>      one QEMU sendkey (down, up, left, right, esc, ret, ...)
#   wait <seconds>  sleep (decimals fine)
#   shot <name>     screendump to <outdir>/<name>.ppm
#
# Exit status: 0 when the script ran through, 1 when a prompt or settle
# never came, 2 on setup errors. The serial log is <outdir>/serial.log.
set -u
cd "$(dirname "$0")/.." || exit 2

BIN="${1:-}"
OUT="${2:-}"
SCRIPT="${3:-}"
TMAX="${4:-${TIMEOUT:-30}}"
[ -n "$BIN" ] && [ -n "$OUT" ] && [ -n "$SCRIPT" ] || {
  echo "usage: qemu-gfx-probe.sh <kernel.bin> <outdir> <script> [timeout]"; exit 2; }
[ -f "$BIN" ] || { echo "error: no kernel $BIN"; exit 2; }
[ -f "$SCRIPT" ] || { echo "error: no script $SCRIPT"; exit 2; }
mkdir -p "$OUT"

QEMU="${QEMU:-qemu-system-x86_64}"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows ;; *) HOST=other ;; esac
QPRE=()
if [ "$HOST" = windows ] && ! command -v "$QEMU" > /dev/null 2>&1; then
  command -v wsl > /dev/null 2>&1 || { echo "error: no $QEMU and no WSL"; exit 2; }
  QPRE=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e)
fi
wslp() { local p d; p=$(cygpath -m -a "$1"); d=$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z'); echo "/mnt/$d${p:2}"; }
hostp() { if [ ${#QPRE[@]} -gt 0 ]; then wslp "$1"; else echo "$1"; fi; }

# The driver runs as one sh script on QEMU's side (the FIFO, the polling
# and the kill all happen where QEMU is). $1 kernel, $2 serial log,
# $3 outdir, $4 DSL script, $5 timeout seconds, $6 qemu binary.
read -r -d '' DRIVER << 'DRIVER_EOF'
bin=$1; log=$2; out=$3; script=$4; tmax=$5; q=$6
rm -f "$log" "$out/status"
fifo=$(mktemp -u); mkfifo "$fifo" || exit 1
"$q" -kernel "$bin" -m 256 -display none -no-reboot \
  -fw_cfg name=opt/org.fides/start,string=text \
  -serial "file:$log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
  -monitor stdio < "$fifo" > "$log.qemu" 2>&1 &
p=$!
exec 9> "$fifo"

alive() { kill -0 $p 2>/dev/null; }
size() { n=0; [ -f "$log" ] && n=$(wc -c < "$log"); echo $n; }

prompt() {
  i=0
  while [ $i -lt $((tmax * 2)) ]; do
    alive || return 1
    [ -f "$log" ] && [ "$(tail -c 2 "$log" 2>/dev/null)" = "> " ] && return 0
    sleep 0.5; i=$((i + 1))
  done
  return 1
}

settle() {
  i=0; last=-1; quiet=0
  while [ $i -lt $((tmax * 2)) ]; do
    alive || return 1
    n=$(size)
    if [ "$n" = "$last" ]; then quiet=$((quiet + 1)); else quiet=0; fi
    [ $quiet -ge 4 ] && return 0
    last=$n; sleep 0.5; i=$((i + 1))
  done
  return 1
}

apos=$(printf '\047'); quot=$(printf '\042'); bslash=$(printf '\134')
keyname() {
  case "$1" in
    ' ') echo spc ;; '.') echo dot ;; '-') echo minus ;; '/') echo slash ;;
    '=') echo equal ;; ';') echo semicolon ;; ',') echo comma ;;
    '>') echo shift-dot ;; '<') echo shift-comma ;; ':') echo shift-semicolon ;;
    '_') echo shift-minus ;; '$') echo shift-4 ;; '|') echo shift-backslash ;;
    '*') echo shift-8 ;; '?') echo shift-slash ;; '+') echo shift-equal ;;
    '!') echo shift-1 ;; '@') echo shift-2 ;; '#') echo shift-3 ;; '%') echo shift-5 ;;
    '^') echo shift-6 ;; '&') echo shift-7 ;; '(') echo shift-9 ;; ')') echo shift-0 ;;
    "$quot") echo shift-apostrophe ;; "$apos") echo apostrophe ;;
    '~') echo shift-grave_accent ;; '`') echo grave_accent ;;
    '[') echo bracket_left ;; ']') echo bracket_right ;;
    '{') echo shift-bracket_left ;; '}') echo shift-bracket_right ;;
    "$bslash") echo backslash ;;
    *) echo "$1" ;;
  esac
}

fail=0
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ""|\#*) continue ;; esac
  op=${line%% *}
  arg=""
  case "$line" in *" "*) arg=${line#* } ;; esac
  case "$op" in
    prompt)
      if ! prompt; then echo "PROBE-FAIL: prompt never came"; fail=1; break; fi
      ;;
    settle)
      if ! settle; then echo "PROBE-FAIL: never settled"; fail=1; break; fi
      ;;
    wait)
      sleep "$arg"
      ;;
    shot)
      echo "screendump $out/$arg.ppm" >&9
      sleep 0.4
      ;;
    key)
      echo "sendkey $arg" >&9
      sleep 0.15
      ;;
    type)
      i=0
      while [ $i -lt ${#arg} ]; do
        ch=$(printf '%s' "$arg" | cut -c $((i + 1)))
        echo "sendkey $(keyname "$ch")" >&9
        sleep 0.05
        i=$((i + 1))
      done
      echo "sendkey ret" >&9
      sleep 0.3
      ;;
  esac
  alive || { echo "PROBE-FAIL: qemu died"; fail=1; break; }
done < "$script"

echo quit >&9
exec 9>&-
j=0; while alive && [ $j -lt 12 ]; do sleep 0.25; j=$((j + 1)); done
kill $p 2>/dev/null; wait $p 2>/dev/null
rm -f "$fifo"
exit $fail
DRIVER_EOF

MSYS_NO_PATHCONV=1 "${QPRE[@]}" sh -c "$DRIVER" sh \
  "$(hostp "$BIN")" "$(hostp "$OUT/serial.log")" "$(hostp "$OUT")" "$(hostp "$SCRIPT")" "$TMAX" "$QEMU"
rc=$?
exit $rc
