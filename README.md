# Fides OS

A bare-metal x86-64 kernel written in [Fid](https://github.com/pledgeandgrow/fid)
and built by Fid's self-hosted compiler. One command turns the kernel's
sources into a bootable image: no C compiler, assembler or linker.

```bash
fid emit kernel/shell.fd --boot --load 0x1000000 -o build/kernel.bin
qemu-system-x86_64 -kernel build/kernel.bin -m 256 -serial stdio -no-reboot
```

## What it is

- A kernel of 27 modules plus a memory map, about 10,000 lines, that boots
  to an interactive shell with 67 commands on VGA text and the serial port.
- Real paths to hardware: the PIT timer and PS/2 keyboard through
  interrupts, preemptive kernel threads, ATA disk sectors, the PCI bus, and
  QEMU's E1000 network card with ARP, IPv4, ICMP and an active TCP open.
- A design exercise: the "fractal kernel" tables (capabilities, messages,
  domains, drivers). They are data structures with self-test commands and
  enforce nothing yet; `docs/fractal-vision.md` says what is missing.

## Status

- **Builds** with `fid` 1.0.0+dev (the Nov 27, 2026 build) into a 418 KB
  Multiboot 1 and 2 image.
- **Not yet booted in this form.** The compiler repository ran the previous
  kernel under QEMU until Nov 22, 2026. The current sources were verified by
  building them and reading the generated code, on a machine without QEMU.
  `make boot-test` (below) is the check to run first.
- No testing on real hardware.

## Quick start

Requirements: the compiler (`../p-lang/release/fid`, or `fid` on the PATH,
or `FID=<path>`), QEMU, and GNU make. For an ISO, also `grub-mkrescue` and
`xorriso`.

```bash
make                 # build/kernel.bin
make run-kernel      # boot it directly in QEMU
make boot-test       # build both kernels, boot each, check COM1
make check           # type-check the sources in extras/
make check-caps      # does the compiler check hardware capabilities?
make minimal         # the 52-line kernel: one line on COM1
make iso             # a GRUB ISO (needs grub-mkrescue)
```

Without make:

```bash
bash scripts/qemu-boot-test.sh            # minimal + shell
bash scripts/qemu-boot-test.sh shell-input   # also types at the shell
bash scripts/build-iso.sh
```

## Tests

`scripts/qemu-boot-test.sh` boots each kernel with `qemu-system-x86_64
-kernel` and checks what it prints on COM1:

| Case | Must hold |
|------|-----------|
| `minimal` | the log is exactly `Hello from Fides OS!` |
| `shell` | the banner `Fides OS v0.1`, the last line of the command list, and the log ending with the prompt `> ` (the banner alone is printed before any initialisation, so it proves little) |
| `shell-input` | the same kernel, typed at through the PS/2 keyboard: `echo hi` prints ` hi`, `mem` prints the memory map and a timer tick count above 0 |

QEMU is taken from the `QEMU` variable, then the PATH; on a Windows host
without it there, it runs in WSL (`WSL_DISTRO` picks the distribution).
`SELFTEST=1` checks the matcher on built-in samples. The compiler repository
runs this same script as one of its own tests
(`p-lang/scripts/fides-os-boot.sh`), which is why `mem` keeps its first
line, `Memory: kernel at 0x100000`, beside the true load address.

## The shell

67 commands; `help` lists them and Tab completes a name that begins with
what was typed.

| Area | Commands |
|------|----------|
| General | `help` `clear` `echo` `info` `mem` `time` `date` `ticks` `reboot` `poweroff` `halt` |
| Memory | `malloc` `free` `heap` `buddy` `slab` `vm` `vmproc` |
| Threads and processes | `threads` `kt` `sched` `ps` `procs` `nice` `kill` `fork` |
| Disk and files | `disk` `ls` `cat` `touch` `rm` `ils` `itree` `icat` `run` `elf` |
| Devices | `pci` `apic` `acpi` `dma` `fb` `mouse` `smp` |
| Network | `net` `arp` `ping` `pstats` `dhcp` `tcp` |
| Fractal kernel | `caps` `capfs` `capcon` `capnet` `capkbd` `capfb` `caprtc` `cappci` `msg` `msgfs` `msgcon` `msgproc` `domains` `domtest` `drivers` `drvtest` `drvtest2` |

Scripting: `name=value` and `$name`, `cmd1 ; cmd2`, `cmd1 | cmd2` (the first
command's output becomes the second's input; no command reads it yet),
`cmd > file` (writes a new file on a FAT32 disk; `>>` is not supported),
and command history with the up and down arrows.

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
extras/           sources outside the build (see extras/README.md)
compiler-patch/  a compiler change the kernel's `use` lines rely on
docs/             architecture, roadmap, fractal kernel vision
initrd/           mkinitrd.c: a RAM-disk packer (its binary is not kept)
iso/              the grub.cfg template
scripts/          build, boot test and QEMU scripts
Makefile
```

## Not in this kernel

These were described by earlier documentation but have no source here:
tmpfs, procfs and a VFS layer; `mkdir`, `rmdir`, `pwd`, `cd`; a DNS
resolver; DHCP beyond one DISCOVER; a socket API; TCP listen and accept;
UDP receive; `mmap` and guard pages; SMP (the `smp` command says "not
available"). Nor is there user mode: the compiler's boot code gives ring 3
no system-call gate and no stack, so `run` and `elf` load a program and
report it without starting it. A framebuffer is drawn only if a loader
provides one; neither QEMU `-kernel` nor the ISO's GRUB configuration does.

## Booting with a disk

Without a disk the file and initrd commands say so and the rest works. The
kernel reads a FAT32 volume whose boot sector is sector 0 of the primary ATA
disk (no partition table), with 512-byte sectors and at most 8 sectors per
cluster, root directory only, 8.3 names. For example, in Linux or WSL:

```bash
truncate -s 16M build/testdisk.img
mkfs.fat -F 32 -S 512 -s 1 build/testdisk.img
qemu-system-x86_64 -kernel build/kernel.bin -drive format=raw,file=build/testdisk.img,if=ide \
    -m 256 -serial stdio
```

then `touch hello` and `echo hi > hello` in the shell, and `ls`, `cat hello`.
(This recipe has not been run; the file code was checked by reading it.)

## License

Same as Fid (MIT).
