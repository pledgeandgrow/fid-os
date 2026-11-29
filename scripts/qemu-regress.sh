#!/bin/bash
# qemu-regress.sh — the regression of Fides OS in QEMU, as a script.
#
# What was verified by hand (the README's "Tests", docs/roadmap.md's first
# item) is typed here instead, case by case, and each case's COM1 log must
# hold what it says. One case is one boot: the QEMU arguments it needs, the
# commands typed at the shell, and what the log must (or must not) hold.
#
# Usage:   bash scripts/qemu-regress.sh [case...]
#          (default: every case; `bash scripts/qemu-regress.sh -l` lists them)
# Environment: FID (default ../p-lang/release/fid(.exe), then fid on PATH),
#   WORK (default build/regress: the kernel, the disk and stick images, one
#   directory of logs per case), BOOT (seconds to wait for the prompt,
#   default 30), NASM (as scripts/build-user.sh finds it). QEMU is found as
#   scripts/qemu-try.sh finds it (in WSL on a Windows host).
#
# A case is defined by three shell functions, `<name>_args`, `<name>_cmds`
# and `<name>_want`: the QEMU arguments (one string), the commands (one per
# line), and the checks (one per line):
#   has:<text>    the log holds the text somewhere
#   line:<text>   a line of the log is exactly the text
#   nore:<text>   the log does not hold the text
#   qemu:<text>   QEMU's own output holds the text (the monitor's answers)
# and by an optional `<name>_prep` that runs before the boot (it makes the
# images the case needs, in WORK).
# A command line starting with "@" or "!" is what it is to qemu-try.sh: a
# monitor command (`@sleep 2`, `@info status`), or a program of the host
# side to run once the kernel waits (`@run python3 .../guest_clients.py
# ...`), or a line typed at what is running ("!spawn 11").
set -u
cd "$(dirname "$0")/.." || exit 2

WORK="${WORK:-build/regress}"
BOOT="${BOOT:-30}"
mkdir -p "$WORK"
here=$(pwd)

# ─── the kernel, and the images ───────────────────────────────────────────
build_kernel() {
  [ -f "$WORK/kernel.bin" ] && return 0
  FID="${FID:-}"
  if [ -z "$FID" ]; then
    for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do
      if [ -x "$f" ]; then FID="$f"; break; fi
    done
    [ -z "$FID" ] && FID="$(command -v fid || true)"
  fi
  [ -n "$FID" ] || { echo "error: no fid (set FID)"; exit 2; }
  "$FID" emit kernel/shell.fd --boot --load 0x1000000 -o "$WORK/kernel.bin" > "$WORK/shell.build.log" 2>&1 \
    || { grep -v '^\[' "$WORK/shell.build.log" | head -20; exit 1; }
  echo "built $WORK/kernel.bin ($(wc -c < "$WORK/kernel.bin") bytes)"
}

# the test disk: PROG.ELF, HIGH.ELF, HELLO.BIN, README.TXT (scripts/mkdisk.sh)
disk_prep() {
  [ -f "$WORK/progdisk.img" ] && return 0
  OUT="$WORK/progdisk.img" bash scripts/mkdisk.sh > "$WORK/mkdisk.log" 2>&1 || { tail -5 "$WORK/mkdisk.log"; return 1; }
}
# the USB stick image through UEFI (scripts/mkusb.sh), with this kernel
stick_prep() {
  disk_prep || return 1
  [ -f "$WORK/usb/fides-os-usb.img" ] && return 0
  KERNEL="$WORK/kernel.bin" OUT="$WORK/usb" bash scripts/mkusb.sh > "$WORK/mkusb.log" 2>&1 || { tail -5 "$WORK/mkusb.log"; return 1; }
}

# ─── the cases ────────────────────────────────────────────────────────────
core_cmds() { cat <<'EOF'
random
fault shell
random
fault thread
threads
run 1
run 3
run 6
run 12
spawn 11
!spawn 11
@sleep 3
jobs
kt
vm
EOF
}
core_want() { cat <<'EOF'
has:random: the clock's jitter
has:[kernel fault] at ip
has:page fault at 0x5000000000 (no page mapped, a write)
has:in a command: the command is dropped
has:The shell is back
has:in a kernel thread: the thread is ended
nore:general protection fault, error
line:Hello from user mode (ring 3)!
has:run: hello exited with 0
has:run: the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it
has:run: the program faulted (general protection fault); the kernel ended it
has:run: the program faulted (page fault at 0x20000 (not allowed, an instruction fetch)); the kernel ended it
has:counter 1:
has:counter 2:
has:pages of the pool free:
has:AbAb
has:CR3: 0x70000
EOF
}

fuzz_cmds() { cat <<'EOF'
run 13
spawn 13
jobs
run 4
run 9
EOF
}
fuzz_want() { cat <<'EOF'
line:fuzz: done; the kernel is still up
nore:inside the kernel's side of its call
nore:[kernel fault]
has:fuzz (1) exited with 0
has:run: heap exited with 0
has:run: files exited with 0
has:pages of the pool free:
EOF
}

files_prep() { disk_prep; }
files_args() { echo "-drive file=progdisk.img,format=raw,if=ide"; }
files_cmds() { cat <<'EOF'
disks
ls
mount ata0 0 rw
mkdir t
echo hello from the disk > t/a.txt
cat t/a.txt
cd t
pwd
ls
cd /
rm t/a.txt
rmdir t
elf PROG.ELF
elf HIGH.ELF
spawn HELLO.BIN
jobs
ls
spawn 14
spawn 15
jobs
EOF
}
files_want() { cat <<'EOF'
has:ata0
line:/ (read-only)
line:PROG.ELF             215 B
has:/ (writable)
has:wrote 21 bytes to t/a.txt
line: hello from the disk
line:/t
line:/t (writable)
line:A.TXT             21 B
has:exited with 7
has:code at 0x400000, data at 0x401000
has:elfhigh: wrote into its data segment
has:page fault at 0x4
has:the kernel ended it
has:HELLO.BIN (3) exited with 0
has:my copy ended with 42; my own marker is still 0
has:my copy ended with 0
has:Hello from user mode (ring 3)!
has:  HELLO.BIN  exited with 0
line:/ (read-only)
line:PROG.ELF             215 B
EOF
}

smap_prep() { disk_prep; }
# The same kernel on a CPU with SMEP and SMAP (-cpu max), with the test
# servers of NETLAB next to QEMU: so the calls that copy to and from a
# program (files, mail, SMS) run with SMAP looking on
smap_args() { echo "-cpu max -drive file=progdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
smap_cmds() { cat <<'EOF'
vm
elf HIGH.ELF
elf HIGH.ELF
spawn HIGH.ELF
run 4
run 9
spawn 9
run 12
spawn 10
EOF
}
smap_want() { cat <<'EOF'
has:SMEP on, SMAP on
has:its stack is at 0x7
has:run: heap exited with 0
has:made by a program in ring 3, through the gate
has:run: files exited with 0
has:(not allowed, an instruction fetch)
has:notify: mail(): SMTP: 10.0.2.2:2525
has:notify: sms(): SMPP: 10.0.2.2:2775
has:notify (5) exited with 0
nore:inside the kernel's side of its call
nore:[kernel fault]
EOF
}

netclients_args() { echo "-netdev user,id=n0 -device e1000,netdev=n0"; }
netclients_cmds() { cat <<'EOF'
dhcp
net
resolve example.com
ping
tcp
mail a@b.c hello
sms 123 456 hi
spawn 10
EOF
}
netclients_want() { cat <<'EOF'
line:DHCP DISCOVER broadcast
has:DHCP OFFER 10.0.2.15 from 10.0.2.2
has:DHCP REQUEST 10.0.2.15
has:DHCP ACK 10.0.2.15
has:Mask 255.255.255.0  gateway 10.0.2.2  name server 10.0.2.3
has:example.com is
has:Reply from 10.0.2.2
has:Recv:
has:mail sent to a@b.c
has:SMS submitted to 456
has:notify (1) exited with 0
EOF
}

netservers_args() { echo "-netdev user,id=n0,hostfwd=tcp:127.0.0.1:8080-:8080,hostfwd=udp:127.0.0.1:9090-:9090 -device e1000,netdev=n0"; }
netservers_cmds() { cat <<EOF
net
udpecho 9090
@run python3 $(clients)/guest_clients.py udp 9090
serve 8080
@run python3 $(clients)/guest_clients.py tcp 8080
@sendkey esc
jobs
EOF
}
netservers_want() { cat <<'EOF'
has:Answered with the same bytes
has:Serving on port 8080 (Esc ends)
has:Connected from 10.0.2.2
has:Asked: GET /hello HTTP/1.0
has:Answered 174 bytes
has:No longer serving
has:udp: OK
has:tcp: OK
has:===== this side of QEMU
EOF
}

usb_args() { echo "-device qemu-xhci -device usb-kbd -device usb-mouse -drive file=progdisk.img,format=raw,if=none,id=stick0 -device usb-storage,drive=stick0"; }
usb_prep() { disk_prep; }
usb_cmds() { cat <<'EOF'
usb
disks
mount usb0 0 rw
mkdir u
echo from the stick > u/s.txt
cat u/s.txt
ls u
EOF
}
usb_want() { cat <<'EOF'
has:a keyboard
has:a mouse
has:a stick or disk
has:usb0
has:/ (writable)
has:wrote 16 bytes to u/s.txt
line: from the stick
line:S.TXT             16 B
EOF
}

sata_args() { echo "-machine q35 -drive file=progdisk.img,format=raw,if=ide"; }
sata_prep() { disk_prep; }
sata_cmds() { cat <<'EOF'
disks
ls
cat readme.txt
EOF
}
sata_want() { cat <<'EOF'
has:sata0
line:PROG.ELF             215 B
has:Fides OS test disk (FAT32, no partition table)
EOF
}

hub_args() { echo "-device qemu-xhci -device usb-hub,id=hub0,port=1 -drive file=progdisk.img,format=raw,if=none,id=stick0 -device usb-storage,port=1.1,drive=stick0"; }
hub_prep() { disk_prep; }
hub_cmds() { cat <<'EOF'
usb
disks
mount usb0 0 rw
mkdir u
echo behind a hub > u/h.txt
cat u/h.txt
EOF
}
hub_want() { cat <<'EOF'
has:a stick or disk
has:1 hubs
has:hub port before its reset 0x101, after 0x103
has:the device behind it came up as
has:usb0, 64 MB
has:FAT32, writable
has:wrote 14 bytes to u/h.txt
line: behind a hub
EOF
}

# The test disks with ext4 volumes (scripts/mkext4.sh, made in WSL where
# mkfs.ext4 is; nothing else needs it): one as mkfs.ext4 makes it by
# default, and a small one with a feature the kernel's reader must refuse
ext4_prep() {
  [ -f "$WORK/ext4disk.img" ] && [ -f "$WORK/ext4inline.img" ] && return 0
  # mk <image> <size in MB> [a feature for mkfs.ext4 -O]
  mk() {
    case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*)
      MSYS_NO_PATHCONV=1 wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e sh "$(wslp "$here/scripts/mkext4.sh")" "$(wslp "$WORK/$1")" "$2" ${3:+"$3"} > "$WORK/mkext4.log" 2>&1 ;;
    *) sh scripts/mkext4.sh "$WORK/$1" "$2" ${3:+"$3"} > "$WORK/mkext4.log" 2>&1 ;;
    esac || { tail -5 "$WORK/mkext4.log"; return 1; }
  }
  mk ext4disk.img 64 || return 1
  mk ext4inline.img 8 inline_data || return 1
}
# (the ATA driver looks at the first drive of its channel only: the second
# volume goes on NVMe, which the kernel numbers before it)
ext4_args() { echo "-drive file=ext4disk.img,format=raw,if=ide -drive file=ext4inline.img,format=raw,if=none,id=nvme0 -device nvme,drive=nvme0,serial=inline0"; }
ext4_cmds() { cat <<'EOF'
disks
ext4
ls
ls docs
cd docs
pwd
ls deep
cd ..
pwd
cat README.TXT
cat readme.txt
cat docs/deep/nested.txt
cat a-long-name-with-many-words.txt
cat many/file599.txt
mkdir x
run 9
mount 0 0 ro
ext4
mount 1 0 ro
ext4
cat mid.txt
EOF
}
ext4_want() { cat <<'EOF'
line:  0 nvme0, 8 MB
line:      0: 64 MB, from block 0, may hold a volume  <- mounted
has:ext4 volume, read-only: blocks of 4096 bytes
line:/ (ext4, read-only)
line:README.TXT                  37 B
line:docs                        <DIR>
line:/docs (ext4, read-only)
line:deep                        <DIR>
line:deep                        <DIR>
line:/docs
line:/
line:Fides OS test disk (ext4, read-only)
line:nested.txt                  5 B
line:deep
line:long
has:line 00299 of the middle file
line:599
has:The ext4 volume is read-only
has:files: the disk's README.TXT, its first line:
has:Fides OS test disk (ext4, read-only)
has:Not a FAT32 or ext4 volume this kernel reads: nothing mounted (it uses features the ext4 reader does not know)
has:ext4: nothing is mounted
has:Mounted: partition 0 of ata0, ext4, read-only
EOF
}

power_args() { echo "-no-shutdown"; }
power_cmds() { printf '%s\n' "acpi" "poweroff" "@info status"; }
power_want() { cat <<'EOF'
has:PM1a_CNT 0x604
has:S5 values
has:Powering off...
qemu:VM status: paused (shutdown)
EOF
}

reset_args() { echo "-no-shutdown -machine q35"; }
reset_cmds() { printf '%s\n' "reboot" "@info status"; }
reset_want() { cat <<'EOF'
has:Resetting...
qemu:VM status: paused (shutdown)
EOF
}

uefi_prep() { stick_prep; }
uefi_args() { echo "-drive file=usb/fides-os-usb.img,format=raw,if=none,id=stick -device usb-storage,drive=stick -netdev user,id=n0 -device e1000,netdev=n0"; }
uefi_cmds() { cat <<'EOF'
boot
disks
ls
dhcp
spawn 1
jobs
EOF
}
uefi_want() { cat <<'EOF'
has:usb0, 65 MB
has:KERNEL.BIN
has:DHCP ACK 10.0.2.15
has:hello (1) exited with 0
has:pages of the pool free:
EOF
}

CASES=(core fuzz files smap netclients netservers usb hub ext4 sata power reset uefi)
[ "${1:-}" = "-l" ] && { printf '%s\n' "${CASES[@]}"; exit 0; }
if [ $# -gt 0 ]; then CASES=("$@"); fi

# ─── the run ──────────────────────────────────────────────────────────────
# QEMU where it is, and this tree as that side sees it (as qemu-try.sh)
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) HOST=windows ;; *) HOST=other ;; esac
QPRE=()
if [ "$HOST" = windows ] && ! command -v qemu-system-x86_64 > /dev/null 2>&1; then
  QPRE=(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e)
fi
wslp() { local p d; p=$(cygpath -m -a "$1"); d=$(printf '%s' "${p:0:1}" | tr 'A-Z' 'a-z'); echo "/mnt/$d${p:2}"; }
if [ ${#QPRE[@]} -gt 0 ]; then CLIENTS=$(wslp "$here/scripts/tests"); else CLIENTS="$here/scripts/tests"; fi

# serial_ok <checks> <log> -> 0 if the log passes; the checks that fail are
# in MISS, one per line (all of them, so that one run tells all that is wrong)
MISS=""
serial_ok() {
  local checks=$1 f=$2 one got bad=""
  [ -f "$f" ] || { MISS="no log"; return 1; }
  got=$(tr -d '\r' < "$f")
  while IFS= read -r one; do
    [ -n "$one" ] || continue
    case "$one" in
      has:*)  case "$got" in *"${one#has:}"*) continue ;; esac ;;
      nore:*) case "$got" in *"${one#nore:}"*) ;; *) continue ;; esac ;;
      line:*) printf '%s\n' "$got" | grep -qaxF -- "${one#line:}" && continue ;;
      qemu:*) tr -d '\r' < "$f.qemu" 2>/dev/null | grep -qaF -- "${one#qemu:}" && continue ;;
      *) ;;
    esac
    bad="$bad
$one"
  done <<< "$checks"
  MISS=${bad#?}
  [ -z "$bad" ]
}

build_kernel || exit 1
# The clients of the kernel's servers: this tree's scripts/tests, by the
# path QEMU's side can read
clients() { echo "$CLIENTS"; }

fail=0
for c in "${CASES[@]}"; do
  want=$("${c}"_want)
  args=""
  type "${c}"_args > /dev/null 2>&1 && args=$("${c}"_args)
  if type "${c}"_prep > /dev/null 2>&1; then
    "${c}"_prep > "$WORK/$c.prep.log" 2>&1 || { echo "FAIL     $c: its images were not made (see $WORK/$c.prep.log)"; fail=$((fail + 1)); continue; }
  fi
  uefi=0
  [ "$c" = uefi ] && uefi=1
  lab=0
  case "$c" in netclients|smap) lab=1 ;; esac
  # One directory per case, holding what the boot names: the kernel, the
  # images, and the logs of this run
  log="$WORK/$c.serial.log"
  rm -rf "$WORK/$c"
  mkdir -p "$WORK/$c"
  cp "$WORK/kernel.bin" "$WORK/$c/"
  [ -f "$WORK/progdisk.img" ] && cp "$WORK/progdisk.img" "$WORK/$c/"
  [ -f "$WORK/ext4disk.img" ] && cp "$WORK/ext4disk.img" "$WORK/$c/"
  [ -f "$WORK/ext4inline.img" ] && cp "$WORK/ext4inline.img" "$WORK/$c/"
  if [ -d "$WORK/usb" ]; then mkdir -p "$WORK/$c/usb"; cp "$WORK/usb/fides-os-usb.img" "$WORK/$c/usb/"; fi
  mapfile -t cmds < <("${c}"_cmds)
  # How long before QEMU is closed (seconds), at most: a case ends by itself
  # once its last command's output is still, so this only matters when the
  # host is busy (the emulator's serial port is the limit: about 1 KB/s,
  # less then). A case that prints much gets more.
  case "$c" in
    core) total=150 ;; fuzz) total=200 ;; files) total=220 ;; smap) total=220 ;;
    netclients) total=170 ;; netservers) total=180 ;; usb|hub) total=140 ;; ext4) total=280 ;; sata) total=100 ;;
    power|reset) total=70 ;; uefi) total=200 ;; *) total=180 ;;
  esac
  # shellcheck disable=SC2086
  WORK="$WORK/$c" BOOT="$BOOT" TOTAL=$total UEFI=$uefi NETLAB=$lab ARGS="$args" bash scripts/qemu-try.sh "${cmds[@]}" > "$WORK/$c.run.log" 2>&1
  mv "$WORK/$c/try.serial.log" "$log" 2>/dev/null
  mv "$WORK/$c/try.serial.log.qemu" "$log.qemu" 2>/dev/null
  if serial_ok "$want" "$log"; then
    echo "ok       $c: $(printf '%s\n' "$want" | grep -c .) checks"
  else
    echo "FAIL     $c: the log does not pass $(printf '%s\n' "$MISS" | grep -c .) of $(printf '%s\n' "$want" | grep -c .) checks:"
    printf '%s\n' "$MISS" | sed 's/^/           /'
    echo "    --- COM1 (the last lines) ---"; tail -c 1200 "$log" 2>/dev/null | tr -d '\r' | sed 's/^/    /'
    fail=$((fail + 1))
  fi
done
echo "regress: $(( ${#CASES[@]} - fail ))/${#CASES[@]} cases ok (logs in $WORK)"
exit $fail
