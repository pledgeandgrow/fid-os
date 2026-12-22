#!/bin/bash
# qemu-boot-test.sh — build the kernels with fid and boot them under QEMU.
#
# `fid emit <kernel> --boot` writes a Multiboot kernel (Multiboot 1 and 2
# headers, the switch to long mode, page tables, GDT, IDT: the compiler's
# boot code), which `qemu-system-x86_64 -kernel` boots directly, no GRUB.
# Each kernel's COM1 output must pass every check below.
#
#   minimal      exactly "Hello from Fides OS!"
#   shell        the banner, the end of the command list, and the shell
#                prompt "> " as the LAST thing on COM1: the kernel ran
#                every init function and is waiting for a command. (The
#                banner alone is printed before any init runs, so it only
#                proves the boot code.)
#   shell-input  the same kernel, typed at through the PS/2 keyboard (QEMU
#                monitor `sendkey`): `echo hi` must print " hi" and `mem`
#                the memory map and a timer tick count above 0, so the
#                keyboard and timer interrupts and the command loop run
#   shell-user   ring 3: a program runs, one that writes into kernel memory
#                faults and is ended, and cli is refused the same way
#   shell-spawn  a program beside the shell (a process of its own, with its
#                address space): it runs, ends, and the shell is back
#
# Usage:   bash scripts/qemu-boot-test.sh [minimal|shell|shell-input]...
#          (default: minimal shell)
# Environment: FID (default ../p-lang/release/fid, then fid on PATH),
#   QEMU (default qemu-system-x86_64; on a Windows host without it on the
#   PATH the kernel runs in WSL, distro WSL_DISTRO or the default one),
#   TIMEOUT (seconds, default 60), LOAD (default 0x1000000),
#   BUILD=0 to boot the binaries in build/ as they are, RUN=0 to build only,
#   SELFTEST=1 to check the COM1 matcher on built-in samples.
# Exit status: the number of kernels that failed (2: setup error).
set -u
cd "$(dirname "$0")/.." || exit 2

TIMEOUT="${TIMEOUT:-60}"
BUILD="${BUILD:-1}"
RUN="${RUN:-1}"
# The kernel image goes at 16 MB (docs/architecture.md, "Memory Layout")
LOAD="${LOAD:-0x1000000}"
QEMU="${QEMU:-qemu-system-x86_64}"
mkdir -p build

KERNELS=("$@")
[ ${#KERNELS[@]} = 0 ] && KERNELS=(minimal shell)

# the source each kernel is built from, and its binary (the Makefile's names)
src_of() { case "$1" in shell-input|shell-user|shell-spawn) echo shell ;; *) echo "$1" ;; esac; }
bin_of() { case "$1" in shell) echo build/kernel.bin ;; *) echo "build/$1.bin" ;; esac; }

# expected COM1 output, one check a line, every one must hold (CR dropped):
#   exact:<text>  the whole log (one trailing newline allowed)
#   has:<text>    text somewhere in the log
#   line:<text>   a line of the log is exactly <text>
#   re:<regex>    a line matches the extended regular expression
#   ends:<text>   the log ends with <text> (trailing newlines dropped)
expect_of() {
  case "$1" in
    minimal) printf '%s\n' "exact:Hello from Fides OS!" ;;
    shell)   printf '%s\n' "has:Fides OS v0.1" "line:  cat     - read file" "ends:> " ;;
    shell-input)
             printf '%s\n' "has:Fides OS v0.1" "line:> echo hi" "line: hi" \
               "line:Memory: kernel at 0x100000" "re:^Timer ticks: [1-9][0-9]*$" "ends:> " ;;
    shell-user)
             # ring 3: a program runs, one that writes into kernel memory
             # faults and is ended, and cli is refused the same way
             printf '%s\n' "line:Hello from user mode (ring 3)!" \
               "line:run: hello exited with 0" \
               "line:run: the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it" \
               "line:run: the program faulted (general protection fault); the kernel ended it" \
               "ends:> " ;;
    shell-spawn)
             # a process: beside the shell, in an address space of its own.
             # (Its lines come while the next command is being typed, so
             # they are looked for in the whole log, not as lines of it.)
             printf '%s\n' "has:Hello from user mode (ring 3)!" \
               "has:hello (1) exited with 0" "line:  1  hello  exited with 0" "ends:> " ;;
    *)       echo "" ;;
  esac
}

# the keys a kernel gets typed (QEMU sendkey names)
keys_of() {
  case "$1" in
    shell-input) echo "e c h o spc h i ret m e m ret" ;;
    shell-user)  echo "r u n spc 1 ret r u n spc 3 ret r u n spc 6 ret" ;;
    shell-spawn) echo "s p a w n spc 1 ret j o b s ret" ;;
    *)           echo "" ;;
  esac
}

# serial_ok <expect> <log file> -> 0 if the log matches; the first check
# that fails is in $SERIAL_MISS
SERIAL_MISS=""
serial_ok() {
  local e="$1" f="$2" got one
  SERIAL_MISS="no log"
  [ -f "$f" ] || return 1
  got=$(tr -d '\r' < "$f")
  while IFS= read -r one; do
    [ -n "$one" ] || continue
    SERIAL_MISS="$one"
    case "$one" in
      exact:*) [ "$got" = "${one#exact:}" ] || return 1 ;;
      has:*)   case "$got" in *"${one#has:}"*) ;; *) return 1 ;; esac ;;
      line:*)  printf '%s\n' "$got" | grep -qaxF -- "${one#line:}" || return 1 ;;
      re:*)    printf '%s\n' "$got" | grep -qaE -- "${one#re:}" || return 1 ;;
      ends:*)  case "$got" in *"${one#ends:}") ;; *) return 1 ;; esac ;;
      *)       return 1 ;;
    esac
  done <<< "$e"
  SERIAL_MISS=""
  return 0
}

if [ "${SELFTEST:-0}" = 1 ]; then
  t=$(mktemp -d); bad=0
  printf 'Hello from Fides OS!\r\n' > "$t/a"; serial_ok "exact:Hello from Fides OS!" "$t/a" || { echo "selftest: exact with CRLF"; bad=1; }
  printf 'Hello from Fides OS!\nmore\n' > "$t/b"; serial_ok "exact:Hello from Fides OS!" "$t/b" && { echo "selftest: exact accepted extra output"; bad=1; }
  printf 'boot\nFides OS v0.1 (x86-64)\n> ' > "$t/c"; serial_ok "has:Fides OS v0.1" "$t/c" || { echo "selftest: has"; bad=1; }
  printf 'Fides OS v0.0\n' > "$t/d"; serial_ok "has:Fides OS v0.1" "$t/d" && { echo "selftest: has accepted a wrong banner"; bad=1; }
  serial_ok "has:x" "$t/none" && { echo "selftest: missing log accepted"; bad=1; }
  sh_ok=$(expect_of shell); in_ok=$(expect_of shell-input)
  printf 'Fides OS v0.1\r\n\r\nCommands:\r\n  cat     - read file\r\n\r\n> ' > "$t/e"
  serial_ok "$sh_ok" "$t/e" || { echo "selftest: shell rejected a good boot ($SERIAL_MISS)"; bad=1; }
  printf 'Fides OS v0.1\n\nCommands:\n  cat     - read file\n\nLoading user program from sector 1...\n' > "$t/f"
  serial_ok "$sh_ok" "$t/f" && { echo "selftest: shell accepted a boot that never reached the prompt"; bad=1; }
  [ "$SERIAL_MISS" = "ends:> " ] || { echo "selftest: wrong miss reported: $SERIAL_MISS"; bad=1; }
  printf 'Fides OS v0.1\n> echo hi\n hi\n> mem\n\nMemory: kernel at 0x100000\nTimer ticks: 161\n> ' > "$t/g"
  serial_ok "$in_ok" "$t/g" || { echo "selftest: shell-input rejected a good session ($SERIAL_MISS)"; bad=1; }
  printf 'Fides OS v0.1\n> echo hi\n hi\n> mem\n\nMemory: kernel at 0x100000\nTimer ticks: 0\n> ' > "$t/h"
  serial_ok "$in_ok" "$t/h" && { echo "selftest: shell-input accepted a timer that never ticked"; bad=1; }
  printf 'Fides OS v0.1\n> echo hi\n> mem\n\nMemory: kernel at 0x100000\nTimer ticks: 7\n> ' > "$t/i"
  serial_ok "$in_ok" "$t/i" && { echo "selftest: shell-input accepted an echo that printed nothing"; bad=1; }
  [ "$(src_of shell-input)" = shell ] && [ "$(bin_of shell)" = build/kernel.bin ] && [ "$(bin_of minimal)" = build/minimal.bin ] \
    && [ -n "$(keys_of shell-input)" ] && [ -z "$(keys_of shell)" ] || { echo "selftest: src_of/bin_of/keys_of"; bad=1; }
  rm -rf "$t"
  [ $bad = 0 ] && echo "qemu-boot-test selftest: ok"
  exit $bad
fi

FID="${FID:-}"
if [ -z "$FID" ] && [ "$BUILD" = 1 ]; then
  for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
    if [ -x "$f" ]; then FID="$f"; break; fi
  done
  [ -z "$FID" ] && FID="$(command -v fid || true)"
  [ -n "$FID" ] || { echo "error: no fid (set FID)"; exit 2; }
fi

# QEMU runs where it is: natively, or inside WSL on a Windows host that has
# it only there. The boot is one sh script so that the poll and the kill of
# QEMU happen on the same side as QEMU.
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows ;; *) HOST=other ;; esac
QPRE=()
if [ "$HOST" = windows ] && ! command -v "$QEMU" > /dev/null 2>&1; then
  command -v wsl > /dev/null 2>&1 || { echo "error: no $QEMU and no WSL (set QEMU=<path>)"; exit 2; }
  QPRE=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e)
fi
# a host path as WSL sees it (C:/x/y -> /mnt/c/x/y)
wslp() { local p d; p=$(cygpath -m -a "$1"); d=$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z'); echo "/mnt/$d${p:2}"; }
hostp() { if [ ${#QPRE[@]} -gt 0 ]; then wslp "$1"; else echo "$1"; fi; }

BOOT_SH='bin=$1; log=$2; t=$3; q=$4; keys=$5; rm -f "$log"; p=
# settled: up to t s, until there is output and it has not grown for 2 s
settled() {
  i=0; last=-1; still=0
  while [ $i -lt $((t * 2)) ]; do
    kill -0 $p 2>/dev/null || return 1
    n=0; [ -f "$log" ] && n=$(wc -c < "$log")
    if [ "$n" -gt 0 ] && [ "$n" = "$last" ]; then still=$((still + 1)); [ $still -ge 4 ] && return 0; else still=0; fi
    last=$n; sleep 0.5; i=$((i + 1))
  done
  return 1
}
# prompt: up to t s, until the log ends with the shell prompt "> "
prompt() {
  i=0
  while [ $i -lt $((t * 2)) ]; do
    kill -0 $p 2>/dev/null || return 1
    [ -f "$log" ] && [ "$(tail -c 2 "$log")" = "> " ] && return 0
    sleep 0.5; i=$((i + 1))
  done
  return 1
}
set -- -kernel "$bin" -m 256 -display none -no-reboot -serial "file:$log" \
  -fw_cfg name=opt/org.fides/start,string=text \
  -device isa-debug-exit,iobase=0xf4,iosize=0x01
if [ -z "$keys" ]; then
  "$q" "$@" -monitor none < /dev/null > "$log.qemu" 2>&1 &
  p=$!
  settled
else
  fifo=$(mktemp -u); mkfifo "$fifo" || exit 1
  "$q" "$@" -monitor stdio < "$fifo" > "$log.qemu" 2>&1 &
  p=$!
  {
    if prompt; then
      for k in $keys; do echo "sendkey $k"; sleep 0.2; done
      settled
    fi
    echo quit
  } > "$fifo"
  j=0; while kill -0 $p 2>/dev/null && [ $j -lt 20 ]; do sleep 0.5; j=$((j + 1)); done
  rm -f "$fifo"
fi
kill $p 2>/dev/null; wait $p 2>/dev/null; exit 0'

fail=0
built=" "; badsrc=" "
[ ${#QPRE[@]} -gt 0 ] && echo "qemu:     $QEMU (in WSL)"
for k in "${KERNELS[@]}"; do
  want=$(expect_of "$k")
  [ -n "$want" ] || { echo "FAIL $k: no expected output known for it"; fail=$((fail + 1)); continue; }
  src=$(src_of "$k")
  bin=$(bin_of "$src")
  case "$badsrc" in *" $src "*) echo "FAIL $k: build of kernel/$src.fd failed"; fail=$((fail + 1)); continue ;; esac
  if [ "$BUILD" = 1 ] && case "$built" in *" $src "*) false ;; *) true ;; esac; then
    rm -f "$bin"
    . scripts/fid-env.sh
    if ! "$FID" emit "kernel/$src.fd" --boot --load "$LOAD" -o "$bin" > "build/$src.build.log" 2>&1 || [ ! -s "$bin" ]; then
      echo "FAIL $k: build"; grep -v '^\[' "build/$src.build.log" | head -20 | sed 's/^/    /'
      badsrc="$badsrc$src "; fail=$((fail + 1)); continue
    fi
    # The kernel's image fits where it goes (scripts/kernel-size.sh)
    if [ "$src" = shell ]; then
      out=$(bash scripts/kernel-size.sh "$bin" 2>&1) || { echo "FAIL $k: $out"; badsrc="$badsrc$src "; fail=$((fail + 1)); continue; }
      echo "$out"
    fi
    built="$built$src "
    echo "built    $src: $(wc -c < "$bin") bytes -> $bin"
  fi
  [ -f "$bin" ] || { echo "FAIL $k: no $bin (build it first, or run without BUILD=0)"; fail=$((fail + 1)); continue; }
  [ "$RUN" = 1 ] || continue
  log="build/$k.serial.log"
  rm -f "$log"
  MSYS_NO_PATHCONV=1 "${QPRE[@]}" sh -c "$BOOT_SH" sh "$(hostp "$bin")" "$(hostp "$log")" "$TIMEOUT" "$QEMU" "$(keys_of "$k")"
  if serial_ok "$want" "$log"; then
    echo "ok       $k: COM1 passes $(printf '%s\n' "$want" | grep -c .) checks"
  else
    echo "FAIL     $k: COM1 does not match \"$SERIAL_MISS\" within ${TIMEOUT}s"
    echo "    --- COM1 ---"; head -c 2000 "$log" 2>/dev/null | tr -d '\r' | sed 's/^/    /'
    sed 's/^/    qemu: /' "$log.qemu" 2>/dev/null | head -5
    fail=$((fail + 1))
  fi
done
echo "boot-test: $(( ${#KERNELS[@]} - fail ))/${#KERNELS[@]} kernels ok"
exit $fail
