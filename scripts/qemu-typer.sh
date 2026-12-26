# qemu-typer.sh — runs next to QEMU (inside WSL on Windows, piped in by
# qemu-try.sh as `sh -s`; carriage returns are stripped before that).
#
# Usage (positional): <kernel.bin> <log> <boot quarter-seconds> <settle
#   quarter-seconds> <file of commands, one per line> <quarter-seconds before
#   QEMU is closed> [QEMU arguments...]
# Boots the kernel with the serial port written to the log. QEMU's monitor,
# on a FIFO, types each command line at the PS/2 keyboard once the shell's
# prompt "> " is at the end of the log, and waits for the prompt to come
# back before the next one — as long as the command still says something,
# and for the boot's time after it has said nothing.
#
# A line of the command file is typed as a shell command, unless it starts
# with "~" (a command that never returns to the prompt, a server or a game:
# what is waited for is the log going still) or
# with "@" (it goes to QEMU's monitor as it is: mouse_move, mouse_button,
# screendump ...; "@BUILD" in it names the directory of the log; "@sleep N"
# waits N seconds; "@run PROGRAM" runs PROGRAM next to QEMU — a client of
# something the kernel serves — with QEMU_LOG naming the live serial log,
# and waits for it to end; what it prints joins the log at the end; "@menu
# WORD KEY", before any prompt, waits until WORD is in the serial log (for a
# minute at most) and then sends KEY to the machine, as the monitor names a
# key: a key for the loader's menu, which comes before the shell; "@until
# WORD SECONDS" waits until WORD is in the serial log, for the seconds said
# at most: what prints as it goes is met at a stage, not by the clock, whose
# pace is the emulator's; "@type TEXT" types TEXT's keys at what is running
# and no Enter after them: the rest of an address is left to a key that
# follows) or
# with "!" (it is typed at what is running, a user program that reads the
# keyboard: there is no prompt then, only the log to be still; an Enter is
# typed after it).
bin=$1; hostlog=$2; bq=$3; sq=$4; cmds=$5; tq=$6
shift 6
# QEMU arguments that name files (a disk image: "file=disk.img") are relative
# to the kernel's directory, the work directory of qemu-try.sh
cd "$(dirname "$hostlog")" || exit 1
if [ "$bin" != none ]; then cd "$(dirname "$bin")" || exit 1; fi
# Everything QEMU reads or writes lives in WSL's own filesystem while it runs,
# and goes to the host paths at the end. Through /mnt/c (9p) a file made on
# the Windows side just now can still be "missing" when it is looked up by
# name, and every byte of the log is a write over it. So the kernel and the
# files the arguments name are copied here first.
# (No argument holds spaces: the list goes through a file, one a line.)
# (QEMU for Windows, run from Git Bash where there is no WSL, does not know
# that shell's names: C:/... is a name to both)
np() { if command -v cygpath > /dev/null 2>&1; then cygpath -m -a "$1"; else printf '%s\n' "$1"; fi; }
hostlog=$(np "$hostlog")
local_dir=$(np "$(mktemp -d)") || exit 1
# A file made on the Windows side just now can be "missing" by name for a
# moment when it is looked up from this side: a few tries
copy_in() {
  try=0
  while [ $try -lt 8 ]; do
    if cp "$1" "$2" 2>/dev/null; then return 0; fi
    sleep 1
    try=$((try + 1))
  done
  return 1
}
if [ "$bin" != none ]; then
  copy_in "$bin" "$local_dir/kernel.bin" || { echo "qemu-typer: cannot read $bin" >&2; exit 2; }
  bin=$local_dir/kernel.bin
fi
argfile=$local_dir/args
: > "$argfile"
for arg in "$@"; do
  case "$arg" in
    file=*)
      # The name ends at the first comma: the rest of the option follows it
      path=${arg#file=}
      rest=${path#*,}
      path=${path%%,*}
      case "$path" in
        /*|[A-Z]:/*) ;;
        *) if copy_in "$path" "$local_dir/"; then
             arg="file=$local_dir/$(basename "$path")"
             if [ "$rest" != "$path" ]; then arg="$arg,$rest"; fi
             # (where it came from, for WRITEBACK)
             printf '%s %s\n' "$local_dir/$(basename "$path")" "$path" >> "$argfile.origins"
           fi ;;
      esac ;;
  esac
  printf '%s\n' "$arg" >> "$argfile"
done
set -- $(cat "$argfile")
log=$(np "$(mktemp)"); qlog=$(np "$(mktemp)")
rm -f "$hostlog" "$hostlog.qemu" "$hostlog.clients"
fifo=$(mktemp -u); mkfifo "$fifo" || exit 1
# Where QEMU puts the pictures it is asked for (@BUILD): a folder on this side,
# copied out at the end. QEMU does nothing else while it writes one, and what
# is typed meanwhile comes all at once after it: written straight to the
# Windows disk of a busy machine a picture took up to 4.5 seconds, and the
# picture after a key was taken before the kernel had seen the key.
# (Measured December 25, 2026.)
shots=$(mktemp -d)
# QEMU gone (the guest reset with -no-reboot): writing to it must not end
# this script before the log is copied out
trap "" PIPE
# The kernel starts in its desktop; the commands are typed at the text
# console, so that is asked for (kernel/fwcfg.fd). START=desktop leaves it be.
start="-fw_cfg name=opt/org.fides/start,string=${START:-text}"
if [ "$bin" = none ]; then
  # No kernel of ours is handed to QEMU: the firmware boots what the
  # arguments name. That is UEFI (qemu-try.sh with UEFI=1), started from
  # OVMF, QEMU's UEFI firmware, with a q35 machine and a copy of its
  # variables that may be written.
  vars=$local_dir/ovmf-vars.fd
  if [ ! -f /usr/share/OVMF/OVMF_CODE_4M.fd ]; then
    echo "qemu-typer: no UEFI firmware: /usr/share/OVMF/OVMF_CODE_4M.fd is missing" >&2
    exit 2
  fi
  cp /usr/share/OVMF/OVMF_VARS_4M.fd "$vars"
  # A q35 machine with a USB 3 controller, as a laptop has: the stick is
  # read through it, by the firmware's own USB driver
  qemu-system-x86_64 -machine q35 -device qemu-xhci \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$vars" \
    -m 256 -display none -no-reboot \
    -serial "file:$log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
    $start "$@" -monitor stdio < "$fifo" > "$qlog" 2>&1 &
elif command -v cygpath > /dev/null 2>&1; then
  # (QEMU for Windows cannot read Git Bash's fifo; a pipe it can. And Windows
  # counts at once the gigabyte it sets aside for the code it makes. The
  # guest's clock goes by the instructions it ran: by the host's clock it
  # loses most of the kernel's thousand ticks a second there, and a case that
  # waits for the guest by the clock may fail still)
  case " $* " in *' -accel '*|*' -enable-kvm '*) ;; *) set -- -accel tcg,tb-size=192 -icount shift=auto,sleep=on "$@" ;; esac
  cat "$fifo" | qemu-system-x86_64 -kernel "$bin" -m 256 -display none -no-reboot \
    -serial "file:$log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
    $start "$@" -monitor stdio > "$qlog" 2>&1 &
else
  qemu-system-x86_64 -kernel "$bin" -m 256 -display none -no-reboot \
    -serial "file:$log" -device isa-debug-exit,iobase=0xf4,iosize=0x01 \
    $start "$@" -monitor stdio < "$fifo" > "$qlog" 2>&1 &
fi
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
# Is the prompt "> " the last thing in the log? — the kernel shell's, or the
# UEFI firmware's own shell's, which follows it with terminal control
# sequences (ESC [ ...), left out of the comparison
at_prompt() {
  [ -f "$log" ] || return 1
  [ "$(tail -c 16 "$log" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | tail -c 2)" = "> " ]
}
# A prompt seen must stay: the look is taken again a tenth of a second later,
# and the log must not have grown in between. The shell shows a command of
# the start-up file's as it runs it — "> elf COUNT.ELF", to the serial port a
# character at a time — and between the space and the command's first letter
# the log ends with "> ". A look that falls there (the first after Return,
# when the kernel is just taking the key) once took it for the prompt: the
# typer sent what came next at once, and the `startup` case of the suite
# failed (the first whole run of December 11, 2026, on the copy s3).
at_prompt_still() {
  at_prompt || return 1
  n=$(size)
  sleep 0.1
  [ "$(size)" = "$n" ] && at_prompt
}
# The first prompt. Some boots print much before it — the UEFI ones name every
# entry of the firmware's memory map, and a first start shows the help: about
# 18 KB, at the pace the serial port goes (a kilobyte a second, less on a busy
# host) — so the wait goes on while the log still grows, up to three times
# the boot time in all. It is given up when nothing has come for the whole of
# the boot time, as it was when the boot time ran out before: a kernel that
# prints no more prints no prompt. (In the second whole run on s3, December
# 11, 2026, the devload case lost its boot that way: its log ends two lines
# before the end of the help, and no command was typed.)
prompt() {
  i=0; last=-1; quiet=0
  while [ $i -lt $((bq * 3)) ]; do
    alive || return 1
    at_prompt_still && return 0
    n=$(size)
    if [ "$n" = "$last" ]; then quiet=$((quiet + 1)); else quiet=0; fi
    [ $quiet -ge $bq ] && return 1
    last=$n; sleep 0.25; i=$((i + 1))
  done
  return 1
}
# After a command was typed ($before: the log's size before its first key):
# until the kernel has taken it, then until the prompt is back — the command
# has ended. The wait goes on while the command still says something (a
# listing of 700 lines takes half a minute on a slow host) and is given up
# when nothing has come for the whole of the boot time ($1: quarter-seconds).
# A busy kernel that has said nothing for a while is not an idle one: keys
# typed into it overflow its keyboard buffer and are lost (a long listing on
# a slow host once lost a whole command line that way). Until December 17,
# 2026 the wait was given up that long after the command was typed, whatever
# the command did: in one whole run three cases (gzip, room, bkeys) typed
# their next line into a listing still going — the kernel's ring of sixteen
# scancodes kept the first word of it and dropped the rest — and the line
# after that began with that word: `browse browse -l …`.
# A command that prints for ever (a program in a loop) never brings the
# prompt back and never goes quiet: the wait has a bound all the same, the
# run's whole time (tq). Without it the `startup` case of December 20, 2026
# waited more than an hour, its Esc keys never sent.
back() {
  i=0
  while [ $i -lt 40 ] && [ "$(size)" = "$before" ]; do
    alive || return 1
    sleep 0.25; i=$((i + 1))
  done
  i=0; last=-1; quiet=0; all=0
  while alive; do
    at_prompt_still && return 0
    n=$(size)
    if [ "$n" = "$last" ]; then quiet=$((quiet + 1)); else quiet=0; fi
    [ $quiet -ge $1 ] && return 1
    all=$((all + 1))
    [ $all -ge $tq ] && return 1
    last=$n
    sleep 0.25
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
    [A-Z]) echo "shift-$(echo "$1" | tr 'A-Z' 'a-z')" ;;
    *) echo "$1" ;;
  esac
}
type_line() {
  i=0
  # Each key is held 40 ms and released before the next: with the default
  # hold (100 ms) keys would overlap, and the UEFI firmware's shell drops
  # keys that do
  while [ $i -lt ${#line} ]; do
    echo "sendkey $(key "$(printf '%s' "$line" | cut -c $((i + 1)))") 40"
    sleep 0.05
    i=$((i + 1))
  done
}
{
  # A key for what comes before the shell's prompt, the loader's menu: the
  # first line "@menu WORD KEY" of the commands waits until WORD is in the
  # serial log and sends the key then (the menu says when it waits for keys)
  menu=$(grep -m1 '^@menu ' "$cmds" 2>/dev/null)
  if [ -n "$menu" ]; then
    printf '%s\n' "$menu" | {
      read -r tag word mkey
      i=0
      while [ $i -lt 240 ] && alive && ! grep -q -- "$word" "$log" 2>/dev/null; do sleep 0.25; i=$((i + 1)); done
      sleep 0.5
      alive && echo "sendkey $mkey"
    }
  fi
  if [ "${START:-text}" = desktop ] || prompt; then
    # A prompt seen is not a prompt ready (the UEFI shell, for one, counts
    # down before it takes a key): first the screen must go still
    still $((sq * 2))
    while IFS= read -r line || [ -n "$line" ]; do
      [ -z "$line" ] && continue
      cmd=${line#@}
      case "$cmd" in
        *'@BUILD'*)
          pre=${cmd%%@BUILD*}; post=${cmd#*@BUILD}
          cmd="$pre$(np "$shots")$post" ;;
      esac
      case "$line" in
        '@sleep '*) sleep "${line#@sleep }" ;;
        '@type '*)
          # Keys typed into the program, and no Enter after them (the rest
          # of an address is left to Tab, or to a suggestion: "@type TEXT")
          line="${cmd#type }"; type_line; sleep 1 ;;
        '@menu '*) ;;
        '@until '*)
          # Until a word is in the serial log, for the seconds said at most
          # ("@until WORD SECONDS"): something that prints as it goes is met
          # at the stage the word says, not by the clock
          uword=$(printf '%s\n' "$cmd" | cut -d' ' -f2)
          umax=$(printf '%s\n' "$cmd" | cut -d' ' -f3)
          i=0
          while alive && [ $i -lt $(( ${umax:-30} * 4 )) ] && ! grep -q -F -- "$uword" "$log" 2>/dev/null; do
            sleep 0.25
            i=$((i + 1))
          done ;;
        '@run '*)
          # A client of the kernel's servers, on this side of QEMU. The
          # line after it waits until the program has ended (the kernel's
          # answer is what it waits for)
          # (cmd is the line without its "@" and with @BUILD replaced)
          # (The pictures there are so far, for one that reads them)
          cp -u "$shots"/* "$(dirname "$hostlog")/" 2>/dev/null
          QEMU_LOG=$log sh -c "${cmd#run }" </dev/null >> "$hostlog.clients" 2>&1 &
          cpid=$!
          while alive && kill -0 $cpid 2>/dev/null; do sleep 0.25; done
          still $sq ;;
        '@'*) echo "$cmd"; sleep 0.5 ;;
        '!'*)
          # A program that keeps printing never lets the log go still: a
          # short wait, then type
          line=${line#!}
          still $((sq * 4))
          type_line; echo "sendkey ret"
          still $((sq * 4)) ;;
        '~'*)
          # A command that never returns to the prompt (a server, a game):
          # only the log going still says it has started. (The tilde is
          # quoted: bare, the shell would expand it to a home directory.)
          line="${line#\~}"
          before=$(size)
          type_line; echo "sendkey ret"
          still $bq
          alive || break ;;
        *)
          before=$(size)
          type_line; echo "sendkey ret"
          back $bq
          alive || break ;;
      esac
    done < "$cmds"
  fi
  # (Only while QEMU is there to read it)
  alive && echo quit
} > "$fifo"
j=0; while alive && [ $j -lt "$tq" ]; do sleep 0.25; j=$((j + 1)); done
kill $p 2>/dev/null; wait $p 2>/dev/null
rm -f "$fifo"
# The host reads the serial log (and, when QEMU itself misbehaves, its own
# output) after this script ends
cp "$log" "$hostlog" 2>/dev/null
cp "$qlog" "$hostlog.qemu" 2>/dev/null
cp "$shots"/* "$(dirname "$hostlog")/" 2>/dev/null
rm -rf "${shots:?}"
if [ -f "$hostlog.clients" ]; then
  {
    echo
    echo "===== this side of QEMU (the @run programs) ====="
    cat "$hostlog.clients"
  } >> "$hostlog"
fi
rm -f "$hostlog.clients"
# WRITEBACK=1: the disk images the arguments named go back to where they came
# from, written as the guest left them (to be read by something else). Without
# it the guest's writes are dropped with the directory.
if [ "${WRITEBACK:-0}" = 1 ] && [ -f "$argfile.origins" ]; then
  while read -r staged origin; do
    [ -f "$staged" ] && cp "$staged" "$origin" 2>/dev/null
  done < "$argfile.origins"
fi
rm -rf "$local_dir"
rm -f "$log" "$qlog"
exit 0
