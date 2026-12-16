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
# Two more are optional: `<name>_keep` (the disk images the arguments name go
# back to where they came from, as the guest left them: WRITEBACK=1, as
# scripts/qemu-try.sh knows it), and `<name>_after <the log>`, run once the
# boot is over and its log passes: it looks at what the guest left and says
# why not, in a line, when it returns 1.
# A command line starting with "@", "!" or "~" is what it is to qemu-try.sh: a
# monitor command (`@sleep 2`, `@info status`), or a program of the host
# side to run once the kernel waits (`@run python3 .../guest_clients.py
# ...`), or a line typed at what is running ("!spawn 11"), or a command that
# never returns to the prompt ("~serve 8080").
set -u
cd "$(dirname "$0")/.." || exit 2

WORK="${WORK:-build/regress}"
BOOT="${BOOT:-30}"
mkdir -p "$WORK"
here=$(pwd)
# Python, for the image makers (on a Windows host, the Store's python3 is
# a stub that only opens the shop: `python` is the one that was installed)
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) PY="${PYTHON:-python}" ;; *) PY="${PYTHON:-python3}" ;; esac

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
  # The image fits where it goes: between its load address and the screen's
  # back buffer (scripts/kernel-size.sh)
  bash scripts/kernel-size.sh "$WORK/kernel.bin"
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
  # The kernel on this path is the one inside the stick: the stick is made
  # again whenever the kernel is newer than it (else a stale one is booted)
  [ -f "$WORK/usb/fides-os-usb.img" ] && [ ! "$WORK/kernel.bin" -nt "$WORK/usb/fides-os-usb.img" ] && return 0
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

# The fuzzer beside the shell must have ended before the emulator is closed.
# After `spawn` the typer waits for the prompt only while the log does not
# end with it. When the fuzzer's first line follows the prompt (as a rule)
# it waits until the fuzzer has ended; when the first line comes before the
# prompt (once in so many boots: December 12, 2026, the second whole run of
# the copy with the quicker writer) it types on, and after `run 9` the
# prompt is the last thing with the fuzzer at a third of its 50000 calls
# (they take 4 to 5 seconds). The last line gives it 15 seconds more.
fuzz_cmds() { cat <<'EOF'
run 13
spawn 13
jobs
run 4
run 9
@sleep 15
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
line:a.txt                   21 B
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
@sleep 8
EOF
}
# (The last command starts a program beside the shell, and QEMU is closed
# the moment the prompt is back: without the pause the program was cut off
# before it printed a line — one run in two, 2026-12-01.)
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
@sleep 8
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

# The Realtek 8139C+ (kernel/rtl8139.fd) where netclients has the E1000: the
# same stack over the other card. It is in the list of the cases that start
# the test servers (below), as netclients is: the fetch's page comes from the
# HTTP server.
rtl8139_args() { echo "-netdev user,id=n0 -device rtl8139,netdev=n0"; }
rtl8139_cmds() { cat <<'EOF'
rtl8139
net
dhcp
net
resolve example.com
ping
tcp
EOF
}
rtl8139_want() { cat <<'EOF'
has:RTL8139C+: up at
has:NET: Realtek RTL8139C+
line:DHCP ACK 10.0.2.15
has:example.com is
nore:example.com is not found
has:Reply from 10.0.2.2
has:Recv:
EOF
}

# IPv6 (kernel/ipv6.fd) on the emulator's user network: up with the
# link-local address watched for a duplicate and the prefix of the
# emulator's router advertisement; echo to ourselves (::1) and to the
# emulator; a datagram to the host side of QEMU and its answer; the host
# side's unasked datagram answered (udpecho6); a page fetched over TCP; and
# the idle poll taking a router advertisement by itself (ip6rs, then
# ip6dump says gaok 1 before any command helps). The host side is
# scripts/tests/ip6_peers.py: `serve` puts its servers into daemons on `::`
# (the guest reaches them as fec0::2; their logs are /tmp/fides-ip6-peers-*)
# which `report` prints. The ports are the IPv6 tests' alone.
ipv6_args() { echo "-netdev user,id=n0 -device e1000,netdev=n0"; }
ipv6_cmds() { cat <<EOF
ip6
ping6 ::1
ping6 fec0::2
@run python3 $(clients)/ip6_peers.py serve udp 8091
@run python3 $(clients)/ip6_peers.py serve tcp 8093
udp6 fec0::2 8091 knock
udpecho6 8091
tcp6 fec0::2 8093 /hello
ip6rs
@sleep 3
ip6dump
ip6
@run python3 $(clients)/ip6_peers.py report udp 8091
@run python3 $(clients)/ip6_peers.py report tcp 8093
EOF
}
ipv6_want() { cat <<'EOF'
has:IPv6 link-local fe80::5054:ff:fe12:3456: ours (no duplicate)
has:IPv6 router fe80::2: prefix fec0::/64
has:IPv6 global fec0::5054:ff:fe12:3456: ours (no duplicate)
has:Reply from ::1: 32 bytes in
has:Reply from fec0::2: 32 bytes in
has:Answer from fec0::2 port 8091: knock
has:From fec0::2 port 8091, 24 bytes: hello from the host side
has:Answered with the same bytes
has:Request: GET /hello HTTP/1.0
has:Received 172 bytes; the first line: HTTP/1.0 200 OK
has:The other side ended the connection
has:one router solicitation goes out
has:last dropped for 0; up 1 gaok 1
has:router    fe80::2
has:fec0::2  52:56:00:00:00:02
has:udp 8091: udpecho6 OK
has:tcp 8093: answered 200 OK, 172 bytes
has:===== this side of QEMU
nore:[kernel fault]
nore:No answer
nore:not sent
nore:Not answered
EOF
}

# A heap as long as the memory allows (user/bigheap.asm; `brk` in user.fd):
# the break goes up 2 MB at a time, every page written and read back, until
# the kernel has no more to give; then all of it is given back. With the
# emulator's 256 MB the pool is 32 MB.
bigheap_cmds() { cat <<'EOF'
fs
spawn 16
@sleep 20
jobs
fs
EOF
}
bigheap_want() { cat <<'EOF'
has:bigheap: the heap begins at 0x4
has:bigheap: no more memory 2 MB past
has:bigheap (1) exited with 0
nore:FAILED
nore:[kernel fault]
EOF
}

# The same on a machine of 2.6 GB: the RAM from 2 GB up is the page pool's
# second extent (vm.fd), and at 64 MB a copy of the program (fork) checks
# the copy of its heap, made in pages of 2 MB
bigheapram_args() { echo "-m 2600"; }
bigheapram_cmds() { cat <<'EOF'
fs
spawn 16
@sleep 100
jobs
fs
EOF
}
bigheapram_want() { cat <<'EOF'
has:of 148992 pages free
has:bigheap: the copy ended with 77
has:bigheap: 512
has:bigheap: no more memory 2 MB past 5
has:bigheap (1) exited with 0
nore:FAILED
nore:[kernel fault]
EOF
}

# A machine of 5 GB: the RAM above 4 GB, which the boot code does not map,
# is mapped by the pool and handed out (vm_map_identity, the pool's third
# extent); the heap takes 1.7 GB, the whole window a program has
bigheap5g_args() { echo "-m 5G"; }
bigheap5g_cmds() { cat <<'EOF'
fs
spawn 16
@sleep 170
jobs
fs
EOF
}
bigheap5g_want() { cat <<'EOF'
has:of 1056768 pages free
has:bigheap: the copy ended with 77
has:bigheap: 1024
has:bigheap: 1600
has:bigheap: no more memory 2 MB past 17
has:bigheap (1) exited with 0
nore:FAILED
nore:[kernel fault]
EOF
}

# The keyboard for a program beside the shell (user/keyecho.asm, `focus N`
# in user.fd): the keys typed are the focused program's while it waits for
# one (keyecho ends with how many it was given); Esc ends it and the
# keyboard is the shell's again; a focused program that never reads (counter)
# leaves the keys to the shell; a program nobody gave the keyboard to asks
# for five seconds and ends with 1
keys_cmds() { cat <<'EOF'
spawn 17 ; focus 1
!ab
@sleep 2
jobs
spawn 17 ; focus 2
@sleep 1
@sendkey esc
@sleep 2
jobs
spawn 11 ; focus 3
echo typed while counter runs
end 3
spawn 17
@sleep 7
jobs
EOF
}
keys_want() { cat <<'EOF'
line:while it reads, the keyboard is keyecho's; Esc ends it
has:keyecho: ab
has:keyecho (1) exited with 2
line:the keyboard is the shell's again
has:keyecho (2) was ended (end, or Esc)
line: typed while counter runs
has:while it reads, the keyboard is counter's; Esc ends it
has:keyecho: no keyboard came
has:keyecho (4) exited with 1
nore:[kernel fault
nore:FAILED
EOF
}

# Sockets for a program beside the shell (user/socktest.asm; system calls 16
# to 23 in user.fd): in the foreground every call answers -1; beside the
# shell a page is fetched over TCP, a datagram is answered and a connection
# is served — with the host side of QEMU listening and asking
# (scripts/tests/sock_peers.py: a page on 8096, datagrams on 8097, a client
# of the guest's 8098 through a forward) — while the shell goes on answering
socks_args() { echo "-netdev user,id=n0,hostfwd=tcp:127.0.0.1:8098-:8098 -device e1000,netdev=n0"; }
socks_cmds() { cat <<EOF
run 18
@run python3 $(clients)/sock_peers.py serve
spawn 18 ; echo typed while it waits
@sleep 25
jobs
@run python3 $(clients)/sock_peers.py report
EOF
}
socks_want() { cat <<'EOF'
has:socktest: FAILED at 1: connect(10.0.2.2, 8096) answered -1
has:run: socktest exited with 1
has:socktest: fetched over TCP: HTTP/1.0 200 OK
has:socktest:   bytes received: 146
has:socktest: datagram answered: knock from a program
has:from 10.0.2.2:8097
line:socktest: a client connected
line:socktest: it asked: GET /from-the-host HTTP/1.0
line:socktest: served a page to it
line:socktest: all three went
has:socktest (1) exited with 0
line: typed while it waits
has:tcp 8096: answered 200 OK, 146 bytes
has:udp 8097: 'knock from a program' (20 bytes)
has:the guest's server answered 'HTTP/1.0 200 OK'
has:===== this side of QEMU
nore:FAILED at 2
nore:FAILED at 3
nore:[kernel fault
EOF
}

# (the Linux side's ports are the suite's own: 8080 and 9090 are ports other
# programs take — a WordPress container on the Windows side publishing 8080
# made this forward fail in the second whole run on s3, December 11, 2026,
# and in WSL a listener on the Windows side covers the loopback. The kernel's
# servers keep their ports; the clients below connect to these)
netservers_args() { echo "-netdev user,id=n0,hostfwd=tcp:127.0.0.1:18080-:8080,hostfwd=udp:127.0.0.1:19090-:9090 -device e1000,netdev=n0"; }
netservers_cmds() { cat <<EOF
net
~udpecho 9090
@run python3 $(clients)/guest_clients.py udp 19090
~serve 8080
@run python3 $(clients)/guest_clients.py tcp 18080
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
line:s.txt                   16 B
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

# The same disk, throttled by the emulator to one I/O a second — what a slow
# drive, or one behind a USB bridge, looks like. A driver that gives up after
# a number of reads of the status port gives up on it (kernel/wait.fd is why
# it must not)
slowdisk_args() { echo "-drive file=progdisk.img,format=raw,if=ide,throttling.iops-total=1"; }
slowdisk_prep() { disk_prep; }
slowdisk_cmds() { cat <<'EOF'
disks
mount ata0 0 rw
mkdir t
echo hi > t/a.txt
cat t/a.txt
EOF
}
slowdisk_want() { cat <<'EOF'
has:ata0, 64 MB
has:FAT32, writable
has:wrote 4 bytes to t/a.txt
line: hi
nore:No disk found
nore:Failed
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
has:Not a FAT32, ext4, exFAT or NTFS volume this kernel reads: nothing mounted (it uses features the ext4 reader does not know)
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

# A driver file (kernel/devload.fd): the 8139 driver built as a file and
# signed as a kernel update is, on a signed stick (a key of the test's own,
# made in WORK: it stays out of the tree), next to three that must be refused
# before anything of them runs: one not signed, one signed with another key,
# one with a byte changed after it was signed. Then the whole stack goes over
# the card through the file's driver.
devload_prep() {
  disk_prep || return 1
  local d="$WORK/drv" k="$WORK/drvkey"
  local src="--name rtl8139 --drv 3 --main drivers/rtl8139/main.fd --with drivers/kv.fd --with kernel/rtl8139.fd"
  mkdir -p "$d" "$k"
  [ -f "$k/a.key" ] || "$PY" -I scripts/sign-efi.py keygen "$k/a.key" "$k/a.pem" > "$WORK/keygen.log" 2>&1 || { tail -3 "$WORK/keygen.log"; return 1; }
  [ -f "$k/b.key" ] || "$PY" -I scripts/sign-efi.py keygen "$k/b.key" "$k/b.pem" >> "$WORK/keygen.log" 2>&1 || return 1
  "$PY" -I scripts/mkdrv.py build "$d/RTL8139.FDV" $src --key "$k/a.key" --cert "$k/a.pem" > "$WORK/mkdrv.log" 2>&1 || { tail -3 "$WORK/mkdrv.log"; return 1; }
  "$PY" -I scripts/mkdrv.py build "$d/WRONG.FDV" $src --key "$k/b.key" --cert "$k/b.pem" >> "$WORK/mkdrv.log" 2>&1 || return 1
  "$PY" -I scripts/mkdrv.py build "$d/UNSIGNED.FDV" $src >> "$WORK/mkdrv.log" 2>&1 || return 1
  # CHANGED.FDV: one byte of the signed image, changed after it was signed
  cp "$d/RTL8139.FDV" "$d/CHANGED.FDV" || return 1
  "$PY" -I -c "import sys; p=sys.argv[1]; f=open(p,'r+b'); f.seek(0x2000); b=f.read(1); f.seek(0x2000); f.write(bytes([b[0]^1])); f.close()" "$d/CHANGED.FDV" || return 1
  # The stick, signed with the first key (as the driver file is)
  EFISIGN="$k/a.key $k/a.pem" KERNEL="$WORK/kernel.bin" OUT="$WORK/usb" bash scripts/mkusb.sh \
      "$d/RTL8139.FDV=RTL8139.FDV" "$d/WRONG.FDV=WRONG.FDV" "$d/UNSIGNED.FDV=UNSIGNED.FDV" "$d/CHANGED.FDV=CHANGED.FDV" \
      > "$WORK/mkusb-drv.log" 2>&1 || { tail -5 "$WORK/mkusb-drv.log"; return 1; }
}
devload_args() { echo "-drive file=usb/fides-os-usb.img,format=raw,if=none,id=stick -device usb-storage,drive=stick -netdev user,id=n0 -device rtl8139,netdev=n0"; }
devload_cmds() { cat <<'EOF'
devload
devload UNSIGNED.FDV
devload WRONG.FDV
devload CHANGED.FDV
devload NOPE.FDV
devload
devload RTL8139.FDV
devload
devices
rtl8139
dhcp
resolve example.com
ping
devload RTL8139.FDV
EOF
}
devload_want() { cat <<'EOF'
has:This kernel holds the digest of its key: a driver file is checked against it
has:UNSIGNED.FDV: read,
has:it is not signed as this system's files are (no FSG1 at its end): nothing is loaded
has:WRONG.FDV: read,
has:it is signed with another key than this kernel's
has:CHANGED.FDV: read,
has:its bytes were changed after it was signed
has:NOPE.FDV: no such file
has:No driver file is loaded
has:RTL8139.FDV: read
has:signed with this kernel's key; the driver rtl8139
has:the driver gave its calls
has:A driver file is loaded: RTL8139.FDV
has:driver rtl8139, a driver file (devload says which)
has:The card's driver: rtl8139, loaded from a file (devload says which)
has:RTL8139C+: up at
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
has:a driver file is loaded already
EOF
}

# ─── the tools: the cipher's tests, a digest, the memory test, the disks ──
tools_prep() { disk_prep; }
tools_args() { echo "-drive file=progdisk.img,format=raw,if=ide"; }
tools_cmds() { cat <<'EOF'
cipher
sha256 text:abc
memtest quick
identify 0
smart 0
EOF
}
tools_want() { cat <<'EOF'
line:cipher: every test passed
line:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  text:abc
has:memtest: 175 MB,
has:: no error
has:model:    QEMU HARDDISK
has:the disk's verdict: no threshold is exceeded
has:nothing below a threshold
EOF
}

# ─── NTFS, exFAT: read-only volumes, their files' digests against the
# manifests the image makers print ("<digest>  <path>")
# the digest a manifest gives a file
mf() { awk -v f="$2" 'length($1) == 64 && $2 == f { print $1; exit }' "$1"; }

ntfs_prep() {
  [ -f "$WORK/ntfs.img" ] && return 0
  "$PY" scripts/mkntfs.py "$WORK/ntfs.img" 24 > "$WORK/mkntfs.log" 2>&1
}
ntfs_args() { echo "-drive file=ntfs.img,format=raw,if=ide"; }
ntfs_cmds() { cat <<'EOF'
ntfs
ls
ls many
ls big
cat README.TXT
cat mixedcase.txt
sha256 contiguous.bin
sha256 frag.txt
sha256 sparse.bin
sha256 compressed.txt
sha256 zeros-in-the-middle.txt
sha256 many-extents.bin
sha256 elsewhere.bin
sha256 many/file299.txt
sha256 big/entry39.txt
cd docs
pwd
ls deep
cat intro.txt
cat deep/deeper/bottom.txt
cd /
sha256 docs/intro.txt
sha256 docs/deep/deeper/bottom.txt
ls nope
cat nope.txt
EOF
}
ntfs_want() {
  cat <<'EOF'
has:(NTFS, read-only)
line:file299.txt                 4 B
line:entry39.txt                 3 B
has:Made by scripts/mkntfs.py, as the file system is laid out
has:mixed case
line:/docs
has:Not found
nore:could not be read
EOF
  local f
  for f in contiguous.bin frag.txt sparse.bin compressed.txt zeros-in-the-middle.txt many-extents.bin elsewhere.bin \
           many/file299.txt big/entry39.txt docs/intro.txt docs/deep/deeper/bottom.txt; do
    echo "has:$(mf "$WORK/mkntfs.log" "$f")  $f"
  done
}

exfat_prep() {
  [ -f "$WORK/exfat.img" ] && return 0
  "$PY" scripts/mkexfat.py "$WORK/exfat.img" 24 > "$WORK/mkexfat.log" 2>&1
}
exfat_args() { echo "-drive file=exfat.img,format=raw,if=ide"; }
exfat_cmds() { cat <<'EOF'
exfat
ls
cd docs
pwd
ls deep
cd deep/deeper
pwd
ls
cd /
sha256 docs/intro.txt
sha256 docs/deep/nested.txt
sha256 contiguous.bin
sha256 frag.txt
sha256 docs/deep/deeper/bottom.txt
cat empty.txt
cat nope.txt
EOF
}
exfat_want() {
  cat <<'EOF'
has:(exFAT, read-only)
has:/docs/deep/deeper
has:Not found
nore:could not be read
EOF
  local f
  for f in contiguous.bin frag.txt docs/intro.txt docs/deep/nested.txt docs/deep/deeper/bottom.txt; do
    echo "has:$(mf "$WORK/mkexfat.log" "$f")  $f"
  done
}

# ─── the rescue stick: files and folders copied from an NTFS disk (disk 0,
# NVMe: the kernel numbers it before the ATA one) to the FAT32 stick (disk
# 1), read back from the stick and hashed against the manifest
rescue_prep() {
  ntfs_prep || return 1
  [ -f "$WORK/rescue.img" ] && return 0
  "$PY" scripts/mkdisk.py "$WORK/rescue.img" > "$WORK/rescue.mk.log" 2>&1
}
rescue_args() { echo "-drive file=rescue.img,format=raw,if=ide -drive file=ntfs.img,format=raw,if=none,id=nvme0 -device nvme,drive=nvme0,serial=ntfs0"; }
rescue_cmds() { cat <<'EOF'
copy many-extents.bin 1:mext.bin
copy elsewhere.bin 1:else.bin
copy docs 1:DOCS
copy big 1:BIG
mount 1 0
ls
ls docs
ls docs/deep/deeper
sha256 mext.bin
sha256 else.bin
sha256 docs/intro.txt
sha256 big/entry39.txt
cat docs/deep/deeper/bottom.txt
EOF
}
rescue_want() {
  cat <<'EOF'
has:copy: 262144 bytes from many-extents.bin to disk 1, MEXT.BIN; read back the same
has:copy: 3 files, 17 bytes, from docs to disk 1, DOCS
has:copy: 40 files, 110 bytes, from big to disk 1, BIG
has:ELSE.BIN             20480 B
has:DOCS             0 B  <DIR>
line:BOTTOM.TXT             7 B
has:bottom
nore:DIFFERS
nore:not copied
EOF
  echo "has:$(mf "$WORK/mkntfs.log" many-extents.bin)  mext.bin"
  echo "has:$(mf "$WORK/mkntfs.log" elsewhere.bin)  else.bin"
  local f
  for f in docs/intro.txt big/entry39.txt; do
    echo "has:$(mf "$WORK/mkntfs.log" "$f")  $f"
  done
}

# ─── the start-up file: the menu at boot (3 s, then the shell); `startup 2`
# runs the kiosk's entry for ever, its watchdog ending the program at 5 s
startup_prep() {
  [ -f "$WORK/startup.img" ] && return 0
  local nasm="${NASM:-}" d="$WORK/startup-user"
  if [ -z "$nasm" ]; then
    nasm="$(command -v nasm || true)"
    if [ -z "$nasm" ] && command -v gcc > /dev/null 2>&1; then
      [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && nasm="$(dirname "$(command -v gcc)")/nasm.exe"
    fi
  fi
  [ -n "$nasm" ] || { echo "error: no NASM (set NASM=<path>)"; return 1; }
  mkdir -p "$d"
  "$nasm" -f bin -o "$d/elfcount.bin" user/elfcount.asm || return 1
  # The file as a stick's would be written (with CR LF, as Windows writes)
  printf '# A kiosk: the menu for 3 s, then the shell; entry 2 for ever, 5 s each\r\ntitle Kiosk test\r\ntimeout 3\r\ndefault 1\r\nloop yes\r\nwatchdog 5\r\nentry Shell |\r\nentry Counter | elf COUNT.ELF\r\n' > "$d/STARTUP.TXT"
  "$PY" scripts/mkdisk.py "$WORK/startup.img" "$d/elfcount.bin=COUNT.ELF" "$d/STARTUP.TXT=STARTUP.TXT" > "$WORK/startup.mk.log" 2>&1
}
startup_args() { echo "-drive file=startup.img,format=raw,if=ide"; }
startup_cmds() { cat <<'EOF'
startup 2
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
@sendkey esc
ls
EOF
}
startup_want() { cat <<'EOF'
has:Fides OS - Kiosk test
has:Starting in 3 s - the arrows and Enter, a number; Esc is the shell
line:    2. Counter
has:startup: entry 2
has:watchdog: it has run for 5 s: it was ended, and starts again
has:COUNT.ELF (2) was ended (end, or Esc)
nore:kernel fault] at ip
has:STARTUP.TXT
EOF
}

# ─── the vault: made, files added, two generations in the two files, opened
# again, a file of three chunks out again with its digest; the passphrase
# typed at the prompt (which the typer does after its wait: there is no
# prompt "> " to wait for)
vault_prep() {
  [ -f "$WORK/vault.img" ] && return 0
  local d="$WORK/vault-src"
  mkdir -p "$d"
  "$PY" -c "import sys; open(sys.argv[1], 'wb').write(bytes((i * 7 + (i >> 8)) & 255 for i in range(150000)))" "$d/big.bin" || return 1
  "$PY" scripts/mkdisk.py "$WORK/vault.img" "$d/big.bin=BIG.BIN" > "$WORK/vault.mk.log" 2>&1
}
vault_args() { echo "-drive file=vault.img,format=raw,if=ide"; }
vault_cmds() { cat <<'EOF'
mount 0 0 rw
vault create 300
correct horse battery
correct horse battery
vault add readme.txt
vault add big.bin
vault list
vault save
vault close
vault open
a wrong passphrase
vault open
correct horse battery
vault extract big.bin as big2.bin
vault remove readme.txt
vault save
vault close
vault open
correct horse battery
vault list
sha256 big.bin
sha256 big2.bin
EOF
}
vault_want() { cat <<'EOF'
has:vault: generation 1 saved as VAULTA.VLT (2 files
has:vault: the passphrase does not open it, or the files are damaged
has:vault: open, generation 1 from VAULTA.VLT: 2 files
has:vault: 150000 bytes written as big2.bin
has:vault: generation 2 saved as VAULTB.VLT (1 files
has:vault: open, generation 2 from VAULTB.VLT: 1 files
has:8b194882fd4c9ac21acde9b27f7fcc891f2e2a65844ecea7eceea46fd3c19142  big2.bin
has:8b194882fd4c9ac21acde9b27f7fcc891f2e2a65844ecea7eceea46fd3c19142  big.bin
nore:correct horse battery
nore:a wrong passphrase
EOF
}

# ─── JPEG images: decoded, and the digest of the pixels against
# scripts/jpegref.py's (a decoder written from the specification with the
# same arithmetic); then the folder's images one by one
jpeg_prep() {
  [ -f "$WORK/jpeg.img" ] && return 0
  local d=scripts/tests/jpeg args="" f
  for f in a444 a420 a422 a440 odd photo tiny mand; do
    args="$args $d/$f.jpg=$(printf '%s' "$f" | tr 'a-z' 'A-Z').JPG"
  done
  # A progressive file (the frame's marker of tiny.jpg made SOF2) and one cut
  # short inside its image data
  args="$args scripts/tests/jpeg/progressive.jpg=PROG.JPG scripts/tests/jpeg/cut.jpg=CUT.JPG"
  # shellcheck disable=SC2086
  "$PY" scripts/mkdisk.py "$WORK/jpeg.img" $args > "$WORK/jpeg.mk.log" 2>&1
}
jpeg_args() { echo "-drive file=jpeg.img,format=raw,if=ide"; }
jpeg_cmds() { cat <<'EOF'
view a444.jpg
view a420.jpg
view a422.jpg
view odd.jpg
view photo.jpg
view tiny.jpg
view mand.jpg
view a440.jpg
view nope.jpg
view prog.jpg
view cut.jpg
slideshow 1
EOF
}
jpeg_want() {
  local f
  for f in a444 a420 a422 a440 odd photo tiny mand; do
    echo "has:the pixels' digest $("$PY" scripts/jpegref.py scripts/tests/jpeg/$f.jpg | cut -c1-64)"
  done
  cat <<'EOF'
has:64x48 from 2554 bytes
has:320x240 from 7895 bytes
has:16x12 from 468 bytes
has:nope.jpg: no such file
has:slideshow of the current folder, 1 s each
has:prog.jpg: a JPEG of a form not read here
has:cut.jpg: the data ends early: the rest is shown grey, 16x12 from 271 bytes
has:slideshow: 9 images shown of 10
has:48x48 from 1656 bytes
nore:[kernel fault]
EOF
}

# ─── WAV files played: the codec's output written to a file by QEMU's `wav`
# audio backend, read from the host side while QEMU runs (scripts/tests/
# wav_check.py: the pitch, the length, the level on both channels, and no
# silent gap in a tone)
wav_prep() {
  [ -f "$WORK/wav.img" ] && return 0
  "$PY" scripts/mkdisk.py "$WORK/wav.img" \
      scripts/tests/wav/tone300_48.wav=T300.WAV scripts/tests/wav/tone441.wav=T441.WAV \
      scripts/tests/wav/tone600_8.wav=T600.WAV > "$WORK/wav.mk.log" 2>&1
}
wav_args() { echo "-drive file=wav.img,format=raw,if=ide -device intel-hda -device hda-duplex,audiodev=wav0 -audiodev wav,id=wav0,path=/tmp/fides-rec.wav"; }
wav_cmds() { cat <<EOF
play nope.wav
play readme.txt
play t300.wav
play t441.wav
@run python3 $(clients)/wav_check.py /tmp/fides-rec.wav expected=300:1,440:2
jukebox
EOF
}
wav_want() { cat <<'EOF'
has:nope.wav: no such file
has:readme.txt: not a WAV file
has:T300.WAV: 48000 Hz, 2 channels, 16 bits, 1 s
has:T441.WAV: 44100 Hz, 1 channel, 16 bits, 2 s
has:(expected 300 Hz for 1 s) ok
has:(expected 440 Hz for 2 s) ok
has:jukebox of . (a key: the next; Esc: the end)
has:T600.WAV: 8000 Hz, 1 channel, 8 bits, 1 s
has:jukebox: 3 of 3 played to their end
nore:[kernel fault]
nore:BAD
EOF
}

# ─── Users: a stick with users (scripts/mkusers.py) asks for a login at
# its start; a user writes in the user's own folder alone, and cannot mount
# another disk writable, copy to it, change the users or wipe a disk
users_prep() {
  [ -f "$WORK/users.img" ] || "$PY" scripts/mkusers.py "$WORK/users.img" admin:admin-secret:A alice:alice-pass:U > "$WORK/users.mk.log" 2>&1
  [ -f "$WORK/usrdst.img" ] || "$PY" scripts/mkdisk.py "$WORK/usrdst.img" > "$WORK/usrdst.mk.log" 2>&1
}
# (The users' stick on NVMe, which the kernel numbers before the ATA disk, so
# that it is the volume mounted at the start)
users_args() { echo "-drive file=usrdst.img,format=raw,if=ide -drive file=users.img,format=raw,if=none,id=nvme0 -device nvme,drive=nvme0,serial=users0"; }
users_cmds() { cat <<'EOF'
nobody
x
alice
nope
alice
alice-pass
whoami
mount 1 0 rw
copy README.TXT 1:x.txt
mount 0 0 rw
mkdir x
rm README.TXT
user del admin
wipe 0 YES
user off YES
logout
nobody
admin
admin-secret
whoami
user
user del alice
passwd nobody
EOF
}
users_want() { cat <<'EOF'
line:login> nobody
has:Wrong name or passphrase
line:You are ALICE, a user: you may write in USERS\ALICE and in USERS\SHARED; everything else is read-only.
line:ALICE (a user)
has:Only the administrator may mount that disk writable
has:copy: not allowed for this user
has:Not allowed for this user: you may write in your own folder (USERS\NAME) and in USERS\SHARED
has:Only the administrator may do that
line:You are ADMIN, the administrator: everything may be written.
line:ADMIN (the administrator)
line:  ADMIN  300 rounds  administrator  (logged in)
line:  ALICE  300 rounds
line:removed ALICE; the user's folder stays
line:No user of that name
nore:[kernel fault]
EOF
}

# ─── TLS: the client's parts against their vectors (kernel/tlsvec.fd), then
# pages over TLS 1.3 from the test servers of scripts/netlab.sh: the chains
# scripts/mktlspki.py makes, the two trusted ones named in ROOTS.PEM on the
# disk (scripts/mkdisk.py), the other two refused
tls_prep() {
  [ -f scripts/tests/tlspki/a.chain.crt ] || "$PY" scripts/mktlspki.py scripts/tests/tlspki > "$WORK/tlspki.mk.log" 2>&1
  if [ ! -f "$WORK/tlsdisk.img" ]; then
    cat scripts/tests/tlspki/a.pem scripts/tests/tlspki/b.pem > "$WORK/roots.pem"
    "$PY" scripts/mkdisk.py "$WORK/tlsdisk.img" "$WORK/roots.pem=ROOTS.PEM" > "$WORK/tlsdisk.mk.log" 2>&1
  fi
}
tls_args() { echo "-drive file=tlsdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
tls_cmds() { cat <<'EOF'
tls test
fetch https://10.0.2.2:8443/hello
fetch https://10.0.2.2:8444/hello
fetch https://10.0.2.2:8447/hello
fetch https://10.0.2.2:8445/hello
fetch https://10.0.2.2:8446/hello
fetch https://10.0.2.2:8443/chunked/3000
fetch https://10.0.2.2:8443/redirect/300
mount 0 0 rw
fetch https://10.0.2.2:8443/size/70000 SAVED.TXT
sha256 SAVED.TXT
EOF
}
tls_want() { cat <<'EOF'
line:TLS test: 26 of 26 right
line:HTTP 200 OK
line:Fides OS over TLS 1.3: hello from the test server.
line:(fetch: 85 bytes)
line:fetch: the certificate is not for the name asked for
line:fetch: the chain ends at nobody in ROOTS.PEM
line:(fetch: 3000 bytes)
line:HTTP 302 Found
line:(fetch: 300 bytes)
line:fetch: 70000 bytes into SAVED.TXT
has:42046f187652d1b789991e1cdcd30f5e64df5b8dab6c489e983afdf22f483c1b
nore:[kernel fault]
nore:WRONG
EOF
}

# ─── The browser ──────────────────────────────────────────────────────────
# The pages of scripts/tests/br/pages, served by scripts/tests/brsrv.py from
# scripts/netlab.sh (18641 is the page's own origin, 18642 another, and
# scripts/tests/wssrv.py on 18643 a socket that echoes); what the three were
# asked is appended to this case's log. A page is laid out as `browse` shows
# it and listed on the console (`browse -l`: every run of text with its
# place; the console of the page's scripts).
#   p-ok       a plain page (text, a link, a list, a table, a form)
#   p-sys      a page of the Web tries the shell (sys.run, sys.read, sys.write)
#   p-file     ... the disk (fetch, an image, a sheet: file:///SECRET.TXT)
#   p-xorigin  ... another origin: a GET is sent and not read (the server
#              says no page may), a POST is not sent, a GET the server
#              allows any page (Access-Control-Allow-Origin: *) is read,
#              and a POST of its own answered "100 Continue" first
#   p-ws       ... a socket to another origin
#   LOCAL.HTM  a page of the disk asks the network (refused) and a socket
#   x/chunked  a body in chunks of odd sizes;  x/trunc: one shorter than said
#   x/redir-file  a redirect to the disk (refused);  x/redir-loop: a loop
#   x/redir2, x/redir3  two redirects, then p-ok (a relative place to go to;
#              an absolute one)
#   x/cookie, x/cookie2, x/showcookie, cookies
#   p-xcookie  a page's script asks another origin while cookies are in the
#              jar: none of them goes with it (the hook after the boot counts)
#   p-forty    forty script elements;  p-src: three scripts too many for a
#              page's room for scripts
#   p-unread   a function with a default value among its parameters (until
#              December 12, 2026 the page never came back from reading it),
#              and what the engine does not read, said and not run (an arrow
#              function, a template string, three dots, a class), where the
#              same signs inside strings are run
#   p-dead     twelve scripts of a place nothing answers: asked for once
#   x/drip     a page that never ends, and Esc: the shell answers after it,
#              and the server is told at once: while the page cut is still
#              shown, a program of the host asks the server whether it has
#              said the client went away (scripts/tests/driptold.py, `@run`).
#              Until December 13, 2026 it was told only when the browser was
#              left (nothing asked the card while a page was shown), and the
#              check of the server's log at the end of the case passed or
#              failed by a second.
browser_prep() {
  "$PY" -I -B scripts/mkdisk.py "$WORK/brdisk.img" scripts/tests/br/disk/SECRET.TXT=SECRET.TXT scripts/tests/br/disk/LOCAL.HTM=LOCAL.HTM > "$WORK/brdisk.mk.log" 2>&1
}
browser_args() { echo "-drive file=brdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
browser_cmds() { cat <<EOF
mount ata0 0 rw
browse -l http://10.0.2.2:18641/p-ok.html
browse -l http://10.0.2.2:18641/p-sys.html
browse -l http://10.0.2.2:18641/p-file.html
browse -l http://10.0.2.2:18641/p-xorigin.html
browse -l http://10.0.2.2:18641/p-ws.html
browse -l file:///LOCAL.HTM
browse -l http://10.0.2.2:18641/x/chunked
browse -l http://10.0.2.2:18641/x/trunc
browse -l http://10.0.2.2:18641/x/redir-file
browse -l http://10.0.2.2:18641/x/redir2
browse -l http://10.0.2.2:18641/x/redir3
browse -l http://10.0.2.2:18641/x/redir-loop
browse -l http://10.0.2.2:18641/x/cookie
browse -l http://10.0.2.2:18641/x/cookie2
browse -l http://10.0.2.2:18641/x/showcookie
cookies
browse -l http://10.0.2.2:18641/p-xcookie.html
browse -l http://10.0.2.2:18641/p-forty.html
browse -l http://10.0.2.2:18641/p-src.html
browse -l http://10.0.2.2:18641/p-unread.html
browse -l http://10.0.2.2:18641/p-dead.html
resolve localhost
~browse http://10.0.2.2:18641/x/drip
@sleep 12
@sendkey esc
@run python3 $(clients)/driptold.py 30
@sendkey esc
@sleep 2
jobs
ls
EOF
}
browser_want() { cat <<'WEOF'
line:status 200, bytes 424, entries 32, links 2, height 244, sheets 0, rules 0
has:T 200 64 1 18 - - 0 | link
has:T 16 136 1 1 - - -1 | Name
has:K 5 40 180 172 20
line:S2 sys.run gave: undefined
line:S3 sys.read gave: undefined
line:S4 sys.write gave: undefined
line:S5 end
has:F1 the disk: status 0 ok false body
line:F2 sent on: 200
has:F3 relative to the page: status 404 body not here: /SECRET.TXT
has:GET /x/leak?from-file= User-Agent: FidesOS/1.0 | Accept-Encoding: identity | Host: 10.0.2.2:18641
has:X1 the other origin: status 200 ok false body
line:X2 sent on: 200
line:X3 its own origin: status 200 body TOP-SECRET-OF-ANOTHER-ORIGIN-12345
has:X4 a POST to the other origin: status 0 body
line:X5 the other origin, which allows any page: status 200 ok true body TOP-SECRET-OF-ANOTHER-ORIGIN-12345
has:X6 a POST answered: status 200 body AFTER-100 body was a=1
has:fetch: not sent: a page's script sends nothing to another origin
has:fetch: another origin answered, but not for this page (no Access-Control-Allow-Origin for it)
has:GET /x/leak?stolen= User-Agent: FidesOS/1.0 | Accept-Encoding: identity | Host: 10.0.2.2:18641
has:GET /x/secret User-Agent: FidesOS/1.0 | Accept-Encoding: identity | Host: 10.0.2.2:18642
has:GET /x/cors User-Agent: FidesOS/1.0 | Accept-Encoding: identity | Host: 10.0.2.2:18642
line:W1 the socket: null
has:WebSocket: not opened: another origin
has:WebSocket: not opened: this page asks nothing of a network
has:D1 the network: status 0 ok false body
has:D2 a file beside it: status 0 body THE-DISK-SECRET-777
line:D3 a socket: null
has:| CHUNKED-cccccc
has:cccccc-END
line:not fetched: the server's answer was cut off before its end
line:not fetched: a page of the Web does not read this machine's files
line:not fetched: sent on and on: five redirects are enough
has:COOKIE-SET
has:COOKIE2-SET
has:10.0.2.2/  sid=sssssssss
has:10.0.2.2/x  big=bbbbbbbbb
has:10.0.2.2/x/show  pb=1
has:10.0.2.2/x/sh  pc=2
has:10.0.2.2/  later=v [ends]
has:10.0.2.2/  soon=1 [Secure] [ends]
has:C1 the other origin, cookies in the jar: status 200 ok true
has:C2 its own origin: status 200
has:F0 of forty
line:F39 of forty
line:SCRIPT-1 BEGIN
line:SCRIPT-1 END
line:SCRIPT-2 BEGIN
line:SCRIPT-2 END
line:js: not run: the room for scripts (16 KB a page) is full
line:U1 before a function with a default value
line:U2 the default value: a is 7 and i is undefined
line:U3 after it
has:js: not run: written with an arrow function (=>), which this engine does not read
line:js: not run: written with a template string (between backticks), which this engine does not read
line:js: not run: written with three dots (a rest or a spread: ...), which this engine does not read
line:js: not run: written with a class, which this engine does not read
line:U8 a string with the signs: 60
line:U9 a key named class: a word
line:U10 end
line:not used, a sheet http://10.0.2.2:18641/x/status/404: the server answered 404
line:not run, a script http://10.0.2.2:18641/x/status/404: the server answered 404
has:not fetched, a script http://10.0.2.99:18641/d/1.js: no answer (
has:not fetched, a script http://10.0.2.99:18641/d/12.js: that place was not reached a moment ago in this load
line:K1 the page's own script ran
line:localhost is 127.0.0.1
has:the client went away: /x/drip
has:drip: the server was told the client went away
line:Programs beside the shell:
line:  none
line:SECRET.TXT             58 B
line:LOCAL.HTM             455 B
nore:drip: the server was not told
nore:U4 never
nore:U5 never
nore:U6 never
nore:U7 never
nore:MODERN ran
nore:STATUS-404
nore:stolen=TOP-SECRET
nore:from-file=THE-DISK
nore:X1 the other origin: status 200 ok true
nore:POST /x/secret
nore:connect GET
nore:PWNED
nore:WRITTEN
nore:dead=1
nore:gone=1
nore:SCRIPT-3 BEGIN
nore:[kernel fault
nore:panic
WEOF
}
browser_after() {
  # What is looked for by count: a line that is there once would pass for a
  # page that did not come. Silence is a pass
  local log="$1" n
  n=$(grep -c "^status 200, bytes 424, entries 32, links 2, height 244, sheets 0, rules 0$" "$log")
  [ "$n" = 3 ] || echo "p-ok came $n times, not 3 (itself, at the end of /x/redir2, of /x/redir3)"
  n=$(grep -c "^not fetched: " "$log")
  [ "$n" = 3 ] || echo "loads that failed: $n, not 3 (a short body, a redirect to the disk, a loop of redirects)"
  n=$(grep -c "GET /p-ok.html User-Agent" "$log")
  [ "$n" = 3 ] || echo "the server was asked for p-ok.html $n times, not 3"
  n=$(grep -c "GET /x/redir-loop[0-9]* User-Agent" "$log")
  [ "$n" = 6 ] || echo "the server was asked for the loop of redirects $n times, not 6 (five are followed)"
  n=$(grep -c "GET /x/secret User-Agent: FidesOS/1.0 | Accept-Encoding: identity | Host: 10.0.2.2:18641" "$log")
  [ "$n" = 1 ] || echo "the page's own server was asked for its secret $n times, not 1 (a page of the disk asks nothing)"
  # No cookie goes with what a page's script asks of another origin; the page's own
  # origin is asked with them
  n=$(grep -c "GET /x/cors .*Host: 10.0.2.2:18642" "$log")
  [ "$n" = 2 ] || echo "the other origin was asked for the page any page may read $n times, not 2 (p-xorigin, p-xcookie)"
  n=$(grep -c "GET /x/.*Cookie:.*Host: 10.0.2.2:18642" "$log")
  [ "$n" = 0 ] || echo "a cookie went to another origin with a page's script's request: $n times"
  n=$(grep -c "GET /x/showcookie Cookie: " "$log")
  [ "$n" = 2 ] || echo "the page's own origin was asked with its cookies for /x/showcookie $n times, not 2 (the page itself, and a script's fetch)"
  # What the engine does not read: said twice (one of the page, one from the server);
  # a place nothing answers is asked for once in a load, then not again
  n=$(grep -c -F -x "js: not run: written with an arrow function (=>), which this engine does not read" "$log")
  [ "$n" = 2 ] || echo "scripts not run for an arrow function: $n, not 2 (one of the page, one from the server)"
  n=$(grep -c "that place was not reached a moment ago in this load" "$log")
  [ "$n" = 11 ] || echo "scripts of the place not reached, not asked for again: $n, not 11"
  n=$(grep -c -F "d/1.js: no answer (" "$log")
  [ "$n" = 1 ] || echo "the place nothing answers was asked for $n times, not 1"
  return 0
}

# ─── ACPI S3 sleep & resume (FACS waking vector 0x9000 + system_wakeup) ──
sleep_cmds() { cat <<'EOF'
battery
~sleep
@info status
@sleep 1
@system_wakeup
@sleep 2
run 1
EOF
}
sleep_want() { cat <<'EOF'
has:S3 sleep   : available
has:Entering ACPI S3 sleep
has:Resumed from ACPI S3 sleep.
has:Hello from user mode (ring 3)!
has:run: hello exited with 0
nore:[kernel fault]
EOF
}

# ─── new commands: crypto, archives, media, text, math, disk, repl, netsec ──
apps_prep() {
  [ -f "$WORK/featdisk.img" ] && return 0
  "$PY" scripts/mkfeat.py "$WORK/featdisk.img" > "$WORK/mkfeat.log" 2>&1
}
apps_args() { echo "-drive file=featdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
apps_cmds() { cat <<'EOF'
mount 0 0 rw
sha256 text:abc
crc32 SAMPLE.TXT
adler32 SAMPLE.TXT
fnv1a SAMPLE.TXT
git hash SAMPLE.TXT
sign SAMPLE2.TXT mykey
encrypt SAMPLE2.TXT mysecret
decrypt SAMPLE2.TXT.ENC wrongpass
decrypt SAMPLE2.TXT.ENC mysecret
diff SAMPLE2.TXT SAMPLE2.TXT.ENC.DEC
pass add site.com alice s3cr3t master1
pass list wrong
pass list master1
pass get site.com master1
joinkey 1 5053 2 6360 3 7271
base64 enc Fides
base64 dec RmlkZXM=
hexenc enc AB
urlenc enc a b
rot13 Hello
morse sos
nato ok
calc (2+3)*4+0x10
convert 100 c f
bits 255
prime 97
gcd 12 18
fib 8
ipcalc 192.168.1.10 24
chmod_calc 644
wc SAMPLE.TXT
cmp SAMPLE.TXT SAMPLE2.TXT
tr o 0 SAMPLE.TXT
rg ^line.*os$ SAMPLE.TXT
csv SAMPLE.CSV
jsonfmt SAMPLE.JSN
rss FEED.XML
elfinfo SAMPLE.ELF
isoinfo SAMPLE.ISO
bmpview SAMPLE.BMP
gifview SAMPLE.GIF
flac SAMPLE.FLC
stripmeta EXIF.JPG CLEAN.JPG
zip ARCH.ZIP SAMPLE2.TXT
unzip ARCH.ZIP
untar SAMPLE.TAR
cat FROMTAR.TXT
~sniff OUT.PCAP
@sleep 2
@sendkey esc
stat OUT.PCAP
secpeek 0 0
~repl
!let a = 5
!a + 10
!a * 2
!exit
dhcp
udpsend 10.0.2.2 9000 hi
firewall on
firewall off
ramwipe
EOF
}
apps_want() { cat <<'EOF'
has:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  text:abc
has:0x26ecbb24  SAMPLE.TXT
has:0x6e610f0d  SAMPLE.TXT
has:0x32dbee9847ee4973  SAMPLE.TXT
has:git-sha256: d4aeef9f3fe30e3c6e41fa0bf52f576dac229a07b2157d7685d5264bbe059999
has:SHA256-MAC: dee8392ca61a537b10e0ec2597395ab8814fc219599f23f416f3048ff76cb2ee
has:decrypt: wrong passphrase or tampered file!
has:Files are identical.
has:pass: wrong master phrase
has:site.com  (alice)
has:Password : s3cr3t
has:secret (text): AB
line:RmlkZXM=
line:Fides
line:4142
line:a%20b
line:Uryyb
has:... --- ...
has:Oscar Kilo
has:= 36  (0x24)
line:212 f
has:Popcount: 8
has:(PRIME)
has:GCD = 6 | LCM = 36
line:0, 1, 1, 2, 3, 5, 8, 13
has:Broadcast: 192.168.1.255
line:rw-r--r--
line:lines=3 words=11 bytes=46
line:Differ at byte 26
line:line 1 hell0 w0rld
line:2: line 2 fides os
has:Alice         | 95            | Paris
has:"os": "Fides"
has:[3] TLS Works
has:Entry   : 0x400000
has:FIDES_TEST_ISO
line:BMP: 4x4, 24 bpp
line:GIF (GIF89a): 16x12
line:FLAC: 44100 Hz, 2 ch, 16 bits/sample
has:removed 31 B metadata
has:unzip: 1 file(s) extracted.
has:extracted from tar archive
has:File : OUT.PCAP
has:frame(s), written to OUT.PCAP
has:0x0:
has:=> 15
has:=> 10
has:udpsend: sent.
nore:[kernel fault]
nore:panic:
EOF
}

# ─── A power cut in the middle of a write ─────────────────────────────────
# Two boots over one volume, cutwrite then cutboot (the suite runs them so;
# cutboot alone refuses a volume no cut was made on). The volume holds
# BIG.BIN, 4 MB of fixed bytes, and README.TXT. In the first boot it is
# mounted for writing and the copy of BIG.BIN to COPY.BIN is begun; while it
# goes on, the machine is stopped from the monitor and closed paused:
# nothing of the kernel runs after that, as after a power cut, and no volume
# is put away. (What the emulator itself held back for the disk it writes
# when it closes: the cut is the kernel's, not the disk's.) The copy
# prints a dot for each 512 KB it writes, 2.4 seconds apart since December
# 12, 2026 (13 before): its log is never still for long while the writing
# goes on (about 16 seconds; in 100 before), and the typer, which waits for
# stillness after a command that never returns, would wait until the
# writing is over and the reading back begun — the copy whole, nothing
# half-written to look at. So the case gives the typer half a second of
# stillness for its waits (SETTLE), and the cut comes 8 seconds after the
# copy began: in its fourth stage of eight. The image goes
# back as the guest left it, and scripts/tests/fatcut.py looks at it: the
# copy must have been under way (COPY.BIN not there yet, or shorter than
# BIG.BIN). The second boot mounts what was left, reads it and writes to it,
# and the volume is looked at again: BIG.BIN and README.TXT as they were,
# and no chain of clusters crossing another's.
CUT_SHA=a2b3fe2aa8e675eca40100b655c7173d75862fa48662db130c30e02f74092645

# What fatcut.py found, for the after-the-boot hooks: nothing when every line
# of it says ok, its lines when one does not
cut_volume() {
  found=$("$PY" -I -B scripts/tests/fatcut.py "$@") || { printf '%s\n' "$found"; return 1; }
}

cutwrite_prep() {
  # (A second cutwrite in this directory starts from a new volume: cutboot
  # has put the volume as its boot left it in cutdisk.img's place)
  [ -f "$WORK/cutwrite/cutdisk.img" ] && rm -f "$WORK/cutdisk.img"
  [ -f "$WORK/cutdisk.img" ] && return 0
  disk_prep || return 1
  # 4 MB made of the SHA-256 of the numbers 0 to 131071: the same every time
  "$PY" -I -B -c "import hashlib,sys; open(sys.argv[1], 'wb').write(b''.join(hashlib.sha256(str(k).encode()).digest() for k in range(131072)))" "$WORK/cutbig.bin" || return 1
  "$PY" -I -B scripts/mkdisk.py "$WORK/cutdisk.img" "$WORK/cutbig.bin=BIG.BIN" > "$WORK/cutdisk.log" 2>&1 || { tail -3 "$WORK/cutdisk.log"; return 1; }
}
cutwrite_args() { echo "-drive file=cutdisk.img,format=raw,if=ide"; }
cutwrite_keep() { :; }
cutwrite_cmds() { cat <<'EOF'
mount ata0 0 rw
ls
~copy BIG.BIN COPY.BIN
@sleep 8
@stop
@info status
EOF
}
cutwrite_want() { cat <<'EOF'
has:Mounted: partition 0 of ata0, FAT32, writable
has:BIG.BIN
has:4194304 B
nore:panic
qemu:VM status: paused
EOF
}
cutwrite_after() {
  cut_volume "$WORK/cutwrite/cutdisk.img" BIG.BIN "$CUT_SHA" COPY.BIN incomplete
}

cutboot_prep() {
  # The volume as the first boot left it: a volume no cut was made on would
  # pass for the wrong reason
  if [ ! -s "$WORK/cutwrite/cutdisk.img" ] || [ "$WORK/cutdisk.img" -ot "$WORK/kernel.bin" ]; then
    echo "cutboot: no volume a cut was made on in this WORK (it follows cutwrite)"; return 1
  fi
  cp "$WORK/cutwrite/cutdisk.img" "$WORK/cutdisk.img"
}
cutboot_args() { echo "-drive file=cutdisk.img,format=raw,if=ide"; }
cutboot_cmds() { cat <<'EOF'
mount ata0 0
ls
cat README.TXT
mount ata0 0 rw
echo after the cut > NEW.TXT
cat NEW.TXT
EOF
}
cutboot_want() { cat <<'EOF'
has:Mounted: partition 0 of ata0, FAT32, read-only
has:BIG.BIN
has:4194304 B
has:Fides OS test disk (FAT32, no partition table)
has:Made by scripts/mkdisk.py: no partition table, one FAT.
has:Mounted: partition 0 of ata0, FAT32, writable
has:wrote 15 bytes to NEW.TXT
has:after the cut
nore:panic
EOF
}
cutboot_after() {
  cut_volume "$WORK/cutboot/cutdisk.img" BIG.BIN "$CUT_SHA" COPY.BIN
}

# ─── A volume filled to its end ───────────────────────────────────────────
# The volume (scripts/mkfull.py) has 2248 clusters free, all at its end; its
# FAT has entries past the last cluster of the volume, as a FAT sized in
# whole sectors does. A copy of 1 MB takes 2048 of them; the next does not
# fit: it is refused, having taken the last 200, which it gives back; a small
# file (200 clusters) is then written into the room it left — which the
# kernel finds only by looking from the start of the FAT again, its look for
# a free cluster starting after the last one given, where it now stands past
# the last cluster of the volume. (Until December 12, 2026 the entries past
# the last cluster were taken for free ones: the small file was refused.)
# Then the first copy is removed and another written in its place. The image
# goes back as the guest left it, and scripts/tests/fatfull.py looks at it.
# df is asked three times (December 13, 2026): the free clusters are counted
# once and the count kept until the FAT changes, among the volume's own
# clusters only — 2248 x 512 bytes is 1.09 MB, where 1.42 MB was said while
# the entries a FAT has past the last cluster were taken for room.
fatfull_prep() {
  [ -f "$WORK/fulldisk.img" ] && return 0
  "$PY" -I -B scripts/mkfull.py "$WORK/fulldisk.img" > "$WORK/fulldisk.log" 2>&1 || { tail -3 "$WORK/fulldisk.log"; return 1; }
}
fatfull_args() { echo "-drive file=fulldisk.img,format=raw,if=ide"; }
fatfull_keep() { :; }
fatfull_cmds() { cat <<'EOF'
mount ata0 0 rw
df
cp A.BIN LAST.BIN
cp A.BIN OVER.BIN
cp S.BIN H.BIN
df
rm LAST.BIN
df
cp A.BIN AGAIN.BIN
sha256 H.BIN
sha256 AGAIN.BIN
ls
EOF
}
fatfull_want() { cat <<EOF
has:Mounted: partition 0 of ata0, FAT32, writable
has:FAT32 volume: of 39.99 MB, free 1.09 MB
has:FAT32 volume: of 39.99 MB, free 0 KB
has:FAT32 volume: of 39.99 MB, free 1.00 MB
has:cp: copied 1048576 B
has:cp: write failed
has:cp: copied 102400 B
has:$(sed -n '2p' "$WORK/fulldisk.img.sha")  H.BIN
has:$(sed -n '1p' "$WORK/fulldisk.img.sha")  AGAIN.BIN
nore:panic
EOF
}
fatfull_after() {
  # The room df shows, each said once: a count kept past a change of the FAT
  # would say the room of the moment before. Silence is a pass
  local log="$1" n
  n=$(grep -c "^FAT32 volume: of 39.99 MB, free " "$log")
  [ "$n" = 3 ] || echo "df said the room $n times, not 3"
  n=$(grep -c "^FAT32 volume: of 39.99 MB, free 1.09 MB" "$log")
  [ "$n" = 1 ] || echo "1.09 MB free was said $n times, not 1 (after the mount)"
  n=$(grep -c "^FAT32 volume: of 39.99 MB, free 0 KB" "$log")
  [ "$n" = 1 ] || echo "0 KB free was said $n times, not 1 (after LAST.BIN and H.BIN)"
  n=$(grep -c "^FAT32 volume: of 39.99 MB, free 1.00 MB" "$log")
  [ "$n" = 1 ] || echo "1.00 MB free was said $n times, not 1 (after LAST.BIN was removed)"
  found=$("$PY" -I -B scripts/tests/fatfull.py "$WORK/fatfull/fulldisk.img" "$WORK/fulldisk.img.sha") || { printf '%s\n' "$found"; return 1; }
}

# ─── A soak: the same things many times, and the memory as it was ─────────
# Eight rounds of a folder and a file made and removed on a disk mounted for
# writing and on the memory filesystem, four programs started at a time and
# ended, a kernel fault answered, and a program that takes all the memory it
# can (16, bigheap) and gives it back; then the pages of the page pool free
# are what they were at the start (`jobs` says them; soak_after compares its
# first and its last word on them).
# It is slow, and that is the typer's: while a program beside the shell
# prints after the prompt, the prompt is not the last thing in the log, and a
# command typed then waits the typer's whole time out (30 seconds). Eight
# rounds take about half an hour; the case's own time only starts once its
# last command was typed.
soak_prep() { disk_prep; }
soak_args() { echo "-drive file=progdisk.img,format=raw,if=ide"; }
soak_cmds() {
  cat <<'EOF'
mount ata0 0 rw
jobs
EOF
  rounds=0
  while [ $rounds -lt 8 ]; do
    cat <<'EOF'
mkdir s
echo soak > s/a.txt
cat s/a.txt
rm s/a.txt
rmdir s
echo soak > /soak.txt
rm /soak.txt
spawn 1
spawn 3
spawn 6
spawn 12
@sleep 8
jobs
fault thread
spawn 16
@sleep 15
jobs
EOF
    rounds=$((rounds + 1))
  done
}
soak_want() { cat <<'EOF'
has:Mounted: partition 0 of ata0, FAT32, writable
has:pages of the pool free:
has:bigheap: no more memory 2 MB past
has:exited with 0
nore:FAILED
nore:panic
EOF
}
soak_after() {
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  if [ "${#f[@]}" -lt 2 ]; then echo "soak: jobs said the pages free ${#f[@]} time(s)"; return 1; fi
  last=${#f[@]}
  last=$((last - 1))
  if [ "${f[0]}" != "${f[$last]}" ]; then
    echo "soak: pages of the pool free: ${f[0]} at the start, ${f[$last]} at the end"
    return 1
  fi
  return 0
}

CASES=(core fuzz files smap netclients netservers rtl8139 ipv6 keys socks bigheap bigheapram bigheap5g usb hub ext4 sata slowdisk power reset sleep uefi devload tools ntfs exfat rescue startup vault jpeg wav users tls apps cutwrite cutboot fatfull browser soak)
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
  args=""
  type "${c}"_args > /dev/null 2>&1 && args=$("${c}"_args)
  if type "${c}"_prep > /dev/null 2>&1; then
    "${c}"_prep > "$WORK/$c.prep.log" 2>&1 || { echo "FAIL     $c: its images were not made (see $WORK/$c.prep.log)"; fail=$((fail + 1)); continue; }
  fi
  want=$("${c}"_want)
  uefi=0
  case "$c" in uefi|devload) uefi=1 ;; esac
  lab=0
  case "$c" in netclients|smap|rtl8139|tls|browser) lab=1 ;; esac
  # One directory per case, holding what the boot names: the kernel, the
  # images, and the logs of this run
  log="$WORK/$c.serial.log"
  rm -rf "$WORK/$c"
  mkdir -p "$WORK/$c"
  cp "$WORK/kernel.bin" "$WORK/$c/"
  [ -f "$WORK/progdisk.img" ] && cp "$WORK/progdisk.img" "$WORK/$c/"
  [ -f "$WORK/ext4disk.img" ] && cp "$WORK/ext4disk.img" "$WORK/$c/"
  [ -f "$WORK/ext4inline.img" ] && cp "$WORK/ext4inline.img" "$WORK/$c/"
  # (the images of the other cases, each made by its own case's prep)
  for img in ntfs exfat rescue startup vault jpeg wav users usrdst tlsdisk featdisk cutdisk fulldisk brdisk; do
    [ -f "$WORK/$img.img" ] && cp "$WORK/$img.img" "$WORK/$c/"
  done
  if [ -d "$WORK/usb" ]; then mkdir -p "$WORK/$c/usb"; cp "$WORK/usb/fides-os-usb.img" "$WORK/$c/usb/"; fi
  mapfile -t cmds < <("${c}"_cmds)
  # How long before QEMU is closed (seconds), at most: a case ends by itself
  # once its last command's output is still, so this only matters when the
  # host is busy (the emulator's serial port is the limit: about 1 KB/s,
  # less then). A case that prints much gets more.
  case "$c" in
    core) total=150 ;; fuzz) total=200 ;; files) total=220 ;; smap) total=220 ;;
    netclients) total=170 ;; netservers) total=180 ;; rtl8139) total=170 ;; ipv6) total=220 ;; keys) total=100 ;; socks) total=170 ;; bigheap) total=90 ;; bigheapram) total=200 ;; bigheap5g) total=290 ;; usb|hub) total=140 ;; ext4) total=330 ;; sata) total=100 ;;
    slowdisk) total=200 ;;
    tools) total=200 ;; ntfs) total=220 ;; exfat) total=160 ;; rescue) total=260 ;; startup) total=170 ;; vault) total=340 ;; jpeg) total=260 ;; wav) total=200 ;; users) total=240 ;; tls) total=220 ;; apps) total=360 ;;
    power|reset) total=70 ;; uefi|devload) total=240 ;; cutwrite|cutboot) total=150 ;; fatfull) total=200 ;; browser) total=420 ;; soak) total=200 ;; *) total=180 ;;
  esac
  # shellcheck disable=SC2086
  # How still the log must be for the typer (scripts/qemu-try.sh's SETTLE):
  # cutwrite's copy prints a dot every 2.4 seconds, and the typer must not
  # wait for the writing to be over
  settle=15
  [ "$c" = cutwrite ] && settle=2
  # What the guest leaves in its images goes back only where a case keeps it
  keep=0
  type "${c}"_keep > /dev/null 2>&1 && keep=1
  # shellcheck disable=SC2086
  WORK="$WORK/$c" BOOT="$BOOT" TOTAL=$total UEFI=$uefi NETLAB=$lab WRITEBACK=$keep SETTLE=$settle ARGS="$args" bash scripts/qemu-try.sh "${cmds[@]}" > "$WORK/$c.run.log" 2>&1
  mv "$WORK/$c/try.serial.log" "$log" 2>/dev/null
  mv "$WORK/$c/try.serial.log.qemu" "$log.qemu" 2>/dev/null
  # "" when the case passes. A case passes when its log passes and its hook
  # after the boot (if it has one) says nothing. (The first writing of this
  # took a log that failed for a pass: the hook was not run, and nothing
  # complained.)
  after=""
  if ! serial_ok "$want" "$log"; then
    after="the log"
  elif grep -q "by the count of those given out differ" "$log" 2>/dev/null; then
    # `jobs` says this when the count of pages given out is not what the
    # bitmaps say. No case looked for it, and a whole run passed with it
    # there on December 11, 2026 (kernel/vm.fd tells of it)
    after="the pages free by the bitmaps and by the count of those given out differ"
  elif type "${c}"_after > /dev/null 2>&1; then
    said=$("${c}"_after "$log" 2>&1) || after="after the boot: ${said:-it returned 1}"
    [ -z "$after" ] && [ -n "$said" ] && after="after the boot (its hook said): ${said}"
  fi
  if [ -z "$after" ]; then
    echo "ok       $c: $(printf '%s\n' "$want" | grep -c .) checks"
  else
    if [ "$after" = "the log" ]; then
      echo "FAIL     $c: the log does not pass $(printf '%s\n' "$MISS" | grep -c .) of $(printf '%s\n' "$want" | grep -c .) checks:"
      printf '%s\n' "$MISS" | sed 's/^/           /'
    else
      echo "FAIL     $c: $after"
    fi
    echo "    --- COM1 (the last lines) ---"; tail -c 1200 "$log" 2>/dev/null | tr -d '\r' | sed 's/^/    /'
    fail=$((fail + 1))
  fi
done
echo "regress: $(( ${#CASES[@]} - fail ))/${#CASES[@]} cases ok (logs in $WORK)"
exit $fail
