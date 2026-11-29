# Fides OS — Roadmap

> What is in the kernel, what is only modelled, what is missing, and what
> to do next. State on November 29, 2026.

## How verified these are

Three levels, and every line below says which:

- **Run**: exercised in QEMU 8.2.2 through the shell, on both boot paths
  (started with `-kernel`; from a stick image under the OVMF firmware)
  unless it says otherwise. The commands typed and what they had to answer
  are in the cases of `scripts/qemu-regress.sh`, in `scripts/qemu-try.sh`
  runs and in the README's "Tests".
- **Built**: it compiles into the image and was read, not run.
- **Hardware**: nothing has been run on a machine other than QEMU.

## In the kernel

| Area | Where | Level | Notes |
|------|-------|-------|-------|
| Boot to a shell prompt | `shell.fd` | run | no disk needed |
| Boot from a USB stick | `boot/efi/loader.c`, `scripts/mkusb.sh` | run (OVMF) | display, memory map and ACPI root handed over; Secure Boot must be off; not tried on a real PC |
| VGA text, serial console, the loader's display | `vga.fd`, `serial.fd`, `console.fd`, `framebuffer.fd` | run | 80×25, COM1, text mirrored onto the display |
| Keyboard (PS/2 and USB), mouse (PS/2 and USB) | `keyboard.fd`, `mouse.fd`, `xhci.fd` | run | scancode ring; USB reports become scancodes |
| Timer at 1000 Hz, preemptive kernel threads | `isr.fd`, `sched.fd` | run | context switch on irq0's epilogue |
| Interrupts through the I/O APIC | `intr.fd` | run | the 8259 fallback is unexercised |
| Other processors | `smp.fd`, `acpi.fd` | run | 2 and 4 CPUs under QEMU; `smp test`, `smp ipi` |
| The firmware's memory map | `boot.fd` | run (OVMF) | the page pool keeps off what the firmware holds |
| Shell | `shell.fd`, `shell_script.fd` | run | 98 commands, Tab completion, history, variables, `;`, `\|`, `>` |
| Memory map | `layout.fd` | run | 125 regions, no overlap (`scripts/layout-check.py`) |
| Allocators | `kalloc.fd`, `vm.fd` | run | compiler `p_malloc`, `heap_alloc`, `page_alloc`, buddy, slab, and the 32 MB page pool |
| Mappings above 4 GB | `vm.fd` | run (OVMF) | page tables from the pool, else from the page pool |
| User programs in ring 3 | `user.fd`, `user_programs.fd`, `elf.fd` | run | fifteen built-in programs, flat files and ELF from a disk; capabilities asked at the gate |
| Programs beside the shell | `user.fd`, `sched.fd`, `isr.fd` | run | `spawn`, `jobs`, `end`: up to four at once, each in an address space of its own, pre-empted; two seen taking turns |
| `fork`, `exec`, `wait` | `user.fd` | run | a program beside the shell copies itself, is replaced by a file's program and keeps its number, waits for another's end; with SMEP and SMAP on too |
| ELF anywhere, code not writable, data not executable | `user.fd`, `elf.fd`, `vm.fd` | run | a program linked at 0x400000; `nxtest` and a write into code refused; a fault ends the program only |
| Hardening | `vm.fd`, `rng.fd`, `isr.fd`, `user.fd` | run | SMEP and SMAP under `-cpu max`; the stack, heap and `mmap` pages of an ELF program placed anew on every run; a kernel fault ends a thread or a shell command, not the machine |
| The gate under hostile calls | `user/fuzz.asm` | run | 150,000 calls in each memory layout, none answered by a fault in the kernel |
| Memory filesystem, `/proc`, a name space | `tmpfs.fd`, `fs.fd` | run | 64 files of up to 48 KB |
| FAT32 | `vfs.fd`, `block.fd` | run | folders and paths, files up to 16 MB, read-only unless mounted `rw`; written, then found after a reboot |
| ext4, read-only | `ext4.fd`, `block.fd`, `fs.fd` | run | a volume as `mkfs.ext4` makes it, on a whole disk; `ls`, `cd`, `pwd`, `cat`, a program's `open`; a 600-entry folder, a file with a hole, a long name, a write refused |
| Disks and their partitions | `block.fd` | run | ATA, SATA, NVMe and USB the same from here up; MBR and EFI tables; the first FAT volume mounted at boot |
| NVMe disk | `nvme.fd` | run | QEMU's NVMe device; reads and writes |
| SATA disk (AHCI) | `ahci.fd` | run | QEMU's AHCI on the `q35` machine; reads and writes |
| USB sticks | `xhci.fd` | run | SCSI over USB on `qemu-xhci`; the stick it boots from, and another one; reads and writes |
| USB hubs | `xhci.fd` | run | a keyboard, a mouse and a stick behind one hub, by hand; the regression has a stick behind one |
| Sound | `hda.fd` | run | QEMU's `intel-hda` with `hda-duplex`; tones measured in a recording |
| PC speaker | `audio.fd` | run | `beep`, `audio`, `music` |
| E1000 network, TCP as a stream | `net.fd`, `tcpstream.fd` | run | ARP, IPv4, ICMP, UDP send and receive, TCP open and listen, routing through the gateway; asked for frames while the shell waits |
| DHCP, DNS, servers | `netproto.fd` | run | the whole DHCP exchange; `resolve` of a real name; `udpecho` and `serve` answered to clients on the host side; unserved ports refused at once |
| Mail and SMS | `smtp.fd`, `smpp.fd` | run | against `scripts/tests/` servers |
| Realtek RTL8168 | `rtl.fd` | built | no emulator model; the Lenovo's chip |
| Capability, message, domain, driver tables | `capability.fd`, `msg.fd`, `domain.fd`, `driver.fd` | run | self-tests; see "Modelled only" |
| RAM disk | `initrd.fd` | run | one sector from sector 10 |
| Soft off and reset | `acpi.fd` | run | from the FADT's registers and the DSDT's S5; `pc` and `q35` |
| The regression | `scripts/qemu-regress.sh` | — | thirteen cases, one boot each: 13 of 13 on November 29, 2026, 129 checks |

## Modelled only

These exist as tables and functions with self-test commands, and do not
change how the kernel runs beyond their tests:

| What | What it is today |
|------|------------------|
| Capabilities | a global table indexed by plain integers; checked at the gate of user programs (for real) and in the `cap*` test wrappers; every other kernel path goes around them |
| Message passing | 8 endpoints of 15 messages; "servers" are functions the test calls in the same thread |
| Domains | 16 rows of fields; no scheduler, heap or capability set belongs to one |
| Drivers | 8 rows; no execution context, `driver_send` queues into the driver's own ring. The real drivers (`nvme.fd`, `xhci.fd`, `hda.fd`, `rtl.fd`) are plain modules |
| Processes | `fork`, `kill`, `wait`, `nice` keep the descriptor table; no process of that table is ever run (the ring-3 programs are, as foreground programs and beside the shell, otherwise, and they have a `fork`, `exec` and `wait` of their own: system calls 13 to 15) |
| Spinlocks | `sched.fd`; unused. With more than one processor idle, this matters |

`fractal-vision.md` describes the design these point at.

## Not in the kernel

A keyboard for programs beside the shell; a socket API for programs; guard
pages; recording sound; interrupts for the disks, the USB controller, the
sound controller and the network cards (each is polled; the network card
whenever the shell waits); sleep states, the battery and the lid (they
need a reader for ACPI's language); a second Ethernet chip for the
emulator (the RTL8139C+, which QEMU has a model of: `rtl.fd` is for the
RTL8168 only); a touchpad (I2C-HID) and Wi-Fi (the Lenovo's RTL8852BE
needs firmware blobs); anything written on an ext4 volume, or its journal
replayed; a page of a program shared with its forked copy (every page is
copied); TLS; a random source fit for cryptography. And no run on
hardware other than QEMU.

## Next

The goal the author set on November 28, 2026: a **1.0 release in a few
months**, then a stick that boots on the Lenovo 83JG "like Tails" — from
the stick, into memory, leaving no trace. In that order:

1. **A first boot on the Lenovo**, Secure Boot off, with the serial port
   or the screen showing `boot`, `pci`, `nvme`, `usb`, `hda`, `rtl`,
   `disks`, `dhcp`: the report of each says where to look. The network
   now asks for an address as a real one does (`dhcp`), but the Realtek
   chip's driver is untested: the first thing to read there is `rtl`.
2. **Interrupts for the drivers.** NVMe, xHCI, HDA and the network cards
   are polled; each has a message-signalled interrupt the controllers
   know how to send (`intr.fd` has `intr_msi_address` and
   `intr_msi_data`). This is what makes sound smooth and the shell idle.
3. **Make the capability tables real.** The compiler part is in
   (`compiler-patch/`); the kernel's real paths must go through the
   tables instead of around them.
4. **Keep the regression honest.** `scripts/qemu-regress.sh` (written on
   November 29) types thirteen cases, one boot each. Still verified by
   hand: the sound recording, and each driver on the second boot path.
   A case for each new feature, and all of them before a release.

## Later

The touchpad (ACPI's GPIO and I2C resources, I2C-HID); a page-fault
handler for the kernel itself and demand paging (a process's pages come
as `brk` and `mmap` ask, not as they are touched); a keyboard for
programs beside the shell; pages shared between a program and its forked
copy, written on a copy; TCP that serves more than a page; TLS; ext4
written, and its journal; recording; power management (sleep, the
battery, the lid); the Wi-Fi chip, if its firmware can be shipped; and
anything else in the old wishlist.
