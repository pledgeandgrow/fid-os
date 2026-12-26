# Fides OS — Roadmap

> What is in the kernel, what is only modelled, what is missing, and what
> to do next. The tables are of November 29, 2026, with what changed since
> marked by its date; `feature-roadmap.md` has the features one by one, and
> `architecture.md` how each part works on December 26, 2026.
>
> December 1, 2026: a second batch was added at the level **built** and none
> of it was run: 183 command words, described with their limits in
> `command-reference.md`. Some of what "Not in the kernel" lists below now
> exists at that level (sleep states, the battery, a touchpad probe, long
> names on FAT32, a volume control, writing on exFAT, an MP3 decoder). The
> direction of the project is in `editions.md`, and the plan of 2027 for a
> first product in `product-plan.md`; `python3
> scripts/command-list.py --check docs/command-reference.md` checks that
> document against the source.
>
> December 1, in the evening, three things changed in paths that were run
> before, and none of the three was run after the change: every power-off and
> reset now wipes what the kernel used first (`ramwipe.fd`, asked from
> `acpi.fd`: a power-off takes longer); the E1000 no longer takes every
> unicast frame, and its address register is written at start; and a firewall
> and a kill-switch are asked of every packet that leaves (`netfilter.fd`).
> `threat-model.md` says what stands and what does not.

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
| Boot from a USB stick | `boot/efi/loader.c`, `scripts/mkusb.sh` | run (OVMF) | display, memory map and ACPI root handed over; a stick signed with Fides OS's own key starts with Secure Boot on where the firmware knows that key (put in from the loader's menu; verified under OVMF on December 7, 2026), an unsigned one only with it off; not tried on a real PC |
| VGA text, serial console, the loader's display | `vga.fd`, `serial.fd`, `console.fd`, `framebuffer.fd` | run | 80×25, COM1, text mirrored onto the display |
| Keyboard (PS/2 and USB), mouse (PS/2 and USB) | `keyboard.fd`, `mouse.fd`, `xhci.fd` | run | scancode ring; USB reports become scancodes |
| Timer at 1000 Hz, preemptive kernel threads | `isr.fd`, `sched.fd` | run | context switch on irq0's epilogue |
| Interrupts through the I/O APIC | `intr.fd` | run | the 8259 fallback is unexercised |
| Other processors | `smp.fd`, `acpi.fd` | run | 2 and 4 CPUs under QEMU; `smp test`, `smp ipi` |
| The firmware's memory map | `boot.fd` | run (OVMF) | the page pool keeps off what the firmware holds |
| Shell | `shell.fd`, `shell_script.fd` | run | 98 commands, Tab completion, history, variables, `;`, `\|`, `>` |
| Memory map | `layout.fd` | run | 125 regions, no overlap (`scripts/layout-check.py`) |
| Allocators | `kalloc.fd`, `vm.fd` | run | compiler `p_malloc`, `heap_alloc`, `page_alloc`, buddy, slab, and the page pool: the 32 MB it always had, and the RAM from 2 GB up that the firmware or the loader says is free (584 MB on an emulator machine of 2.6 GB) |
| Lines of two programs never interleaved | `console.fd` | run | a line buffer per kernel thread; `spawn 14`, `spawn 11` twice seen whole |
| Waits bounded in time | `wait.fd`, `ata.fd` | run | a disk the emulator throttles to one I/O a second is found, mounted `rw` and written (`slowdisk`); the flush of a write is waited for |
| The ATA disk by interrupt | `ata.fd`, `intr.fd` | run | IRQ14 routed through the I/O APIC and taken in `ata.fd`; in a traced boot each of the disk's 17 interrupts found the processor halted in the wait (`files`, `slowdisk`) |
| Mappings above 4 GB | `vm.fd` | run (OVMF) | page tables from the pool, else from the page pool |
| User programs in ring 3 | `user.fd`, `user_programs.fd`, `elf.fd` | run | sixteen built-in programs, flat files and ELF from a disk; capabilities asked at the gate |
| A heap as long as the memory allows | `user.fd`, `user/bigheap.asm` | run | `spawn 16`: 578 MB on an emulator machine of 2.6 GB, every page written and read back, in pages of 4 KB then of 2 MB; a forked copy checks the copy of it; all of it given back at the end (`bigheap`, `bigheapram`) |
| Programs beside the shell | `user.fd`, `sched.fd`, `isr.fd` | run | `spawn`, `jobs`, `end`: up to four at once, each in an address space of its own, pre-empted; two seen taking turns |
| `fork`, `exec`, `wait` | `user.fd` | run | a program beside the shell copies itself, is replaced by a file's program and keeps its number, waits for another's end; with SMEP and SMAP on too |
| ELF anywhere, code not writable, data not executable | `user.fd`, `elf.fd`, `vm.fd` | run | a program linked at 0x5000000; `nxtest` and a write into code refused; a segment over the kernel's own memory refused (`elfover`); a fault ends the program only |
| Hardening | `vm.fd`, `rng.fd`, `isr.fd`, `user.fd` | run | SMEP and SMAP under `-cpu max`; the stack, heap and `mmap` pages of an ELF program placed anew on every run; a kernel fault ends a thread or a shell command, not the machine |
| The gate under hostile calls | `user/fuzz.asm` | run | 150,000 calls in each memory layout, none answered by a fault in the kernel |
| Memory filesystem, `/proc`, a name space | `tmpfs.fd`, `fs.fd` | run | files and folders as large as the memory allows; gone with the power |
| Programs built for Linux | `linux.fd` | run | unchanged, from an ext4 volume, with the network and several processors (`linux`, `linuxsh`, `linuxnet`, `linuxcores`, `linuxweb`; December 24 to 26) |
| Modern web pages | `webengine.fd`, `pack.fd`, `engine/fidesweb.c` | run | WebKit as a Linux program, on live sites by hand; `linuxeng` with a stand-in (December 26) |
| What strangers send, read in ring 3 | `services/`, `pictures.fd`, `tlsclient.fd`, `answers.fd`, `packets.fd`, `pages.fd` | run | `pictures`, `secure`, `answers`, `packets`, `pages` (December 24 to 26) |
| Updates and the way back | `update.fd`, `boot/efi/loader.c` | run | `scripts/update-test.py`, thirteen cases (December 26) |
| FAT32 | `vfs.fd`, `block.fd` | run | folders and paths, files up to 16 MB, read-only unless mounted `rw`; written, then found after a reboot |
| ext4 | `ext4.fd`, `block.fd`, `fs.fd` | run | a volume as `mkfs.ext4` makes it, on a whole disk; `ls`, `cd`, `pwd`, `cat`, a program's `open`; a 600-entry folder, a file with a hole, a long name, a write refused while read-only; written since December 6 (feature roadmap 31) |
| exFAT | `exfat.fd`, `rofs.fd` | run | a volume as `scripts/mkexfat.py` makes it: 312 files' digests; not a camera's or a phone's own (`exfat`) |
| NTFS | `ntfs.fd`, `rofs.fd` | run | a volume as `scripts/mkntfs.py` makes it: files kept in their record, fragmented, sparse, compressed, kept in other records; folders as B-trees; 358 digests; never a volume Windows itself wrote (`ntfs`) |
| `copy`, to another disk's FAT32 | `filetool.fd` | run | a file, or a folder with its subfolders, read back and compared; digests as the originals' (`rescue`); 8.3 names only |
| Cryptography | `crypt.fd` | run | SHA-256, HMAC, PBKDF2, ChaCha20-Poly1305: twenty tests against answers made elsewhere (`tools`); not reviewed by anyone else |
| The random source | `crypt.fd` | run | RDRAND and RDSEED with `-cpu max`; the clock's jitter otherwise |
| The technician's stick | `disktool.fd`, `memtest.fd` | run | `memtest`, `identify`, `smart`, `diskhash`, `clone`, `wipe`, NVMe `erase`; ATA security erase never run (no emulator model) |
| The start-up file | `shell.fd` | run | `STARTUP.TXT`: the menu, its timeout and default; the kiosk loop; the watchdog ending an `elf` process at 5 s and it coming back (`startup`) |
| The vault | `vault.fd` | run | two generations in two files; a wrong passphrase refused; a file of three chunks out again with its digest (`vault`) |
| JPEG images | `services/pictures/jpeg.fd`, `view.fd` | run | eight images made with ffmpeg, the pixels' digests as `scripts/jpegref.py` gives them (`jpeg`); `view`, `slideshow` |
| Disks and their partitions | `block.fd` | run | ATA, SATA, NVMe and USB the same from here up; MBR and EFI tables; the first FAT volume mounted at boot |
| NVMe disk | `nvme.fd` | run | QEMU's NVMe device; reads and writes |
| SATA disk (AHCI) | `ahci.fd` | run | QEMU's AHCI on the `q35` machine; reads and writes |
| USB sticks | `xhci.fd` | run | SCSI over USB on `qemu-xhci`; the stick it boots from, and another one; reads and writes |
| USB hubs | `xhci.fd` | run | a keyboard, a mouse and a stick behind one hub, by hand; the regression has a stick behind one |
| Sound | `hda.fd` | run | QEMU's `intel-hda` with `hda-duplex`; tones measured in a recording |
| WAV files played | `wav.fd`, `hda.fd` | run | five tones of `scripts/tests/wav` (8 to 96 kHz, 8 to 24 bits, mono and stereo), their pitch, length and both channels measured in a recording of the codec (`wav`); `play`, `jukebox`; never listened to |
| PC speaker | `audio.fd` | run | `beep`, `audio`, `music` |
| E1000 network, TCP as a stream | `net.fd`, `tcpstream.fd` | run | ARP, IPv4, ICMP, UDP send and receive, TCP open and listen, routing through the gateway; asked for frames while the shell waits |
| DHCP, DNS, servers | `netproto.fd` | run | the whole DHCP exchange; `resolve` of a real name; `udpecho` and `serve` answered to clients on the host side; unserved ports refused at once |
| Mail and SMS | `smtp.fd`, `smpp.fd` | run | against `scripts/tests/` servers |
| Realtek RTL8168 | `rtl.fd` | built | no emulator model; the Lenovo's chip |
| Realtek RTL8139C+ | `rtl8139.fd` | run | QEMU's `rtl8139` in C+ mode: DHCP, a name resolved, ping, a page fetched — the IPv4 stack over it (`rtl8139`) |
| IPv6 | `ipv6.fd` | run | link-local and global addresses (a router's advertisement), a neighbor cache, `ping6`, UDP both ways, a page fetched over TCP (`ipv6`, 22 checks) |
| Capability, message, domain, driver tables | `capability.fd`, `msg.fd`, `domain.fd`, `driver.fd` | run | self-tests; see "Modelled only" |
| RAM disk | `initrd.fd` | run | one sector from sector 10 |
| Soft off and reset | `acpi.fd` | run | from the FADT's registers and the DSDT's S5; `pc` and `q35` |
| S3 sleep | `acpi.fd`, `power.fd`, `s3_wake.asm` | run | entered through PM1a_CNT with a real-mode waking vector; woken by QEMU's monitor in the `sleep` case. Not on hardware |
| The regression | `scripts/qemu-regress.sh` | — | **December 26, 2026: 94 of 94 cases, 1,406 checks, in one run on one kernel.** Before: thirty-six cases, one boot each (the power cut is two): 33 of 33 on December 8, 2026, from 03:26 to 04:07 (392 of 392 checks) on one tree, the first whole passing run; the three cases added that day (a power cut in two boots, and a soak) ran on the same kernel after it and pass; 28 of 29 on November 29, 2026, at night, 308 of 309 checks; `core`, `ext4`, `exfat`, `ntfs`, `tools`, `power`, `reset`, `sleep`, `users` and `tls` on December 1, 2026, on the rebuilt tree |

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

(December 26, 2026.) A keyboard for programs beside the shell; the ext4 journal
replayed; a folder made on NTFS; a
touchpad seen to move a pointer, and any Wi-Fi chip's own driver; Linux's walls
between programs (namespaces, filters of calls), which WebKit's sandbox needs; in
WebKit's pages sound, video, downloads and printing; a display for other Linux
programs; the memory between 128 MB and 2 GB, unused; a server of updates, and
updates of the loader and of `WEBKIT.PAK`; progressive JPEG; a heartbeat from a
program for the watchdog. And no run on hardware other than QEMU.

## Next

The goal the author set on November 28, 2026: a **1.0 release in a few
months**, then a stick that boots on the Lenovo 83JG "like Tails" — from
the stick, into memory, leaving no trace. In that order:

1. **A first boot on the Lenovo**, with Secure Boot off or, where its
   setup leaves the lists of keys open, on after the loader's menu has put
   the key of Fides OS in (E); with the serial port or the screen showing
   `boot`, `pci`, `nvme`, `usb`, `hda`, `rtl`, `disks`, `dhcp`, and
   `sysreport REPORT.TXT` with `acpidump ACPI.BIN` for what the stick can
   bring back: the report of each says where to look. The network
   now asks for an address as a real one does (`dhcp`), but the Realtek
   chip's driver is untested: the first thing to read there is `rtl`.
2. **Interrupts for the drivers.** Done for NVMe, xHCI, HDA and the E1000
   (message-signalled through `intr.fd`; counted in QEMU on November 30):
   each wait is ended by the device, and the processor halts meanwhile.
   The other cards still count reads.
3. **Make the capability tables real.** The compiler part is in
   (`compiler-patch/`); the kernel's real paths must go through the
   tables instead of around them.
4. **Keep the regression honest.** `scripts/qemu-regress.sh` (written on
   November 29) types ninety-four cases, one boot each. Still verified by
   hand: the sound recording, and each driver on the second boot path.
   A case for each new feature, and all of them before a release. The six
   added in the evening of the 29th: all eight pass, and in the one whole run of the final tree 28 of 29 cases do (the other is another session's `socks`, in progress)

## Later

The touchpad (ACPI's GPIO and I2C resources, I2C-HID); a page-fault
handler for the kernel itself and demand paging (a process's pages come
as `brk` and `mmap` ask, not as they are touched); a keyboard for
programs beside the shell; pages shared between a program and its forked
copy, written on a copy; TCP that serves more than a page; ext4
written, and its journal; TLS with SHA-384 and ECDSA certificates, several
pages at a time and sessions taken up again; long names kept by `copy`; a copy that does not change the mount for
every stage; a controller interrupt for the sound stream (it is fed by
looking at its position between halts) and a volume control; MP3 and
other formats, if a decoder can be had; progressive JPEG; a watchdog that hears a
program's heartbeat; the timer taking an Esc only from a program's own
frame; recording; power management (sleep, the
battery, the lid); the Wi-Fi chip, if its firmware can be shipped; and
anything else in the old wishlist.
