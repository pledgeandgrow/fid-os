# Fides OS

A bare-metal x86-64 kernel written in [Fid](https://github.com/pledgeandgrow/fid)
and built by Fid's self-hosted compiler. One command turns the kernel's
sources into a bootable image: no C compiler, assembler or linker (the USB
stick's small boot loader is the one exception, see "Booting from a USB
stick").

```bash
fid emit kernel/shell.fd --boot --load 0x1000000 -o build/kernel.bin
qemu-system-x86_64 -kernel build/kernel.bin -m 256 -serial stdio -no-reboot
```

## What it is

- A kernel of 50 modules (one of them the memory map), about 23,600 lines,
  that boots to an interactive shell with 102 commands on VGA text and the
  serial port.
- Real paths to hardware, each exercised in QEMU: the PIT timer and PS/2
  keyboard through interrupts, preemptive kernel threads, ATA, SATA, NVMe
  and USB disks with their partition tables, FAT32 with folders and ext4
  read-only, USB keyboards, mice and sticks behind hubs too, sound through
  HD audio, the PCI bus, the I/O APIC, more than one processor, and the
  E1000 network card with a stack that gets an address by DHCP, resolves
  names, and serves.
- Programs in ring 3, one in the foreground or several beside the shell,
  each in an address space of its own where code is never writable and
  data never executable; a gate of system calls that checks what each was
  granted: fifteen built-in ones, flat files, and ELF files from a disk,
  linked wherever they say. A program beside the shell can start a
  copy of itself (`fork`), put another program in its place (`exec`) and
  wait for one to end (`wait`).
- Hard against its programs: the processor's SMEP and SMAP are switched on
  where it has them, every address a program hands the kernel is checked
  page by page, a program's stack and mapped pages are somewhere else on
  every run, and a fault in the kernel on a program's behalf ends the
  program — a fault in a kernel thread or a shell command ends that
  thread or command, and the kernel goes on.
- A memory filesystem and a `/proc` beside FAT32, with names and folders
  under one root.
- A design exercise: the "fractal kernel" tables (capabilities, messages,
  domains, drivers). They are data structures with self-test commands and
  enforce nothing yet; `docs/fractal-vision.md` says what is missing.

## Status

State on November 29, 2026.

- **Builds** with `fid` 0.8.7-unstable (the self-hosted compiler of
  November 28, 2026; `../p-lang/release`) into a Multiboot 1 and 2 image
  of about 1 MB.
- **Boots and was exercised in QEMU** (8.2.2), in two ways: started
  directly with `-kernel`, and from a USB stick image under real UEFI
  firmware (OVMF).
- **Not run on real hardware.** Everything below marked "verified" was
  verified in the emulator only.

| Area | In QEMU |
|------|---------|
| Ring 3 programs, their system calls, capability grants at the gate | verified |
| Programs beside the shell (`spawn`, `jobs`, `end`): several at once, each in its own address space, pre-empted by the timer | verified |
| ELF programs linked away from 0x10000 (0x400000), code read-only, data not executable (`nxtest`), a fault ending the program only | verified |
| `fork`, `exec`, `wait` for a program beside the shell (`forktest`, `exectest`), also with SMEP and SMAP on | verified |
| SMEP and SMAP on (`-cpu max`): the kernel may not run a program's page, nor touch its memory unasked; `vm` says whether they are on | verified |
| A kernel fault ends one thread (`fault thread`) or one shell command (`fault shell`); the kernel goes on | verified |
| The system-call gate under 150,000 hostile calls in each memory layout (`fuzz`), with no fault inside the kernel | verified |
| Memory filesystem, `/proc`, FAT32 over ATA, NVMe, SATA and USB, with folders and paths, read-only unless mounted `rw`; files still there after a reboot | verified |
| ext4 volumes read-only (ext2/3/4 as `mkfs.ext4` makes them: whole disks, MBR and GPT partitions), `ls`, `cd`, `pwd`, `cat`, a program's `open`; writes refused | verified on a volume made in WSL; a 600-entry folder, a long name, a file with a hole |
| USB hubs: a keyboard, a mouse and a stick behind one hub | verified by hand; the regression's `hub` case has the stick |
| The regression as a script, 13 cases (`scripts/qemu-regress.sh`) | verified: 13 of 13 on November 29, 2026, 129 checks |
| Disks: ATA, SATA (AHCI), NVMe, USB sticks; MBR and EFI partition tables | verified |
| Network: DHCP (address, mask, gateway, name server), DNS, UDP received and answered, a TCP page served, connections refused at once when nobody has the port | verified, the servers from the host side of QEMU |
| `poweroff` and `reboot` as the ACPI tables say them (FADT registers, the DSDT's S5) | verified on the `pc` and the `q35` machine |
| Other processors, started from ACPI's table (2 and 4 CPUs) | verified |
| Interrupts through the I/O APIC | verified |
| Boot from a USB stick image under UEFI; the firmware's memory map handed over | verified under OVMF |
| NVMe disk (identify, queues, reads, mounting its EFI partition) | verified |
| USB keyboard and mouse on an xHCI controller, with or without a hub in between | verified |
| Sound through an HD audio controller and codec | verified, by a recording of what the codec plays |
| `ping`, a TCP fetch, mail by SMTP (with `AUTH PLAIN`), SMS by SMPP | verified against local test servers |
| Realtek RTL8168 Ethernet | **not verified**: the emulator has no model of the chip |
| The Lenovo laptop's parts: touchpad, Wi-Fi, the Realtek codec's own quirks | not done or not verified |

## Quick start

Requirements: the compiler (`../p-lang/release/fid`, or `fid` on the PATH,
or `FID=<path>`), QEMU, and GNU make. For an ISO, also `grub-mkrescue` and
`xorriso`. On a Windows host without QEMU, the scripts run it in WSL
(`WSL_DISTRO` picks the distribution).

```bash
make                 # build/kernel.bin
make run-kernel      # boot it directly in QEMU
make boot-test       # build both kernels, boot each, check COM1
make check           # type-check the sources in extras/
make check-caps      # does the compiler check hardware capabilities?
make minimal         # the 52-line kernel: one line on COM1
make iso             # a GRUB ISO (needs grub-mkrescue)
```

To try commands by hand, `scripts/qemu-try.sh` boots the kernel, types a
list of commands at its shell and prints what comes out on COM1:

```bash
bash scripts/qemu-try.sh "smp" "run 1" "ls"
ARGS="-smp 4" bash scripts/qemu-try.sh "smp test"
```

`ARGS` holds extra QEMU arguments, `WORK` another directory than `build`
for the image and the logs (another session may be building there), and
`NETLAB=1` starts local test servers (HTTP, an SMTP sink, an SMPP
simulator) next to QEMU. For the drivers:

```bash
ARGS="-device qemu-xhci -device usb-kbd -device usb-mouse" bash scripts/qemu-try.sh "usb" "mouse"
ARGS="-drive file=usb/fides-os-usb.img,format=raw,if=none,id=nvme0 -device nvme,drive=nvme0,serial=nvme0" \
    bash scripts/qemu-try.sh "nvme" "ls" "cat readme.txt"
ARGS="-device intel-hda -device hda-duplex,audiodev=wav0 -audiodev wav,id=wav0,path=/tmp/out.wav" \
    bash scripts/qemu-try.sh "hda" "sound 440 300"
```

## Tests

`scripts/qemu-boot-test.sh` boots each kernel with `qemu-system-x86_64
-kernel` and checks what it prints on COM1:

| Case | Must hold |
|------|-----------|
| `minimal` | the log is exactly `Hello from Fides OS!` |
| `shell` | the banner `Fides OS v0.1`, the last line of the command list, and the log ending with the prompt `> ` (the banner alone is printed before any initialisation, so it proves little) |
| `shell-input` | the same kernel, typed at through the PS/2 keyboard: `echo hi` prints ` hi`, `mem` prints the memory map and a timer tick count above 0 |
| `shell-user` | `run 1`, `run 3`, `run 6`: the program runs, one that writes into kernel memory faults and is ended, `cli` is refused the same way |
| `shell-spawn` | `spawn 1`: a program beside the shell runs in an address space of its own, ends, and `jobs` says so |

QEMU is taken from the `QEMU` variable, then the PATH; on a Windows host
without it there, it runs in WSL. `SELFTEST=1` checks the matcher on
built-in samples. The compiler repository runs this same script as one of
its own tests (`p-lang/scripts/fides-os-boot.sh`), which is why `mem`
keeps its first line, `Memory: kernel at 0x100000`, beside the true load
address.

Beyond it, the verification of November 28, 2026 was by hand through
`scripts/qemu-try.sh`, command by command, on both boot paths. Three
pieces of it are repeatable:

- `NETLAB=1 bash scripts/qemu-try.sh "tcp" "mail a@b.c hello" "sms 123 456 hi"`
  ends with what the three test servers saw (`scripts/tests/`).
- The kernel's own servers, with clients on the host side of QEMU
  (`scripts/tests/guest_clients.py`, through ports QEMU forwards; an
  `@run` line of `scripts/qemu-try.sh` starts one once the kernel waits):

  ```bash
  C=scripts/tests/guest_clients.py
  ARGS="-netdev user,id=n0,hostfwd=tcp:127.0.0.1:8080-:8080,hostfwd=udp:127.0.0.1:9090-:9090 -device e1000,netdev=n0" \
      bash scripts/qemu-try.sh "udpecho 9090" "@run python3 $C udp 9090" \
          "serve 8080" "@run python3 $C tcp 8080" "@sendkey esc"
  ```

  ends with `udp: OK` and `tcp: OK` under "this side of QEMU". (In WSL,
  give the client's path as `/mnt/c/...`.)
- The sound check: the `hda-duplex` codec with QEMU's `wav` audio backend
  writes what the codec plays to a file; reading its samples shows each
  tone at the pitch and the length asked for.
- `python scripts/layout-check.py` checks that the memory map's regions
  do not overlap.

Most of it is now one script, `scripts/qemu-regress.sh`: thirteen cases,
each one boot in QEMU with its own devices, the commands typed at the
shell and what the serial log must hold.

```bash
bash scripts/qemu-regress.sh           # every case: about 20 minutes on an idle machine
bash scripts/qemu-regress.sh -l        # their names
bash scripts/qemu-regress.sh ext4 hub  # some of them
```

| Case | What it holds |
|------|---------------|
| `core` | random numbers before and after a fault in a shell command and in a thread; four programs in the foreground; two counters beside the shell; `jobs`, `kt`, `vm` |
| `fuzz` | `run 13` and `spawn 13`: 150,000 hostile system calls each, and none of the kernel's fault messages; `heap` and `files` after them |
| `files` | a FAT32 disk mounted `rw`: a folder made, a file written, read and removed; two ELF programs; `fork`, `exec`, `wait` |
| `smap` | the same kernel with `-cpu max` and the local test servers: SMEP and SMAP on (`vm`), an ELF program twice with a different stack each time, programs in the foreground and beside the shell, mail and SMS sent through the gate |
| `netclients` | the kernel as a client of the local test servers: `dhcp`, `resolve`, `ping`, `tcp`, mail, SMS |
| `netservers` | the kernel's own servers, with clients on the host side: `udpecho`, `serve`, a port refused |
| `usb` | a USB keyboard, mouse and stick on `qemu-xhci`; a file written on the stick |
| `hub` | the stick behind a USB hub, the same file written (a keyboard and a mouse behind a hub were tried by hand) |
| `ext4` | an ext4 volume (made by `scripts/mkext4.sh` in WSL) mounted read-only: `ls`, `cd`, `pwd`, `cat`, a program's `open`, a write refused; a second volume with a feature the reader does not know is refused with its reason |
| `sata` | a SATA disk on the `q35` machine: `disks`, `ls`, `cat` |
| `power`, `reset` | `poweroff` and `reboot` as the ACPI tables say them |
| `uefi` | the USB stick's image through OVMF, with a network card: the loader's hand-over (`boot`), `disks`, `ls`, `dhcp`, a program beside the shell |

A case is three shell functions in the script — the QEMU arguments, the
commands, and the checks (`has:`, `line:`, `nore:`, `qemu:`) — so adding
one is a few lines. `WORK` is where the kernel, the images and one log per
case go (`build/regress` by default).

## The shell

102 commands; `help` lists them and Tab completes a name that begins with
what was typed.

| Area | Commands |
|------|----------|
| General | `help` `clear` `echo` `info` `mem` `time` `date` `ticks` `vars` `random` `fault` `hwreport` `reboot` `poweroff` `halt` |
| Memory | `malloc` `free` `heap` `buddy` `slab` `vm` `vmproc` `mmap` |
| Threads and processes | `threads` `kt` `sched` `ps` `procs` `nice` `kill` `fork` |
| Programs | `run` `programs` `elf` `grant` `spawn` `jobs` `end` |
| Disk and files | `disk` `disks` `mount` `ls` `cd` `pwd` `mkdir` `rmdir` `cat` `touch` `rm` `write` `fs` `ext4` `ils` `itree` `icat` |
| Devices | `pci` `apic` `acpi` `dma` `fb` `mouse` `smp` `boot` `nvme` `usb` `hda` `sound` `rtl` `beep` `audio` `music` |
| Graphics and games | `gfxtest` `gfxdemo` `snake` |
| Network | `net` `arp` `ping` `pstats` `dhcp` `resolve` `serve` `udpecho` `tcp` `mail` `mailf` `mailauth` `smtp` `sms` `smpp` `smppbind` |
| Fractal kernel | `caps` `capfs` `capcon` `capnet` `capkbd` `capfb` `caprtc` `cappci` `msg` `msgfs` `msgcon` `msgproc` `domains` `domtest` `drivers` `drvtest` `drvtest2` |

Scripting: `name=value` and `$name`, `cmd1 ; cmd2`, `cmd1 | cmd2` (the first
command's output becomes the second's input; no command reads it yet),
`cmd > file` (writes a new file on a FAT32 disk; `>>` is not supported),
and command history with the up and down arrows.

## Programs in ring 3

The kernel gives a program an address space of its own (the kernel's
tables, with the program's pages for ring 3), a stack, a heap and what
`mmap` hands out, and enters ring 3. The program asks the kernel through
`int 0x80`; the gate's handler runs with interrupts on, and looks up what
the program was granted before it writes to the console, reads the
keyboard, opens a file, maps memory or talks to the network. `grant
console off` takes one away from the next programs started; `run 8` shows
a program refused.

Two ways to run one:

- `run N` runs a built-in program in the foreground: the shell waits.
- `spawn N` (or `spawn /file`) starts one beside the shell, as a
  *process*: up to four at a time, each a thread of the scheduler's, so
  the timer moves from one to the other as from any thread. `jobs` lists
  them with how each ended, `end N` stops one. A process has its own open
  files and capabilities; it has no keyboard (the shell's is the user's).
- `elf /file` runs an ELF program in the foreground, `spawn /file` beside
  the shell; `run /file` a flat binary linked at 0x10000.

What a program may do to its pages: an ELF program's segments are mapped
as their flags say, code executable and not writable, data writable and
not executable (the processor's no-execute bit), and a segment that is
both is refused. The stack, the heap and `mmap` pages are never
executable, for a flat binary too; a flat binary's own two pages are
writable and executable, as nothing says which of its bytes are code.
`nxtest` calls into a page of data and is ended; `user/elfhigh.asm`
(0x400000 on a test disk) writes into its code page and is ended.

A fault in a program ends the program, never the kernel: in its ring 3,
or in the kernel's side of its system call (the kernel checks every
pointer it is handed, page by page). The shell says what was tried, and
goes on.

Three of the processor's own protections are used where it has them (the
emulator's default CPU has none: `-cpu max` has all three):

- **No execute**: a page of data is not executable (above).
- **SMEP and SMAP** (`vm_enable_smep_smap` in `vm.fd`): the kernel may not
  execute a program's page, nor read or write the program's memory unless
  it says so for the moment (`vm_user_access_begin` and `_end`, around
  each copy to or from a program in `user.fd`). `vm` says whether they
  are on.
- **A place that is not the same twice**: the stack, the heap and the
  `mmap` pages of an ELF program are placed by a random number on every
  run, so that an address of the program has to be guessed. The code and
  data stay where they were linked.

The random source is `rng.fd`: xorshift128+, seeded from the processor's
clock counter and the uptime. It is randomness against guessing, not a
cryptographic one (the processor's own random instruction, `rdrand`, is
not among those the compiler's inline assembler takes).
`random` prints numbers from it, and system call 12 hands them to
programs.

A fault in the kernel itself no longer ends the machine. In a kernel
thread the thread is ended; on the shell's stack (inside a command, or
between two) the command is dropped and the shell's loop starts again,
after a line saying where the fault was. `fault thread` and `fault shell`
show it. Nothing of what the faulting code had done is undone ("what
the fault left may be a mess", the shell says), and a fault before the
shell's loop starts, or inside the fault handler itself, still ends the
machine.

`fork`, `exec` and `wait` (system calls 13, 14, 15) are for a program
beside the shell; in the foreground there is one address space and they
answer -1. `fork` copies the program's pages into a new process that goes
on from where its parent is; `exec` loads a file of the disk into the
place of the calling program, which keeps its number; `wait` sleeps until
the program of that number has ended and answers its code. `forktest`
(`spawn 14`) and `exectest` (`spawn 15`, with `HELLO.BIN` on the test
disk) show the three.

| `run` | Program |
|-------|---------|
| 1 | `hello`: one line, then exit |
| 2 | `echo`: echoes what is typed, until Enter or `q` |
| 3 | `crash`: a write into kernel memory; the kernel ends it |
| 4 | `heap`: `brk`, `mmap`, `sleep` |
| 5 | `spin`: never exits; Esc ends it (`run`), `end N` (`spawn`) |
| 6 | `priv`: `cli` in ring 3; the kernel ends it |
| 7 | `badop`: an instruction no processor has; the kernel ends it |
| 8 | `caps`: console, files and memory as granted or not |
| 9 | `files`: makes, writes and reads files through the gate |
| 10 | `notify`: a mail and an SMS through the gate |
| 11 | `counter`: its number and a count, twelve times; `spawn 11` twice shows them taking turns |
| 12 | `nxtest`: calls into a page of data; the processor refuses |
| 13 | `fuzz`: the system-call gate under hostile arguments, 150,000 calls; the kernel must answer each and stay up |
| 14 | `forktest`: `fork`; the copy goes on with memory of its own; the first `wait`s for it and learns its code |
| 15 | `exectest`: `fork`, and the copy becomes `HELLO.BIN` by `exec` |

The fifteen are written in assembly (`user/`) and kept in the kernel as
hexadecimal text (`kernel/user_programs.fd`, made by
`scripts/gen-user-programs.py`). `scripts/mkdisk.sh` makes a test disk
with three files on it: `PROG.ELF` (linked at 0x10000), `HIGH.ELF` (at
0x400000: a code segment and a data segment) and `HELLO.BIN` (flat).
A name with no slash is a file of the disk: `elf HIGH.ELF`.

## Files

One name space, under `/`:

- `/name` is a file of the memory filesystem (`tmpfs.fd`: 64 files, pages
  from the page pool) or one of `/proc/version`, `/proc/uptime`,
  `/proc/meminfo`, made when read.
- Everything else is on a disk: a FAT32 volume, read by `block.fd` from
  whichever disk it is on (ATA, SATA, NVMe or USB; a whole disk, or a
  partition of an MBR or EFI table). `disks` lists them, `mount <disk>
  <partition> ro|rw` mounts one.

A disk is mounted **read-only** unless `mount` says `rw`: a system that
runs from a stick leaves no trace on the disks it finds. At boot the
first FAT volume among the disks is mounted read-only. Folders and paths
work on it (`cd`, `pwd`, `mkdir`, `rmdir`, `ls <path>`, `> folder/file`),
with files up to 16 MB; a name is matched by its short form (8.3, any
case) and by its long form where the file has one (a file made here gets
a short name only). What is written with `rw` is still there after a
reboot. `fs` says what the name space holds. The volume's sectors are
512 bytes and a cluster at most 8 of them.

**ext4, read-only** (`ext4.fd`): the file system of Linux, as
`mkfs.ext4` makes it — ext2, ext3 and ext4 alike, with blocks of 1, 2 or
4 KB, extents or the old block pointers, and large folders. It is known
on a whole disk, on an MBR partition of type 0x83 and on a GPT partition
of Linux's type; at boot the first volume the kernel reads is mounted
read-only (USB sticks first, then NVMe, SATA and ATA disks), whichever of
FAT32 and ext4 it is, and `mount <disk> <partition> ro` mounts another.
`ls`, `cd`, `pwd`, `cat` and a program's `open` read it; a name is
matched as written, then without regard to case; a symlink is listed,
not followed. Nothing is written on it, and the journal is not replayed:
a volume that was not unmounted cleanly shows the files as they were
before the writes its journal still holds (`ext4` says so). A volume with
a feature the reader does not know — data inside the inode, encryption,
compression, blocks in clusters — is refused, and `ext4` says which. To
make a test volume: `bash scripts/mkext4.sh ext4disk.img 64` (inside WSL,
where `mkfs.ext4` is).

## Booting from a USB stick

`bash scripts/mkusb.sh` makes `build/fides-os-usb.img`: a 65 MB image
with a partition table and one FAT32 partition holding

```
EFI\BOOT\BOOTX64.EFI   the boot loader
kernel.bin             the kernel
README.TXT
```

Written to a stick as it is (balenaEtcher, Rufus in DD mode, `dd`), a PC
with UEFI firmware starts `BOOTX64.EFI`. The loader
(`boot/efi/loader.c`, C, built by `scripts/build-efi.sh` with the x86-64
gcc of MinGW) switches the firmware's watchdog off, notes the display the
firmware set up, reads the kernel, leaves the firmware services, hands
the kernel its display as a Multiboot 2 framebuffer, and enters it. It
also leaves the kernel a note of the firmware's memory map and of where
the ACPI tables are: the page pools then keep off what the firmware still
holds (`boot` says what), and the other processors are found through the
firmware's own tables. The loader prints its steps on the serial port.

In the emulator:

```bash
bash scripts/mkusb.sh
UEFI=1 ARGS="-drive file=fides-os-usb.img,format=raw,if=none,id=stick -device usb-storage,drive=stick" \
    bash scripts/qemu-try.sh "boot" "smp" "ls"
```

`UEFI=1` boots through OVMF (QEMU's UEFI firmware, in WSL from the
`ovmf` package) on a `q35` machine with a USB controller; files named in
`ARGS` are looked up in `WORK`, so the stick image is put there.

This is as far as it goes today: **it has not been tried on a real
machine.** Two things are known about the first such try:

- The loader is not signed. **Secure Boot must be switched off** in the
  firmware's setup, or the firmware will not start it.
- The reference machine is a Lenovo 83JG (AMD Ryzen 7 250). Its parts
  and how far the kernel goes with each:

| Part | Driver | State |
|------|--------|-------|
| NVMe SSD (Samsung) | `nvme.fd` | verified in QEMU's NVMe device |
| USB (`1022:15b9`… xHCI) | `xhci.fd` | verified in QEMU's `qemu-xhci` |
| HD audio (`1022:15e3`, Realtek codec) | `hda.fd` | controller verified in QEMU; the codec's way to the speaker is found generically, untested on Realtek |
| Ethernet (`10ec:8168`) | `rtl.fd` | written, untested |
| PS/2 keyboard | `keyboard.fd` | verified |
| Display through the firmware | `framebuffer.fd` | verified under OVMF |
| Touchpad (I2C-HID), Wi-Fi (`10ec:b852`) | none | out of reach for now (the Wi-Fi chip needs firmware blobs) |

## Drivers added on November 28 and 29

| Module | For | How |
|--------|-----|-----|
| `nvme.fd` | NVMe solid-state disks | one admin queue, one I/O queue pair, polled; read and write through `block.fd` |
| `ahci.fd` | SATA disks | ports reset one by one, identify, DMA reads and writes; `ahci` says where it stopped |
| `xhci.fd` | USB 3 host controllers | ports reset, each device addressed and described (through hubs: each port's route is in the slot's context, and a hub's ports are asked for a device, reset and given a feature by class requests); a boot keyboard and a boot mouse armed on their interrupt endpoints, a mass-storage device with its bulk endpoints (SCSI over USB: capacity, read, write); polled whenever a key or a move is looked for. `keyboard.fd` and `mouse.fd` take USB input as if it were PS/2 |
| `block.fd` | the machine's disks | every disk the same from here up: a number of 512-byte blocks; partition tables (MBR, EFI) read; one volume mounted at a time, read-only unless `mount` says `rw` |
| `hda.fd` | HD audio | a ring of commands to the codec and one of answers, the codec walked from the speaker's pin back to a converter, one output stream; `sound hz ms`, `hda` |
| `rtl.fd` | Realtek RTL8168 | polled send and receive rings; used by the network stack when there is no E1000. **Untested** |
| `boot.fd` | the loader's note | `boot_keeps`, `boot_rsdp`, the `boot` command |
| `netproto.fd` | DHCP, DNS, servers | the whole DHCP exchange (address, mask, gateway, name server, lease), a name to an address by DNS (`resolve`), a datagram answered (`udpecho`) and a page served over TCP (`serve`); on a stack that now keeps what comes in over UDP, listens (`net.fd`) and is asked for frames while the shell waits |
| `intr.fd` | the I/O APIC | routes the timer, keyboard and mouse through it when ACPI gives one; the 8259 stays as the way in otherwise |
| `ext4.fd` | ext4 volumes, read-only | the superblock, the group descriptors, inodes, a file's blocks through extents or the old pointers, folders as lists of checked entries; `ls`, `cd`, `pwd`, `cat` on it and a program's `open`; `ext4` says what is mounted or why it was refused |
| `rng.fd` | random numbers | xorshift128+ seeded from the clock counter and the uptime; places a program's stack, heap and mapped pages; `random`, and system call 12 |

Each reports where it stopped if it does (`nvme`, `usb`, `hda`, `rtl`),
which is the first thing to read on real hardware.

## Memory map

Every address the kernel keeps state at is named once, in
[kernel/layout.fd](kernel/layout.fd), with its size. The modules define
their constants from those names. `docs/architecture.md` explains the
layout.

## Hardware capabilities

Each `use` line in `kernel/shell.fd` names the hardware its module may
touch itself, as capability names the compiler checks: `Port` for I/O
ports, `PhysMem` for physical memory, `Irq` for interrupts on and off,
`Paging` for address spaces.

```fid
use serial with { Port };
use vm with { PhysMem, Paging };
```

This needs a compiler with [compiler-patch/](compiler-patch/README.md)
applied; one without it accepts the names and checks nothing.
`make check-caps` tells which kind of compiler is on the PATH.

## Repository layout

```
kernel/           the kernel: shell.fd is the entry point, layout.fd the memory map
kernel/minimal.fd a second, 52-line kernel
boot/efi/         the USB stick's boot loader (C)
user/             the ring-3 programs (assembly)
extras/           sources outside the build (see extras/README.md)
compiler-patch/  a compiler change the kernel's `use` lines rely on
docs/             architecture, roadmap, fractal kernel vision
initrd/           mkinitrd.c: a RAM-disk packer (its binary is not kept)
iso/              the grub.cfg template
scripts/          build, boot test and QEMU scripts; mkusb, mkdisk, mkext4, netlab
scripts/qemu-regress.sh   the regression: thirteen cases, one boot each
scripts/tests/    the network test servers, and clients of the kernel's own
Makefile
```

## Not in this kernel

Guard pages; a heap that grows past 16 MB; a keyboard for programs beside
the shell; a socket API for programs (they get the kernel's mail and SMS
clients through the gate, not the stack); recording sound; interrupts for
the disks, the USB controller, the sound controller and the network cards
(each is polled: the network card whenever the shell waits, the others
whenever something is asked of them); sleep states, the battery and the
lid (they need a reader for ACPI's language); the Realtek Ethernet chip
(`rtl.fd`, written for RTL8168, untested: the emulator has no model of
it); the laptop's touchpad and Wi-Fi; anything written on an ext4 volume;
a cryptographic random source, or TLS. Nothing has been tried on hardware
other than QEMU.

## Graphics and games

The kernel switches QEMU's standard VGA into a 1024×768×32 linear
framebuffer itself, through the Bochs VBE interface on ports 0x1CE/0x1CF —
no boot-loader support needed, so this works with `qemu -kernel` and with
the ISO. The shell's output is mirrored onto the graphics screen in a
bitmap font. Games draw into a back buffer in RAM and copy it to the card
in one burst per frame; the timer tick is 1000 Hz, so a frame loop can pace
itself in milliseconds. Three commands show it:

| Command | What it is |
|---------|------------|
| `gfxtest` | colour bars, a grey gradient and text — the static check of the mode |
| `gfxdemo` | bouncing squares at a paced frame rate — the animation check |
| `snake` | the game: arrows or WASD, fruit, score, PC-speaker beeps, `r` restarts, ESC returns to the shell |

`gfxtest` and `snake` have been booted and checked in QEMU by pixel
inspection of screendumps (`scripts/qemu-gfx-probe.sh` boots the kernel,
types at it through the monitor, captures the screen; `scripts/ppm_check.py`
reads the pixels). A boot loader that provides a multiboot2 framebuffer
tag is used when one is present (the USB stick's loader does); the Bochs
interface is the fallback.

## Booting with a disk

Without a disk the commands for files say so and the rest works. With a
disk, the first volume the kernel reads is mounted read-only at boot: a
FAT32 volume (512-byte sectors, at most 8 per cluster) or an ext4 one.
`scripts/mkdisk.sh` makes a FAT32 test image with a README and three
programs on it (`OUT=/tmp/disk.img` chooses where):

```bash
bash scripts/mkdisk.sh
qemu-system-x86_64 -kernel build/kernel.bin -drive format=raw,file=build/disk.img,if=ide \
    -m 256 -serial stdio
```

`ls`, `cat README.TXT`, `elf PROG.ELF`, `elf HIGH.ELF` and `run
HELLO.BIN` answer as they should in QEMU, and after `mount ata0 0 rw` so
do `touch new.txt`, `echo hi > new.txt`, `cat new.txt` and `rm new.txt`.

## License

Same as Fid (MIT).
