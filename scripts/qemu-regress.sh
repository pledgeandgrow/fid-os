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
#   PRIVNET=1 gives each network case a network of its own (scripts/netns.sh),
#   so that two runs at the same time do not share the servers' ports.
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
  # (scripts/fid-env.sh: what the compiler is told for the kernel)
  . scripts/fid-env.sh
  # The hole only shrinks: no module gains the memory grant (scripts/physmem-grants.txt)
  "$PY" -B scripts/capability-audit.py --check || { echo "error: the kernel was not built (the memory grant: scripts/physmem-grants.txt)"; exit 1; }
  "$PY" -B scripts/gen-service-program.py --check || { echo "error: the kernel was not built (a program in it is not of its sources)"; exit 1; }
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
  # (nor is the signed stick devload_prep leaves there an unsigned one: in a
  # whole run `install` was given it, and failed)
  [ -f "$WORK/usb/fides-os-usb.img" ] && [ ! -f "$WORK/usb-signed" ] && [ ! "$WORK/kernel.bin" -nt "$WORK/usb/fides-os-usb.img" ] && return 0
  KERNEL="$WORK/kernel.bin" OUT="$WORK/usb" bash scripts/mkusb.sh > "$WORK/mkusb.log" 2>&1 || { tail -5 "$WORK/mkusb.log"; return 1; }
  rm -f "$WORK/usb-signed"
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
fault shell
fault shell
fault shell
fault shell
jobs
kt
vm
fb
fb bench
fb uc
fb bench
fb wc
fb bench
fb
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
nore:the program faulted inside the kernel's side of its call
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
has:write-combining: on, 3072 KB from 0x
has:PAT: 0x7010600070106
has:fb: the display's pages uncached, as the firmware left them
has: ms each (write-combining off)
has:fb: the display's pages write-combined
has:fb bench: 
has: ms each (write-combining on)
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
has:code at 0x5000000, data at 0x5001000
has:elfhigh: wrote into its data segment
has:page fault at 0x5000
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
tls roots
dhcp
spawn 1
jobs
EOF
}
# The stick carries what it works on its own with since December 22, 2026:
# ROOTS.PEM and FONT.TTF (assets/), and the kernel reads the whole of the
# first (the number is what assets/roots/ROOTS.PEM holds: scripts/mkroots.py
# check says it; change the two lines when the store is made again). The
# program that reads the roots is number 1 (services/secure/), hello is 2
uefi_want() { cat <<'EOF'
has:usb0, 65 MB
has:KERNEL.BIN
has:ROOTS.PEM
has:FONT.TTF
has:roots in ROOTS.PEM: 146 trusted
has:DHCP ACK 10.0.2.15
has:hello (2) exited with 0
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
  # Firmware (kernel/fwload.fd): three files of random bytes under Linux's
  # long names, their list made and signed with the same key by
  # scripts/mkfw.py; the third changed after the list was made
  local fs="$WORK/fwsrc" fo="$WORK/fwout"
  rm -rf "$fs" "$fo"; mkdir -p "$fs/rtl_nic"
  "$PY" -I -c "import os,sys; d=sys.argv[1]; [open(os.path.join(d,n),'wb').write(os.urandom(s)) for n,s in (('rtl_nic/rtl8125b-2.fw',5000),('iwlwifi-cc-a0-77.ucode',70000),('rtl_nic/rtl8168h-2.fw',3000))]" "$fs" || return 1
  "$PY" -I scripts/mkfw.py build "$fs" "$fo" --key "$k/a.key" --cert "$k/a.pem" > "$WORK/mkfw.log" 2>&1 || { tail -3 "$WORK/mkfw.log"; return 1; }
  "$PY" -I -c "import sys; p=sys.argv[1]; f=open(p,'r+b'); f.seek(100); b=f.read(1); f.seek(100); f.write(bytes([b[0]^1])); f.close()" "$fo/RTL8168H.FW" || return 1
  # The stick, signed with the first key (as the driver file is); the mark
  # tells stick_prep that it is not the unsigned one
  : > "$WORK/usb-signed"
  EFISIGN="$k/a.key $k/a.pem" KERNEL="$WORK/kernel.bin" OUT="$WORK/usb" bash scripts/mkusb.sh \
      "$d/RTL8139.FDV=RTL8139.FDV" "$d/WRONG.FDV=WRONG.FDV" "$d/UNSIGNED.FDV=UNSIGNED.FDV" "$d/CHANGED.FDV=CHANGED.FDV" \
      "$fo/FIRMWARE.LST=FIRMWARE/FIRMWARE.LST" "$fo/IWLWIFIC.UCO=FIRMWARE/IWLWIFIC.UCO" \
      "$fo/RTL8125B.FW=FIRMWARE/RTL8125B.FW" "$fo/RTL8168H.FW=FIRMWARE/RTL8168H.FW" \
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
fw check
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
has:Firmware (FIRMWARE/FIRMWARE.LST): signed with this kernel's key, 3 file(s)
has:IWLWIFIC.UCO: 70000 bytes, given
has:RTL8125B.FW: 5000 bytes, given
has:RTL8168H.FW: 3000 bytes, its SHA-256 is not the list's: refused
EOF
}

# ─── the installer ────────────────────────────────────────────────────────
# `install` puts the system on one of the machine's disks: the stick (made
# by stick_prep, unsigned, this kernel in it) through OVMF, and beside it a
# second, blank disk of 256 MB (IDE; the kernel's AHCI driver has it, as
# sata0, disk 1). Without YES nothing is written: the first line is tried
# without it, and only the warning must come. With YES the six steps are
# said, the two files of an unsigned stick are copied and read back the
# same (and, since December 22, 2026, ROOTS.PEM and FONT.TTF, which every
# stick has), the files of a signed stick are said left out, and the last lines
# say how the machine is started from the disk. The image goes back as the
# guest left it, and scripts/tests/install.py reads it (the protective
# MBR, the GPT and its CRC32s, the two partitions, a FAT32 boot sector on
# each volume). The second case, `installed`, boots that disk alone: the
# firmware starts the loader on it, the loader the kernel, the shell
# answers from the disk's own volume, and a file written on the data
# partition and read back proves the volume usable.
install_prep() {
  stick_prep || return 1
  [ -f "$WORK/blank.img" ] && return 0
  "$PY" -I -B -c "import sys; f=open(sys.argv[1],'wb'); [f.write(bytes(1048576)) for i in range(256)]; f.close()" "$WORK/blank.img" || return 1
}
install_args() { echo "-drive file=usb/fides-os-usb.img,format=raw,if=none,id=stick -device usb-storage,drive=stick -drive file=blank.img,format=raw,if=ide"; }
install_keep() { :; }
install_cmds() { cat <<'EOF'
disks
install 1
~install 1 YES
@until one-time 240
@sleep 3
disks
@sleep 5
EOF
}
install_want() { cat <<'EOF'
has:  0 usb0, 65 MB
has:  1 sata0, 256 MB
has:install: everything on disk 1 (sata0, 256.00 MB) will be erased: type the line again with YES at its end
has:install: 1. A GPT on the disk
has:install: 2. The partitions are in: an EFI system partition of 64 MB (slot 1), the rest of the disk one data partition (slot 2)
has:install: 3. The EFI system partition made a FAT32 volume
has:install: 4. The files copied from usb0, the volume the system was started from
has:install: EFI/BOOT/BOOTX64.EFI copied, 
has:install: KERNEL.BIN copied,
has:install: EFI/BOOT/FIDES.CER is not on the stick (a signed one has it): left out
has:install: ROOTS.PEM copied,
has:install: FONT.TTF copied,
has:install: 5. Every file read back from the disk and compared with its source
has:install: EFI/BOOT/BOOTX64.EFI read back, the same in every byte
has:install: KERNEL.BIN read back, the same in every byte
has:install: ROOTS.PEM read back, the same in every byte
has:install: FONT.TTF read back, the same in every byte
has:install: 6. The data partition made a FAT32 volume
has:install: done. Fides OS is on disk 1
has:the firmware's one-time boot menu
has:The stick may be taken out
has:  1: 64 MB, from block 2048, may hold a volume
has:  2: 190 MB, from block 133120
nore:THE COPY DIFFERS
nore:panic
EOF
}
install_after() {
  # (A hook says nothing when all is well: its output would be the case's
  # failing line. scripts/tests/install.py says what it looked at only when
  # one of its checks does not hold.)
  local found
  found=$("$PY" -I -B scripts/tests/install.py "$WORK/install/blank.img" 2048 131072) || { printf '%s\n' "$found"; return 1; }
}

installed_prep() {
  # The disk as `install` left it in this WORK (it follows install)
  if [ ! -s "$WORK/install/blank.img" ] || [ "$WORK/install/blank.img" -ot "$WORK/kernel.bin" ]; then
    echo "installed: no disk an install made in this WORK (it follows install)"; return 1
  fi
  cp "$WORK/install/blank.img" "$WORK/blank.img"
}
installed_args() { echo "-drive file=blank.img,format=raw,if=ide"; }
installed_cmds() { cat <<'EOF'
disks
mount 0 1
ls
tls roots
mount 0 2 rw
echo written on the installed system > NOTE.TXT
cat NOTE.TXT
@sleep 3
EOF
}
installed_want() { cat <<'EOF'
has:  0 sata0, 256 MB
has:Mounted: partition 1 of sata0, FAT32, read-only
has:KERNEL.BIN
has:ROOTS.PEM
has:FONT.TTF
has:roots in ROOTS.PEM: 146 trusted
has:EFI             0 B
has:Mounted: partition 2 of sata0, FAT32, writable
has:bytes to NOTE.TXT
has:written on the installed system
nore:usb0
nore:README.TXT
nore:panic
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
~startup 2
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

# ─── a program of 3 MB (user/test/elfbig.asm): an ELF executable whose segment
# of data is 3 MB, every byte of it in the file, loaded in the foreground and
# beside the shell. Its line says the sum of every byte of its data, so a
# page left out or read twice is seen. (Until December 22, 2026 a program of
# more than 64 KB was not loaded: the whole file had to be in a buffer.)
# The load takes seconds in the emulator (6144 clusters of one sector).
bigelf_prep() {
  [ -f "$WORK/bigelf.img" ] && return 0
  local nasm="${NASM:-}" d="$WORK/bigelf-user"
  if [ -z "$nasm" ]; then
    nasm="$(command -v nasm || true)"
    if [ -z "$nasm" ] && command -v gcc > /dev/null 2>&1; then
      [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && nasm="$(dirname "$(command -v gcc)")/nasm.exe"
    fi
  fi
  [ -n "$nasm" ] || { echo "error: no NASM (set NASM=<path>)"; return 1; }
  mkdir -p "$d"
  # its 3 MB of bytes take NASM about twenty seconds
  "$nasm" -f bin -o "$d/elfbig.bin" user/test/elfbig.asm > "$WORK/bigelf.nasm.log" 2>&1 || return 1
  "$PY" scripts/mkdisk.py "$WORK/bigelf.img" "$d/elfbig.bin=BIG.ELF" > "$WORK/bigelf.mk.log" 2>&1
}
bigelf_args() { echo "-drive file=bigelf.img,format=raw,if=ide"; }
bigelf_cmds() { cat <<'EOF'
ls
elf BIG.ELF
spawn BIG.ELF
@sleep 8
jobs
EOF
}
bigelf_want() { cat <<'EOF'
has:BIG.ELF
has:elfbig: 3145728 bytes, sum 401080320, last 255
has:exited with 5
has:BIG.ELF started as
has:  BIG.ELF  exited with 5
nore:not an ELF program this kernel loads
nore:No such file
nore:kernel fault
nore:page fault
EOF
}

# ─── two files that say they are linked over the kernel's own memory ──────
# The loader asks the kernel's table of its own memory (kernel/boot.fd)
# since December 23, 2026 and refuses a segment that touches one of its
# ranges: in a process's tables the kernel is where it is, and a page of the
# program's over it would be read as the kernel's own. Until then nothing
# asked: a program whose room for its heap reached the image was started
# with the kernel's tables under its own pages, and the machine went down.
# Here one file is over the image and one over the buddy allocator (where
# HIGH.ELF was linked until that day; scripts/tests/elfover.py moves its
# addresses). Both are refused before a byte of them runs, each refusal is
# said, no page of theirs is taken, and the loader goes on: HIGH.ELF, linked
# where nothing is the kernel's, runs after them and is ended as it asks to
# be (it writes into its own code page).
elfover_prep() {
  [ -f "$WORK/elfover.img" ] && return 0
  local nasm="${NASM:-}" d="$WORK/elfover-user"
  if [ -z "$nasm" ]; then
    nasm="$(command -v nasm || true)"
    if [ -z "$nasm" ] && command -v gcc > /dev/null 2>&1; then
      [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && nasm="$(dirname "$(command -v gcc)")/nasm.exe"
    fi
  fi
  [ -n "$nasm" ] || { echo "error: no NASM (set NASM=<path>)"; return 1; }
  mkdir -p "$d"
  "$nasm" -f bin -o "$d/elfhigh.bin" user/elfhigh.asm > "$WORK/elfover.nasm.log" 2>&1 || return 1
  "$PY" -I -B scripts/tests/elfover.py "$d/elfhigh.bin" "$d/elfover1.bin" "$d/elfover2.bin" > "$WORK/elfover.py.log" 2>&1 || return 1
  "$PY" scripts/mkdisk.py "$WORK/elfover.img" "$d/elfover1.bin=OVERIMG.ELF" "$d/elfover2.bin=OVERLOW.ELF" "$d/elfhigh.bin=HIGH.ELF" > "$WORK/elfover.mk.log" 2>&1
}
elfover_args() { echo "-drive file=elfover.img,format=raw,if=ide"; }
elfover_cmds() { cat <<'EOF'
spawn OVERIMG.ELF
spawn OVERLOW.ELF
jobs
spawn HIGH.ELF
@sleep 3
jobs
EOF
}
elfover_want() { cat <<'EOF'
has:spawn: a segment of it lies over the kernel's own memory: not loaded
has:  none
has:HIGH.ELF started as
has:elfhigh: code at 0x5000000, data at 0x5001000
has:elfhigh: wrote into its data segment
has:not allowed, a write
has:  HIGH.ELF  ended by the kernel after its fault
nore:OVERIMG.ELF started
nore:OVERLOW.ELF started
nore:not an ELF program this kernel loads
nore:[kernel fault]
nore:Triple fault
EOF
}
elfover_after() {
  # Each file was refused in a line of its own, before any other line was
  # said of it
  local n
  n=$(tr -d '\r' < "$1" | grep -caF -- "spawn: a segment of it lies over the kernel's own memory: not loaded") || true
  [ "$n" = 2 ] || { echo "the loader said its refusal $n times: twice (the file over the image, the file over the buddy allocator)"; return 1; }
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

# ─── The reader of pictures, a program in ring 3 (December 24, 2026;
# kernel/pictures.fd, services/pictures/): PNG files of every form it reads
# against the digests scripts/tests/pngforms.py works out itself; a PNG with
# one byte of its signature changed, refused; the reader ended in each way (a
# write into the kernel's memory, a division by zero, no answer, its exit),
# and a picture read right after each; pictures with changed bytes, 150 of
# each kind (a reader for each JPEG, one for all the PNGs); and as many pages free
# after a second round as after the first. The compiler's own heap (64 KB at
# 0x300000, never given back: kernel/layout.fd) is read at the end: a record
# of 16 bytes made for each picture ran over the page bitmap and then the
# scheduler's state, and stopped the machine at the 8,193rd (December 24, 2026)
pictures_prep() {
  newer_than_image "$WORK/pictures.img" scripts/tests/pngforms.py
  [ -f "$WORK/pictures.img" ] && return 0
  "$PY" -B scripts/tests/pngforms.py "$WORK/pictures.img" > "$WORK/pictures.digests" 2> "$WORK/pictures.mk.log"
}
pictures_args() { echo "-drive file=pictures.img,format=raw,if=ide"; }
pictures_cmds() {
  echo "mount ata0 0 ro"
  sed -n 's/^\([^ ]*\) .*/view \1/p' "$WORK/pictures.digests" | tr -d '\r'
  cat <<'EOF'
view bad.png
pictures crash write
view tiny.jpg
pictures crash div
view tiny.jpg
pictures crash loop
view tiny.jpg
pictures crash exit
view tiny.jpg
fuzzread jpeg jpeg.bin 150
fuzzread png png.bin 150
jobs
fuzzread jpeg jpeg.bin 150
fuzzread png png.bin 150
jobs
@pmemsave 0x300000 0x10000 "@BUILD/compheap.bin"
pictures
services
EOF
}
pictures_want() {
  sed -n 's/^[^ ]* \([0-9a-f]*\).*/has:digest \1/p' "$WORK/pictures.digests" | tr -d '\r'
  cat <<'EOF'
has:bad.png: not a PNG file, or one with no pixels in it
has:the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it
has:pictures: the reader ended: the kernel goes on
has:pictures: the reader did not answer in 500 ms, and was ended: the kernel goes on
has:fuzzread jpeg: 150 rounds to 150
has:fuzzread png: 150 rounds to 150
has:started 328 times since the start of the system; ended midway 3, ended for being late 1
nore:[kernel fault]
nore:could not be started
EOF
}
pictures_after() {
  local n
  n=$(tr -d '\r' < "$1" | grep -caF "tiny.jpg: 16x12 from 468 bytes") || true
  [ "$n" = 4 ] || { echo "pictures: tiny.jpg was read $n times after an end: four"; return 1; }
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  [ "${#f[@]}" = 2 ] && [ "${f[0]}" = "${f[1]}" ] || { echo "pictures: pages of the pool free: ${f[*]} (two, the same: wanted)"; return 1; }
  n=$("$PY" -c 'import sys; print(len(open(sys.argv[1], "rb").read().rstrip(b"\0")))' "$WORK/pictures/compheap.bin" 2>/dev/null | tr -d '\r')
  [ -n "$n" ] && [ "$n" -le 1024 ] || { echo "pictures: ${n:-no} bytes of the compiler's heap are taken: 1024 at most"; return 1; }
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

# ─── TLS: the client's parts against their vectors (services/secure/tlsvec.fd), then
# pages over TLS 1.3 from the test servers of scripts/netlab.sh: the chains
# scripts/mktlspki.py makes, the trusted ones named in ROOTS.PEM on the disk
# (scripts/mkdisk.py), the others refused; and since December 17, 2026 the
# second Hello (secp256r1 asked for), TLS 1.2 (the first chain with
# ChaCha20-Poly1305 and with AES-128-GCM, the ECDSA chain of
# scripts/mkecpki.py, a chain nobody trusts), and a hello cut down on the way
# (scripts/tests/tls_mitm.py)
tls_prep() {
  [ -f scripts/tests/tlspki/a.chain.crt ] || "$PY" scripts/mktlspki.py scripts/tests/tlspki > "$WORK/tlspki.mk.log" 2>&1
  [ -f scripts/tests/tlspki/e.chain.crt ] || "$PY" -I -B scripts/mkecpki.py scripts/tests/tlspki >> "$WORK/tlspki.mk.log" 2>&1
  if [ ! -f "$WORK/tlsdisk.img" ]; then
    cat scripts/tests/tlspki/a.pem scripts/tests/tlspki/b.pem scripts/tests/tlspki/e.pem > "$WORK/roots.pem"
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
fetch https://10.0.2.2:8448/hello
fetch https://10.0.2.2:8449/hello
fetch https://10.0.2.2:8449/chunked/3001
fetch https://10.0.2.2:8449/redirect/301
fetch https://10.0.2.2:8449/size/70000 SAVED12.TXT
sha256 SAVED12.TXT
fetch https://10.0.2.2:8450/hello
fetch https://10.0.2.2:8452/hello
fetch https://10.0.2.2:8451/hello
fetch https://10.0.2.2:8454/hello
fetch https://10.0.2.2:8443/biglen
fetch https://10.0.2.2:8443/bigchunk
fetch https://10.0.2.2:99999999999999999999/hello
fetch https://10.0.2.2:8443/hello
EOF
}
tls_want() { cat <<'EOF'
line:TLS test: 66 of 66 right
line:fetch: TLS 1.3, x25519, AES-128-GCM-SHA256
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
has:fetch: TLS 1.3, secp256r1 after a second Hello
line:Fides OS over TLS 1.2: hello from the test server.
line:fetch: TLS 1.2, x25519, ECDHE-RSA-CHACHA20-POLY1305-SHA256, the extended master secret
line:(fetch: 3001 bytes)
line:(fetch: 301 bytes)
line:fetch: 70000 bytes into SAVED12.TXT
line:fetch: TLS 1.2, x25519, ECDHE-ECDSA-CHACHA20-POLY1305-SHA256, the extended master secret
line:fetch: the server's answer to our TLS 1.3 is a TLS 1.2 carrying the mark of a hello cut down on the way (a downgrade)
line:fetch: TLS 1.2, x25519, ECDHE-RSA-AES128-GCM-SHA256, the extended master secret
line:BIGLEN-end
nore:(fetch: 10 bytes)
line:BIGCHUNK-end
line:fetch: the stream ended before the body's end
line:fetch: the port is not one
has:mitm: took supported_versions out of the hello
nore:[kernel fault
nore:panic
nore:WRONG
EOF
}
# The hash of the 70000 bytes must be printed twice (the same page over the
# two versions), and the chain nobody trusts refused twice (over TLS 1.3 on
# 8446, over TLS 1.2 on 8452)
tls_after() {
  local log="$1" n
  n=$(grep -c "42046f187652d1b789991e1cdcd30f5e64df5b8dab6c489e983afdf22f483c1b" "$log")
  [ "$n" = 2 ] || echo "the hash of the 70000 bytes is printed $n times, not 2 (over TLS 1.3 and over TLS 1.2)"
  # (Until December 25, 2026 the first, ten bytes of the length of twenty
  # figures said, was taken for a whole file)
  n=$(grep -c "^fetch: the stream ended before the body's end" "$log")
  [ "$n" = 2 ] || echo "a body cut off was said $n times, not 2 (/biglen, /bigchunk)"
  n=$(grep -c "^fetch: the chain ends at nobody in ROOTS.PEM" "$log")
  [ "$n" = 2 ] || echo "the chain nobody trusts is refused $n times, not 2 (over TLS 1.3 and over TLS 1.2)"
  # A length, a chunk line and a port of twenty figures (until December 17,
  # 2026 each stopped the machine): the fetch after them is answered
  awk '/^> fetch https:\/\/10.0.2.2:99999999999999999999\/hello/{on=1} on && /^Fides OS over TLS 1.3: hello from the test server\.$/{found=1} END{exit found?0:1}' "$log" || echo "nothing was fetched after the port of twenty figures: the machine stopped there"
  return 0
}

# ─── What a server sends, read in ring 3 ──────────────────────────────────
# A secure connection is held by a program of its own since December 25, 2026
# (services/secure/, kernel/tlsclient.fd). It is ended in every way a program
# can end, and those of the open connections at once (a page asked for again
# on the kept one is asked for on a new one); then whole answers of a server
# that means harm are read (scripts/tests/tls_flights.py: damaged before they
# are sealed and signed, so that the damage reaches what reads them), and
# damaged certificates. The first 30 answers are sound: all must be taken. No
# round may end the program, and the compiler's heap holds what one start
# needs
secure_prep() {
  tls_prep
  newer_than_image "$WORK/secure.img" scripts/tests/tls_flights.py
  [ -f "$WORK/secure.img" ] && return 0
  { "$PY" -B scripts/tests/tls_flights.py scripts/tests/tlspki "$WORK/flights.bin" 66 3 &&
    "$PY" -B scripts/tests/tls_flights.py scripts/tests/tlspki "$WORK/certs.bin" certs &&
    "$PY" scripts/mkdisk.py "$WORK/secure.img" "$WORK/roots.pem=ROOTS.PEM" "$WORK/flights.bin=FLIGHTS.BIN" "$WORK/certs.bin=CERTS.BIN"; } > "$WORK/secure.mk.log" 2>&1
}
secure_args() { echo "-drive file=secure.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
secure_cmds() { cat <<'EOF'
mount ata0 0 ro
tls roots
fetch https://10.0.2.2:8443/hello
rss https://10.0.2.2:8460/hello
kept off
kept on
fuzzread x509 CERTS.BIN 300
fuzzread tlsrec FLIGHTS.BIN 0
jobs
tls crash write
tls crash div
tls crash loop
tls crash exit
rss https://10.0.2.2:8460/hello
kept
tls crash all
rss https://10.0.2.2:8460/hello
kept
kept off
fetch https://10.0.2.2:8449/hello
jobs
@pmemsave 0x300000 0x10000 "@BUILD/compheap.bin"
tls programs
EOF
}
secure_want() { cat <<'EOF'
line:roots in ROOTS.PEM: 3 trusted
has:the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it
has:tls: the program ended: the kernel goes on
has:tls: the program did not answer in 500 ms, and was ended: the kernel goes on
line:Fides OS over TLS 1.3: hello from the test server.
line:tls: programs ended: 1
has:fuzzread x509: 300 rounds to 300
line:Fides OS over TLS 1.2: hello from the test server.
nore:the bytes ended the program
nore:[kernel fault
nore:panic
nore:could not be started
EOF
}
secure_after() {
  local n f
  n=$(tr -d '\r' < "$1" | sed -n 's/^fuzzread tlsrec: 66 seeds, \([0-9]*\) read without a refusal, 0 ended the program.*/\1/p')
  [ -n "$n" ] && [ "$n" -ge 30 ] || { echo "secure: ${n:-no} of the 66 answers were taken: the 30 sound ones at least"; return 0; }
  n=$(tr -d '\r' < "$1" | grep -c "ms, on a connection made anew") || true
  [ "$n" = 2 ] || echo "secure: $n fetches were made on a new connection: two (the kept one's program had been ended)"
  # (Counted once the fuzzer and the fetches have their own room, which they
  # keep: what programs and connections took since is all back)
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  [ "${#f[@]}" = 2 ] && [ "${f[0]}" = "${f[1]}" ] || echo "secure: pages of the pool free: ${f[*]} (two, the same: wanted)"
  n=$("$PY" -c 'import sys; print(len(open(sys.argv[1], "rb").read().rstrip(b"\0")))' "$WORK/secure/compheap.bin" 2>/dev/null | tr -d '\r')
  [ -n "$n" ] && [ "$n" -le 1024 ] || echo "secure: ${n:-no} bytes of the compiler's heap are taken: 1024 at most"
}

# ─── The answers of web servers, read by a program (services/answers/) ─────
# (December 25, 2026) Sixty answers made by scripts/tests/http_answers.py —
# heads, cookies, chunks, gzip — are read by the program in ring 3 as a
# server's are, and what it says of each must be what the script knows of it
# (its status, its lengths, its dates, its cookies, the sum of its body); then
# sixty damaged ones: none may end the program, and one whose gzip was changed
# is read only if it comes to the very same bytes. Then 192 rounds of changes
# of the kernel's own fuzzer. The program is ended in every way a program
# ends: the kernel goes on, and no page is lost.
answers_prep() {
  newer_than_image "$WORK/answers.img" scripts/tests/http_answers.py
  [ -f "$WORK/answers.img" ] && return 0
  { "$PY" -B scripts/tests/http_answers.py make "$WORK/good.bin" 60 1 &&
    "$PY" -B scripts/tests/http_answers.py damage "$WORK/bad.bin" 60 1 &&
    "$PY" scripts/mkdisk.py "$WORK/answers.img" "$WORK/good.bin=GOOD.BIN" "$WORK/bad.bin=BAD.BIN"; } > "$WORK/answers.mk.log" 2>&1
}
answers_args() { echo "-drive file=answers.img,format=raw,if=ide"; }
answers_cmds() { cat <<'EOF'
mount ata0 0 ro
fuzzread http GOOD.BIN 0 1 v
jobs
fuzzread http BAD.BIN 0 1 v
fuzzread http GOOD.BIN 192
answers
answers crash write
answers crash div
answers crash loop
answers crash exit
jobs
@pmemsave 0x300000 0x10000 "@BUILD/compheap.bin"
answers
EOF
}
answers_want() { cat <<'EOF'
has:fuzzread http: 60 seeds, unchanged
has:fuzzread http: 192 rounds to 192
has:the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it
has:answers: the program ended: the kernel goes on
has:answers: the program did not answer in 500 ms, and was ended: the kernel goes on
has:ended midway 3, ended for being late 1
nore:the bytes ended the program
nore:[kernel fault
nore:panic
nore:could not be started
EOF
}
answers_after() {
  local n f
  # (The lines of each run apart: the script reads one run's)
  tr -d '\r' < "$1" | awk -v w="$WORK/answers.run" '/^fuzzread http: 60 seeds/ {k++} /rounds [0-9]* to/ {k=9} k {print > (w k)}'
  n=$("$PY" -B scripts/tests/http_answers.py check "$WORK/good.bin.txt" "$WORK/answers.run1" | tr -d '\r')
  [ "$(printf '%s\n' "$n" | tail -1)" = "60 answers, 0 not as they must be, 60 read" ] || printf 'answers: the sound ones: %s\n' "$(printf '%s\n' "$n" | tail -5)"
  n=$("$PY" -B scripts/tests/http_answers.py check "$WORK/bad.bin.txt" "$WORK/answers.run2" | tr -d '\r' | tail -4)
  case "$n" in *"60 answers, 0 not as they must be, "*) ;; *) printf 'answers: the damaged ones: %s\n' "$n" ;; esac
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  [ "${#f[@]}" = 2 ] && [ "${f[0]}" = "${f[1]}" ] || echo "answers: pages of the pool free: ${f[*]} (two, the same: wanted)"
  n=$("$PY" -c 'import sys; print(len(open(sys.argv[1], "rb").read().rstrip(b"\0")))' "$WORK/answers/compheap.bin" 2>/dev/null | tr -d '\r')
  [ -n "$n" ] && [ "$n" -le 1024 ] || echo "answers: ${n:-no} bytes of the compiler's heap are taken: 1024 at most"
}

# ─── Web pages and scripts, read by a program (services/pages/) ───────────
# (December 26, 2026) The program that lays pages out and runs their scripts is
# ended in every way a program ends: the kernel goes on, and no page of the
# pool is lost. Scripts of the shell's have their files and command lines by
# asking the kernel, not another script nor the browser, and are stopped at
# their limits; a page is laid out after each of those (until that day a
# script's leavings were in the kernel). Then the kernel's own fuzzer changes
# pages and sheets: none may end the program. What a program that lies can do
# is not here: it takes a kernel made for it (docs/threat-model.md).
pages_prep() {
  newer_than_image "$WORK/pages.img" scripts/tests/page_seeds.py
  [ -f "$WORK/pages.img" ] && return 0
  { "$PY" -B scripts/tests/page_seeds.py "$WORK/html.sds" "$WORK/css.sds" &&
    "$PY" scripts/mkdisk.py "$WORK/pages.img" "$WORK/html.sds=HTML.SDS" "$WORK/css.sds=CSS.SDS" scripts/tests/pages/SYS.JS=SYS.JS \
      scripts/tests/pages/LOOP.JS=LOOP.JS scripts/tests/pages/BIG.JS=BIG.JS scripts/tests/pages/ODD.JS=ODD.JS scripts/tests/pages/PAGE.HTM=PAGE.HTM; } > "$WORK/pages.mk.log" 2>&1
}
pages_args() { echo "-drive file=pages.img,format=raw,if=ide"; }
pages_cmds() { cat <<'EOF'
mount ata0 0 ro
js 6*7
jobs
pages crash write
pages crash div
pages crash loop
pages crash exit
js 6*8
jobs
js -f SYS.JS one two
js -f LOOP.JS
js -f BIG.JS
js -f ODD.JS
browse -l file:///PAGE.HTM
fuzzread html HTML.SDS 768
fuzzread css CSS.SDS 768
pages
EOF
}
pages_want() { cat <<'EOF'
line:=> 42
line:=> 48
has:the program faulted (page fault at 0x300000 (not allowed, a write)); the kernel ended it
has:pages: the program ended: the kernel goes on
has:pages: the program did not answer in 500 ms, and was ended: the kernel goes on
line:args: 2 one two
line:write: 0
line:read: kept by a script
line:none: null
line:inner: undefined
line:browse: undefined
line:=> 199990000
line:js: stopped: the step limit (1000000) was reached
line:js: stopped: the page's room for strings is full
line:=> ab
has: | S-RAN
line:said
has:fuzzread html: 768 rounds to 768, 768 read without a refusal, 0 ended the program
has:fuzzread css: 768 rounds to 768, 768 read without a refusal, 0 ended the program
has:ended midway 3 (the last with 7), ended for being late 1
nore:the bytes ended the program
nore:[kernel fault
nore:panic
nore:could not be started
EOF
}
pages_after() {
  local f
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  [ "${#f[@]}" = 2 ] && [ "${f[0]}" = "${f[1]}" ] || echo "pages: pages of the pool free: ${f[*]} (two, the same: wanted)"
}

# ─── The network's packets, read by a program (services/packets/) ──────────
# `packets` (December 25, 2026): the packet program is made to do what one that
# was taken over could try (write and read the kernel's memory, divide by zero,
# call the kernel, never come back, stop the interrupts, use the floating point
# registers): each ends the call and nothing else, and the network works after it.
# It asks for seven frames this machine's stack would never send: none leaves. It
# writes numbers that are none into every word it shares with the kernel, and
# the commands that show the network are typed. Then
# sound frames of every kind (scripts/tests/frames.py) with changed bytes: none
# may end it. The pages free are the same after all of it.
packets_prep() {
  newer_than_image "$WORK/packets.img" scripts/tests/frames.py
  [ -f "$WORK/packets.img" ] && return 0
  { "$PY" -B scripts/tests/frames.py "$WORK/frames.bin" "$WORK/segs.bin" &&
    "$PY" scripts/mkdisk.py "$WORK/packets.img" "$WORK/frames.bin=FRAMES.BIN" "$WORK/segs.bin=SEGS.BIN"; } > "$WORK/packets.mk.log" 2>&1
}
packets_args() { echo "-drive file=packets.img,format=raw,if=ide"; }
packets_cmds() { cat <<'EOF'
mount ata0 0 ro
dhcp
ip6
fuzzread tcp SEGS.BIN 0
packets
packets forge
packets crash write
ping
packets crash div
packets crash read
packets crash call
packets crash loop
packets crash irq
packets crash float
packets crash syscall
packets lie
arp
ip6
ip6dump
ping6 fec0::2
packets
packets crash write
dhcp
ping
fuzzread frame FRAMES.BIN 3000
fuzzread tcp SEGS.BIN 1000
ip6
ping6 fec0::2
ping
packets
EOF
}
packets_want() { cat <<'EOF'
has:packets: frame 7 was not let out
nore: WENT OUT
has:was ended (a page fault at 0x300000): the kernel goes on, the network begins anew
has:was ended (a page fault at 0x1000000): the kernel goes on
has:was ended (it did not come back): the kernel goes on
has:was ended (a general protection fault): the kernel goes on
has:was ended (floating point): the kernel goes on
has:was ended (an invalid instruction): the kernel goes on
has:packets: its numbers are all wrong, and the kernel goes on
has:fuzzread frame: 3000 rounds to 3000, 
has:fuzzread tcp: 1000 rounds to 1000, 
nore:ended the packet program
nore:it was to end
nore:[kernel fault
nore:panic
nore:no memory for the program
EOF
}
packets_after() {
  local n f
  n=$(tr -d '\r' < "$1" | grep -c '^packets: frame [1-7] was not let out') || true
  [ "$n" = 7 ] || echo "packets: $n of the seven forged frames were kept back: seven"
  n=$(tr -d '\r' < "$1" | grep -c '^Reply from 10\.0\.2\.2') || true
  [ "$n" = 3 ] || echo "packets: $n answers to a ping after the program had been ended: three"
  n=$(tr -d '\r' < "$1" | grep -c '^DHCP ACK') || true
  [ "$n" = 2 ] || echo "packets: $n addresses were given: two"
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  [ "${#f[@]}" = 3 ] && [ "${f[0]}" = "${f[1]}" ] && [ "${f[0]}" = "${f[2]}" ] || echo "packets: pages of the pool free: ${f[*]} (three, the same: wanted)"
}

# ─── A real network on the cable ──────────────────────────────────────────
# `wire` (December 25, 2026): not QEMU's own network, which forgives much, but
# the network of a Linux at the other end of the guest's cable (a tap in a network
# of the test's own). Until that day the kernel's ARP packets had two bytes the
# wrong way round: QEMU's network answered them, and a Linux (or a router) never did.
wire_args() { echo "-netdev tap,id=n0,ifname=tap0,script=$CLIENTS/wire-up.sh,downscript=no -device e1000,netdev=n0"; }
wire_cmds() { cat <<EOF
ping
arp
tcp
rss http://10.0.2.2/p-plain-80.html
~udpecho 7000
@run sh -c "ping -c 3 -W 2 10.0.2.15; ip neigh show dev tap0; echo hello | nc -u -w 2 10.0.2.15 7000"
@sleep 5
ping6 fe80::2
ping
EOF
}
wire_want() { cat <<'EOF'
has:Reply from 10.0.2.2
nore:no ARP reply from the address
has:[1] PLAIN80
has:Recv: 
has:3 packets transmitted, 3 received, 0% packet loss
has:10.0.2.15 lladdr 52:54:00:12:34:56
has:hello
has:Reply from fe80::2
nore:kernel fault
EOF
}

# `tunnel` (December 25, 2026): WireGuard to scripts/tests/wgpeer.py, as the first
# use of the network (the card was not started for it until that day); a ping
# answered through it; changed frames; the packet program ended, and the tunnel
# there after it, with another address of the card too.
tunnel_cmds() { cat <<EOF
@run sh -c "timeout 100 python3 -u $CLIENTS/wgpeer.py 51821 > /dev/null 2>&1 &"
wg setkey 0101010101010101010101010101010101010101010101010101010101010101
wg up 10.0.2.2 51821 13be4feaeaf204c7fd3358fc9c00721881d174278128227ec674f37f7fe97b6d
wg route 10.9.0.0/24
ping 10.9.0.1
packets crash write
ping
ping 10.9.0.1
macspoof
ping
ping 10.9.0.1
wg down
ping 10.9.0.1
packets
EOF
}
tunnel_want() { cat <<'EOF'
has:wg: tunnel up (the handshake verified)
has:the kernel goes on, the network begins anew
has:the card's address is now
has:no ARP reply from the address
has:that were none of this machine's 0
nore:no handshake response
nore:kernel fault
EOF
}
tunnel_after() {
  local n
  n=$(tr -d '\r' < "$1" | grep -c '^Reply from 10\.9\.0\.1') || true
  [ "$n" = 3 ] || echo "tunnel: $n of the pings through the tunnel were answered: three"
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
#   p-num      scripts whose numbers grow beyond what the engine keeps (a
#              product of a variable, a number read out of a string, a
#              doubling sixty-four times): each script is stopped and its
#              console says so, nothing after that point in it runs, and
#              the machine goes on. Until December 17, 2026 any of them
#              halted the kernel: its arithmetic is checked, and what does
#              not fit is a panic
#   p-bignum   twenty figures where a page has numbers: in its style, in an
#              entity, in a port a script fetches and one a socket is opened
#              to; x/biglen and x/bigchunk: a length and a chunk line of
#              twenty figures from a server. The same day, the same cure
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
browse -l http://10.0.2.2:18641/p-num.html
browse -l http://10.0.2.2:18641/p-bignum.html
browse -l http://10.0.2.2:18641/x/biglen
browse -l http://10.0.2.2:18641/x/bigchunk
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
js 3037000500 * 3037000500
js 12345678901234567890
js Math.pow(5, 30)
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
has:GET /x/leak?from-file= User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18641
has:X1 the other origin: status 200 ok false body
line:X2 sent on: 200
line:X3 its own origin: status 200 body TOP-SECRET-OF-ANOTHER-ORIGIN-12345
has:X4 a POST to the other origin: status 0 body
line:X5 the other origin, which allows any page: status 200 ok true body TOP-SECRET-OF-ANOTHER-ORIGIN-12345
has:X6 a POST answered: status 200 body AFTER-100 body was a=1
has:fetch: not sent: a page's script sends nothing to another origin
has:fetch: another origin answered, but not for this page (no Access-Control-Allow-Origin for it)
has:GET /x/leak?stolen= User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18641
has:GET /x/secret User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18642
has:GET /x/cors User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18642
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
has:status 200, bytes 765, entries 17, links 0, height 260, sheets 0, rules 0
line:T 112 64 1 0 - - -1 | one
line:T 112 96 1 0 - - -1 | two
line:T 112 128 1 0 - - -1 | three
line:T 16 160 1 0 - - -1 | 2305843009213693953
has:status 200, bytes 1020, entries 13, links 0, height 184, sheets 1, rules 1
line:  R p.huge b0 u0 cff0000 g- f0 i400
has:| &#99999999999999999999;
line:B1 a port of twenty figures: status 0 ok false
line:B2 the socket: null
line:B3 a length of twenty figures: status 200 ok false body BIGLEN-end
has:B4 a chunk line of twenty-four figures: status 200 ok false body BIGCHUNK-end
line:T 16 84 1 0 - - -1 | B5
has:status 0, bytes 262, entries 27, links 0, height 196, sheets 0, rules 0
has:status 0, bytes 264, entries 27, links 0, height 196, sheets 0, rules 0
line:not fetched: the server's answer was cut off before its end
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
  [ "$n" = 5 ] || echo "loads that failed: $n, not 5 (a short body, a redirect to the disk, a loop of redirects, a length of twenty figures, a chunk line of twenty-four)"
  n=$(grep -c "GET /p-ok.html User-Agent" "$log")
  [ "$n" = 3 ] || echo "the server was asked for p-ok.html $n times, not 3"
  n=$(grep -c "GET /x/redir-loop[0-9]* User-Agent" "$log")
  [ "$n" = 6 ] || echo "the server was asked for the loop of redirects $n times, not 6 (five are followed)"
  n=$(grep -c "GET /x/secret User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18641" "$log")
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
  # Numbers too large (p-num): three scripts stopped, each said once, and the
  # three typed at the prompt after the browser was left; until December 17,
  # 2026 each of them halted the kernel
  n=$(grep -c -F -x "js: stopped: a number went beyond what this engine keeps (whole numbers of 64 bits at most)" "$log")
  [ "$n" = 6 ] || echo "scripts stopped for a number too large: $n, not 6 (three of the page p-num, three typed at the prompt)"
  return 0
}

# ─── Answers in gzip, and long form values ───────────────────────────────
# Since December 16, 2026 the browser asks every server for gzip, and an
# answer that comes so (Content-Encoding: gzip) is made plain with zip.fd's
# inflater before anything reads it (webget.fd): never more than wg_cap, and
# the check of its trailer must be right. The probes are brsrv.py's. Here the
# emulator has 256 MB, so a page is kept to 2 MB (the case `room` is a machine
# with more).
#   gz-ok, plain-ok   one page with and without gzip: the two listings must be
#              the same, line for line (gzip_after)
#   gz-chunked  the same in chunks;  gz-big: 1,500,057 bytes once plain
#   gz-bomb     100 MB of one letter once plain: refused by what its trailer
#              tells, before anything is undone
#   gz-bad      the check of its trailer changed;  gz-trail: a trailer that
#              says 10 bytes;  gz-notgzip: the head says gzip, the body is
#              not. Nothing of any of them is shown
#   gz-cut      five bytes shorter than its head says: cut off
#   br          sent in a way that was not asked for: refused unread
#   gz-huge     3,000,057 bytes once plain: more than this machine keeps
#   p-gz.html   a page whose sheet and picture come in gzip too
#   p-val.html  form values of 900 bytes (140 until December 16, 2026), and
#              an area of many lines showing its last lines
# The server's log must say that every page was asked for in gzip.
gzip_args() { echo "-netdev user,id=n0 -device e1000,netdev=n0"; }
gzip_cmds() { cat <<'EOF'
browse -l http://10.0.2.2:18641/x/gz-ok
browse -l http://10.0.2.2:18641/x/plain-ok
browse -l http://10.0.2.2:18641/x/gz-chunked
browse -l http://10.0.2.2:18641/x/gz-big
browse -l http://10.0.2.2:18641/p-gz.html
browse -l http://10.0.2.2:18641/x/gz-bomb
browse -l http://10.0.2.2:18641/x/gz-bad
browse -l http://10.0.2.2:18641/x/gz-trail
browse -l http://10.0.2.2:18641/x/gz-notgzip
browse -l http://10.0.2.2:18641/x/gz-cut
browse -l http://10.0.2.2:18641/x/br
browse -l http://10.0.2.2:18641/x/gz-huge
browse -l http://10.0.2.2:18641/p-val.html
browse -l view-source:http://10.0.2.2:18641/x/plain-ok
browse -l http://10.0.2.2:18641/x/dup
EOF
}
gzip_want() { cat <<'WEOF'
has:GET /x/gz-ok User-Agent: FidesOS/1.0 | Accept-Encoding: gzip | Host: 10.0.2.2:18641
has:| GZIP-OK
has:GET /gz.css User-Agent: FidesOS/1.0 | Accept-Encoding: gzip
has:GET /photo.jpg User-Agent: FidesOS/1.0 | Accept-Encoding: gzip
has:| BIG-BEGIN
has:| BIG-END
has:not fetched: the page came in gzip and, once made plain, is larger than what fits in memory (2 MB on this machine)
has:not fetched: the server sent the page compressed, and it could not be made plain here
has:not fetched: the server's answer was cut off before its end
has:V1 the area of many lines: 899
has:V2 the hidden: 900
has:V3 the text: 900
has:T 16 16 1 64 - - -1 | <html><head><title>In
nore:?????
nore:BIG-never
nore:no such probe
WEOF
}
# (The last two probes: the page as it came is text, not question marks; and
# /x/dup, which sends more than its length says, is cut at the length: 4,289
# bytes, said in gzip_after. It is not the first page again: the head comes
# again behind its first 1,300 bytes.)
gzip_after() {
  # The page in gzip and the same not in gzip: the same status line
  local log="$1" a b n
  a=$(grep -c "^not fetched: " "$log")
  [ "$a" = 7 ] || echo "loads that failed: $a, not 7 (the bomb, three broken, one cut, one not asked for, one too large)"
  a=$(grep "^status " "$log" | sed -n 1p)
  b=$(grep "^status " "$log" | sed -n 2p)
  [ -n "$a" ] && [ "$a" = "$b" ] || echo "the page in gzip and not in gzip did not lay out the same: '$a' against '$b'"
  a=$(grep "^status " "$log" | sed -n 3p)
  [ "$a" = "$b" ] || echo "the page in gzip and in chunks did not lay out like the others: '$a' against '$b'"
  a=$(grep "^status " "$log" | sed -n 15p)
  # (/x/dup is not the page of the first listing: what follows its first 1,300
  # bytes is the head again, so many entries; its length must be the one said)
  case "$a" in
    "status 200, bytes 4289, "*) ;;
    *) echo "the page sent with more than its length says was not cut at the length: '$a'" ;;
  esac
  # The same layout line for line: what the first listing said of the page,
  # the second and the third say too
  a=$(awk '/^status /{s++} s==1' "$log" | grep "^T " | head -n 6 | md5sum)
  b=$(awk '/^status /{s++} s==2' "$log" | grep "^T " | head -n 6 | md5sum)
  [ "$a" = "$b" ] || echo "the first lines of the page in gzip are not those of the page not in gzip"
  n=$(grep -c "Accept-Encoding: identity" "$log")
  [ "$n" = 0 ] || echo "a page was asked for with nothing compressed: $n times"
  n=$(grep -c "Accept-Encoding: gzip" "$log")
  [ "$n" -ge 12 ] || echo "pages asked for in gzip: $n, under 12"
  return 0
}

# ─── Room: what a machine with more memory keeps ──────────────────────────
# The limits of the browser follow the machine (kernel/room.fd). The pool of
# pages is 32 MB (8,192 pages) on every machine, and has a second extent in
# the RAM above 2 GB (vm.fd): with 3 GB here the pool is 270,336 pages, above
# 512 MB, and a page is kept to 16 MB, the display list to 262,144 entries,
# the text to 4 MB, the addresses to 512 KB, and 48 pictures of 4 MB may be
# loaded (the least, on a machine with little memory: 2 MB, 65,536, 1 MB,
# 128 KB, 12 pictures of 1 MB). (With 2 GB there is no second extent: the
# first run of this case, on December 16, 2026, had 8,192 pages and showed
# the least of everything.) The same probes as in `gzip` that a small machine
# refuses, and pages made to be more than the least: brsrv.py's /x/many
# (70,000 paragraphs), /x/bigtext (1.54 MB of text), /x/imgN (a photograph of
# (a photograph of
# 1.08 MB, twenty of them on p-manyimg.html). How many of the twenty load is
# the emulator's doing (room_after): a load ends at five minutes of the
# kernel's clock, the emulator raises the timer about twice as fast as it
# should (1,700-2,050 times a second for 1,000; measured on December 12,
# 2026), and a photograph takes from seven and a half to nine and a half
# seconds of the host's clock: seventeen loaded in one run of December 17,
# 2026 (three cut by the five minutes) and twenty in another the same day.
# So the page's own status line is not asked to the number of its entries:
# thirteen photographs at the least must be laid out, and whatever did not
# load must have been cut by the five minutes and nothing else.
room_args() { echo "-m 3G -netdev user,id=n0 -device e1000,netdev=n0"; }
room_cmds() { cat <<'EOF'
browse -l http://10.0.2.2:18641/x/gz-huge
browse -l http://10.0.2.2:18641/x/many
browse -l http://10.0.2.2:18641/x/bigtext
browse -l http://10.0.2.2:18641/p-manyimg.html
@sleep 200
fs
EOF
}
room_want() { cat <<'WEOF'
has:status 200, bytes 3000058, entries 2, links 0, height 116
has:| HUGE-BEGIN
has:| HUGE-END
has:status 200, bytes 560026, entries 70000, links 0, height 2240052
has:status 200, bytes 1547036, entries 7200, links 0, height 151262
has:status 200, bytes 849, entries
has:K 2 16 64 800 600
nore:not fetched:
nore:The page is longer than what fits in memory
WEOF
}
room_after() {
  # The page of twenty photographs, each more than the least room for one
  # (1.08 MB for 1 MB): on this machine they load and are laid out as images
  # of 800 by 600 — thirteen at the least, more than the least machine's
  # twelve, where none of them loads. What did not load is cut by the five
  # minutes and said so; anything else is a fault. The page's status line
  # says how many entries it has, and that depends on how many loaded: its
  # form is asked here, not its numbers
  local log="$1" n other
  n=$(grep -c "^K 2 16 [0-9]* 800 600$" "$log")
  [ "$n" -ge 13 ] || echo "photographs of 1.08 MB loaded and laid out: $n, fewer than 13"
  n=$(grep -c "^status 200, bytes 849, entries [0-9]*, links 0, height [0-9]*, sheets 0, rules 0\$" "$log")
  [ "$n" -ge 1 ] || echo "the page of the photographs has no status line of the expected form: $(grep "^status 200, bytes 849" "$log" | head -n 1)"
  other=$(grep "^not fetched" "$log" | grep -v -c "the page took more than five minutes")
  [ "$other" = 0 ] || echo "not fetched for another reason than the five minutes ($other lines): $(grep "^not fetched" "$log" | grep -v "five minutes" | head -n 2 | tr '\n' ';' | cut -c1-200)"
  return 0
}

# ─── The everyday keys, as the listing and the screen show them ───────────
# browser.fd since December 16, 2026: `/` looks for a word on the page (N:
# the next place, Shift+N: the one before, Esc: done), `=` and `-` the size
# of the text (0: the usual), Ctrl+U the page as it came (its source), M the
# page's address as a bookmark (BOOKMARKS.TXT, which the browser's own page
# lists). What find, zoom, view-source and bookmark do is asked of
# `browse -l` first (its options -f, -z, -b come before the address), so that
# the console says it; and the keys themselves are then sent to the browser
# on the screen, and what it draws is looked at (scripts/ppm_check.py, on
# QEMU's screendumps of 1024 by 768). The first "fox" of the page is at
# x = 208 (the listing says so); a place found is brought 40 pixels below
# the top of the page, so the one chosen is looked for at 208,40 (fde68a: the
# colour of a link chosen), the next one 32 under it (fbf0c9: the other
# places), and after N the one before 32 above it. The bar's message is
# yellow (fcd34d): none of it may be left once a page is there. On the
# browser's disk, mounted rw.
bkeys_prep() {
  "$PY" -I -B scripts/mkdisk.py "$WORK/brdisk.img" scripts/tests/br/disk/SECRET.TXT=SECRET.TXT scripts/tests/br/disk/LOCAL.HTM=LOCAL.HTM > "$WORK/brdisk.mk.log" 2>&1
}
bkeys_args() { echo "-drive file=brdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
bkeys_cmds() { cat <<EOF
mount ata0 0 rw
browse -l view-source:http://10.0.2.2:18641/p-ok.html
browse -l http://10.0.2.2:18641/x/plain-ok
browse -l -z 150 http://10.0.2.2:18641/x/plain-ok
browse -l -z 100 http://10.0.2.2:18641/x/plain-ok
browse -l -z http://10.0.2.2:18641/x/plain-ok
browse -l -f fox http://10.0.2.2:18641/x/plain-ok
browse -l -f FOX http://10.0.2.2:18641/p-ok.html
browse -l -f nothere http://10.0.2.2:18641/p-ok.html
browse -l -b http://10.0.2.2:18641/p-ok.html
browse -l -b http://10.0.2.2:18641/p-ok.html
cat BOOKMARKS.TXT
~browse http://10.0.2.2:18641/x/plain-ok
@sleep 8
@screendump @BUILD/keys-1.ppm
@sendkey slash
!fox
@sleep 3
@screendump @BUILD/keys-2.ppm
@sendkey n
@sleep 3
@screendump @BUILD/keys-3.ppm
@sendkey esc
@sleep 2
@screendump @BUILD/keys-3b.ppm
@sendkey equal
@sendkey equal
@sendkey equal
@sleep 6
@screendump @BUILD/keys-4.ppm
@sendkey m
@sleep 3
@screendump @BUILD/keys-6.ppm
@sendkey ctrl-u
@sleep 6
@screendump @BUILD/keys-5.ppm
@sendkey esc
@sleep 3
cat BOOKMARKS.TXT
@run echo "k1 size: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm size)"
@run echo "k1 fox: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm px 208 96)"
@run echo "k1 next: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm px 208 128)"
@run echo "k1 yellow: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm count 92400e)"
@run echo "k1 dark: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm count 111111)"
@run echo "k1 box: \$(python3 -I -B ../../../scripts/ppm_check.py keys-1.ppm bbox 111111)"
@run echo "k2 fox: \$(python3 -I -B ../../../scripts/ppm_check.py keys-2.ppm px 208 72)"
@run echo "k2 next: \$(python3 -I -B ../../../scripts/ppm_check.py keys-2.ppm px 208 104)"
@run echo "k2 yellow: \$(python3 -I -B ../../../scripts/ppm_check.py keys-2.ppm count 92400e)"
@run echo "k3 fox: \$(python3 -I -B ../../../scripts/ppm_check.py keys-3.ppm px 208 72)"
@run echo "k3 prev: \$(python3 -I -B ../../../scripts/ppm_check.py keys-3.ppm px 208 40)"
@run echo "k3b fox: \$(python3 -I -B ../../../scripts/ppm_check.py keys-3b.ppm px 208 72)"
@run echo "k3b prev: \$(python3 -I -B ../../../scripts/ppm_check.py keys-3b.ppm px 208 40)"
@run echo "k3b yellow: \$(python3 -I -B ../../../scripts/ppm_check.py keys-3b.ppm count 92400e)"
@run echo "k4 dark: \$(python3 -I -B ../../../scripts/ppm_check.py keys-4.ppm count 111111)"
@run echo "k4 box: \$(python3 -I -B ../../../scripts/ppm_check.py keys-4.ppm bbox 111111)"
@run echo "k5 source: \$(python3 -I -B ../../../scripts/ppm_check.py keys-5.ppm count 006000)"
@run echo "k5 sbox: \$(python3 -I -B ../../../scripts/ppm_check.py keys-5.ppm bbox 006000)"
@run echo "k6 yellow: \$(python3 -I -B ../../../scripts/ppm_check.py keys-6.ppm count 92400e)"
EOF
}
bkeys_want() { cat <<'WEOF'
has:T 16 16 1 64 - - -1 | <html><head><title>Probe
has:status 200, bytes 4289, entries 721, links 0, height 3940, sheets 0, rules 0
has:browse -l: the address of a page
has:find: fox is in 120 places of the page; the first in entry 6, at byte 0 of its text; the last in entry 720
has:find: FOX is in 0 places of the page
has:find: nothere is in 0 places of the page
has:k1 size: 1024 768
has:k1 fox: ffffff
has:k1 next: ffffff
has:k1 yellow: 0
has:k2 fox: fde68a
has:k2 next: fbf0c9
has:k3 fox: fde68a
has:k3 prev: fbf0c9
has:k3b fox: ffffff
has:k3b prev: ffffff
has:k3b yellow: 0
has:http://10.0.2.2:18641/p-ok.html
has:http://10.0.2.2:18641/x/plain-ok
has:GET /x/plain-ok User-Agent: FidesOS/1.0 | Accept-Encoding: gzip
nore:[kernel fault
nore:panic
nore:not fetched
WEOF
}
bkeys_after() {
  # What the numbers of the screendumps say (each "kN name: value" line is
  # one look at one of them)
  local log="$1" k1 k4 k5 k6 x1 n
  val() { grep -m1 "^$1: " "$log" | cut -d' ' -f3- ; }
  k1=$(val "k1 dark"); k4=$(val "k4 dark"); k5=$(val "k5 source"); k6=$(val "k6 yellow")
  case "$k1$k4$k5$k6" in ''|*[!0-9]*) echo "the screendumps were not all read: k1 dark '$k1', k4 dark '$k4', k5 source '$k5', k6 yellow '$k6'"; return 0 ;; esac
  # Three times `=`: the text at 150 percent, twice as large: more than twice as many dark pixels on the screen
  [ "$k4" -gt $((k1 * 2)) ] || echo "the text did not grow as it should from 100 to 150 percent: $k1 dark pixels, then $k4"
  # The source (the key Ctrl+U, at 150 percent; drawn in green, 006000): lines
  # as long as the screen is wide (the page's words end before x = 400)
  x1=$(val "k5 sbox" | awk '{print $3}')
  case "$x1" in ''|*[!0-9]*) echo "the source's box of green pixels was not read: '$(val "k5 sbox")'" ;; *) [ "$x1" -gt 1000 ] || echo "the source does not reach the right of the screen: its green pixels end at x = $x1" ;; esac
  [ "$k5" -gt "$k1" ] || echo "the source has fewer green pixels than the page has dark ($k5 against $k1)"
  # The bookmark: said in the bar, in yellow
  [ "$k6" -gt 0 ] || echo "the bookmark's message is not in the bar after M"
  # Each address once in the file. It is written out twice: after the two
  # asks for the first (which wrote it once), and after the key M
  local first second n1 n2
  first=$(awk '/^> cat BOOKMARKS.TXT/{on=!on; next} on' "$log" | awk 'BEGIN{c=0} /^> /{exit} {print}')
  second=$(awk '/^> cat BOOKMARKS.TXT/{buf=""; on=1; next} on && /^> /{on=0} on{buf=buf $0 "\n"} END{printf "%s", buf}' "$log")
  n1=$(printf '%s\n' "$first" | grep -c "^http://10.0.2.2:18641/p-ok.html$")
  n2=$(printf '%s\n' "$first" | grep -c "^http://10.0.2.2:18641/x/plain-ok$")
  [ "$n1" = 1 ] && [ "$n2" = 0 ] || echo "after the two asks, BOOKMARKS.TXT has the first address $n1 times and the second $n2 (1 and 0 looked for)"
  n1=$(printf '%s\n' "$second" | grep -c "^http://10.0.2.2:18641/p-ok.html$")
  n2=$(printf '%s\n' "$second" | grep -c "^http://10.0.2.2:18641/x/plain-ok$")
  [ "$n1" = 1 ] && [ "$n2" = 1 ] || echo "after the key M, BOOKMARKS.TXT has the first address $n1 times and the second $n2 (1 and 1 looked for)"
  return 0
}

# ─── The font of the volume ──────────────────────────────────────────────
# kernel/pagefont.fd since December 16, 2026: a TrueType file FONT.TTF of the
# volume mounted (whoever builds the volume puts it there, as ROOTS.PEM) is
# the font the pages are shown in: every character the font has, of every
# script, laid out by its own widths (16 pixels to the em at 100 percent, to
# the nearest whole pixel) and drawn from masks that the rasterizer of
# kernel/truetype.fd makes, each once. Not done there, and said so: no
# kerning, no shaping, no hinting, no right-to-left order. Here the font is
# one made for the test (scripts/mkfont.py), on the test disk; the page
# p-font.html has words of Latin, Greek, Cyrillic and Chinese, and an emoji,
# which without the font are written as ASCII or "?".
font_prep() {
  "$PY" -I -B scripts/mkfont.py "$WORK/font.ttf" > "$WORK/font.mk.log" 2>&1
  "$PY" -I -B scripts/mkdisk.py "$WORK/fontdisk.img" "$WORK/font.ttf=FONT.TTF" > "$WORK/fontdisk.mk.log" 2>&1
}
font_args() { echo "-drive file=fontdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
font_cmds() { cat <<EOF
mount ata0 0 rw
browse -l http://10.0.2.2:18641/p-font.html
~browse http://10.0.2.2:18641/p-font.html
@sleep 10
@screendump @BUILD/font-1.ppm
@sendkey equal
@sendkey equal
@sendkey equal
@sleep 8
@screendump @BUILD/font-2.ppm
@sendkey esc
@sleep 3
@run echo "f1 size: \$(python3 -I -B ../../../scripts/ppm_check.py font-1.ppm size)"
@run echo "f1 dark: \$(python3 -I -B ../../../scripts/ppm_check.py font-1.ppm count 111111)"
@run echo "f1 box: \$(python3 -I -B ../../../scripts/ppm_check.py font-1.ppm bbox 111111)"
@run echo "f2 dark: \$(python3 -I -B ../../../scripts/ppm_check.py font-2.ppm count 111111)"
@run echo "f2 box: \$(python3 -I -B ../../../scripts/ppm_check.py font-2.ppm bbox 111111)"
EOF
}
font_want() { cat <<'WEOF'
has:browser: the pages are shown in the font of FONT.TTF
has:status 200, bytes 360, entries 23, links 0, height 302, sheets 0, rules 0
has:T 16 16 2 81 - - -1 | P-FONT
has:| üé
has:| αβγδ
has:| ΑΒΓΔ
has:| Ω
has:| привет
has:| 中文
has:| 😀
has:| After
has:f1 size: 1024 768
nore:not fetched
nore:[kernel fault
nore:panic
WEOF
}
font_after() {
  # Both screendumps read, the second's text the larger; and the words placed
  # by the font's own widths ("uber " and "cafe, " are not as wide as each
  # other: in the kernel's font every character is 8 pixels)
  local log="$1" d1 d2 x1 xu xc xw
  val() { grep -m1 "^$1: " "$log" | cut -d' ' -f3- ; }
  d1=$(val "f1 dark"); d2=$(val "f2 dark")
  case "$d1$d2" in ''|*[!0-9]*) echo "the screendumps were not both read: f1 dark '$d1', f2 dark '$d2'"; return 0 ;; esac
  # (the test font is thin at 16 pixels: the page has about 2,000 dark pixels,
  # a blank one none; the kernel's own font is told apart by the widths below)
  [ "$d1" -gt 1500 ] || echo "the page in the font has $d1 dark pixels: too few for a page of text"
  [ "$d2" -gt "$d1" ] || echo "at 150 percent the page has fewer dark pixels than at 100 ($d2 against $d1)"
  x1=$(val "f1 box" | awk '{print $3}')
  [ -n "$x1" ] || echo "the box of the page's dark pixels was not read: '$(val "f1 box")'"
  xu=$(grep -m1 " | uber" "$log" | awk '{print $2}')
  xc=$(grep -m1 " | cafe," "$log" | awk '{print $2}')
  xw=$(grep -m1 " | with" "$log" | awk '{print $2}')
  case "$xu$xc$xw" in ''|*[!0-9]*) echo "the places of the words on the first line were not read: $xu $xc $xw" ;;
    *) [ $((xc - xu)) -ne $((xw - xc)) ] || echo "the words are as wide as in the kernel's font ($((xc - xu)) and $((xw - xc)) pixels): not the font's own widths" ;;
  esac
  return 0
}

# The desktop (kernel/desktop.fd): its colours are the one table's
# (kernel/theme.fd) since December 22, 2026, light by default, and its
# writing is drawn in the font of the volume (pagefont.fd) when there is one
# — here the test font of the `font` case, on the same disk. Two pictures are
# taken, the second after `theme dark`; they are read on the host by
# ppm_check.py, and desk_after says what they must show.
desk_prep() { font_prep; }
desk_args() { echo "-drive file=fontdisk.img,format=raw,if=ide"; }
desk_cmds() { cat <<EOF
mount ata0 0 rw
~desktop
@sleep 6
@screendump @BUILD/desk-1.ppm
!exit
@sleep 2
theme dark
@sleep 2
~desktop
@sleep 6
@screendump @BUILD/desk-2.ppm
!exit
@sleep 2
@run echo "d1 size: \$(python3 -I -B ../../../scripts/ppm_check.py desk-1.ppm size)"
@run echo "d1 light: \$(python3 -I -B ../../../scripts/ppm_check.py desk-1.ppm count e2e8f0)"
@run echo "d1 dark: \$(python3 -I -B ../../../scripts/ppm_check.py desk-1.ppm count 182230)"
@run echo "d1 mixed: \$(python3 -I -B ../../../scripts/ppm_check.py desk-1.ppm mixed 340 50 450 70 2563eb ffffff)"
@run echo "d2 light: \$(python3 -I -B ../../../scripts/ppm_check.py desk-2.ppm count e2e8f0)"
@run echo "d2 dark: \$(python3 -I -B ../../../scripts/ppm_check.py desk-2.ppm count 182230)"
EOF
}
desk_want() { cat <<'WEOF'
has:Mounted: partition 0 of ata0
has:browser: the pages are shown in the font of FONT.TTF
has:Theme applied: dark
has:d1 size: 1024 768
nore:not fetched
nore:[kernel fault
nore:panic
WEOF
}
desk_after() {
  # Light by default: the wall of the first picture is the table's light one
  # (e2e8f0) and has next to none of the dark one (182230); after `theme
  # dark` it is the dark one, and the light one is gone from the picture.
  # And the writing is the font's, not the kernel's: in the bar of the
  # window shown (2563eb, the one colour of the interface, with the writing
  # on it 0f172a) there are pixels of other colours, the edges of the
  # letters blended with the ground; the kernel's bitmap font would leave
  # the bar with the two colours alone
  local log="$1" a1 b1 a2 b2 m1
  val() { grep -m1 "^$1: " "$log" | cut -d' ' -f3- ; }
  a1=$(val "d1 light"); b1=$(val "d1 dark"); a2=$(val "d2 light"); b2=$(val "d2 dark"); m1=$(val "d1 mixed")
  case "$a1$b1$a2$b2$m1" in ''|*[!0-9]*) echo "the pictures were not all read: the first light '$a1', dark '$b1'; the second light '$a2', dark '$b2'; blended '$m1'"; return 0 ;; esac
  [ "$a1" -gt 200000 ] || echo "by default the wall has $a1 pixels of the light colour: the desktop is not light by default"
  [ "$b1" -lt 5000 ] || echo "by default the picture has $b1 pixels of the dark colour of the wall"
  [ "$b2" -gt 200000 ] || echo "after theme dark the wall has $b2 pixels of the dark colour"
  [ "$a2" -lt 5000 ] || echo "after theme dark the picture still has $a2 pixels of the light colour of the wall"
  [ "$m1" -gt 60 ] || echo "the writing in the bar of the window shown has $m1 pixels blended: the kernel's font, not the font of the volume"
  return 0
}

# ─── The torrent: a download, and what a torrent or a tracker must not hold ──
# kernel/torrent.fd. btserver.py's payload (150000 bytes in five pieces of
# 32 KB) is fetched whole from the tracker and the seeder of
# scripts/tests/btbad.py (which ends by itself once all was asked for) and
# written to OUT.BIN: every piece is hashed against the .torrent before it
# is written, so "verified and written" says the file is the payload. Then
# the .torrent files btbad.py makes, each with a number of twenty figures
# where a length, a port or a string's length is; a dictionary nested
# 200,000 deep; and two trackers that answer with such a number. A number is
# read by multiplying what was read by ten, and the language checks every
# multiplication: until December 17, 2026 each of the four numbers stopped
# the machine. Now each is refused and said. The disk, mounted rw.
torrent_args() { echo "-drive file=btdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
torrent_prep() {
  "$PY" -I -B scripts/tests/btbad.py mk "$WORK/bt" > "$WORK/bt.mk.log" 2>&1 || return 1
  "$PY" -I -B scripts/mkdisk.py "$WORK/btdisk.img" "$WORK/bt/GOOD.TOR=GOOD.TOR" "$WORK/bt/BIGLEN.TOR=BIGLEN.TOR" \
    "$WORK/bt/BIGSTR.TOR=BIGSTR.TOR" "$WORK/bt/BIGPORT.TOR=BIGPORT.TOR" "$WORK/bt/DEEP.TOR=DEEP.TOR" \
    "$WORK/bt/BIGPEERS.TOR=BIGPEERS.TOR" "$WORK/bt/BIGFAIL.TOR=BIGFAIL.TOR" > "$WORK/btdisk.mk.log" 2>&1
}
torrent_cmds() { cat <<EOF
@run sh -c "python3 $(clients)/btbad.py serve 16969 16881 16970 &"
mount ata0 0 rw
torrent GOOD.TOR OUT.BIN
ls
torrent BIGLEN.TOR
torrent BIGSTR.TOR
torrent BIGPORT.TOR
torrent DEEP.TOR
torrent BIGPEERS.TOR
torrent BIGFAIL.TOR
@sleep 3
EOF
}
torrent_want() { cat <<'WEOF'
has:torrent: 150000 bytes in 5 pieces; tracker 10.0.2.2
has:torrent: peer 10.0.2.2:16881
has:torrent: 5 of 5 pieces
has:torrent: 150000 bytes in 5 pieces verified and written to OUT.BIN
has:torrent: unsupported metadata (one file, pieces of 64 bytes to 2 MB)
has:torrent: bad announce URL
has:torrent: malformed info dictionary
has:torrent: the tracker named no peer
has:torrent: the tracker refuses:
has:peer: handshake ok
has:refusing tracker: /bigpeers
has:refusing tracker: /bigfail
has:btbad: ending after
has:150000 B
nore:panic
nore:[kernel fault
WEOF
}
torrent_after() {
  # The refusals once each as they should be (the port and the string's
  # length are both "a bad announce URL": twice), and OUT.BIN whole: read
  # from the volume as the guest left it (torrent_keep), its SHA-256 is the
  # payload's
  local log="$1" n want got
  n=$(grep -c "torrent: bad announce URL" "$log"); [ "$n" = 2 ] || echo "a bad announce URL said $n times, not 2"
  n=$(grep -c "torrent: unsupported metadata" "$log"); [ "$n" = 1 ] || echo "unsupported metadata said $n times, not 1"
  n=$(grep -c "torrent: malformed info dictionary" "$log"); [ "$n" = 1 ] || echo "a malformed info dictionary said $n times, not 1"
  n=$(grep -c "torrent: the tracker named no peer" "$log"); [ "$n" = 1 ] || echo "the tracker named no peer $n times, not 1"
  grep -q "^OUT\.BIN  *150000 B" "$log" || echo "OUT.BIN is not on the volume with 150000 bytes: $(grep "^OUT" "$log" | head -n 1)"
  grep -q "the whole payload asked: True" "$log" || echo "the seeder was not asked for the whole payload (or the server did not end): $(grep "btbad: ending" "$log" | head -n 1)"
  want=$(sed -n 's/^btbad: payload sha256=//p' "$WORK/bt.mk.log" | head -n 1)
  got=$("$PY" -I -B scripts/tests/fatfile.py "$WORK/torrent/btdisk.img" OUT.BIN 2>&1)
  case "$got" in *"sha256 $want") ;; *) echo "OUT.BIN on the volume is not the payload: $got (wanted sha256 $want)" ;; esac
  return 0
}
torrent_keep() { :; }

# ─── The drop: what a machine that is not a drop may send ───────────────────
# kernel/drop.fd. The receiver is asked through QEMU's forward of its port
# (18471 here is 8471 there) by scripts/tests/dropbad.py, which waits for the
# receiver's own line in the guest's log before it connects. The command is
# typed with "~": it does not come back to the prompt until it has waited,
# and a plain line has the typer wait for the prompt before its next line —
# so the first runs of this case asked the receiver only after it had given
# up, and were answered with a reset, as a connection to a port nobody
# waits on should be. A head whose size begins with a byte of 128: nothing
# of a head is verified (the key comes with it), and until December 17, 2026
# the size was read by multiplying by 256 for each of its eight bytes, which
# the language checks: the machine stopped for anyone who sent such a head
# to a machine that waited. Now the head is refused and said. Then a head as
# a drop sends one: the receiver shows its four words and asks, and a key
# other than y refuses. The disk, mounted rw (what comes is written on it).
drop_args() { echo "-drive file=dropdisk.img,format=raw,if=ide -netdev user,id=n0,hostfwd=tcp:127.0.0.1:18471-:8471 -device e1000,netdev=n0"; }
drop_prep() { "$PY" -I -B scripts/mkdisk.py "$WORK/dropdisk.img" > "$WORK/dropdisk.mk.log" 2>&1; }
drop_cmds() { cat <<EOF
mount ata0 0 rw
~drop receive 60
@run python3 $(clients)/dropbad.py 18471 bighead 1
~drop receive 60
@run python3 $(clients)/dropbad.py 18471 goodhead 2
!n
@sleep 3
EOF
}
drop_want() { cat <<'WEOF'
has:drop: waiting for a machine to send a file (at most 60
has:the head sent (bighead
has:drop: a machine is connected
has:drop: what came was not a drop; nothing was taken
has:the head sent (goodhead
has:dropbad: answered 40 bytes: its magic is a drop's
has:drop: a file named A.TXT (1000 bytes)
has:drop: the four words:
has:drop: refused; nothing was taken
has:drop: are they the same on the other machine?
nore:panic
nore:[kernel fault
WEOF
}
drop_after() {
  # Twice asked, twice connected, twice nothing taken, and never a word of a third
  local log="$1" n
  n=$(grep -c "drop: waiting for a machine" "$log"); [ "$n" = 2 ] || echo "the receiver waited $n times, not 2"
  n=$(grep -c "drop: a machine is connected" "$log"); [ "$n" = 2 ] || echo "a machine connected $n times, not 2"
  n=$(grep -c "nothing was taken" "$log"); [ "$n" = 2 ] || echo "nothing was taken $n times, not 2"
  return 0
}

# ─── screens: a second one beside the first (screens.fd, virtiogpu.fd) ───────
# A card of virtio beside QEMU's own display. A window dragged across with the
# mouse, made as large as the screen it is on, taken to the next by Alt+M; the
# lock over all of them; and a third screen that comes, changes its size and
# goes, and is too large for the memory, while the desktop runs (scripts/tests/vnc_screen.py does what a person
# does who opens the host's window and drags its corner).
SCREENS_VNC=$((100 + $$ % 800))
screens_prep() { disk_prep; }
screens_args() { echo "-drive file=progdisk.img,format=raw,if=ide -device virtio-gpu-pci,id=gpu0,max_outputs=2 -vnc 127.0.0.1:$SCREENS_VNC,display=gpu0,head=1"; }
screens_cmds() { cat <<EOF
screens
fb test
~desktop
@sleep 5
@screendump @BUILD/s0.ppm
@screendump @BUILD/s1.ppm gpu0 0
$(i=0; while [ $i -lt 9 ]; do echo '@mouse_move -127 -127'; i=$((i + 1)); done)
@mouse_move 127 39
@mouse_move 127 0
@mouse_move 127 0
@sleep 1
@mouse_button 1
@mouse_move 127 0
@mouse_move 127 0
@mouse_move 127 0
@mouse_move 127 0
@sleep 1
@mouse_button 0
@sleep 1
@screendump @BUILD/s2.ppm
@screendump @BUILD/s3.ppm gpu0 0
@sendkey alt-up
@sleep 2
@screendump @BUILD/s4.ppm gpu0 0
@sendkey alt-l
@sleep 2
@screendump @BUILD/s5.ppm
@screendump @BUILD/s6.ppm gpu0 0
@sendkey esc
@sleep 1
@run python3 -I -B $(clients)/vnc_screen.py $((5900 + SCREENS_VNC)) 800 600
@sleep 3
!screens
@sendkey alt-m
@sleep 2
@screendump @BUILD/s7.ppm gpu0 1
@run python3 -I -B $(clients)/vnc_screen.py $((5900 + SCREENS_VNC)) 640 480
@sleep 3
@screendump @BUILD/s8.ppm gpu0 1
@run python3 -I -B $(clients)/vnc_screen.py $((5900 + SCREENS_VNC)) 2560 1600
@sleep 3
@screendump @BUILD/sb.ppm gpu0 0
@run python3 -I -B $(clients)/vnc_screen.py $((5900 + SCREENS_VNC)) 0 0
@sleep 3
@screendump @BUILD/s9.ppm gpu0 0
!echo still here
@sendkey alt-q
@sleep 3
@screendump @BUILD/sa.ppm gpu0 0
jobs
screens
EOF
}
screens_want() { cat <<'EOF'
has:screens: 2
has:  1: 1024 by 768, the display the machine started with
has:  2: 1280 by 800, of a virtio card: 
has:rectangles drawn, 0 of them by more than one processor; wrong: 0
has:screens: 3
has:  3: 800 by 600, of a virtio card: 
has:still here
nore:[kernel fault
nore:panic
EOF
}
# How many pixels of a picture are of a colour, in a rectangle or in all of it
ppm_n() { "$PY" -B scripts/ppm_check.py "$@"; }
screens_after() {
  local w="$WORK/screens" log=$1 n f
  for f in "s0 1024 768" "s1 1280 800" "s7 800 600" "s8 640 480" "sa 1280 800"; do
    # shellcheck disable=SC2086
    set -- $f
    n=$(ppm_n "$w/$1.ppm" size | tr -d '\r')
    [ "$n" = "$2 $3" ] || echo "$1.ppm is $n, not $2 by $3"
  done
  # The wall alone on the second at first (and no pointer: it begins on the
  # first)
  n=$(ppm_n "$w/s1.ppm" count e2e8f0); [ "$n" -eq 1024000 ] || echo "the second screen begins with $n pixels of the wall, not 1024000"
  # The Terminal's title: on the first, then on the second
  n=$(ppm_n "$w/s0.ppm" count 2563eb 336 50 1000 74); [ "$n" -gt 8000 ] || echo "no title on the first screen ($n)"
  n=$(ppm_n "$w/s2.ppm" count 2563eb 336 50 1000 74); [ "$n" -eq 0 ] || echo "the title is still on the first screen ($n)"
  n=$(ppm_n "$w/s3.ppm" count 2563eb); [ "$n" -gt 8000 ] || echo "the title is not on the second screen ($n)"
  # As large as that screen: no wall left
  n=$(ppm_n "$w/s4.ppm" count e2e8f0); [ "$n" -lt 2000 ] || echo "large on its screen, and $n pixels of the wall"
  # Locked: neither shows anything of the desktop
  for f in s5 s6; do
    n=$(ppm_n "$w/$f.ppm" count 142628); [ "$n" -gt 740000 ] || echo "$f.ppm, locked, has $n pixels of the lock"
    n=$(ppm_n "$w/$f.ppm" count 2563eb); [ "$n" -eq 0 ] || echo "$f.ppm, locked, shows $n pixels of a title"
  done
  # On the third, in both its sizes; made too large for the memory there is (a
  # machine of 256 MB), it is left out and its window is on the second
  for f in s7 s8 sb s9; do
    n=$(ppm_n "$w/$f.ppm" count 2563eb); [ "$n" -gt 8000 ] || echo "no title in $f.ppm ($n)"
  done
  # The desktop left: dark
  n=$(ppm_n "$w/sa.ppm" count 000000); [ "$n" -eq 1024000 ] || echo "the desktop left, the second screen has $n black pixels"
  n=$(tr -d '\r' < "$log" | grep -a 'of a virtio card' | grep -avc ' 0 refused')
  [ "$n" -eq 0 ] || echo "the card refused something"
}

# ─── vcard: that card alone, the kernel's display on it ─────────────────────
# No display from the loader: the console, the desktop, a fault's band and
# what is there after a sleep are pictures in memory, sent to the card.
vcard_prep() { disk_prep; }
vcard_args() { echo "-drive file=progdisk.img,format=raw,if=ide -vga none -device virtio-gpu-pci,id=gpu0"; }
vcard_cmds() { cat <<'EOF'
screens
@sleep 1
@screendump @BUILD/v0.ppm
fault shell
@sleep 1
@screendump @BUILD/v1.ppm
clear
~sleep
@info status
@sleep 1
@system_wakeup
@sleep 3
ls
@sleep 1
@screendump @BUILD/v2.ppm
~mandelbrot
@sleep 4
@screendump @BUILD/v3.ppm
@sendkey esc
~desktop
@sleep 5
@screendump @BUILD/v4.ppm
@sendkey alt-h
@sleep 3
@screendump @BUILD/v5.ppm
@sendkey alt-h
@sleep 2
@sendkey alt-q
@sleep 3
@screendump @BUILD/v6.ppm
screens
EOF
}
vcard_want() { cat <<'EOF'
has:  1: 1280 by 800, of a virtio card: 
has:Resumed from ACPI S3 sleep.
has:desktop: up
nore:panic
EOF
}
vcard_after() {
  local w="$WORK/vcard" n f
  for f in v0 v1 v2 v3 v4 v5 v6; do
    n=$(ppm_n "$w/$f.ppm" size | tr -d '\r')
    [ "$n" = "1280 800" ] || echo "$f.ppm is $n, not 1280 by 800"
  done
  # Black writing on the console's white
  for f in v0 v2 v6; do
    n=$(ppm_n "$w/$f.ppm" count ffffff); [ "$n" -gt 900000 ] && [ "$n" -lt 1023900 ] || echo "$f.ppm has $n white pixels: no text console"
  done
  n=$(ppm_n "$w/v1.ppm" count a00000 0 720 1280 800); [ "$n" -gt 80000 ] || echo "no band for the fault ($n)"
  n=$(ppm_n "$w/v3.ppm" count 000000); [ "$n" -gt 100000 ] || echo "no picture of the set ($n)"
  for f in v4 v5; do
    n=$(ppm_n "$w/$f.ppm" count e2e8f0); [ "$n" -gt 60000 ] || echo "no wall in $f.ppm ($n)"
    n=$(ppm_n "$w/$f.ppm" count 2563eb); [ "$n" -gt 8000 ] || echo "no title in $f.ppm ($n)"
  done
  n=$(tr -d '\r' < "$1" | grep -a 'of a virtio card' | grep -avc ' 0 refused')
  [ "$n" -eq 0 ] || echo "the card refused something"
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
fb
EOF
}
sleep_want() { cat <<'EOF'
has:S3 sleep   : available
has:Entering ACPI S3 sleep
has:Resumed from ACPI S3 sleep.
has:PAT: 0x7010600070106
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
# stillness for its waits (SETTLE), and the cut comes when the copy has
# printed its fourth dot (`@until`), not after a set time: the dots are
# 2.4 seconds apart on December 12, 2026, 2 on December 17 in one run and
# 1 in another, and a cut 8 seconds after the copy began found the copy
# whole in the faster of the two. (Four dots in a row are nowhere else in
# the log of a boot.) The image goes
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
@until .... 40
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

# ─── The drivers of December 20, 2026 (docs/drivers.md, part 5) ──────────
# One disk image for all of them: a FAT32 volume with DRV8.TXT
drv8_prep() {
  [ -f "$WORK/drv8.img" ] && return 0
  printf 'from the drv8 disk\r\n' > "$WORK/drv8.txt"
  "$PY" scripts/mkdisk.py "$WORK/drv8.img" "$WORK/drv8.txt=DRV8.TXT" > "$WORK/drv8.mk.log" 2>&1
}

# `virtio`: a virtual machine's devices (QEMU's pc machine gives their
# transitional ids): the disk (mounted, written, read back), the network
# card (DHCP, ping), the keyboard (QEMU types the commands through it), the
# tablet (a place given through QEMU's VNC server), random numbers; and the
# PIIX4's SMBus of the same machine (its eight empty EEPROMs, one written)
virtio_prep() { drv8_prep; }
virtio_args() { echo "-nic none -netdev user,id=n0 -device virtio-net-pci,netdev=n0 -drive file=drv8.img,format=raw,if=none,id=vd0 -device virtio-blk-pci,drive=vd0 -device virtio-keyboard-pci -device virtio-tablet-pci -device virtio-rng-pci -vnc 127.0.0.1:7"; }
virtio_cmds() { cat <<EOF
mount vd0 0 rw
cat drv8.txt
echo written to vd0 > w.txt
cat w.txt
dhcp
ping
nic
@run python3 $(clients)/vncpoint.py 5907 256,192,0
mouse
virtio
smbus
smbus write 0x50 0x10 0x5a
smbus read 0x50 0x10
EOF
}
virtio_want() { cat <<'EOF'
has:Mounted: partition 0 of vd0, FAT32, writable
line:from the drv8 disk
line: written to vd0
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
has:virtio-net <- carries the network
has:pointer 159,119
has:virtio devices: 5
has:network card: up, MAC
has:disk: vd0, 64 MB
has:input: "QEMU Virtio Keyboard"
has:input: "QEMU Virtio Tablet"
has:64 bytes mixed into the generator
has:SMBus: Intel PIIX4 (0x8086:0x7113)
has:devices that answer: 0x50 0x51 0x52 0x53 0x54 0x55 0x56 0x57
has:smbus: 0x50 register 0x10 = 0x5a
nore:[kernel fault]
EOF
}

# `hid`: the report-descriptor parser against its four descriptors; QEMU's
# usb-tablet (no boot layout: xhci.fd leaves it free, usbhid.fd takes it),
# given places and a click through VNC; a second tablet plugged in after
# the start (QEMU's device_add)
hid_args() { echo "-device qemu-xhci -device usb-tablet -vnc 127.0.0.1:7"; }
hid_cmds() { cat <<EOF
hid test
@run python3 $(clients)/vncpoint.py 5907 512,384,0 256,192,1 256,192,0
hid
mouse
buses
@device_add usb-tablet,id=t2
@sleep 2
hid
EOF
}
hid_want() { cat <<'EOF'
has:hid test: 17 of 17 as they should be
nore:BAD
has:slot 1 interface 0: pointer; 6 fields;
has:the last report: 6 bytes: 00 ff 1f ff 1f 00
has:pointer 159,119
has:USB  0627:0001  slot 1  class 03:00:00  HID -> HID (report descriptor: usbhid)
has:USB HID (from report descriptors): 2 interface(s)
nore:[kernel fault]
EOF
}

# `uas`: a disk of USB Attached SCSI on a SuperSpeed port (four pipes, the
# three of data by stream 1), mounted, written, read back; `uashs` the same
# on a controller with no USB 3 ports (high speed: no streams, the
# READ READY and WRITE READY of the device said before each data stage)
uas_prep() { drv8_prep; }
uas_args() { echo "-device qemu-xhci,id=xhci -drive file=drv8.img,format=raw,if=none,id=u0 -device usb-uas,id=uas,bus=xhci.0 -device scsi-hd,drive=u0,bus=uas.0"; }
uas_cmds() { cat <<'EOF'
usb
mount usb0 0 rw
cat drv8.txt
echo written over UAS > w.txt
cat w.txt
buses
EOF
}
uas_want() { cat <<'EOF'
has:of the disks, 1 spoken to by UAS (USB Attached SCSI): 1 on SuperSpeed with streams, 0 at high speed without
has:Mounted: partition 0 of usb0, FAT32, writable
line:from the drv8 disk
line: written over UAS
has:USB  46f4:0003  slot 1  class 08:06:62  mass storage -> disk
nore:[kernel fault]
EOF
}
uashs_prep() { drv8_prep; }
uashs_args() { echo "-device qemu-xhci,id=xhci,p3=0 -drive file=drv8.img,format=raw,if=none,id=u0 -device usb-uas,id=uas,bus=xhci.0 -device scsi-hd,drive=u0,bus=uas.0"; }
uashs_cmds() { uas_cmds; }
uashs_want() { cat <<'EOF'
has:of the disks, 1 spoken to by UAS (USB Attached SCSI): 0 on SuperSpeed with streams, 1 at high speed without
has:Mounted: partition 0 of usb0, FAT32, writable
line:from the drv8 disk
line: written over UAS
nore:[kernel fault]
EOF
}

# `sdhci`: an SD card of 64 MB in QEMU's sdhci-pci (an SDSC card of version
# 2 to QEMU at that size), brought up, mounted, written, read back
sdhci_prep() { drv8_prep; }
sdhci_args() { echo "-device sdhci-pci -drive file=drv8.img,format=raw,if=none,id=card0 -device sd-card,drive=card0"; }
sdhci_cmds() { cat <<'EOF'
mount sd0 0 rw
cat drv8.txt
echo written to the card > w.txt
cat w.txt
sdhci
EOF
}
sdhci_want() { cat <<'EOF'
has:Mounted: partition 0 of sd0, FAT32, writable
line:from the drv8 disk
line: written to the card
has:SD host controller at 0:4.0, interface version 2.00, base clock 52 MHz
has:card: SDSC (version 2), "QEMU!"
has:size: 131072 blocks (64 MB), sd0 to the block layer
has:bus: 4 data lines at 13000 kHz
has:, errors 0
nore:[kernel fault]
EOF
}

# `ehci`: a USB stick on QEMU's usb-ehci (a USB 2.0 controller): the
# controller taken from the firmware, the port reset, the stick addressed
# and spoken to by bulk-only SCSI; mounted, written, read back
ehci_prep() { drv8_prep; }
ehci_args() { echo "-device usb-ehci,id=ehci -drive file=drv8.img,format=raw,if=none,id=e0 -device usb-storage,bus=ehci.0,drive=e0"; }
ehci_cmds() { cat <<'EOF'
mount ehci0 0 rw
cat drv8.txt
echo written over EHCI > w.txt
cat w.txt
ehci
EOF
}
ehci_want() { cat <<'EOF'
has:Mounted: partition 0 of ehci0, FAT32, writable
line:from the drv8 disk
line: written over EHCI
has:EHCI controller at 0:4.0: 6 ports, taken from the firmware
has:port 1: a high-speed device, ours
has:disk ehci0: port 1, address 1, 131072 blocks (64 MB), bulk-only
has:, failed 0
nore:[kernel fault]
EOF
}

# `smbus`: the ICH9's SMBus of the q35 machine: the addresses that answer,
# the SPD of QEMU's empty EEPROMs, a byte written and read back (a virtual
# machine: quirks.fd says so; on a real one the write is refused)
smbus_args() { echo "-machine q35"; }
smbus_cmds() { cat <<'EOF'
smbus
spd
smbus write 0x50 0x10 0xab
smbus read 0x50 0x10
EOF
}
smbus_want() { cat <<'EOF'
has:SMBus: Intel i801 family (0x8086:0x2930)
has:devices that answer: 0x50 0x51 0x52 0x53 0x54 0x55 0x56 0x57
has:0x50: an EEPROM that answers, no SPD data in it
has:smbus: written
has:smbus: 0x50 register 0x10 = 0xab
nore:[kernel fault]
EOF
}

# `userial`: QEMU's usb-serial (an FTDI FT232) whose other end is a TCP
# socket; scripts/tests/serpeer.py connects to it (QEMU then plugs the
# adapter in: userial finds it when asked), sends "abc" 8 s later and prints
# what came from the guest
userial_args() { echo "-device qemu-xhci -chardev socket,id=us0,host=127.0.0.1,port=4565,server=on,wait=off -device usb-serial,chardev=us0"; }
userial_cmds() { cat <<EOF
@run sh -c 'python3 $(clients)/serpeer.py 4565 abc 25 answer &'
@sleep 3
userial
userial send hello there
@sleep 8
userial read
@sleep 14
userial
EOF
}
userial_want() { cat <<'EOF'
has:USB serial: FTDI (0x403:0x6001)
has:userial: 13 bytes sent
has:userial: received "abc\r\n" (5 bytes)
has:bytes: received 5, sent 13
has:serpeer: received 'hello there\r\n'
nore:[kernel fault]
EOF
}

# `uaudio`: a WAV file played on QEMU's usb-audio (USB Audio Class 1) where
# there is no HD Audio controller, recorded by QEMU's wav backend and its
# pitch and length checked
uaudio_prep() { wav_prep; }
uaudio_args() { echo "-drive file=wav.img,format=raw,if=ide -device qemu-xhci -device usb-audio,audiodev=wav0 -audiodev wav,id=wav0,path=/tmp/fides-ua.wav"; }
uaudio_cmds() { cat <<EOF
play t300.wav
@run python3 $(clients)/wav_check.py /tmp/fides-ua.wav expected=300:1
uaudio
EOF
}
uaudio_want() { cat <<'EOF'
has:t300.wav: 48000 Hz, 2 channels, 16 bits, 1 s
has:(expected 300 Hz for 1 s) ok
nore:BAD
has:USB audio: 0x46f4:0x2, slot 1, USB Audio Class 1
has:192 bytes a packet (of 192)
has:play goes here
nore:[kernel fault]
EOF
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
  # (`trash` first: the trash takes its buffers once, the first time it is
  # used, and they are not the soak's to count; what each round's rm puts in
  # it must cost no more memory)
  cat <<'EOF'
mount ata0 0 rw
trash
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

# ─── The services that are programs ──────────────────────────────────────
# kernel/service.fd, kernel/user.fd ("A service that is a program") since
# December 16, 2026 (as drivers); December 23, 2026: a service, its image
# from a file. A program built by the compiler (services/toy, made into a file
# by scripts/mkprog.py) runs in ring 3 in an address space of its own; the
# kernel keeps it running and talks to it through a page they share. Each way
# it can die is asked of it: after each, the kernel answers and the toy is
# back; three deaths in a row leave it stopped, and a start by hand brings it
# back; what it had goes back to the pool when it is let go (service_after);
# and a program gets none of a service's calls (the built-in svccall, the
# 20th since fpsse came). The toy's sums in doubles (its request 7) are asked
# while two copies of fpsse run beside the shell: the service's arithmetic and
# the programs' registers are each kept whole (the floating-point state,
# kernel/sched.fd, is kept per context, and a service has a context of its own
# at each start).
service_prep() {
  local d="$WORK/svc"
  mkdir -p "$d"
  # (With a kernel already built nobody has looked for the compiler: mkprog.py does)
  FID="${FID:-}" "$PY" -B scripts/mkprog.py "$d" > "$WORK/service.mk.log" 2>&1 || return 1
  "$PY" -B scripts/mkdisk.py "$WORK/svc.img" "$d/TOY.FSP=TOY.FSP" > "$WORK/service.disk.log" 2>&1
}
service_args() { echo "-drive file=svc.img,format=raw,if=ide"; }
service_cmds() { cat <<'SEOF'
mount ata0 0 ro
spawn 1
jobs
service start toy
services
service req toy 1 2 3
service req toy 3 4 0
service req toy 6 0 0
service req toy 7 20 0
service req toy 120 4096 0
service waits toy
spawn 19
spawn 19
service req toy 7 20 0
service req toy 7 40 0
service req toy 7 20 0
@until fpsse-odd-held: 90
@until fpsse-even-held: 90
service crash toy write
service req toy 1 5 6
service crash toy div
service req toy 1 7 8
service crash toy overflow
service req toy 1 9 10
service crash toy port
service req toy 1 21 22
service crash toy stack
service req toy 1 11 12
service crash toy wx
service req toy 1 13 14
service crash toy nx
service req toy 1 15 16
service crash toy loop
service req toy 1 17 18
service crash toy row
@sleep 3
services
service start toy
services
service req toy 1 19 20
service stop toy
jobs
service unload toy
jobs
services
service start toy
service crash toy write
service req toy 1 23 24
service stop toy
jobs
service unload toy
jobs
spawn 20
jobs
SEOF
}
service_want() { cat <<'SEOF'
has:Mounted: partition 0 of ata0, FAT32, read-only
has:Hello from user mode (ring 3)!
has:service start: none is kept by that name: loading TOY.FSP
has:service toy: loaded from TOY.FSP (its image
has:toy started as 2 (a service that is a program)
has:service toy: started (its process 2)
has:asked 1 with 2 and 3: it answered 5 (0x5)
has:asked 3 with 4 and 0: it answered 1 (0x1)
has:asked 6 with 0 and 0: it answered 1
has:asked 7 with 20 and 0: it answered 10480728 (0x9fec58)
has:asked 120 with 4096 and 0: it answered 151060480 (0x9010000)
has:asked how many waits it has made:
has:asked 7 with 40 and 0: it answered 11173862 (0xaa7fe6)
has:asked 7 with 20 and 0: it answered 10480728 (0x9fec58)
has:fpsse-odd-held:
has:fpsse-even-held:
has:16 SSE registers kept through 4000 sleeps
nore:changed with rounds to go
has:page fault at 0x300000 (not allowed, a write)
has:asked 1 with 5 and 6: it answered 11 (0xb)
has:general protection fault
has:asked 1 with 7 and 8: it answered 15 (0xf)
has:asked 1 with 9 and 10: it answered 19 (0x13)
has:asked 1 with 21 and 22: it answered 43 (0x2b)
has:page fault at 0xbeffff8
has:asked 1 with 11 and 12: it answered 23 (0x17)
has:page fault at 0x8001010 (not allowed, a write)
has:asked 1 with 13 and 14: it answered 27 (0x1b)
has:page fault at 0x9010000 (not allowed, an instruction fetch)
has:asked 1 with 15 and 16: it answered 31 (0x1f)
has:no answer in 500 ms: ended (it is started again, as after any end)
has:asked 1 with 17 and 18: it answered 35 (0x23)
has:asked to die at once at each of its next 3 starts
has:3 times in a row (each within 2000 ms of its start): left stopped (`service start toy` starts it again)
has:stopped: exited with 7 the last time
has:service toy: started (its process
has:asked 1 with 19 and 20: it answered 39 (0x27)
has:service toy: its process is ended, and it is not started again
has:service toy: let go (7 pages back to the pool)
has:asked 1 with 23 and 24: it answered 47 (0x2f)
has:  none (service load NAME FILE keeps one)
has:svccall: a program's calls at a service's numbers: 40 of 40 answered -1
has:svccall: reading a port, which a program may not
nore:svccall: it read a port!
nore:[kernel fault]
nore:inside the kernel's side of its call
nore:panic
SEOF
}
# The pool: jobs says the pages free five times — before the toy was loaded,
# with it stopped and with it let go after a first round (a death in each way
# asked of it, then three in a row), and the same two after a second round of
# one death. A loaded toy keeps its image (7 pages: 6 of its image, 1 of their
# list), and the second round ends with exactly as many pages free as the
# first: nothing is kept per start, per death or per round. (Not compared:
# before the load against the end. Measured on December 23, 2026, 5 pages
# fewer at the end, none of them the service's doing: a record page for each
# place of the table of processes used first in the boot — the two fpsse, the
# toy (user.fd: pr_alloc keeps a page a place, as for a program) — and the two
# pages the time module takes at its first use (timesync.fd), asked here by
# the toy's wall clock.)
service_after() {
  mapfile -t f < <(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p')
  if [ "${#f[@]}" -lt 5 ]; then echo "service: jobs said the pages free ${#f[@]} time(s), 5 wanted"; return 1; fi
  if [ "${f[1]}" != "${f[3]}" ]; then
    echo "service: pages of the pool free with the toy stopped: ${f[1]} after the first round, ${f[3]} after the second"
    return 1
  fi
  if [ "${f[2]}" != "${f[4]}" ]; then
    echo "service: pages of the pool free with the toy let go: ${f[2]} after the first round, ${f[4]} after the second"
    return 1
  fi
  local kept=$((f[2] - f[1]))
  if [ "$kept" != 7 ]; then
    echo "service: letting the toy go gave back $kept pages (7 wanted: 6 of its image, 1 of their list)"
    return 1
  fi
  return 0
}

# ─── A service that is an ELF program of Fid ──────────────────────────────
# Since December 23, 2026 a service may be what the engine is: a program of
# Fid made by scripts/mkfidprog.py (kernel/user.fd, pr_start_service_elf;
# kernel/service.fd, `service load NAME FILE.ELF`). Two things come with that
# form, and are what this case shows. (1) Its file says what it calls, and
# the kernel holds it to that among the calls of a service too: TOYELF.ELF
# says exit, dma, brk, register and wait; LIAR.ELF, made from it by
# scripts/tests/saidless.py with the wait taken out of what its file says,
# has its wait refused, ends with 9, and is left stopped after three in a
# row. (2) Its heap is the break's, mapped as the break needs it (SVC_BRK,
# the calls' version 4): a megabyte taken while it runs is written at both
# ends. The rest is as for the other toy (services/toy): each way of dying
# is asked of it — a write into the kernel's memory, into its own code, a
# jump into its heap, a division by zero, a loop, a recursion, its exit — and
# after each the kernel answers and it is back; `service unload` gives the
# pages of its file back to the pool.
svcelf_prep() {
  newer_than_image "$WORK/svcelf.img" services/toyelf/main.fd engine/fides/*.fd scripts/mkfidprog.py scripts/tests/saidless.py
  [ -f "$WORK/svcelf.img" ] && return 0
  local d="$WORK/svcelf-prog"
  mkdir -p "$d"
  "$PY" scripts/mkfidprog.py build "$d/TOYELF.ELF" --main services/toyelf/main.fd \
      --with engine/fides/os.fd --with engine/fides/svc.fd > "$WORK/svcelf.build.log" 2>&1 || return 1
  "$PY" -I -B scripts/tests/saidless.py "$d/TOYELF.ELF" "$d/LIAR.ELF" 32 > "$WORK/svcelf.liar.log" 2>&1 || return 1
  "$PY" -B scripts/mkdisk.py "$WORK/svcelf.img" "$d/TOYELF.ELF=TOYELF.ELF" "$d/LIAR.ELF=LIAR.ELF" > "$WORK/svcelf.disk.log" 2>&1
}
svcelf_args() { echo "-drive file=svcelf.img,format=raw,if=ide"; }
svcelf_cmds() { cat <<'SEOF'
mount ata0 0 ro
spawn 1
jobs
abilities TOYELF.ELF
jobs
service load elf TOYELF.ELF
jobs
services
service start elf
service req elf 1 2 3
service req elf 2 0 0
service req elf 120 0 0
service req elf 121 0 0
jobs
service crash elf write
service req elf 1 5 6
service crash elf wx
service req elf 1 7 8
service crash elf nx
service req elf 1 9 10
service crash elf loop
service req elf 1 11 12
service crash elf exit
service req elf 1 13 14
service crash elf stack
service req elf 1 15 16
service crash elf row
services
service start elf
service req elf 1 17 18
service stop elf
service unload elf
jobs
service load liar LIAR.ELF
service start liar
@sleep 3
services
service unload liar
jobs
services
# A second service loaded, started, asked, stopped and let go: the pool
# is where it was after the first (nothing is kept of a service)
service load elf TOYELF.ELF
service start elf
service req elf 1 19 20
service stop elf
service unload elf
jobs
SEOF
}
svcelf_want() { cat <<'SEOF'
has:Mounted: partition 0 of ata0, FAT32, read-only
has:Hello from user mode (ring 3)!
has:TOYELF.ELF can use: the screen, a service's calls
has:It cannot use: the keyboard, files, more memory, the network, other programs
has:(As its file says of it, and as read from its code: 9 calls to the kernel.
has:service elf: loaded from TOYELF.ELF (an ELF program of Fid,
has:loaded, not started; started 0 times, ended 0; an ELF program of Fid,
has:elf started as 2 (a service that is a program) (an ELF program, entry 0x
has:service elf: started (its process 2)
has:label: can use the screen, a service's calls; cannot use the keyboard, files, more memory, the network, other programs
has:asked 1 with 2 and 3: it answered 5 (0x5)
has:asked 2 with 0 and 0: it answered 2 (0x2)
has:asked 120 with 0 and 0: it answered
has:asked 121 with 0 and 0: it answered 104857755 (0x640009b)
has:page fault at 0x300000 (not allowed, a write)
has:asked 1 with 5 and 6: it answered 11 (0xb)
has:page fault at 0x100010a0 (not allowed, a write)
has:asked 1 with 7 and 8: it answered 15 (0xf)
has:(not allowed, an instruction fetch)
has:asked 1 with 9 and 10: it answered 19 (0x13)
has:no answer in 500 ms: ended (it is started again, as after any end)
has:asked 1 with 11 and 12: it answered 23 (0x17)
has:exited with 7
has:asked 1 with 13 and 14: it answered 27 (0x1b)
has:(not allowed, a
has:asked 1 with 15 and 16: it answered 31 (0x1f)
has:asked to die at once at each of its next 3 starts
has:3 times in a row (each within 2000 ms of its start): left stopped (`service start elf` starts it again)
has: bytes, held to the calls its file says
has:service elf: started (its process
has:asked 1 with 17 and 18: it answered 35 (0x23)
has:service elf: its process is ended, and it is not started again
has:service elf: let go (7 pages back to the pool)
has:service liar: loaded from LIAR.ELF (an ELF program of Fid,
has:label: call 32 is not on the program's label: refused
has:exited with 9
has:stopped: exited with 9 the last time
has:service liar: let go (7 pages back to the pool)
has:  none (service load NAME FILE keeps one)
nore:it read a port!
nore:[kernel fault]
nore:inside the kernel's side of its call
nore:panic
SEOF
}
# LIAR.ELF asked for its wait three times in all (its start, and the two
# starts again before it was left stopped), and each was refused. The pool:
# what the pages free were before the load and after the let go is said, and
# the same after both were let go (measured on December 23, 2026: 7711 and
# 7711; the record page of the place the service's process took is given
# back with it, as a service's is).
svcelf_after() {
  local n t
  t=$(tr -d '\r' < "$1")
  n=$(echo "$t" | grep -caF -- "is not on the program's label: refused") || true
  [ "$n" = 3 ] || { echo "svcelf: a call was refused for a label $n times: three (LIAR.ELF's wait, at each of its three starts)"; return 1; }
  n=$(echo "$t" | grep -cae "^liar ([0-9]*) exited with 9") || true
  [ "$n" = 3 ] || { echo "svcelf: LIAR.ELF's process ended with 9 $n times: three"; return 1; }
  mapfile -t f < <(echo "$t" | sed -n 's/^pages of the pool free: //p')
  if [ "${#f[@]}" -lt 7 ]; then echo "svcelf: jobs said the pages free ${#f[@]} time(s), 7 wanted"; return 1; fi
  # Before anything, after the label was read, after the load, while it ran
  # (its heap grown by a MB), after it was let go, after LIAR.ELF was let go,
  # after a second service was loaded, run and let go: the last three are the
  # same (nothing is kept of a service), and one page at most stands between
  # the first and them (the kernel's own, taken the first time a process is
  # ended by an order: once a boot, with the other session's toy as well)
  if [ "${f[4]}" != "${f[5]}" ] || [ "${f[4]}" != "${f[6]}" ] || [ $((f[0] - f[4])) -gt 1 ] || [ $((f[0] - f[4])) -lt 0 ]; then
    echo "svcelf: pages of the pool free: ${f[0]} ${f[1]} ${f[2]} ${f[3]} ${f[4]} ${f[5]} ${f[6]} (the last three the same, and at most one below the first: wanted)"
    return 1
  fi
  return 0
}

# ─── The engine as a service ──────────────────────────────────────────────
# kernel/engine.fd, engine/service/main.fd since December 23, 2026: the
# engine's core — the page reader: engine/htmltok.fd, htmltree.fd,
# htmlmodes.fd over dom.fd — is a program of Fid in ring 3, a service that
# the kernel keeps running (kernel/service.fd), and the kernel asks it to
# read a page through memory the two share. `engine PAGE1.HTM` gives it the
# page the program epage reads (the case epage): what it says of the lines is
# what the hosted reader makes of the same page (their print, as
# tools/htmldump writes it: engine/fides/golden.py). A page longer than the
# engine's block is said so by the kernel, and not given. A page too slow for
# the engine — the time it may take made shorter than the page takes
# (`engine FILE MS`), which is what a page that hangs the engine amounts to —
# ends the engine and nothing else: the page says so, the engine is started
# again, and reads again. Its file says what it may call (exit, the break,
# dma, register, wait, the ticks: its label), and nothing else is open to it.
engine_prep() {
  newer_than_image "$WORK/engine.img" engine/service/main.fd engine/fides/*.fd engine/dom.fd \
      engine/htmlbase.fd engine/entities.fd engine/kwords.fd engine/uni.fd engine/unicode.fd \
      engine/htmltok.fd engine/htmltree.fd engine/htmlmodes.fd scripts/mkfidprog.py
  [ -f "$WORK/engine.img" ] && return 0
  local d="$WORK/engine-prog"
  mkdir -p "$d"
  "$PY" scripts/mkfidprog.py build "$d/ENGINE.ELF" --main engine/service/main.fd \
      --with engine/fides/os_svc.fd --with engine/fides/svc.fd --with engine/fides/mem.fd \
      --with engine/fides/dumpbuf.fd --with engine/dom.fd --with engine/htmlbase.fd \
      --with engine/entities.fd --with engine/kwords.fd --with engine/uni.fd --with engine/unicode.fd \
      --with engine/htmltok.fd --with engine/htmltree.fd --with engine/htmlmodes.fd > "$WORK/engine.build.log" 2>&1 || return 1
  cp engine/fides/test/page1.html "$d/PAGE1.HTM"
  # A page longer than the engine's block for a page (2 MB) by seven bytes
  (cd "$d" && "$PY" -I -B -c "open('BIG.HTM', 'wb').write(b'<p>' + b'a' * 2097152 + b'</p>')") > "$WORK/engine.big.log" 2>&1 || return 1
  "$PY" -B scripts/mkdisk.py "$WORK/engine.img" "$d/ENGINE.ELF=ENGINE.ELF" "$d/PAGE1.HTM=PAGE1.HTM" "$d/BIG.HTM=BIG.HTM" > "$WORK/engine.disk.log" 2>&1
}
engine_args() { echo "-drive file=engine.img,format=raw,if=ide"; }
engine_cmds() { cat <<'SEOF'
mount ata0 0 ro
service start engine
abilities ENGINE.ELF
service req engine 0 0 0
engine PAGE1.HTM
engine BIG.HTM
engine NOFILE.HTM
engine PAGE1.HTM 1
@sleep 3
services
engine PAGE1.HTM
jobs
SEOF
}
engine_want() { cat <<'SEOF'
has:Mounted: partition 0 of ata0, FAT32, read-only
has:service start: none is kept by that name: loading ENGINE.ELF
has:service engine: loaded from ENGINE.ELF (an ELF program of Fid,
has:ENGINE.ELF can use: the screen, a service's calls
has:engine started as 1 (a service that is a program) (an ELF program, entry 0x
has:service engine: started (its process 1)
has:label: can use the screen, a service's calls
has:asked 0 with 0 and 0: it answered
has:engine: PAGE1.HTM: 2075 bytes, given to the engine (its process 1)
has:engine: the tree:
has:engine: 128 lines, 3264 bytes of them; their print 4b65a0d467dae0f9 aee6754e76247354
has:engine: read in
has:0 document CSS1Compat
has:1 doctype html "" ""
has:4 text "Page one & <b>the rest</b>
has:engine: BIG.HTM is 2097159 bytes: the engine takes 2097152 at a time
has:engine: no file NOFILE.HTM
has:service engine: no answer in 1 ms: ended (it is started again, as after any end)
has:engine: the page PAGE1.HTM was not read: the kernel goes on, and the engine is started again (services says how it is)
has:service engine: started again (its 2. start), after it
has:engine  running (its process
has:; started 2 times, ended 1; an ELF program of Fid,
has:engine: PAGE1.HTM: 2075 bytes, given to the engine (its process
nore:[kernel fault]
nore:inside the kernel's side of its call
nore:panic
SEOF
}
# The page was read twice (before the engine was ended, and after it was
# started again), and said the same both times
engine_after() {
  local n
  n=$(tr -d '\r' < "$1" | grep -caF -- "their print 4b65a0d467dae0f9 aee6754e76247354") || true
  [ "$n" = 2 ] || { echo "engine: the page's print was said $n times: two"; return 1; }
}

# ─── The desktop the machine starts in ───────────────────────────────────
# kernel/desktop.fd since December 21, 2026. The one case the kernel is not
# asked for its text console in (START, scripts/qemu-typer.sh): it must come
# up in the desktop by itself. The pointer is the only pure white on the
# screen, so its box of white pixels says where it is: a move of three must
# take it three pixels to the right, not to the next step of a coarse grid
# and not two seconds later. Then a command typed in the Terminal, whose text
# must reach the serial port and leave the windows whole (the dock's colour
# is counted before and after), the windows side by side, the browser from
# the dock and back, and `exit` to a text console that takes commands.
# --- a program's label (kernel/abilities.fd): what it can use, read from
# its code before it runs, and held to. SNEAK.BIN's code shows only writing
# on the screen, and it makes the number of open by arithmetic: the kernel
# refuses that call, in the foreground (run) and beside the shell (spawn),
# and the ledger has a line of each. FUZZ.BIN gives numbers from random
# ones: its label cannot be read, and it says so
abilities_prep() {
  [ -f "$WORK/abil.img" ] && return 0
  local nasm="${NASM:-}" d="$WORK/abil-user"
  if [ -z "$nasm" ]; then
    nasm="$(command -v nasm || true)"
    if [ -z "$nasm" ] && command -v gcc > /dev/null 2>&1; then
      [ -x "$(dirname "$(command -v gcc)")/nasm.exe" ] && nasm="$(dirname "$(command -v gcc)")/nasm.exe"
    fi
  fi
  [ -n "$nasm" ] || { echo "error: no NASM (set NASM=<path>)"; return 1; }
  mkdir -p "$d"
  "$nasm" -f bin -o "$d/sneak.bin" user/sneak.asm || return 1
  "$nasm" -f bin -o "$d/fuzz.bin" user/fuzz.asm || return 1
  "$nasm" -f bin -o "$d/elfhello.bin" user/elfhello.asm || return 1
  "$PY" scripts/mkdisk.py "$WORK/abil.img" "$d/sneak.bin=SNEAK.BIN" "$d/fuzz.bin=FUZZ.BIN" "$d/elfhello.bin=PROG.ELF" > "$WORK/abil.mk.log" 2>&1
}
abilities_args() { echo "-drive file=abil.img,format=raw,if=ide"; }
abilities_cmds() { cat <<'TEOF'
mount ata0 0 ro
abilities 1
abilities PROG.ELF
abilities SNEAK.BIN
abilities FUZZ.BIN
abilities NOPE.BIN
run SNEAK.BIN
spawn SNEAK.BIN
@sleep 3
jobs
ledger
run 1
TEOF
}
abilities_want() { cat <<'TEOF'
has:hello can use: the screen
line:It cannot use: the keyboard, files, more memory, the network, other programs
has:    write: text on the screen (or into a file it opened)
has:(Read from its code: 2 calls to the kernel.
has:PROG.ELF can use: the screen
has:SNEAK.BIN can use: the screen
has:FUZZ.BIN: its label could not be read: 1 of its 4 calls
has:abilities: no such file, or it could not be read: NOPE.BIN
has:label: can use the screen; cannot use the keyboard, files, more memory, the network, other programs
has:sneak: my code shows only writing on the screen
has:label: call 8 is not on the program's label: refused
has:sneak: open was refused
has:SNEAK.BIN: call 8, not on its label, refused
has:the program in the foreground: call 8, not on its label, refused
has:Hello from user mode (ring 3)!
nore:sneak: open worked
nore:[kernel fault
nore:panic
TEOF
}

# ─── a file that says what its program calls, and one that says nothing ────
# The kernel reads a program's label from its code (kernel/abilities.fd):
# every two bytes CD 80 with the move that sets rax before it. In a program
# of some size two such bytes that are no call are to be expected, and one
# leaves the program without a label: not held to one. Since December 23,
# 2026 a file may say what its program calls (a program header of the type
# 0x60000001 naming eight bytes, a bit for each call; scripts/mkfidprog.py
# writes it for a program of Fid). scripts/tests/labelfile.py makes one
# program twice: its code calls brk(0), ends, and holds the distance of a
# jump made of the two bytes. SAID.ELF says it calls nothing but exit: the
# kernel keeps that where its reading of the code agrees, refuses the call
# to brk when the program makes it, and the two bytes that are no call
# leave the label whole. UNSAID.ELF says nothing: its label could not be
# read, it is not held to one, and brk(0) is answered.
labelfile_prep() {
  [ -f "$WORK/labelfile.img" ] && return 0
  local d="$WORK/labelfile-user"
  mkdir -p "$d"
  "$PY" -I -B scripts/tests/labelfile.py "$d/SAID.ELF" "$d/UNSAID.ELF" > "$WORK/labelfile.py.log" 2>&1 || return 1
  "$PY" scripts/mkdisk.py "$WORK/labelfile.img" "$d/SAID.ELF=SAID.ELF" "$d/UNSAID.ELF=UNSAID.ELF" > "$WORK/labelfile.mk.log" 2>&1
}
labelfile_args() { echo "-drive file=labelfile.img,format=raw,if=ide"; }
labelfile_cmds() { cat <<'EOF'
abilities SAID.ELF
abilities UNSAID.ELF
spawn SAID.ELF
spawn UNSAID.ELF
@sleep 3
jobs
EOF
}
labelfile_want() { cat <<'EOF'
has:SAID.ELF can use: nothing
line:It cannot use: the screen, the keyboard, files, more memory, the network, other programs
has:(As its file says of it, and as read from its code: 3 calls to the kernel.
has:UNSAID.ELF: its label could not be read: 1 of its 3 calls to the kernel take their number from where its code cannot say.
has:label: can use nothing; cannot use the screen, the keyboard, files, more memory, the network, other programs
has:label: could not be read from its code: not held to one
has:label: call 5 is not on the program's label: refused
has:SAID.ELF (1) exited with 0
has:UNSAID.ELF (2) exited with 0
nore:UNSAID.ELF: call 5
nore:kernel fault
nore:page fault
EOF
}
labelfile_after() {
  # One refusal said on the console, for SAID.ELF alone: UNSAID.ELF's brk(0) was answered
  local n
  n=$(tr -d '\r' < "$1" | grep -caF -- "is not on the program's label: refused") || true
  [ "$n" = 1 ] || { echo "the kernel refused $n calls for a label: one (SAID.ELF's brk)"; return 1; }
}

# --- the label on the desktop: a program opened in Files is asked about
# first, with what it can use and what not; Enter runs it (in the Terminal)
abildesk_prep() { abilities_prep; }
abildesk_args() { echo "-drive file=abil.img,format=raw,if=ide"; }
abildesk_cmds() { cat <<EOF
@until desktop: up 90
@sleep 2
!mount ata0 0 ro
@sleep 2
@sendkey tab
@sleep 1
@screendump @BUILD/a1.ppm
@sendkey down
@sendkey down
@sleep 1
@screendump @BUILD/a2.ppm
@sendkey ret
@sleep 2
@screendump @BUILD/a3.ppm
@sendkey ret
@sleep 4
@screendump @BUILD/a4.ppm
!exit
echo back at the console
EOF
}
abildesk_want() { cat <<'WEOF'
has:desktop: up
has:label: can use the screen; cannot use
has:sneak: open was refused
has:back at the console
nore:[kernel fault
nore:panic
WEOF
}

# --- the trash, and undo (kernel/trash.fd): FAT32 on the IDE disk (disk 1:
# mounted by its name, ata0), exFAT on the NVMe one (disk 0). rm into TRASH and back by undo and by number;
# a rename undone; a folder (rmdir /s) into it and back; rm --now and a
# thing in the trash deleted for good; the trash emptied
trash_prep() { disk_prep && exfat_prep; }
trash_args() { echo "-drive file=progdisk.img,format=raw,if=ide -drive file=exfat.img,format=raw,if=none,id=nx -device nvme,drive=nx,serial=trashx"; }
trash_cmds() { cat <<'TEOF'
disks
mount usb9 0 rw
mount ata0 0 rw
echo one > A.TXT
echo two > B.TXT
mkdir D
echo three > D/C.TXT
rm A.TXT
trash
ls TRASH
undo
cat A.TXT
rm A.TXT
rm D/C.TXT
trash
trash restore 2
cat D/C.TXT
mv B.TXT E.TXT
undo
cat B.TXT
rmdir /s D
undo
cat D/C.TXT
rm --now B.TXT
cat B.TXT
undo
cat A.TXT
rm A.TXT
cd TRASH
rm 1-A.TXT
cd /
trash
rm D/C.TXT
trash empty
trash
undo
fsckfat
mount nvme0 0 rw
rm frag.txt
trash
undo
sha256 frag.txt
TEOF
}
trash_want() { cat <<'TEOF'
has:No such disk (disks lists them)
has:Mounted: partition 0 of ata0, FAT32, writable
has:OK: in the trash as number 1 (undo, or trash restore 1, puts it back; trash empty frees its room)
line:  1  /A.TXT
has:1 in the trash
has:1-A.TXT
has:OK: /A.TXT is back from the trash
has:OK: in the trash as number 2
line:  2  /D/C.TXT
has:OK: /D/C.TXT is back
line: three
has:OK (undo puts it back)
has:OK: /E.TXT is /B.TXT again
line: two
has:OK: /D is back from the trash
has:(it was in the trash: deleted for good)
has:OK: the trash is empty, and its room free
has:The trash is empty
has:Nothing to undo
has:Mounted: partition 0 of nvme0, exFAT, writable
line:  1  /frag.txt
has:OK: /frag.txt is back from the trash
nore:Not undone
nore:[kernel fault
nore:panic
TEOF
  # (frag.txt as it was before it went into the trash and came back)
  echo "has:$(mf "$WORK/mkexfat.log" frag.txt)  frag.txt"
}
# --- the trash on ext4 (the IDE disk its only one): a file into it and
# back, a rename undone, a folder into it, the trash emptied
trash4_prep() { ext4_prep; }
trash4_args() { echo "-drive file=ext4disk.img,format=raw,if=ide"; }
trash4_cmds() { cat <<'TEOF'
mount 0 0 rw
mkdir t
echo on ext4 > t/a.txt
rm t/a.txt
trash
undo
cat t/a.txt
mv README.TXT r.txt
undo
cat README.TXT
rmdir /s t
trash
undo
cat t/a.txt
rmdir /s t
trash empty
trash
ls
TEOF
}
trash4_want() { cat <<'TEOF'
has:ext4
has:OK: in the trash as number 1
line:  1  /t/a.txt
has:OK: /t/a.txt is back from the trash
line: on ext4
has:OK: /r.txt is /README.TXT again
line:  1  /t
has:OK: /t is back from the trash
has:OK: the trash is empty, and its room free
has:The trash is empty
nore:Not undone
nore:[kernel fault
nore:panic
TEOF
}

desktop_prep() { disk_prep; }
desktop_args() { echo "-drive file=progdisk.img,format=raw,if=ide"; }
desktop_cmds() { cat <<EOF
@until desktop: up 90
@sleep 2
@screendump @BUILD/d1.ppm
@mouse_move 3 0
@sleep 1
@screendump @BUILD/d2.ppm
!mount ata0 0 ro
!echo typed on the desktop
@sleep 1
@screendump @BUILD/d3.ppm
@sendkey alt-t
@sleep 1
@screendump @BUILD/d4.ppm
@sendkey alt-t
$(i=0; while [ $i -lt 9 ]; do echo '@mouse_move -127 -127'; i=$((i + 1)); done)
@sleep 1
@mouse_move 127 127
@mouse_move 127 127
@mouse_move 42 127
@mouse_move 0 83
@sleep 1
@screendump @BUILD/d5.ppm
@mouse_button 1
@mouse_button 0
@until browse 30
@sleep 4
@screendump @BUILD/d6.ppm
@sendkey esc
@sleep 2
@screendump @BUILD/d7.ppm
!mount ata0 0 rw
!echo keep me > K.TXT
!rm K.TXT
@sendkey ctrl-z
@sleep 2
!cat K.TXT
@sendkey tab
@sleep 1
@sendkey alt-n
@sleep 1
@type NFDIR
@sendkey ret
@sleep 2
!exit
echo back at the console
settings
@run echo "d1 pointer: \$(python3 -I -B ../../../scripts/ppm_check.py d1.ppm bbox 101a1b)"
@run echo "d2 pointer: \$(python3 -I -B ../../../scripts/ppm_check.py d2.ppm bbox 101a1b)"
@run echo "d5 pointer: \$(python3 -I -B ../../../scripts/ppm_check.py d5.ppm bbox 101a1b)"
@run for i in 1 3 4 6 7; do echo "d\$i dock: \$(python3 -I -B ../../../scripts/ppm_check.py d\$i.ppm count f9fafb 390 720 420 750)"; done
@run for i in 1 6 7; do echo "d\$i wall: \$(python3 -I -B ../../../scripts/ppm_check.py d\$i.ppm count e2e8f0)"; done
@run for i in 1 4; do echo "d\$i terminal: \$(python3 -I -B ../../../scripts/ppm_check.py d\$i.ppm bbox 1f2937)"; done
EOF
}
desktop_want() { cat <<'WEOF'
has:desktop: up
has:Mounted: partition 0 of ata0, FAT32
has:typed on the desktop
has:OK: in the trash as number 1
line: keep me
has:NFDIR made
has:back at the console
has:Starts in     : the desktop
nore:Esc: the text console
nore:[kernel fault
nore:panic
WEOF
}
desktop_after() {
  # (Colours since the table of December 22, 2026, theme.fd. The pointer is
  # found by its edge, 101a1b, white being the ground of Files too. The dock
  # is counted in a strip of its ground that no icon, pointer or shadow
  # covers; the browser is seen by the wall it covers.)
  local log="$1" a b n b1 b3 b6 b7 w1 w6 w7 t1 t4
  val() { grep -m1 "^$1: " "$log" | cut -d' ' -f3- ; }
  a=$(val "d1 pointer"); b=$(val "d2 pointer")
  case "$a$b" in *none*|'') echo "the pointer was not found: '$a', '$b'"; return 0 ;; esac
  n=$(( ${b%% *} - ${a%% *} ))
  [ "$n" = 3 ] || echo "a move of 3 took the pointer $n pixels to the right"
  b1=$(val "d1 dock"); b3=$(val "d3 dock"); b6=$(val "d6 dock"); b7=$(val "d7 dock")
  w1=$(val "d1 wall"); w6=$(val "d6 wall"); w7=$(val "d7 wall")
  case "$b1$b3$b6$b7$w1$w6$w7" in ''|*[!0-9]*) echo "the screendumps were not all read: '$b1' '$b3' '$b6' '$b7' '$w1' '$w6' '$w7'"; return 0 ;; esac
  [ "$b1" -gt 700 ] || echo "the dock is not there: $b1 pixels of its colour in the strip"
  n=$((b3 - b1)); [ ${n#-} -lt 30 ] || echo "a command's text went over the dock: $b1 pixels of its colour, then $b3"
  [ "$w1" -gt 200000 ] && [ "$w6" -lt 5000 ] || echo "the browser did not take the screen: $w6 pixels of the wall are left of $w1"
  [ "$b6" -lt 50 ] || echo "the browser did not cover the dock: $b6 pixels of its colour are left"
  n=$((b7 - b1)); [ ${n#-} -lt 30 ] || echo "after the browser the dock is not whole: $b1 pixels of its colour, then $b7"
  [ "$w7" -gt 270000 ] || echo "after the browser the wall is not whole: $w7 pixels of its colour, from $w1"
  t1=$(val "d1 terminal"); t4=$(val "d4 terminal")
  # Side by side, the Terminal has the right half: from the middle to the edge
  set -- $t4
  [ "${1:-0}" -ge 510 ] && [ "${1:-0}" -le 520 ] && [ "${3:-0}" -gt 1010 ] || echo "side by side, the Terminal is at '$t4' (it was at '$t1')"
  return 0
}

# ─── the hardware of 2015 on, as far as the emulator has it ───────────────
# `platform`: a q35 machine without its PIT (the tick is the local APIC's
# timer, measured by the ACPI PM timer: tick.fd), PCI Express's
# configuration space through MCFG (pcie.fd), SMBIOS's strings and the
# quirks (quirks.fd: no-msi given by hand to the e1000e's ids, so that its
# interrupt is the line; no-s3, so that sleep refuses), the 82574L (e1000e.fd)
# carrying DHCP, ping and a TCP connection to the test servers, the list of
# what has no driver (bus.fd: hcl) and the screen of a halt (panicscr.fd).
platform_args() { echo "-machine q35,pit=off -smbios type=1,manufacturer=Fides,product=Lab-Book-14 -nic none -netdev user,id=n0 -device e1000e,netdev=n0"; }
platform_cmds() { cat <<'EOF'
tick
pcie
quirks add no-msi 8086:10d3
quirks add no-s3
sleep
dhcp
ping
tcp
e1000e
nic
buses
hcl
fault screen
EOF
}
platform_want() { cat <<'EOF'
has:The tick (1 ms): the local APIC's timer (the PIT gave nothing in 30 ms: it took the PIT's place)
has:measured by: the ACPI PM timer
has:segment 0, buses 0 to 255 at 0xb0000000
has:0:2.0: [advanced error reporting] [serial number]
has:Machine: Fides Lab-Book-14 (firmware SeaBIOS
has:SMBIOS 3.0 at
has:device 8086:10d3: no-msi
has:quirks given by hand: no-s3
has:sleep: refused on this machine (quirks: no-s3, it would not wake)
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
has:Recv:
has:Intel e1000e: up at 0:2.0, device 8086:0x10d3
has:link up, 1000 Mb/s, full duplex
has:interrupt: its line
has:e1000e <- carries the network
has:PCI  00:02.0  8086:10d3  class 02:00:00  Intel 82574L (e1000e) -> e1000e
has:ACPI PNP0A08  (PNP0A03) \_SB_.PCI0  PCI root bridge -> pci, intr
has:PCI  00:1f.3  8086:2930  class 0c:05:00  Intel ICH9 SMBus -> smbus
has:nothing: every device found has a driver here
has:fault screen: the screen of a halt drawn at the top
nore:[kernel fault]
EOF
}

# `igb`: the 82576 (igc.fd, the igb half: advanced descriptors, its PHY's
# autonegotiation restarted, MSI) carrying DHCP, ping and TCP
igb_args() { echo "-machine q35 -nic none -netdev user,id=n0 -device igb,netdev=n0"; }
igb_cmds() { cat <<'EOF'
dhcp
ping
tcp
igc
EOF
}
igb_want() { cat <<'EOF'
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
has:Recv:
has:Intel igb/igc: up at 0:2.0, device 8086:0x10c9 (igb)
has:link up, 1000 Mb/s, full duplex
has:interrupt: MSI
nore:[kernel fault]
EOF
}

# `usbnet`: QEMU's usb-net behind the xHCI controller: RNDIS chosen before
# the network starts (usbnet.fd's messages: INITIALIZE, a QUERY of the
# address, SET of the filter, the 44-byte header of each packet), then DHCP,
# ping, TCP; and what `buses` says of it
usbnet_args() { echo "-nic none -device qemu-xhci -netdev user,id=n0 -device usb-net,netdev=n0"; }
usbnet_cmds() { cat <<'EOF'
usbnet rndis
dhcp
ping
tcp
usbnet
buses
EOF
}
usbnet_want() { cat <<'EOF'
has:it offers: RNDIS (configuration 2) <- used CDC-ECM (configuration 1)
has:up, RNDIS
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
has:Recv:
has:USB  0525:a4a2  slot 1  class 02  communications -> network (usbnet)
nore:[kernel fault]
EOF
}

# `wifi`: the 802.11 station (wlan.fd) and WPA2 (wpa.fd) against the two
# access points scripts/tests/wifisim.py plays on the guest's COM2 (netlab.sh
# starts it): the vectors of `wpa test`, a scan, a passphrase refused (the
# access point finds message 2's MIC wrong and sends the station away, or
# the station's wait for message 3 ends first: either is said), the right one (the 4-way
# handshake, the GTK unwrapped), then DHCP, ARP, ping and DNS over CCMP
wifi_args() { echo "-nic none -chardev socket,id=wl,host=127.0.0.1,port=19500,server=on,wait=off -serial chardev:wl"; }
wifi_cmds() { cat <<'EOF'
wpa test
wifi scan
wifi connect FidesLab not-the-passphrase
wifi connect FidesLab fides-lab-pass
dhcp
ping 192.168.77.1
resolve example.com
wifi
EOF
}
wifi_want() { cat <<'EOF'
has:10 of 10
has:wifi: 2 network(s) heard
has:FidesOpen  02:fd:00:00:00:02  channel 6  open
has:FidesLab  02:fd:00:00:00:01  channel 6  WPA2
has:wifi: not joined: 
has:wifi: joined FidesLab (WPA2: the 4-way handshake done, the keys in)
has:DHCP ACK 192.168.77.50
has:Reply from 192.168.77.1
has:example.com is 192.168.77.1
has:state: joined FidesLab (02:fd:00:00:00:01), WPA2-PSK, CCMP, AID 
has:wifisim: 4way msg2 mic FAILED
has:wifisim: 4way done 02:fd:57:4c:41:4e
nore:[kernel fault]
EOF
}

# `brpriv`: what the browser does for a person's privacy without being asked
# (December 22, 2026), and what its toolbar does. The disk has the first root
# of the test (ROOTS.PEM): the secure connection to the server of port 443
# (netlab.sh) is checked against it. The tracker is the address of this
# machine on its own network, by which the emulator's guest reaches it (so
# that it is another site, and its server is the one of port 18642, which
# writes to the same log). One page is asked for twice: with the trackers
# blocked (its tracker's files are then /x/t1.*) and with them allowed
# (/x/t2.*): the log says which were asked for. In screen mode: the toolbar,
# the lock, an address typed in the field whole, one completed from the
# bookmarks, a link followed and one completed from the history, then Fire
# (which forgets the history and what was typed, and keeps the bookmarks).
# The address of this machine on its own network, as the emulator's guest
# reaches it (the suite runs on Windows with QEMU in WSL: the address is
# asked of the side QEMU runs on, `HOST` below)
wslip() {
  if [ -z "${WSLIP:-}" ]; then
    if [ "${HOST:-}" = windows ]; then WSLIP=$(wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e hostname -I 2>/dev/null | cut -d' ' -f1 | tr -d '\r '); else WSLIP=$(hostname -I | cut -d' ' -f1); fi
  fi
  echo "$WSLIP"
}
brpriv_prep() {
  "$PY" -I -B scripts/mkdisk.py "$WORK/brpdisk.img" scripts/tests/tlspki/a.pem=ROOTS.PEM > "$WORK/brpdisk.mk.log" 2>&1
}
brpriv_args() { echo "-drive file=brpdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
brpriv_cmds() { cat <<EOF
mount ata0 0 rw
theme
@screendump @BUILD/priv-c1.ppm
theme dark
clear
@screendump @BUILD/priv-c2.ppm
theme
theme light
theme hc
theme
theme light
search
search no-mark
search http://10.0.2.2:18641/x/search?q=%s
browse -l -b http://10.0.2.2:18641/s/z1
browse -l -b http://10.0.2.2:18641/p-ok.html
browse -l http://10.0.2.2:18641/x/cookie
cookies
adblock
adblock add $(wslip)
browse -l http://10.0.2.2:18641/x/tpage?h=$(wslip)&n=1
adblock
adblock off
browse -l http://10.0.2.2:18641/x/tpage?h=$(wslip)&n=2
cookies
browse -l http://10.0.2.2:18641/x/tone?h=$(wslip)&n=3
adblock on
browse -l http://10.0.2.2:18641/x/tpage?h=10.0.2.2&n=4
browse -l http://10.0.2.2/hello
browse -l http://$(wslip)/p-plain-80.html
browse -l fides:keys
browse -l ducks in ponds
theme dark
~browse http://10.0.2.2:18641/p-ok.html
@sleep 10
@screendump @BUILD/priv-4.ppm
@sendkey esc
@sleep 3
theme light
~browse http://10.0.2.2:18641/p-ok.html
@sleep 10
@screendump @BUILD/priv-1.ppm
@sendkey u
@type https://10.0.2.2/hello
@sendkey ret
@sleep 12
@screendump @BUILD/priv-2.ppm
@sendkey u
@type http://10.0.2.2:18641/s/z
@sendkey tab
@sendkey ret
@sleep 8
@sendkey u
@type http://10.0.2.2:18641/s/z2
@sendkey ret
@sleep 8
@sendkey u
@type http://10.0.2.2:18641/s/link
@sendkey ret
@sleep 8
@sendkey tab
@sendkey ret
@sleep 8
@sendkey u
@type http://10.0.2.2:18641/s/h
@sendkey tab
@sendkey ret
@sleep 8
@sendkey esc
@sleep 3
cat HISTORY.TXT
browse -l fides:home
~browse http://10.0.2.2:18641/p-ok.html
@sleep 10
@sendkey u
@type http://10.0.2.2:18641/s/z
@sendkey tab
@sendkey ret
@sleep 8
@sendkey x
@sleep 6
@screendump @BUILD/priv-3.ppm
@sendkey esc
@sleep 3
ls
cat HISTORY.TXT
cookies
browse -l fides:home
~browse http://10.0.2.2:18641/p-ok.html
@sleep 10
@sendkey u
@type http://10.0.2.2:18641/s/h
@sendkey tab
@sendkey ret
@sleep 6
@sendkey u
@type http://10.0.2.2:18641/s/z
@sendkey tab
@sendkey ret
@sleep 8
@sendkey esc
@sleep 3
@run echo "p1 face: \$(python3 -I -B ../../../scripts/ppm_check.py priv-1.ppm px 600 2)"
@run echo "p1 field: \$(python3 -I -B ../../../scripts/ppm_check.py priv-1.ppm px 600 16)"
@run echo "p1 lock: \$(python3 -I -B ../../../scripts/ppm_check.py priv-1.ppm px 126 16)"
@run echo "p1 fire: \$(python3 -I -B ../../../scripts/ppm_check.py priv-1.ppm px 1004 16)"
@run echo "p1 edge: \$(python3 -I -B ../../../scripts/ppm_check.py priv-1.ppm px 600 31)"
@run echo "p2 lock: \$(python3 -I -B ../../../scripts/ppm_check.py priv-2.ppm px 126 16)"
@run echo "p3 face: \$(python3 -I -B ../../../scripts/ppm_check.py priv-3.ppm px 600 2)"
@run echo "p3 fire: \$(python3 -I -B ../../../scripts/ppm_check.py priv-3.ppm px 1004 16)"
@run echo "p4 face: \$(python3 -I -B ../../../scripts/ppm_check.py priv-4.ppm px 600 2)"
@run echo "p4 lock: \$(python3 -I -B ../../../scripts/ppm_check.py priv-4.ppm px 126 16)"
@run echo "p4 bar: \$(python3 -I -B ../../../scripts/ppm_check.py priv-4.ppm px 600 760)"
@run echo "c1 console: \$(python3 -I -B ../../../scripts/ppm_check.py priv-c1.ppm px 1000 700)"
@run echo "c2 console: \$(python3 -I -B ../../../scripts/ppm_check.py priv-c2.ppm px 1000 700)"
EOF
}
brpriv_want() { cat <<EOF
has:Theme: light (
has:Theme applied: dark
has:Theme: dark (
has:Theme applied: high contrast
has:Search: words that are not an address go to https://lite.duckduckgo.com/lite/?q=%s
has:search ADDRESS: an address of at most 199 signs, with %s once, where the words go
has:Search: words that are not an address go to http://10.0.2.2:18641/x/search?q=%s
has:=== Browser Session Cookies ===
has:Ad/tracker blocker: ON (
has:From now on nothing is asked of $(wslip) while a page of another site is shown.
has:/x/t1.css: not asked for: $(wslip) is on the list of trackers
has:/x/t1.js: not asked for: $(wslip) is on the list of trackers
has:/x/t1.png: not asked for: $(wslip) is on the list of trackers
has:not asked for: 3 of this page's requests (the last: $(wslip))
has:names on the list; 3 not asked for since the browser was started
has:Ad/tracker blocker: OFF
has:END-TPAGE
has:END-TONE
has:TRACKER-JS RAN
has:| 1.3:
has:| server.
has:https first: asked for in plain http, fetched the secure way: https://10.0.2.2/hello
has:| PLAIN80
has:https first: the host takes no secure connection; fetched the plain way
has:GET /hello -> 200
has:GET /p-plain-80.html HTTP/1.1" 200
has:T 272 16 2 81 - - -1 | browser
has:| types
has:| top;
has:| WORDS:
has:| ducks
has:| ponds
has:GET /x/search?q=ducks+in+ponds
has:GET /s/z1
has:GET /s/z2
has:GET /s/link
has:GET /s/h3
has:| http://10.0.2.2:18641/s/h3
has:| Favourites
has:| referrer
has:| ever
has:| sent:
has:cookies: jar is empty
has:p1 face: f9fafb
has:p1 field: ffffff
has:p1 lock: b45309
has:p1 fire: ea580c
has:p1 edge: d1d5db
has:p2 lock: 2563eb
has:p3 face: f9fafb
has:p3 fire: ea580c
has:p4 face: 1f2937
has:p4 lock: fcd34d
has:p4 bar: 374151
has:c1 console: ffffff
has:c2 console: 000000
nore:[kernel fault
nore:panic
EOF
}
brpriv_after() {
  # What the servers of the browser saw (their logs are at the end of this
  # one), what the start page listed before Fire and after, and the numbers
  # of the screendumps
  local log="$1" seen ser home1 home2 n1 n2 n3 ck all gpc ref z1 z2 h3
  seen=$(awk '/--- the browser.s servers/{p=1} p' "$log")
  n1=$(printf '%s\n' "$seen" | grep -c "GET /x/t1\.")
  n2=$(printf '%s\n' "$seen" | grep -c "GET /x/t2\.")
  [ "$n1" = 0 ] || echo "with the blocker on, $n1 of the tracker's files were asked for"
  [ "$n2" = 3 ] || echo "with the blocker off, $n2 of the tracker's 3 files were asked for"
  # A page's script that comes after a picture, of the page's own site (so
  # not blocked): asked for and run. Until December 22, 2026 the scripts were
  # named at the first layout of a page and read after the last, between
  # which the addresses of the page were made anew: the script was asked for
  # at the place of the picture's address, and never ran
  n4=$(printf '%s\n' "$seen" | grep -c "GET /x/t4\.js")
  [ "$n4" = 1 ] || echo "the script after a picture, of the page's own site, was asked for $n4 times: once"
  # The page with one picture of the tracker, asked for with the blocker off
  n3=$(printf '%s\n' "$seen" | grep -c "GET /x/t3\.")
  [ "$n3" = 1 ] || echo "with the blocker off, the page with one picture asked for it $n3 times"
  # A cookie set by the tracker (a sheet, a script or a picture of another site) going back to it
  ck=$(printf '%s\n' "$seen" | grep "GET /x/t[23]\." | grep -c "Cookie:")
  [ "$ck" = 0 ] || echo "a cookie of another site went back to it: $ck requests"
  # Every request says Sec-GPC: 1, and none says where it came from
  all=$(printf '%s\n' "$seen" | grep -c "GET \|POST ")
  gpc=$(printf '%s\n' "$seen" | grep "GET \|POST " | grep -c "Sec-GPC: 1")
  [ "$all" = "$gpc" ] || echo "Sec-GPC: 1 went with $gpc of $all requests"
  ref=$(printf '%s\n' "$seen" | grep -c "Referer:")
  [ "$ref" = 0 ] || echo "a referrer was sent: $ref requests"
  # The addresses completed, in the order the field offers them: what was
  # typed in the session first, then the bookmarks, then the history. So
  # "…/s/z" + Tab takes z1 from the bookmarks while z2 is not typed yet, z2
  # once it is (once typed whole, once completed from what was typed), and z1
  # again after Fire, which forgets what was typed and keeps the bookmarks
  # (z1: asked for at the start as a bookmark, completed twice); h3 from the
  # history (a link once, completed once; never again after Fire). (A listing
  # says a word on a line of its own: a text of several words is looked for
  # by one)
  z1=$(printf '%s\n' "$seen" | grep -c "GET /s/z1 ")
  z2=$(printf '%s\n' "$seen" | grep -c "GET /s/z2 ")
  h3=$(printf '%s\n' "$seen" | grep -c "GET /s/h3 ")
  [ "$z1" -ge 3 ] || echo "/s/z1 was asked for $z1 times: kept as a bookmark, completed from it before z2 is typed and after Fire"
  [ "$z2" = 2 ] || echo "/s/z2 was asked for $z2 times: typed once, completed from what was typed once"
  [ "$h3" = 2 ] || echo "/s/h3 was asked for $h3 times: a link once, the history's completion once, and never after Fire"
  # The start page before Fire lists where the person has been; after, it does not
  ser=$(awk '/===== netlab: what the servers saw/{exit} {print}' "$log")
  home1=$(printf '%s\n' "$ser" | awk '/browse -l fides:home/{n++} n==1')
  home2=$(printf '%s\n' "$ser" | awk '/browse -l fides:home/{n++} n==2')
  printf '%s\n' "$home1" | grep -q "| been" || echo "before Fire, the start page did not list where the person had been"
  if printf '%s\n' "$home2" | grep -q "| been"; then echo "after Fire, the start page still lists where the person had been"; fi
  if printf '%s\n' "$home2" | grep -q "/s/h3"; then echo "after Fire, the start page still has the address of a page been to"; fi
}

# `bnew`, and `bkeep` after it (it boots the volume the first left, as cutboot
# follows cutwrite): the browser's work of December 22, 2026 after the privacy
# rows. A page's icon (a listing says which file and what it was made; the
# count of its colour in a screendump's rectangle says it is drawn by the
# address field), the line of a load's progress in a listing, a name added
# kept in ADBLOCK.CFG from one boot to the next, a link's file saved with
# Ctrl+S (the link chosen with Tab: where the pointer is is another
# session's to change), and pages kept in memory for Back and Forward (what
# the servers saw says how often each was asked for)
bnew_prep() {
  "$PY" -I -B scripts/mkdisk.py "$WORK/bnewdisk.img" scripts/tests/tlspki/a.pem=ROOTS.PEM > "$WORK/bnewdisk.mk.log" 2>&1
}
bnew_args() { echo "-drive file=bnewdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
bnew_keep() { :; }
bnew_cmds() { cat <<EOF
mount ata0 0 rw
adblock
adblock add tracker.example
cat ADBLOCK.CFG
adblock
browse -l http://10.0.2.2:18641/icon.html
browse -l http://10.0.2.2:18641/iconj.html
~browse http://10.0.2.2:18641/icon.html
@sleep 10
@screendump @BUILD/bnew-1.ppm
@sendkey esc
@sleep 3
~browse http://10.0.2.2:18641/s/link
@sleep 10
@sendkey tab
@sendkey ret
@sleep 8
@sendkey b
@sleep 8
@sendkey f
@sleep 8
@sendkey b
@sleep 8
@sendkey tab
@sleep 2
@sendkey ctrl-s
@sleep 4
@sendkey ret
@sleep 8
@screendump @BUILD/bnew-2.ppm
@sendkey esc
@sleep 3
@run echo "b1 icon: \$(python3 -I -B ../../../scripts/ppm_check.py bnew-1.ppm count e67e22 146 6 170 26)"
ls
EOF
}
bnew_want() { cat <<'EOF'
has:Ad/tracker blocker: ON (362 names on the list)
has:From now on nothing is asked of tracker.example while a page of another site is shown.
has:Ad/tracker blocker: ON (363 names on the list)
has:  added: tracker.example (in ADBLOCK.CFG)
has:icon: /icon32.png (32x32, made 16x16)
has:icon: /photo.jpg (320x240, made 16x16)
has:progress: connecting waiting receiving
has:| ICON-END
has:| ICONJ-END
has:GET /s/link
has:GET /s/h3
has:GET /icon32.png
has:GET /photo.jpg
has:h3.htm
nore:(not read)
nore:[kernel fault
nore:panic
EOF
}
bnew_after() {
  # How often the servers were asked for each page gone back to (the log of
  # the servers is at the end of this one): once each. Back and Forward
  # showed the pages as they were kept in memory, and Ctrl+S had the link's
  # file from there
  local log="$1" seen nl nh ni
  seen=$(awk '/--- the browser.s servers/{p=1} p' "$log")
  nl=$(printf '%s\n' "$seen" | grep -c "GET /s/link ")
  nh=$(printf '%s\n' "$seen" | grep -c "GET /s/h3 ")
  ni=$(printf '%s\n' "$seen" | grep -c "GET /icon32.png ")
  [ "$nl" = 1 ] || echo "/s/link was asked for $nl times: once (Back shows it as it is kept in memory)"
  [ "$nh" = 1 ] || echo "/s/h3 was asked for $nh times: once (Forward and Back show it as it is kept in memory, and Ctrl+S saves it from there)"
  [ "$ni" = 2 ] || echo "the page's icon was asked for $ni times: twice (once for the listing, once for the page shown)"
  # The icon by the address field: its orange, counted where the icon is
  # drawn (one pixel could be the white ring of the icon, or move with the
  # toolbar: on another kernel of the same day the icon was one pixel left)
  val() { grep -m1 "^$1: " "$log" | cut -d' ' -f3- ; }
  ni=$(val "b1 icon")
  [ -n "$ni" ] && [ "$ni" -gt 100 ] || echo "the icon by the address field has $ni pixels of its orange in its place: more than 100"
}
bkeep_prep() {
  # The volume as the first boot left it: a volume nothing was written to
  # would pass for the wrong reason
  if [ ! -s "$WORK/bnew/bnewdisk.img" ] || [ "$WORK/bnew/bnewdisk.img" -ot "$WORK/kernel.bin" ]; then
    echo "bkeep: no volume bnew wrote to in this WORK (it follows bnew)"; return 1
  fi
  cp "$WORK/bnew/bnewdisk.img" "$WORK/bkeepdisk.img"
}
bkeep_args() { echo "-drive file=bkeepdisk.img,format=raw,if=ide"; }
bkeep_cmds() { cat <<'EOF'
mount ata0 0 rw
cat ADBLOCK.CFG
adblock
adblock del tracker.example
cat ADBLOCK.CFG
adblock
ls
EOF
}
bkeep_want() { cat <<'EOF'
has:add tracker.example
has:Ad/tracker blocker: ON (363 names on the list)
has:  added: tracker.example (in ADBLOCK.CFG)
has:Off the list of those added: tracker.example (a name written in the list in the kernel stays on it)
has:Ad/tracker blocker: ON (362 names on the list)
has:h3.htm
nore:[kernel fault
nore:panic
EOF
}
bkeep_after() {
  # The file after the name was taken off the list again: without it
  local log="$1" after
  after=$(awk '/cat ADBLOCK.CFG/{n++} n==2' "$log")
  if printf '%s\n' "$after" | grep -q "add tracker.example"; then echo "after adblock del, ADBLOCK.CFG still holds the name"; fi
}
# `kvm` (not in the default list: it needs /dev/kvm where QEMU runs): the
# host's processor, whose x2APIC the LAPIC layer takes (apic.fd), and the
# switch to long mode's EFER written in one piece (vm.fd); the network on
# the e1000e. `bash scripts/qemu-regress.sh kvm`
kvm_args() { echo "-machine q35 -accel kvm -cpu host -nic none -netdev user,id=n0 -device e1000e,netdev=n0"; }
kvm_cmds() { cat <<'EOF'
apic
tick
dhcp
ping
EOF
}
kvm_want() { cat <<'EOF'
has:Local APIC: x2APIC
has:DHCP ACK 10.0.2.15
has:Reply from 10.0.2.2
nore:[kernel fault]
EOF
}

# Two copies of the program of the SSE registers beside the shell, with
# patterns of their own, started one right after the other so that they run
# together for most of their four thousand sleeps: the floating-point state
# each has is kept at every switch of context (kernel/sched.fd, "The
# floating-point state"). The odd number says one line, the even number the
# other. (On a kernel that keeps none, each finds the other's pattern and
# ends with 1: seen December 23, 2026.)
fpsse_cmds() { cat <<'EOF'
spawn 19
spawn 19
@until fpsse-odd-held: 90
@until fpsse-even-held: 90
jobs
EOF
}
fpsse_want() { cat <<'EOF'
has:fpsse-odd-held:
has:fpsse-even-held:
has:16 SSE registers kept through 4000 sleeps
nore:changed with rounds to go
nore:exited with 1
nore:ended by the kernel
has:exited with 0
nore:kernel fault
EOF
}

# A prep keeps its image in WORK from one run to the next: forget the image
# when one of the files named is newer than it (newer_than_image <image> <file>...)
newer_than_image() {
  local img=$1 s; shift
  [ -f "$img" ] || return 1
  for s in "$@"; do
    if [ -e "$s" ] && [ "$s" -nt "$img" ]; then rm -f "$img"; return 0; fi
  done
  return 1
}

# ─── the engine outside the kernel: its page reader as a program of ring 3 ──
# engine/fides/epage.fd is built by scripts/mkfidprog.py into an ELF file,
# put with a page written for it (engine/fides/test/page1.html) on a volume
# of the test, and started beside the shell (`spawn`: a program beside the
# shell has a break that goes far). It reads the page, makes its tree with
# the engine's own modules (dom, htmltok, htmltree, htmlmodes: the code the
# host's tools/htmldump is built of) and says what it made. The numbers it
# must say are what the host's reader makes of the page
# (engine/fides/golden.py).
epage_prep() {
  newer_than_image "$WORK/epage.img" engine/fides/*.fd engine/fides/test/page1.html scripts/mkfidprog.py \
      engine/dom.fd engine/htmlbase.fd engine/entities.fd engine/kwords.fd engine/uni.fd engine/unicode.fd \
      engine/htmltok.fd engine/htmltree.fd engine/htmlmodes.fd
  [ -f "$WORK/epage.img" ] && return 0
  local d="$WORK/epage-prog"
  mkdir -p "$d"
  # the page as the volume holds it: its lines end in LF
  "$PY" -c "import sys; open(sys.argv[2], 'wb').write(open(sys.argv[1], 'rb').read().replace(b'\r\n', b'\n'))" engine/fides/test/page1.html "$d/EPAGE.HTM" || return 1
  "$PY" scripts/mkfidprog.py build "$d/EPAGE.ELF" --main engine/fides/epage.fd \
      --with engine/fides/os.fd --with engine/fides/mem.fd --with engine/fides/dumpbuf.fd \
      --with engine/dom.fd --with engine/htmlbase.fd --with engine/entities.fd --with engine/kwords.fd \
      --with engine/uni.fd --with engine/unicode.fd --with engine/htmltok.fd --with engine/htmltree.fd \
      --with engine/htmlmodes.fd > "$WORK/epage.build.log" 2>&1 || return 1
  "$PY" scripts/mkdisk.py "$WORK/epage.img" "$d/EPAGE.ELF=EPAGE.ELF" "$d/EPAGE.HTM=EPAGE.HTM" > "$WORK/epage.disk.log" 2>&1
}
epage_args() { echo "-drive file=epage.img,format=raw,if=ide"; }
epage_cmds() { cat <<'EOF'
spawn EPAGE.ELF
@until done 90
jobs
EOF
}
epage_want() { cat <<'EOF'
has:label: can use the screen, the keyboard, files, more memory; cannot use the network, other programs
has:EPAGE.ELF started as
has:epage: EPAGE.HTM: 2075 bytes
has:epage: 128 lines, 3264 bytes of them; their print 4b65a0d467dae0f9 aee6754e76247354
has:epage: 0 document CSS1Compat
has:epage: 1 doctype html "" ""
has:epage: 1 element html lang="en"
has:epage: 3 element title
has:epage: 4 text "Page one & <b>the rest</b>"
has:exited with 0
nore:kernel fault
nore:page fault
nore:panic:
nore:out of memory
nore:not a file this program may read
nore:could not be read
EOF
}

# ─── the smallest program of Fid in ring 3 (engine/fides/probe.fd) ────────
# Built by scripts/mkfidprog.py, on a volume of the test, started beside the
# shell: what the platform gives a program, in lines (probe.fd says which).
fprobe_prep() {
  newer_than_image "$WORK/fprobe.img" engine/fides/*.fd scripts/mkfidprog.py
  [ -f "$WORK/fprobe.img" ] && return 0
  local d="$WORK/fprobe-prog"
  mkdir -p "$d"
  "$PY" scripts/mkfidprog.py build "$d/FPROBE.ELF" --main engine/fides/probe.fd \
      --with engine/fides/os.fd --with engine/fides/mem.fd > "$WORK/fprobe.build.log" 2>&1 || return 1
  "$PY" scripts/mkdisk.py "$WORK/fprobe.img" "$d/FPROBE.ELF=FPROBE.ELF" > "$WORK/fprobe.disk.log" 2>&1
}
fprobe_args() { echo "-drive file=fprobe.img,format=raw,if=ide"; }
fprobe_cmds() { cat <<'EOF'
spawn FPROBE.ELF
@until hello 90
@sleep 2
jobs
EOF
}
fprobe_want() { cat <<'EOF'
has:label: can use the screen, more memory
has:FPROBE.ELF started as
has:fp3 B 1
has:fp3 D 77
has:fp3 E 7812437500 56
has:fp3 F 42
has:fp3 G 3fd8000000000000
has:fp3 H 3fd3333333333334
has:fp3 I 3fd5555555555555
has:fp3 J 33
has:fp3 K 9007199254740993
has:fp3 L 4340000000000000
has:fp3 Z hello from a program of Fid in ring 3
has:exited with 0
nore:kernel fault
nore:page fault
nore:panic:
nore:no block from p_malloc
EOF
}

# ─── The connection kept, and the cache of a page's parts ─────────────────
# kernel/webget.fd since December 23, 2026. Until then each file of a page
# was asked for on a connection of its own (a TCP connection made, and a TLS
# handshake made, for each). Now the connection of an answer that came whole
# is kept for the next file of the same place: the lab's server on 8460 keeps
# its connections (KEEPALIVE=1), and the kernel's `kept` command says what is
# kept and how the last fetch went. Three fetches of that place go over one
# connection (the third's answer is in chunks: its end is read to the empty
# line, or the next answer would begin behind it); a fetch of another place
# closes it; `kept off` closes it, and none is kept. And a part of a page
# that the server says is fresh (Cache-Control: max-age) is not asked for
# again while it is: the browser's server has /x/kpage, whose sheet, script
# and picture are said to be fresh and one picture is said nothing of; the
# page loaded again, the first three are answered from the memory and the
# last is asked for. What the servers saw is counted after the boot.
# (Loaded again after 18 seconds: a connection is kept for 15, so the second
# load makes its own. Until December 24, 2026 ten were enough, because the
# kernel's clock ran twice too fast here: tick.fd, tick_recheck)
kept_prep() {
  [ -f scripts/tests/tlspki/a.chain.crt ] || "$PY" scripts/mktlspki.py scripts/tests/tlspki > "$WORK/tlspki.mk.log" 2>&1
  if [ ! -f "$WORK/keptdisk.img" ]; then
    "$PY" -I -B scripts/mkdisk.py "$WORK/keptdisk.img" scripts/tests/tlspki/a.pem=ROOTS.PEM > "$WORK/keptdisk.mk.log" 2>&1
  fi
}
kept_args() { echo "-drive file=keptdisk.img,format=raw,if=ide -netdev user,id=n0 -device e1000,netdev=n0"; }
kept_cmds() { cat <<'EOF'
mount ata0 0 ro
rss https://10.0.2.2:8460/hello
kept
rss https://10.0.2.2:8460/chunked/5000
kept
rss https://10.0.2.2:8460/page.html
kept
rss https://10.0.2.2:8443/hello
kept
rss https://10.0.2.2:8460/size/100000
kept
kept off
kept
rss https://10.0.2.2:8460/hello
kept
kept on
~browse http://10.0.2.2:18641/x/kpage
@sleep 18
@sendkey r
@sleep 10
@sendkey esc
@sleep 3
EOF
}
kept_want() { cat <<'EOF'
has:Mounted: partition 0 of ata0, FAT32, read-only
has:kept: a connection to 10.0.2.2:8460, secure, kept
has:ms ago for the next file of that place (on); 0 request(s) were made on a kept connection
has:kept: the last fetch took
has:ms, on a connection made anew
has:(on); 1 request(s) were made on a kept connection
has:ms, its request on a connection kept
has:(on); 2 request(s) were made on a kept connection
has:kept: no connection is kept (on); 2 request(s) were made on a kept connection
has:kept: off (every file is asked for on a connection of its own; the one kept is closed)
has:kept: no connection is kept (off); 2 request(s) were made on a kept connection
has:kept: on (after an answer whole
nore:[kernel fault
nore:panic
EOF
}
kept_after() {
  # What the servers saw (at the end of this log). On 8460: three connections
  # (the first three fetches over one; one after a fetch of another place
  # came between, which closed it; one after `kept off` closed that), and
  # five requests. On 8443, whose server closes after each answer: one
  # connection, one request. The browser's server: the page twice, what it
  # says fresh once, what it says nothing of twice, each load's files over one
  # kept connection (two connections after the lab's first seconds: the lab's
  # own looks at its servers come before then)
  local log="$1" k a b
  k=$(awk '/^--- TLS \(keep\)/{p=1; next} /^--- /{p=0} p' "$log")
  a=$(awk '/^--- TLS \(a\)/{p=1; next} /^--- /{p=0} p' "$log")
  b=$(awk '/^--- the browser.s servers/{p=1} p' "$log")
  local n
  n=$(printf '%s\n' "$k" | grep -c '^TLS ') || true
  [ "$n" = 3 ] || echo "kept: the server on 8460 saw $n connections: three"
  n=$(printf '%s\n' "$k" | grep -c '^GET ') || true
  [ "$n" = 5 ] || echo "kept: the server on 8460 was asked $n times: five"
  n=$(printf '%s\n' "$a" | grep -c '^TLS ') || true
  [ "$n" = 1 ] || echo "kept: the server on 8443 saw $n connections: one"
  n=$(printf '%s\n' "$a" | grep -c '^GET ') || true
  [ "$n" = 1 ] || echo "kept: the server on 8443 was asked $n times: one"
  n=$(printf '%s\n' "$b" | grep -c 'GET /x/kpage ') || true
  [ "$n" = 2 ] || echo "kept: the page /x/kpage was asked for $n times: twice (loaded again)"
  n=$(printf '%s\n' "$b" | grep -c 'GET /x/kc/a.css ') || true
  [ "$n" = 1 ] || echo "kept: the sheet the server says is fresh was asked for $n times: once"
  n=$(printf '%s\n' "$b" | grep -c 'GET /x/kc/a.js ') || true
  [ "$n" = 1 ] || echo "kept: the script the server says is fresh was asked for $n times: once"
  n=$(printf '%s\n' "$b" | grep -c 'GET /x/kc/a.png ') || true
  [ "$n" = 1 ] || echo "kept: the picture the server says is fresh was asked for $n times: once"
  n=$(printf '%s\n' "$b" | grep -c 'GET /x/kn/b.png ') || true
  [ "$n" = 2 ] || echo "kept: the picture the server says nothing of was asked for $n times: twice"
  n=$(printf '%s\n' "$b" | awk '/-- connection/ && $1 + 0 >= 5' | wc -l | tr -d ' ') || true
  [ "$n" = 2 ] || echo "kept: the browser's servers saw $n connections after the lab's first seconds: two (the files of each load over one kept connection)"
}

# ─── programs built for Linux (kernel/linux.fd) ──────────────────────────
# A disk made by scripts/mklinux.sh, inside Linux (WSL on a Windows host): its
# own ls, sort, grep and dash as they are, and the three programs of
# scripts/tests/linux. `linux`: what the calls answer (files, pipes, signals,
# threads); `linuxsh`: a shell typed at, a program beside the shell, one ended
# by Esc, and 60 programs one after the other, then 90 more, after which the
# pages free are as many as after the first 60 (whose places, and the pages of
# the files they read, are kept).
linux_disk() {
  [ -f "$WORK/linuxdisk.img" ] && return 0
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*)
    tr -d '\r' < scripts/mklinux.sh > "$WORK/mklinux.lf.sh"
    MSYS_NO_PATHCONV=1 wsl ${WSL_DISTRO:+-d "$WSL_DISTRO"} -e bash "$(wslp "$WORK/mklinux.lf.sh")" "$(wslp "$WORK/linuxdisk.img")" "$(wslp "$here/scripts/tests/linux")" < /dev/null ;;
  *) bash scripts/mklinux.sh "$WORK/linuxdisk.img" scripts/tests/linux ;;
  esac
}
linux_prep() { linux_disk; }
linux_args() { echo "-m 3G -drive file=linuxdisk.img,format=raw,if=ide"; }
linux_cmds() { cat <<'EOF'
linux hello one 'two words'
linux hello-static
linux hello-fixed
linux ls -la /usr
linux signals
linux threads
linux sh /usr/bin/try.sh hi
elf /usr/bin/uname -s
EOF
}
linux_want() { cat <<'EOF'
line:arg 2: two words
line:file: written 42
has:hello-fixed
has:lib64
nore:Function not implemented
line:usr1 hits 2 d=6.50
line:segv caught 2
line:pipe 14 'from the child' wait 1 code 5
line:killed by 15
line:segv ends it: 11
line:ro 0 wx -1
line:mremap keeps 1
line:exec code 7
line:signals done
line:8 threads: count 160000 ok 8
line:ping-pong 200 turns done
line:many: 40 made, count right
line:timed wait timed out
line:exit with threads running: 3
line:threads done
line:script hi
line:found 1
line:kept
line:status 1
line:Linux
nore:kernel fault
nore:inside the kernel's side
EOF
}
linuxsh_prep() { linux_disk; }
linuxsh_args() { echo "-m 3G -drive file=linuxdisk.img,format=raw,if=ide"; }
linuxsh_cmds() { cat <<'EOF'
linux many.sh 60
jobs
linux many.sh 90
jobs
linux sh -c 'ls /usr/bin | grep -c many.sh; x=5; echo x is $x'
~linux sh
!echo typed $((6*7))
!ls /etc | grep mo
!exit 4
~linux sh -c 'echo waits; while true; do seq 1 3 > /dev/null; done'
@sleep 2
@sendkey esc
@sleep 2
linux sh -c 'sleep 1; echo beside' &
@sleep 3
jobs
EOF
}
linuxsh_want() { cat <<'EOF'
has:did 60 in
has:did 90 in
line:x is 5
line:linux: ended by signal 9
line:linux: exited with 4
has:typed 42
line:motd
line:waits
has:beside
nore:kernel fault
nore:inside the kernel's side
EOF
}
# The pages free after 90 more programs are those free before them
linuxsh_after() {
  local n
  n=$(tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*' | head -2 | sort -u | wc -l | tr -d ' ')
  [ "$n" = 1 ] || { echo "linuxsh: the pages free differ between the times they were said"; tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*'; }
}

# `linuxnet`: sockets between programs, TCP and UDP over the machine's own
# address (then again with one packet of every 20 lost), epoll, eventfd,
# timerfd, select. Each program says a line a call, and scripts/tests/linux/
# *.txt is what a Linux answered: the same is wanted, line for line
# Then calls no honest program makes, thousands of them (hostile.c).
# (first 70 small programs: `jobs` keeps a page for each of the last that ended,
# and the pages free are compared once that list is full)
linuxnet_prep() { linux_disk; }
linuxnet_args() { echo "-m 3G -drive file=linuxdisk.img,format=raw,if=ide"; }
linuxnet_cmds() { cat <<'EOF'
linux many.sh 70
linux hostile 6 7
linux inet 1
linux sockets
linux events
~linux sh -c 'echo waits; nc -l 9001 & nc -l -U /tmp/s & inet 500'
@sleep 4
@sendkey esc
@sleep 2
linux net lose 20
linux inet 1
linux net lose 0
jobs
linux hostile 6 7
linux sockets
~linux sh -c 'echo waits; nc -l 9001 & nc -l -U /tmp/s & inet 500'
@sleep 4
@sendkey esc
@sleep 2
jobs
EOF
}
linuxnet_want() { cat <<'EOF'
line:sockets done
line:events done
line:inet done
line:a circle: refused
line:after a deep chain: ok
line:hostile done
line:waits
line:linux: ended by signal 9
has:one of every 20 is lost
nore:kernel fault
nore:inside the kernel's side
EOF
}
linuxnet_after() {
  local t k n
  for t in 'inet 1' 'sockets 1' 'events 1' 'inet 2'; do
    k=${t#* }; t=${t% *}
    # (what it says from its command on; its own times are not compared)
    diff <(tr -d '\r' < "scripts/tests/linux/$t.txt") \
         <(tr -d '\r' < "$1" | grep -v '^(.* ms' | awk -v c="linux $t" -v z="$t done" -v k="$k" \
             'on && $0!="" {print} on && $0==z {exit} index($0, c) && !on {if (++n==k) on=1}') > "$WORK/linuxnet.$t$k.diff" ||
      echo "linuxnet: $t (time $k) does not answer as a Linux does: $(head -3 "$WORK/linuxnet.$t$k.diff" | tr '\n' '/')"
  done
  n=$(tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*' | sort -u | wc -l | tr -d ' ')
  [ "$n" = 1 ] || { echo "linuxnet: the pages free differ between the times they were said"; tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*'; }
}

# `linuxeng` (December 26, 2026): what an engine of the web asks of the Linux
# layer. Memory programs give each other, thousands of areas, a hundred threads
# at once, the wide registers (shared.c); files and folders kept in memory
# (files.c): line for line as a Linux answers. Then the browser with a stand-in
# for the engine (engine.c, in a WEBKIT.PAK of its own): it is started from the
# pack, has four hundred threads, is told of addresses and keys and asked to
# leave; ended by its own trap it leaves the browser running. After each time
# as many pages are free, but for a page table made once for each 2 MB a guard
# falls in: four or five a time, and none from the sixth time on.
linuxeng_prep() { linux_disk; }
linuxeng_args() { echo "-m 3G -smp 4 -drive file=linuxdisk.img,format=raw,if=ide"; }
linuxeng_cmds() { cat <<'EOF'
linux shared
linux files
linux shared
linux files
linux trace unknown
~browse http://192.0.2.1/one
@sleep 4
@sendkey a
@sleep 1
@sendkey ctrl-q
@sleep 2
jobs
~browse http://192.0.2.1/two
@sleep 4
@sendkey ctrl-r
@sleep 1
@sendkey ctrl-q
@sleep 2
jobs
~browse http://192.0.2.1/three
@sleep 4
@sendkey x
@sleep 2
@sendkey ctrl-q
@sleep 2
jobs
EOF
}
linuxeng_want() { cat <<'EOF'
line:engine: of its file: read from the pack
line:engine: its file takes no writing: 1
line:engine: the volume's files are out of its sight: 1
line:engine: threads: 400
line:engine: tab 0: http://192.0.2.1/one
line:engine: tab 0: http://192.0.2.1/two
line:engine: tab 0: http://192.0.2.1/three
line:engine: key 30 97
line:engine: again
has:run: the program faulted (breakpoint); the kernel ended it
nore:no new thread
nore:kernel fault
nore:inside the kernel's side
EOF
}
linuxeng_after() {
  local t k n
  for t in 'shared 1' 'files 1' 'shared 2' 'files 2'; do
    k=${t#* }; t=${t% *}
    diff <(tr -d '\r' < "scripts/tests/linux/$t.txt") \
         <(tr -d '\r' < "$1" | grep -v '^(signals' | awk -v c="linux $t" -v z="$t done" -v k="$k" \
             'on && $0!="" {print} on && $0==z {exit} index($0, c) && !on {if (++n==k) on=1}') > "$WORK/linuxeng.$t$k.diff" ||
      echo "linuxeng: $t (time $k) does not answer as a Linux does: $(head -3 "$WORK/linuxeng.$t$k.diff" | tr '\n' '/')"
  done
  # (A picture of the page kept would be some hundreds)
  n=$(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p' | sort -n | awk 'NR==1 {a=$1} {b=$1} END {print NR==3 ? b - a : 99}')
  [ "${n:-99}" -le 16 ] || { echo "linuxeng: the pages free differ"; tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*'; }
}

# `linuxcores` (December 24, 2026): four processors. Threads of a Linux program
# run on all of them (manycores.c: work, doubles, locks, a page made read-only
# while another processor writes it, copies of a program that writes on, threads
# that never call the kernel ended): the answers are those of a Linux, line for
# line, with four processors and with one, and the pages free are the same
# after. Hostile calls. Then the machine sleeps, twice, and the programs have
# all four processors again. And each exception a program can raise with one
# instruction (traps.c): it ends the program, where some of them stopped the
# machine until December 25, 2026 (7, 8 and 9 raise none in this emulator). (Its speed is not judged: the host may be busy.)
linuxcores_prep() { linux_disk; }
linuxcores_args() { echo "-m 3G -smp 4 -drive file=linuxdisk.img,format=raw,if=ide"; }
linuxcores_cmds() { cat <<'EOF'
linux many.sh 70
linux hostile 2 9
linux threads
linux manycores 3
linux cores
linux traps
jobs
linux threads
linux cores 1
linux manycores 3
linux cores 4
linux hostile 6 9
linux traps
linux manycores 3
jobs
~sleep
@sleep 2
@system_wakeup
@sleep 3
~sleep
@sleep 2
@system_wakeup
@sleep 3
linux uname -s
smp test
linux manycores 3
jobs
EOF
}
linuxcores_want() { cat <<'EOF'
line:cores done
line:traps done
has:trap 1: signal 
has:trap 6: signal 
has:trap 14: signal 
line:threads done
line:hostile done
has:the programs' threads run on 4 of 4 processor(s)
has:the programs' threads run on 1 of 4 processor(s)
has:Resumed from ACPI S3 sleep.
line:Linux
nore:kernel fault
nore:inside the kernel's side
EOF
}
linuxcores_after() {
  local k n
  for k in 1 2 3 4; do
    diff <(tr -d '\r' < scripts/tests/linux/manycores.txt) \
         <(tr -d '\r' < "$1" | awk -v k="$k" 'on && $0!="" && !/^\(/ {print} on && $0=="cores done" {exit} index($0, "linux manycores") && !on {if (++n==k) on=1}') > "$WORK/linuxcores.$k.diff" ||
      echo "linuxcores: the time $k does not answer as a Linux does: $(head -3 "$WORK/linuxcores.$k.diff" | tr '\n' '/')"
  done
  # (No other processor ran a thread: then this proved nothing)
  tr -d '\r' < "$1" | grep -q 'processor 3: threads run [1-9]' || echo "linuxcores: the fourth processor ran no thread"
  # (Two pages at most between the readings: what the kernel takes once and
  # keeps comes sooner or later by where the threads' stacks fell. December 24,
  # 2026: one page less at the third reading of a whole run; the same programs
  # 21 rounds long, and manycores 8 times, end at the same count each time)
  n=$(tr -d '\r' < "$1" | sed -n 's/^pages of the pool free: //p' | sort -n | awk 'NR==1 {a=$1} {b=$1} END {print b - a}')
  [ "${n:-9}" -le 2 ] || { echo "linuxcores: the pages free differ"; tr -d '\r' < "$1" | grep -o 'pages of the pool free: [0-9]*'; }
}

# `linuxweb`: programs of a Linux as they are, over the network: curl and wget
# from the servers of scripts/netlab.sh, over TLS with the certificate checked
# and one refused, openssl, nc; a program that serves, asked from outside; the
# plain questions of DNS refused while DoH is on
linuxweb_prep() { [ -f scripts/tests/tlspki/a.chain.crt ] || "$PY" scripts/mktlspki.py scripts/tests/tlspki > "$WORK/tlspki.mk.log" 2>&1; linux_disk; }
linuxweb_args() { echo "-m 3G -drive file=linuxdisk.img,format=raw,if=ide -netdev user,id=n0,hostfwd=tcp:127.0.0.1:18081-:9000 -device e1000,netdev=n0"; }
linuxweb_cmds() { cat <<EOF
linux curl -sS http://10.0.2.2/p-plain-80.html
linux wget -nv -O /tmp/x http://10.0.2.2/p-plain-80.html
linux wc -c /tmp/x
linux curl -sS --cacert /etc/testroot.pem https://10.0.2.2:8443/hello
linux curl -sS --cacert /etc/testroot.pem https://10.0.2.2:8446/hello
linux sh -c 'curl -s --cacert /etc/testroot.pem https://10.0.2.2:8443/size/1000000 | openssl dgst -sha256'
linux sh -c 'openssl s_client -connect 10.0.2.2:8449 -CAfile /etc/testroot.pem -brief </dev/null 2>&1'
linux curl -sS http://10.0.2.2:81/
~linux sh -c "printf 'HTTP/1.0 200 OK\\r\\n\\r\\nGET /from-nc HTTP/1.0' | nc -N -l 9000"
@run python3 $(clients)/guest_clients.py tcp 18081 "GET /from-nc HTTP/1.0"
doh on 10.0.2.2 localhost
linux curl -sS -m 5 http://10.0.2.2:53/
doh off
jobs
EOF
}
linuxweb_want() { cat <<'EOF'
has:fetched the plain way
line:142 /tmp/x
line:Fides OS over TLS 1.3: hello from the test server.
has:curl: (60)
has:Protocol version: TLSv1.2
line:Verification: OK
has:curl: (7) Failed to connect to 10.0.2.2 port 81
has:OK — the page says what was asked
has:to 10.0.2.2 port 53
has:7a4c7c00608f27b65c31415047a3fb4bdf34bf20f4113acbd87429460d93d567
nore:kernel fault
nore:inside the kernel's side
EOF
}

CASES=(core fuzz files smap netclients netservers rtl8139 ipv6 keys socks bigheap bigheapram bigheap5g usb hub ext4 sata slowdisk power reset sleep uefi devload install installed tools ntfs exfat rescue startup bigelf vault jpeg pictures wav users tls secure answers pages packets wire tunnel apps cutwrite cutboot fatfull browser gzip room bkeys brpriv bnew bkeep font desk torrent drop platform igb usbnet wifi virtio hid uas uashs sdhci ehci smbus userial uaudio trash trash4 abilities abildesk desktop screens vcard soak fpsse elfover labelfile fprobe epage service svcelf engine kept linux linuxsh linuxnet linuxcores linuxweb linuxeng)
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
if [ ${#QPRE[@]} -gt 0 ]; then CLIENTS=$(wslp "$here/scripts/tests")
elif [ "$HOST" = windows ]; then CLIENTS=$(cygpath -m "$here/scripts/tests")
else CLIENTS="$here/scripts/tests"; fi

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
  case "$c" in uefi|devload|install|installed) uefi=1 ;; esac
  lab=0
  case "$c" in wire|tunnel|netclients|smap|rtl8139|tls|secure|browser|gzip|room|bkeys|brpriv|bnew|font|platform|igb|usbnet|wifi|kept|linuxweb) lab=1 ;; esac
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
  for img in ntfs exfat rescue startup bigelf vault jpeg pictures wav users usrdst tlsdisk secure answers pages packets featdisk cutdisk fulldisk brdisk brpdisk bnewdisk bkeepdisk fontdisk btdisk dropdisk blank drv8 abil elfover labelfile epage fprobe svc svcelf engine keptdisk linuxdisk; do
    [ -f "$WORK/$img.img" ] && cp "$WORK/$img.img" "$WORK/$c/"
  done
  if [ -f "$WORK/usb/fides-os-usb.img" ]; then mkdir -p "$WORK/$c/usb"; cp "$WORK/usb/fides-os-usb.img" "$WORK/$c/usb/"; fi
  mapfile -t cmds < <("${c}"_cmds)
  # How long before QEMU is closed (seconds), at most: a case ends by itself
  # once its last command's output is still, so this only matters when the
  # host is busy (the emulator's serial port is the limit: about 1 KB/s,
  # less then). A case that prints much gets more.
  case "$c" in
    core) total=150 ;; fuzz) total=200 ;; files) total=220 ;; smap) total=220 ;; fpsse) total=220 ;; elfover|labelfile) total=140 ;; epage|fprobe) total=200 ;; linux|linuxsh|linuxnet|linuxweb|linuxeng) total=170 ;; linuxcores) total=230 ;;
    netclients) total=170 ;; netservers) total=180 ;; rtl8139) total=170 ;; ipv6) total=220 ;; keys) total=100 ;; socks) total=170 ;; bigheap) total=90 ;; bigheapram) total=200 ;; bigheap5g) total=290 ;; usb|hub) total=140 ;; ext4) total=330 ;; sata) total=100 ;;
    slowdisk) total=200 ;;
    tools) total=200 ;; ntfs) total=220 ;; exfat) total=160 ;; rescue) total=260 ;; startup) total=170 ;; vault) total=340 ;; jpeg) total=260 ;; pictures) total=300 ;; answers|pages) total=300 ;; packets) total=260 ;; wire|tunnel) total=150 ;; wav) total=200 ;; users) total=240 ;; tls) total=330 ;; secure) total=420 ;; apps) total=360 ;;
    power|reset) total=70 ;; uefi|devload) total=240 ;; install) total=420 ;; installed) total=200 ;; cutwrite|cutboot) total=150 ;; fatfull) total=200 ;; browser) total=420 ;; gzip) total=330 ;; room) total=420 ;; bkeys) total=330 ;; brpriv) total=540 ;; bnew) total=330 ;; bkeep) total=150 ;; font) total=330 ;; desk|screens|vcard) total=200 ;; torrent) total=260 ;; drop) total=220 ;; soak) total=200 ;; service) total=660 ;; svcelf) total=360 ;; engine) total=240 ;; kept) total=220 ;; platform) total=200 ;; wifi) total=200 ;; *) total=180 ;;
  esac
  # shellcheck disable=SC2086
  # How still the log must be for the typer (scripts/qemu-try.sh's SETTLE):
  # cutwrite's copy prints a dot every 2.4 seconds, and the typer must not
  # wait for the writing to be over
  settle=15
  [ "$c" = cutwrite ] && settle=2
  # What the guest leaves in its images goes back only where a case keeps it
  # Where the kernel is to start: every case types at the text console but one
  start=text
  [ "$c" = desktop ] && start=desktop
  [ "$c" = abildesk ] && start=desktop
  keep=0
  type "${c}"_keep > /dev/null 2>&1 && keep=1
  # A network of its own reaches nothing outside: not for the cases that ask a
  # name server for example.com, or a time server for the time
  priv=${PRIVNET:-0}
  case "$c" in rtl8139|brpriv) priv=0 ;; wire) priv=1 ;; esac
  # shellcheck disable=SC2086
  WORK="$WORK/$c" PRIVNET=$priv BOOT="$BOOT" TOTAL=$total UEFI=$uefi NETLAB=$lab WRITEBACK=$keep SETTLE=$settle START=$start ARGS="$args" bash scripts/qemu-try.sh "${cmds[@]}" > "$WORK/$c.run.log" 2>&1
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
