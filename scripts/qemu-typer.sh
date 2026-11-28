# qemu-typer.sh — runs next to QEMU (inside WSL on Windows, piped in by
# qemu-try.sh as `sh -s`; carriage returns are stripped before that).
#
# Usage (positional): <kernel.bin> <log> <boot quarter-seconds> <settle
#   quarter-seconds> <file of commands, one per line> [QEMU arguments...]
# Boots the kernel with the serial port written to the log. QEMU's monitor,
# on a FIFO, types each command line at the PS/2 keyboard once the shell's
# prompt "> " is at the end of the log, and waits for the log to stop
# growing before the next one.
bin=$1; log=$2; bq=$3; sq=$4; cmds=$5
shift 5
rm -f "$log"
fifo=$(mktemp -u); mkfifo "$fifo" || exit 1
qemu-system-x86_64 -kernel "$bin" -m 256 -display none -no-reboot \
  -serial "file:$log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
  "$@" -monitor stdio < "$fifo" > "$log.qemu" 2>&1 &
p=$!

size() { n=0; [ -f "$log" ] && n=$(wc -c < "$log"); echo $n; }
alive() { kill -0 $p 2>/dev/null; }
# Up to $1 quarter-seconds, until the log has not grown for sq of them
still() {
  i=0; last=-1; quiet=0
  while [ $i -lt $1 ]; do
    alive || return 1
    n=$(size)
    if [ "$n" = "$last" ]; then quiet=$((quiet + 1)); else quiet=0; fi
    [ $quiet -ge $sq ] && return 0
    last=$n; sleep 0.25; i=$((i + 1))
  done
  return 1
}
prompt() {
  i=0
  while [ $i -lt $bq ]; do
    alive || return 1
    [ -f "$log" ] && [ "$(tail -c 2 "$log")" = "> " ] && return 0
    sleep 0.25; i=$((i + 1))
  done
  return 1
}
apos=$(printf '\047'); quot=$(printf '\042'); bslash=$(printf '\134')
key() {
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
{
  if prompt; then
    while IFS= read -r line || [ -n "$line" ]; do
      [ -z "$line" ] && continue
      i=0
      while [ $i -lt ${#line} ]; do
        echo "sendkey $(key "$(printf '%s' "$line" | cut -c $((i + 1)))")"
        sleep 0.05
        i=$((i + 1))
      done
      echo "sendkey ret"
      still $bq || break
    done < "$cmds"
  fi
  echo quit
} > "$fifo"
j=0; while alive && [ $j -lt 120 ]; do sleep 0.25; j=$((j + 1)); done
kill $p 2>/dev/null; wait $p 2>/dev/null
rm -f "$fifo"
exit 0
