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

- A kernel of 232 source files under `kernel/` (one of them the memory map),
  about 151,000 lines, that boots to a desktop, or to an interactive shell on
  VGA text and the serial port: some hundred commands of the shell's own, and
  220 more command words, whose rows in `docs/command-reference.md` say which
  were run and which were only built.
- Real paths to hardware, each exercised in QEMU: the PIT timer and PS/2
  keyboard through interrupts, preemptive kernel threads, ATA, SATA, NVMe
  and USB disks with their partition tables, FAT32, exFAT, ext4 and
  (in part) NTFS read and written, USB keyboards, mice and sticks behind hubs too, sound through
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
- **Programs built for Linux**, unchanged, from an ext4 volume with their own
  libraries: shells, `curl`, `wget`, servers, their threads on up to eight
  processors (`kernel/linux.fd`; `docs/architecture.md`, section 7).
- **A browser** with two engines: WebKit, run as such a program, for today's
  sites, when the volume has a file `WEBKIT.PAK` (not part of this project:
  `scripts/webpack.py` makes it from a WebKit you have) and the machine 3 GB of
  memory or more; and a small one of our own, with a subset of JavaScript,
  otherwise and in secure mode. WebKit's own sandbox is off here
  (`docs/threat-model.md`).
- **Updates by themselves**, signed, tried once, and the version before started
  again when a new one does not come up (`kernel/update.fd`). There is no
  server of releases yet.
- A **service**: a program built by the kernel's own compiler, run in ring 3
  in an address space of its own and kept running by the kernel; its image
  comes from a file of the volume and its code is read-only to it; a fault,
  a stray write or a port it was not given ends the service alone, and the
  kernel starts it again (`kernel/service.fd`, `services/`,
  `docs/architecture.md`, "Services").
- **Readers of what strangers send, out of the kernel**: PNG and JPEG
  pictures, secure connections (TLS and the servers' certificates), the
  answers of web servers (their heads, cookies, chunks and gzip) and web pages
  with their scripts are each read by a program in ring 3, started for that one
  picture, connection, answer or page and ended with it (`services/pictures/`,
  `services/secure/`, `services/answers/`, `services/pages/`;
  `docs/architecture.md`, "A reader"). The packets themselves — ARP, IP, TCP,
  UDP, IPv6 — are read and built by one more, which the kernel calls for each
  frame (`services/packets/`; "The packets"): it has no card, and the kernel
  looks at every frame before it leaves. Still read in the kernel: feeds and
  JSON, the frames of web sockets, MP3 and AVI files, archives.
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
  enforce nothing yet; `docs/fractal-vision.md` says what is missing. The
  real beginning is the service manager (`kernel/service.fd`).

## Status

State on December 26, 2026; the paragraphs with a date say what was so on that day.

- **Builds** with `fid` 0.8.9+dev (the self-hosted compiler of December 23,
  2026; `../p-lang/release`) into a Multiboot 1 and 2 image of 11.5 MB (12 MB
  is the most there is room for).
- **Boots and was exercised in QEMU** (8.2.2), in two ways: started
  directly with `-kernel`, and from a USB stick image under real UEFI
  firmware (OVMF).
- **Not run on real hardware.** Everything below marked "verified" was
  verified in the emulator only.
- **December 26: modern sites, updates, pages outside the kernel.** The whole
  suite passed in one run on one kernel: 94 cases, 1,406 checks, and the
  thirteen of `scripts/update-test.py`. In QEMU only. WebKit itself was tried
  by hand on live sites; what is missing there (its sandbox, video, downloads,
  printing) is in `docs/architecture.md`, section 10.
- **December 23: the hole only shrinks, and a service.** (1) The modules
  that take memory by a raw address are named once, in
  `scripts/physmem-grants.txt` (177), and no kernel is built while a module
  holds that grant and is not named there (`scripts/capability-audit.py
  --check`, run by `make`, the suite, `qemu-try.sh` and `mkusb.sh`). (2) A
  program built by the compiler runs in ring 3 as a **service**
  (`kernel/service.fd`): loaded from a file (`scripts/mkprog.py`,
  `services/toy`), its code mapped read-only, kept running by a manager that
  starts it again 200 ms after it dies and leaves it stopped after three
  deaths in a row, and asked through a page it shares with the kernel. In
  QEMU: a write into kernel memory, a division by zero, an overflow, a port
  not given, a loop for ever, a recursion past its stack, a wild read, a
  jump into its heap, a write into its own code and its own exit each ended
  only the toy; two programs holding the sixteen SSE registers beside it kept
  them while it summed in doubles; a program making all forty of a service's
  calls got -1 each time; loaded, the toy kept 7 pages of the pool and letting
  it go gave them back, and a second round of loading it, starting it and
  letting it go left the pool with exactly as many pages free as the first
  (the suite's case `service`). Nothing on hardware. (3) A fault of longer
  standing, met on the way in the suite's case `files`: `wait` on a copy
  that had called `exec` returned at once with 0 while the copy ran on (the
  wait watched the record `exec` had left behind, `kernel/user.fd`: now it
  follows the program into its new record).
- **December 22, evening: the kernel builds from this tree again,** with
  everything that works in one place: the browser and its privacy, the one
  table of colours, the desktop with its bar and dock, the trash and undo,
  the abilities label, and programs of any size. (Commit 82e56cd had taken in
  half-written modules and did not compile.) Nine unfinished drivers are left
  out of the build, their files still in `kernel/`: Intel Wi-Fi, webcam,
  modem, Intel graphics and five more; `drafts/README.md` says what each
  needs first. The cases of `scripts/qemu-regress.sh` were run on it in QEMU;
  nothing was run on real hardware.
- **December 1: a second batch, built and not run.** 183 command words in
  `kernel/filecmds.fd` (files and volumes, images and sound, security and
  privacy, network, tools), the long names of FAT32, writing on exFAT,
  `format`, an MP3 decoder, a desktop, power by ACPI. Each is described with
  its limits in `docs/command-reference.md`; several carry a name that
  promises more than the code does. None of it is in the table below, and
  `poweroff` and `reboot` now go through `power.fd` instead of the commands
  the table was verified with. `docs/editions.md` says where the project is
  going.
- **December 7: run in QEMU, on none of it on hardware.** Secure Boot (a
  stick signed with Fides OS's own key; the key put in from the loader's
  menu); the kit for a first boot on a real machine (`sysreport FILE.TXT`,
  `acpidump`); the browser over `https` on a screen of 1920 by 1200 and
  with a part of style sheets (`browse -l` writes what the layout made);
  and the reader of ACPI's language, which now takes the emulator's whole
  table; the clock (`clock`, `ntp`), set from the network before a connection
  over `https` when the machine's clock cannot be right, and a certificate's
  dates no longer skipped when the clock says nothing; with a proxy set to
  carry everything (`proxy ... only`, now a line of STARTUP.TXT), a capture
  of the emulator's wire shows that nothing else leaves the card. The last
  rows of the table say so.
- **December 8: run in QEMU, on none of it on hardware.** The stick copied
  whole into memory (`toram`, at a command and from a line of STARTUP.TXT):
  the copy is block for block the stick's, a file written to it stays in
  memory, and the stick can be taken out while the copy is still read. A
  kernel signed with the running kernel's key (`update check`, `update
  apply`): the right one is written over KERNEL.BIN and starts under Secure
  Boot; every other is refused with its reason. Under Secure Boot's firmware
  the system's own stick was not mounted until this day (the FAT32 tables
  stood in memory that such a firmware keeps to itself; they are pages of the
  page pool now). The readers under changed bytes ran further, and a made
  JPEG that stopped the machine is repaired. The screen's font has small
  letters: until this day every line was shown in capitals. The USB storage
  driver gave the device 32-bit addresses and misread a block count: repaired
  with `toram`. The desktop's keys and its lock were run through, and the
  keyboard layouts are in the key translation. The regression, whole for the first time on one tree: 33 of 33 cases, 392 of 392 checks. A case for a power cut in the middle of a write and a soak were added and pass on the same kernel: after a cut the volume mounts again, is read and written to, and what was not being written is intact; the clusters the cut file had taken are lost until something reclaims them, and nothing does yet. Eight rounds of a soak leave the free pages as they were. One tree built twice in two
  directories gave the same kernel (`docs/reproducible-builds.md`; one machine
  only).
- **December 8, afternoon: drivers.** A device table says what each driver
  serves (the PCI ids of Linux's `e1000` and `r8169` drivers, or a class);
  every device on the bus is matched once at the start, and `devices` lists
  them, the ones left without a driver among them. A driver interface
  (`kv.fd`) is the fixed set of calls a driver makes on the kernel, and the
  calls a network card's driver gives back. The 8139 is driven through it,
  from one file built two ways: into the kernel, and as a driver file
  (`scripts/mkdrv.py`) that `devload` loads on a signed stick after checking
  its signature against the kernel's own key (`docs/drivers.md`). Run in
  QEMU on December 8, 2026: three bad files refused by name, the right one
  carrying DHCP, a name resolved and a ping. The other drivers do not use
  the interface yet, and a loaded driver runs as the kernel does.

| Area | In QEMU |
|------|---------|
| Ring 3 programs, their system calls, capability grants at the gate | verified |
| Programs beside the shell (`spawn`, `jobs`, `end`): several at once, each in its own address space, pre-empted by the timer | verified |
| Programs built for Linux, unchanged (`linux ls`, `linux sh`): files, pipes, threads, signals, and since December 24, 2026 the network (`linux curl https://example.com`) and up to eight processors for their threads; no display for them yet | verified |
| ELF programs linked away from 0x10000 (0x5000000), code read-only, data not executable (`nxtest`), a segment over the kernel's own memory not loaded (`elfover`), a fault ending the program only | verified |
| `fork`, `exec`, `wait` for a program beside the shell (`forktest`, `exectest`), also with SMEP and SMAP on | verified |
| SMEP and SMAP on (`-cpu max`): the kernel may not run a program's page, nor touch its memory unasked; `vm` says whether they are on | verified |
| A kernel fault ends one thread (`fault thread`) or one shell command (`fault shell`); the kernel goes on | verified |
| The system-call gate under 150,000 hostile calls in each memory layout (`fuzz`), with no fault inside the kernel | verified |
| Memory filesystem, `/proc`, FAT32 over ATA, NVMe, SATA and USB, with folders and paths, read-only unless mounted `rw`; files still there after a reboot | verified |
| ext4 volumes (ext2/3/4 as `mkfs.ext4` makes them: whole disks, MBR and GPT partitions): read-only by default (`ls`, `cd`, `pwd`, `cat`, a program's `open`), and written when mounted `rw` (`touch`, `mkdir`, `copy`, `mv`, `rm`, `rmdir`, files grown block by block through extents, every checksum `metadata_csum` asks for kept right) | verified on volumes made in WSL: reading (a 600-entry folder, a long name, a file with a hole); writing — a 108 KB file copied, its digest the same, and `e2fsck -fn` on the image the kernel left finds nothing. A folder already indexed by hash is not changed; NTFS stays read-only |
| USB hubs: a keyboard, a mouse and a stick behind one hub | verified by hand; the regression's `hub` case has the stick |
| The regression as a script, 36 cases (`scripts/qemu-regress.sh`) | verified: 33 of 33 on December 8, 2026, from 03:26 to 04:07 (392 of 392 checks) on one tree, the first whole passing run; the three cases added that day (a power cut in two boots, and a soak) ran on the same kernel after it and pass; 28 of 29 on November 29, 2026, at 23:41, in 36 minutes — 308 of 309 checks (the one miss was `socks`, a case another session was working on that evening). On December 1, 2026, the cases `core`, `ext4`, `exfat`, `ntfs`, `tools`, `power`, `reset`, `sleep`, `users` and `tls` pass on the rebuilt tree; the two new cases are `users` (login, a user's rights, the administrator) and `sleep` (S3 entered through QEMU's monitor and woken, a ring-3 program after it) |
| exFAT volumes written (as cameras, phones and big drives have them): files made, written, copied, renamed, moved, removed; folders made and removed; the image the kernel left read by a reader written from the specification (`scripts/exfatls.py`): 312 files' digests, the allocation bitmap, every entry's checksum | verified on a volume made by `scripts/mkexfat.py` |
| ACPI S3 sleep (suspend to RAM): `sleep` | verified in QEMU: the machine suspends (`VM status: paused (suspended)` in its monitor), wakes by the monitor's `system_wakeup`, and the kernel goes on (a ring-3 program ran after it). The battery, the lid and the temperature are found by name in the tables now (`battery` says where it read them): read on the Lenovo's own tables as far as QEMU can, as they need the laptop's embedded controller to answer. Not run on the laptop |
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
| Eight drivers more (December 20, 2026; `docs/drivers.md`, part 5): virtio (net, blk, input, rng), any USB HID device from its report descriptor, USB Attached SCSI, SD cards (SDHCI), USB audio (UAC1/UAC2), USB 2.0 controllers (EHCI) and their sticks, the SMBus and the memory modules' SPD, USB serial adapters (FTDI, CDC-ACM, CP210x, CH340) | verified in QEMU, each by a case of the suite (`virtio`, `hid`, `uas`, `uashs`, `sdhci`, `ehci`, `smbus`, `userial`, `uaudio`): disks mounted, written and read back over virtio, UAS (both speeds), SD and EHCI; the network over virtio-net; places given to a USB and a virtio tablet through VNC; a WAV played on usb-audio and its pitch checked; bytes both ways over an FTDI. **Not run**: UAC2, CDC-ACM, CP210x, CH340, AMD's FCH SMBus, Intel's xHCI port routing; **not written**: EHCI hubs, split transactions and periodic transfers, UHCI/OHCI, SDHCI's DMA and eMMC |
| The hardware of 2015 on (December 20, 2026; `docs/drivers.md`, part 4): x2APIC, the tick without the PIT, PCI Express's extended space (MCFG), Intel e1000e (82571–I219) and igb/igc (82575–I226) cards, USB networking (CDC-ECM, CDC-NCM, RNDIS), the RTL8111/8168/8125 driver rewritten, MSI for the cards, quirks by SMBIOS and PCI id, every device on PCI, USB and ACPI listed with its driver (`buses`) and what has none (`hcl`), a red screen for a kernel fault, firmware files checked against a signed list, an 802.11 station with WPA2-PSK | verified in QEMU (the suite's cases `platform`, `igb`, `usbnet`, `wifi` and `devload`): the 82574L and the 82576 (DHCP, ping, TCP, MSI), `usb-net` in ECM and RNDIS, the PIT off on `q35`, x2APIC under KVM, quirks under SeaBIOS and OVMF; Wi-Fi joined over a **simulated** radio only. **Not verified**: the I219, the I225/I226, the RTL8168/8125, CDC-NCM, Intel VMD's notice, on any card. **Not written**: a driver for any Wi-Fi chip (Intel, MediaTek, Realtek, Qualcomm), the RTL8153's own USB mode, WPA3, I2C and GPIO controllers |
| Secure Boot: a stick signed with Fides OS's own key, and the key put in from the loader's menu | verified under OVMF on December 7, 2026: the signed stick boots with Secure Boot on, an unsigned stick is refused by the firmware, a tampered kernel by the loader; on December 8, 2026, under the firmware with SMM, the stick's own volume is mounted and a kernel written by `update apply` starts |
| The browser over `https` (TLS 1.3) on a screen of 1920 by 1200, and a part of style sheets | verified on December 7, 2026: against a TLS server of the test, and on five written pages read back with `browse -l` |
| The browser's items of December 16, 2026: answers in gzip (asked for and made plain); the keys of every day (`/`, `=` and `-`, `Ctrl+U`, `m`); the room of a machine with more memory; a TrueType font on a volume (`FONT.TTF`); TLS 1.2 and a second Hello for secp256r1; the stale message of the bar | verified in QEMU on December 17, 2026 by the suite's cases `gzip`, `bkeys`, `room`, `font` and `tls`, and by pages seen in Arial (read from the machine's own fonts as test input, never put into the repository); the rasterizer against FreeType on the host over every glyph of Arial. **A page's number no longer stops the machine** (December 17, 2026): until that day one line of a page's script (`3037000500 * 3037000500`, a literal of nineteen digits), a `Content-Length` of twenty figures from a server, or a number of such length in a page's style halted the kernel with a panic on an overflow of its arithmetic (seen in QEMU); now the script is stopped and its console says so, and nine readers of what a page or a server gives stop at a thousand billions (seen in QEMU, before and after). **Not done:** of the 80 places in 59 modules that read a number so (each read, December 17), 54 read what a person types — a number of twenty figures typed at a prompt still stops the machine — and 3 read the machine's own files. **Built and not seen:** the white flash between pages (the first layout of a page is no longer shown; no screendump can catch a flash). **Not begun:** a ring-3 engine for a page's scripts, which stands on driver isolation that is not in this tree |
| A number of the network or of a file that stopped the machine: the torrent's readers of bencoded numbers (`torrent.fd`), and the drop's reader of a head's size (`drop.fd`), read before anything of the head is verified; the torrent's nesting limited to sixteen levels | seen in QEMU on December 17, 2026 on the kernel of that morning (a `.torrent` with a length of twenty figures, a tracker's answer with such a length, a head whose size begins with a byte of 128: each a panic and the machine stopped; a file nested 200,000 deep: the command dropped by the stack's guard) and after the cure in the suite's new cases `torrent` (the 150000 bytes fetched whole, read back from the volume with the seeder's SHA-256; six refusals) and `drop` (the head refused and said; a head as a drop sends one shown with its words and refused by a key) |
| A copy given up while the disk was still flushing its cache (`ata.fd`) | seen once, in the second whole run of a copy on December 17, 2026 (`copy: the volume has no more room (or a write failed): nothing kept`, at the copy's first write on a fresh volume), and made again under a load of the host's disk: the wait of three seconds given to a flush ended while the disk was still busy and reported no error — three seconds of the kernel's clock are a second and a half of the host's in the emulator, and the emulator answers a flush with a real flush on the host's disk; cured: a flush is waited for thirty seconds, and a wait that ends, or an error the disk reports, is said (how long the disk kept busy, its error register, after which command); seen in QEMU: under the same load the cured kernel copied 4 MB whole three times of three (flushes of up to 5.8 seconds beside the boots), and on a disk whose every flush, or every write, is made to fail by the emulator the error is said, the copy keeps nothing and the shell goes on. Not in the suite: a slow or a failing disk has no case of its own |
| The reader of ACPI's language (`amlload`, `amldump`, `aml`): the emulator's whole table, and 25 methods written for it | verified on December 7, 2026 |
| `sysreport FILE.TXT`, `acpidump FILE.BIN` | verified under OVMF on December 7, 2026 |
| The device table (`devices`), the 8139 through the driver interface, and a driver file loaded by `devload` on a signed stick (not signed, another key, a byte changed after signing: each refused; the right one carrying the network; the load at the start from STARTUP.TXT) | verified in QEMU on December 8, 2026, on the emulator's model of the 8139; on no other machine |
| The clock (`clock`, `ntp`): the time set from SNTP and from a site's Date line, through a proxy too; a certificate's dates never read against a clock that says nothing | verified on December 7, 2026, against a time server of the test and a clock chip started at 2000-01-01 |
| With `proxy ... only`: nothing leaves the card but TCP to the proxy's port, from boot when STARTUP.TXT says so | verified on December 7, 2026 by a capture of the emulator's wire: 57 packets, every one to the proxy; `resolve`, `ping`, `ntp` and IPv6 refused; with the kill-switch on, nothing |
| An installed system: `install <disk> YES` puts Fides OS on one of the machine's disks from the running stick — the disk erased, a GPT on it (an EFI system partition of 64 MB, the rest one data partition), both made FAT32; the loader, the kernel and, from a signed stick, the files of Secure Boot copied onto the first, each copy read back and compared byte for byte; the disk the system runs from is refused | verified under OVMF on December 18, 2026, in two boots (the suite's cases `install` and `installed`): `install 1 YES` onto a blank disk of 256 MB beside the stick (the six steps said on the console, `EFI/BOOT/BOOTX64.EFI` and `KERNEL.BIN` read back the same, the image the guest left passing sixteen checks of a reader written from the specification, `scripts/tests/install.py`), then that disk alone: the firmware starts the loader on it, the loader the installed kernel, the shell answers from the disk's own volume, and a file written on the data partition is read back. Not in the suite: an install from a signed stick, onto a disk that already holds files, Esc in the middle of a copy |
| The browser for a person's privacy, and its toolbar (December 22, 2026): cookies of another site than the page's not kept; a list of trackers not asked for; `Sec-GPC` on every request; the secure way tried first; no referrer; Fire; search from the address bar; a start page; a field always shown with a lock | verified in QEMU on December 22, 2026 by the suite's case `brpriv` (58 checks of the log, and counts of what the servers of the test were asked after the boot); the toolbar and the keys by `browser`, `bkeys`, `font`, `gzip` and `room` on the same kernel. The search engine's own site is never asked by the suite: a server of the test answers in its place. Nothing of it on hardware |
| One table of colours for the console, the desktop and the browser, light by default; the desktop's writing in the font of the volume when there is one | verified in QEMU on December 22, 2026: `brpriv` reads the pixels of the console and of the browser's toolbar in the light theme and in the dark one; the case `desk` reads two pictures of the desktop (light by default, dark after `theme dark`, the letters of a window's bar blended as the font draws them); seen besides by eye with Arial and with Roboto, read from this machine as test input |
| Modern sites, updates by themselves, pages read outside the kernel (December 26, 2026; `docs/architecture.md`, section 10): with a file `WEBKIT.PAK` on the volume the browser shows pages with WebKit, run as a Linux program; a newer kernel is fetched, tried once, and the one before started again if it does not come up; the small engine's pages and scripts are read by a program in ring 3 | in QEMU only. WebKit was tried by hand on live sites (React, Wikipedia, GitHub, YouTube's first page, the BBC, OpenStreetMap, MDN); the suite's case `linuxeng` uses a stand-in for it. Its own sandbox is off, and the build tried is a test build that is not given out with this project. Updates: `scripts/update-test.py`, the power cut at each write among its cases. Pages: the case `pages` |
| Felt in the first minute, and the browser's afternoon (December 22, 2026): arrow keys in the shell's line, Tab completing a file's name, `help <command>`, one hint line at boot; the mouse's wheel in the browser, the Files window and the console; a battery at 20 and at 10 per cent said; the theme and the time zone in the Settings window; a new folder in the Files window. In the browser: a line of progress while a page loads; pages kept in memory for Back and Forward; choosing and copying text; `L` filling a login form from `pass`; `Ctrl+S` saving a link's file, a picture or the page; a site's tracker choice kept in `ADBLOCK.CFG`; 362 names on the list; a site's icon by its tab | verified in QEMU on December 22, 2026: each item seen by hand in the emulator; then the suite's twelve cases on two kernels — on a copy of the tree as it was at 00:52 that day plus this work, all twelve (310 checks), and on the kernel the tree itself builds, all twelve again (317 checks): `bnew` and `bkeep`, two new cases of two boots on one volume (with counts of what the servers were asked for), with `core`, `keys`, `files`, `brpriv`, `browser`, `bkeys`, `font`, `gzip`, `room` and `desk`. Nothing of it on hardware |

## Quick start

Requirements: the compiler (`../p-lang/release/fid`, or `fid` on the PATH,
or `FID=<path>`), QEMU, and GNU make. For an ISO, also `grub-mkrescue` and
`xorriso`. On a Windows host without QEMU, the scripts run it in WSL
(`WSL_DISTRO` picks the distribution); where QEMU for Windows is on the `PATH`
of Git Bash, they use that one, without WSL (December 25, 2026). The guest's
clock is slower than the wall's there, and the cases that need the test network
(`scripts/netlab.sh`), a program that forks on this side, ext4 or NTFS images,
Linux programs or UEFI need WSL or a Linux still.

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
simulator, and five HTTPS servers for the TLS client when
`scripts/mktlspki.py` has made their certificates) next to QEMU. For the drivers:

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
  ARGS="-netdev user,id=n0,hostfwd=tcp:127.0.0.1:18080-:8080,hostfwd=udp:127.0.0.1:19090-:9090 -device e1000,netdev=n0" \
      bash scripts/qemu-try.sh "udpecho 9090" "@run python3 $C udp 19090" \
          "serve 8080" "@run python3 $C tcp 18080" "@sendkey esc"
  ```

  ends with `udp: OK` and `tcp: OK` under "this side of QEMU". (In WSL,
  give the client's path as `/mnt/c/...`.)
- The sound check: the `hda-duplex` codec with QEMU's `wav` audio backend
  writes what the codec plays to a file; reading its samples shows each
  tone at the pitch and the length asked for.
- `python scripts/layout-check.py` checks that the memory map's regions
  do not overlap.

Most of it is now one script, `scripts/qemu-regress.sh`: ninety-four cases,
each one boot in QEMU with its own devices, the commands typed at the
shell and what the serial log must hold.

```bash
bash scripts/qemu-regress.sh           # every case, one after the other: some hours
bash scripts/qemu-regress.sh -l        # their names
bash scripts/qemu-regress.sh ext4 hub  # some of them
```

| Case | What it holds |
|------|---------------|
| `linux` | the programs of an Ubuntu (ls, dash, sort, grep) and three of `scripts/tests/linux`: files, pipes, exit codes, signals, 8 and 40 threads at once |
| `linuxsh` | a Linux shell typed at, one ended by Esc, one beside the shell; 150 programs one after the other, and the pages free the same after |
| `linuxnet` | sockets between programs, TCP and UDP over the machine's own address (again with one packet in 20 lost), `epoll`, `eventfd`, `timerfd`, `select`, alarms: line for line what a Linux answered (`scripts/tests/linux/*.txt`); thousands of hostile calls; the pages free the same after |
| `linuxweb` | an Ubuntu's `curl`, `wget`, `openssl` and `nc`: http, TLS 1.3 and 1.2 with the certificate checked, one refused, 1 MB with its sum; a Linux server asked from outside; plain DNS refused while DoH is on |
| `linuxcores` | threads of a Linux program on four processors, then on one: the answers of a Linux, line for line; hostile calls from several processors at once; sleep and waking; the pages free the same after |
| `linuxeng` | the browser with a stand-in for the web engine, from a `WEBKIT.PAK` of the test: shared memory, 400 threads, files of the memory; addresses, keys and a picture between the two; the volume's files out of its sight; what the browser does when it ends by itself |
| `pages` | the program that reads web pages and runs their scripts, in ring 3: pages of `scripts/tests/pages`; made to write into the kernel, divide by zero, never answer and exit; pages and style sheets of changed bytes; scripts that do not end or ask for too much |
| `service`, `svcelf` | a service made by the compiler, as a flat image and as an ELF: each way it can die ends it alone, and it is started again |
| `engine`, `epage`, `fprobe` | our own page reader as a service and as a program, and the smallest program of Fid in ring 3 |
| `labelfile`, `abilities`, `abildesk` | a program's label read from its code or said by its file, held to when it runs, and shown on the desktop before it starts |
| `fpsse` | two programs with SSE registers of their own, kept at each switch |
| `bigelf`, `bigheap`, `bigheapram`, `bigheap5g` | a program of 3 MB; a heap as long as the memory allows, on machines of 256 MB, 2.6 GB and 5 GB |
| `desktop`, `trash`, `trash4` | the desktop the machine starts in; the trash and undo on FAT32 and exFAT, and on ext4 |
| `kept` | one connection for several files of a site, and the memory of a page's parts |
| `ipv6` | addresses, `ping6`, UDP both ways and a page over TCP |
| `slowdisk`, `fatfull`, `cutwrite`, `cutboot`, `soak` | a disk of one read a second; a volume filled to its end; the power cut in the middle of a write, and the start after it; the same things many times, and the memory as it was |
| `core` | random numbers before and after a fault in a shell command and in a thread; four programs in the foreground; two counters beside the shell, and four faults in shell commands while they run; `jobs`, `kt`, `vm` |
| `fuzz` | `run 13` and `spawn 13`: 150,000 hostile system calls each, and none of the kernel's fault messages; `heap` and `files` after them |
| `files` | a FAT32 disk mounted `rw`: a folder made, a file written, read and removed; two ELF programs; `fork`, `exec`, `wait` |
| `smap` | the same kernel with `-cpu max` and the local test servers: SMEP and SMAP on (`vm`), an ELF program twice with a different stack each time, programs in the foreground and beside the shell, mail and SMS sent through the gate |
| `netclients` | the kernel as a client of the local test servers: `dhcp`, `resolve`, `ping`, `tcp`, mail, SMS |
| `netservers` | the kernel's own servers, with clients on the host side: `udpecho`, `serve`, a port refused |
| `usb` | a USB keyboard, mouse and stick on `qemu-xhci`; a file written on the stick |
| `hub` | the stick behind a USB hub, the same file written (a keyboard and a mouse behind a hub were tried by hand) |
| `ext4` | an ext4 volume (made by `scripts/mkext4.sh` in WSL) mounted read-only: `ls`, `cd`, `pwd`, `cat`, a program's `open`, a write refused; a second volume with a feature the reader does not know is refused with its reason (writing to one is checked by hand with `e2fsck`, see the table above) |
| `secure` | the programs of the secure connections, in ring 3: one made to write into the kernel, divide by zero, never answer and exit; the program of a kept connection ended, and the next page asked for on a new one; 300 changed certificates; 66 whole answers of a server made by `scripts/tests/tls_flights.py`, 30 of them sound (all taken) and the others damaged before they are sealed and signed (none ends the program); as many pages free after as before; nothing left in the compiler's own heap |
| `answers` | the program that reads what web servers answer, in ring 3: sixty answers made by `scripts/tests/http_answers.py` (interim answers, dates, cookies, chunks, gzip in every way zlib writes it), each compared with what the script knows of it — status, lengths, how long it is fresh, its texts, its cookies, the sum of its body; sixty damaged ones (none ends the program, and one whose gzip was changed is read only if it comes to the very same bytes); 192 rounds of changes; one made to write into the kernel, divide by zero, never answer and exit; as many pages free after as before |
| `packets` | the program that reads the network's packets, in ring 3: made to write and read the kernel's memory, divide by zero, call the kernel, never answer, stop the interrupts, use the floating point registers — each time the call is ended, and an address is given and a ping answered after it; seven forged frames, none let out; wrong numbers in all it shares with the kernel, and the commands that show the network typed; 3,000 changed frames of every kind (`scripts/tests/frames.py`) and 1,000 changed segments, none of which ends it; as many pages free after as before |
| `wire` | the network of a Linux at the other end of the guest's cable (a tap, in a network of the test's own) in place of QEMU's, which forgives much: a ping each way, over IPv4 and to an address of IPv6, the guest in that Linux's table of neighbors, a page over TCP, a datagram answered |
| `tunnel` | WireGuard to a peer written for it (`scripts/tests/wgpeer.py`) as the first use of the network: the handshake, a ping through the tunnel; the packet program ended, then another address for the card, and a ping through it after each |
| `screens` | a second screen (virtio-gpu) beside QEMU's display: a window dragged onto it, made large there, taken to a third by `Alt+M`; the lock over all; a screen that comes, changes its size and goes while the desktop runs; what draws, against plain loops |
| `vcard` | the virtio card as the only display: the console, a fault's band, S3 sleep and waking, the desktop in both sizes |
| `users`, `tls`, `sleep`, `apps` | login and a user's rights; the TLS 1.3 client against local servers and its own vectors; S3 sleep entered and woken; 49 checks across the new crypto, archive, media, text, math, disk, REPL, UDP and firewall/ramwipe commands |
| `sata` | a SATA disk on the `q35` machine: `disks`, `ls`, `cat` |
| `tools` | `cipher` (twenty tests, every one passed), `sha256 text:abc`, `memtest quick` (191 MB, no error), `identify`, `smart` |
| `ntfs` | an NTFS volume made by `scripts/mkntfs.py`: the root, a folder of 300 names, eleven files' digests against the maker's manifest |
| `exfat` | an exFAT volume made by `scripts/mkexfat.py`: folders nested, five digests against the manifest |
| `rescue` | that NTFS disk beside a FAT32 one: two files and two folders copied to the FAT32 disk, read back there, their digests against the manifest |
| `startup` | a stick with `STARTUP.TXT`: the menu at boot and its timeout; `startup 2` runs a program for ever, the watchdog ending it at 5 s; Esc in the pause comes back to the shell; no kernel fault |
| `vault` | a vault made, two files added and saved, closed, a wrong passphrase refused, reopened, a file of three chunks extracted with its digest, one removed, the second generation opened |
| `wav` | two WAV files played and the folder's three by `jukebox`, with what the codec plays recorded by QEMU's `wav` audio backend and read on the host side (`scripts/tests/wav_check.py`: pitch, length, both channels, no gap) |
| `jpeg` | eight JPEG images of `scripts/tests/jpeg` decoded by `view`, each with the digest of its pixels as `scripts/jpegref.py` gives it; a name not there; a progressive file refused and said so; a file cut short in its data, shown to where it ends; `slideshow` over the folder |
| `pictures` | the reader of pictures, a program in ring 3: PNG files of every colour type and bit depth against digests worked out by `scripts/tests/pngforms.py`; a PNG with one byte of its signature changed, refused; the reader made to write into the kernel, divide by zero, never answer and exit, and a picture read right after each; 600 pictures with changed bytes; as many pages free after the second half as after the first; nothing left in the compiler's own heap by a picture |
| `power`, `reset` | `poweroff` and `reboot` as the ACPI tables say them |
| `uefi` | the USB stick's image through OVMF, with a network card: the loader's hand-over (`boot`), `disks`, `ls`, `dhcp`, a program beside the shell |
| `install`, `installed` | the stick through OVMF and a second, blank disk of 256 MB: `install 1` without `YES` (the warning only), `install 1 YES` (the six steps, both files copied and read back the same), the image kept and checked by `scripts/tests/install.py`; `installed` boots that image alone: the loader and the kernel from the disk, `ls` of its first partition, a file written on the second and read back |

A case is three shell functions in the script — the QEMU arguments, the
commands, and the checks (`has:`, `line:`, `nore:`, `qemu:`) — so adding
one is a few lines. `WORK` is where the kernel, the images and one log per
case go (`build/regress` by default).

**What stable means.** A tree is stable when the whole regression has passed
twice in a row on one and the same copy of it, with nothing changed in that
copy between the two runs or since. One clean run says the tree passed once;
a fault fixed after a run leaves a tree that has not run yet.
`scripts/stable-check.sh` holds the definition: `freeze DIR` copies the tree
outside the repository and says its digest, `run DIR 1` and `run DIR 2` run
every case in that copy, `verdict DIR` says `stable` only for two clean
runs on an unchanged copy, and `same DIR` says whether the working tree
still is that content — which is what may be committed as a checkpoint.
Nothing has ever run on hardware other than QEMU: stable here means stable
in the emulator, on the cases the suite has — and no more than they look
at. On December 11, 2026, a tree had just passed twice when a line of
`jobs` that no case looked at showed that in one of the two runs the count
of pages given out had come out 3072 pages too high. The suite refuses that
line in every case now.

## The shell

102 commands; `help` lists them, `help <command>` gives that command's line,
a word that is no command is answered with the names nearest to it, and Tab
completes a name that begins with what was typed — a command's, then a
file's name in the folder shown; a second Tab lists the choices. In the
line, Left, Right, Home, End and Delete work, and the mouse's wheel brings
back the lines that have gone from the screen (December 22, 2026).

| Area | Commands |
|------|----------|
| General | `help` `clear` `echo` `info` `mem` `time` `date` `ticks` `vars` `random` `fault` `hwreport` `devices` `devload` `reboot` `poweroff` `halt` |
| Memory | `malloc` `free` `heap` `buddy` `slab` `vm` `vmproc` `mmap` |
| Threads and processes | `threads` `kt` `sched` `ps` `procs` `nice` `kill` `fork` |
| Programs | `linux` `run` `programs` `elf` `grant` `spawn` `jobs` `end` |
| Disk and files | `disk` `disks` `mount` `ls` `cd` `pwd` `mkdir` `rmdir` `cat` `touch` `rm` `write` `fs` `ext4` `ils` `itree` `icat` |
| Devices | `pci` `apic` `acpi` `dma` `fb` `mouse` `smp` `boot` `nvme` `usb` `hda` `sound` `rtl` `rtl8139` `beep` `audio` `music` |
| Graphics and games | `gfxtest` `gfxdemo` `snake` |
| Network | `net` `arp` `ping` `pstats` `dhcp` `resolve` `serve` `udpecho` `tcp` `mail` `mailf` `mailauth` `smtp` `sms` `smpp` `smppbind` `ip6` `ping6` `udpecho6` `udp6` `tcp6` `fetch` `fetchv` `tls` |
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
- `spawn N` (or `spawn FILE`) starts one beside the shell, as a
  *process*: up to four at a time, each a thread of the scheduler's, so
  the timer moves from one to the other as from any thread. `jobs` lists
  them with how each ended, `end N` stops one. A process has its own open
  files and capabilities; it has no keyboard (the shell's is the user's).
- `linux PROGRAM` runs a program built for Linux from a mounted ext4
  volume, with its own libraries (`scripts/mklinux.sh` makes a disk to
  try it with).
- `elf FILE` runs an ELF program in the foreground, `spawn FILE` beside
  the shell; `run FILE` a flat binary linked at 0x10000. FILE is a file of
  the mounted volume, named without a slash (`run HELLO.BIN`); a name
  under `/` is a memory file or `/proc`, never a file of the disk.

What one program may be given, beyond `grant`: a file beside the program,
named as the program with `.CAP` for its extension (`HELLO.BIN` has
`HELLO.CAP`; December 11, 2026), says in words what it may be given —
`console`, `files`, `readonly`, `memory`, `network`, or `all`. What the file
does not name is not given, whatever `grant` says; `grant app NAME console
files` writes it. A program without a file is given what `grant` gives every
program. **Run in QEMU on December 12, 2026**: beside the shell, a program
whose file said `network` alone printed nothing while another program with
the console ran in the foreground after it, and its copy (fork) neither, and
the ledger said of it `the console refused` and `files refused`; with
`console` written by `grant app` its three lines came and the file it asked
for was refused; in the foreground, the same program with `network` alone
printed nothing and the ledger said the console was refused, and with
`console files` its line came. (A claim here that this had run on December 11
was wrong: that boot named the file `/HELLO.BIN`, which is no file of the
disk, and the shell had said no such file.)

What a program may do to its pages: an ELF program's segments are mapped
as their flags say, code executable and not writable, data writable and
not executable (the processor's no-execute bit), and a segment that is
both is refused. Nor is one loaded over the kernel's own memory (the
kernel's one table of it, `kernel/boot.fd`, asked since December 23, 2026):
in a process's tables the kernel is where it is, and a page of the
program's over it would be read as the kernel's own. The stack, the heap and `mmap` pages are never
executable, for a flat binary too; a flat binary's own two pages are
writable and executable, as nothing says which of its bytes are code.
`nxtest` calls into a page of data and is ended; `user/elfhigh.asm`
(0x5000000 on a test disk: where nothing is the kernel's) writes into its
code page and is ended.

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

These are written in assembly (`user/`) and kept in the kernel as
hexadecimal text (`kernel/user_programs.fd`, made by
`scripts/gen-user-programs.py`). `scripts/mkdisk.sh` makes a test disk
with three files on it: `PROG.ELF` (linked at 0x10000), `HIGH.ELF` (at
0x5000000: a code segment and a data segment) and `HELLO.BIN` (flat).
A name with no slash is a file of the disk: `elf HIGH.ELF`.

## Files

One name space, under `/`:

- `/name` is a file of the memory filesystem (`tmpfs.fd`: files and
  folders in pages of the page pool, gone with the power) or one of `/proc/version`, `/proc/uptime`,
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
case) and by its long form where the file has one (a file made here has
both when its name needs it). What is written with `rw` is still there after a
reboot. `fs` says what the name space holds. The volume's sectors are
512 bytes and a cluster at most 8 of them.

**ext4** (`ext4.fd`): the file system of Linux, as
`mkfs.ext4` makes it — ext2, ext3 and ext4 alike, with blocks of 1, 2 or
4 KB, extents or the old block pointers, and large folders. It is known
on a whole disk, on an MBR partition of type 0x83 and on a GPT partition
of Linux's type; at boot the first volume the kernel reads is mounted
read-only (USB sticks first, then NVMe, SATA and ATA disks), whichever of
FAT32 and ext4 it is, and `mount <disk> <partition> ro` mounts another.
`ls`, `cd`, `pwd`, `cat` and a program's `open` read it; a name is
matched as written, then without regard to case; a symlink is listed,
not followed. Mounted `rw` it is written too (files and folders made,
written, renamed, deleted; December 2026), and the journal is not replayed:
a volume that was not unmounted cleanly shows the files as they were
before the writes its journal still holds (`ext4` says so). A volume with
a feature the reader does not know — data inside the inode, encryption,
compression, blocks in clusters — is refused, and `ext4` says which. To
make a test volume: `bash scripts/mkext4.sh ext4disk.img 64` (inside WSL,
where `mkfs.ext4` is).
| exFAT volumes read-only (as cameras, phones and big drives have them): `ls`, `cd`, `pwd`, `cat`, `sha256`; nothing writes | verified on a volume made by `scripts/mkexfat.py`, 312 files' digests against what the maker computed; not on a camera's or a phone's own |
| NTFS volumes read-only (Windows' own): files kept in their record, fragmented, sparse, compressed, kept in other records through an attribute list; folders as B-trees; `ls`, `cd`, `pwd`, `cat`, `sha256`; an encrypted file refused with a reason | verified on a volume made by `scripts/mkntfs.py`, 358 files' digests against the maker's manifest (and its own second reader); never on a volume Windows itself wrote |
| `copy`: a file, or a whole folder with its subfolders, from the mounted volume to another disk's FAT32, under 8.3 names, each copy read back and compared | verified from NTFS to FAT32 (single files; a folder three deep; folders of 40 and of 300 files); the copies' digests as the originals' |
| SHA-256, HMAC, PBKDF2, ChaCha20-Poly1305; a random source (RDRAND and RDSEED where the processor has them, else a ChaCha20 generator seeded by the clock's jitter) | verified by twenty tests against answers made elsewhere, in the emulator with the default CPU and with `-cpu max`; not reviewed by anyone else |
| `memtest`, `identify`, `smart`, `diskhash`, `clone`, `wipe`, `erase`: the technician's stick | verified in QEMU (a clone's copy read back in the guest); ATA security erase is not modelled by the emulator and was never run; no real disk was wiped |
| `STARTUP.TXT`: a menu at boot (arrows, a number, a timeout), a kiosk loop, a watchdog by time | verified in QEMU: the menu and its default, the loop starting a program again, the watchdog ending an `elf` process at 5 s and its coming back |
| `vault`: an encrypted vault on the stick (a key from the passphrase by PBKDF2, ChaCha20-Poly1305; two files, so that a save cut short loses nothing) | verified in QEMU: made, saved, closed, reopened, a wrong passphrase refused, a file of three chunks extracted with its digest; a save cut short was not tried |
| JPEG images (`view`, `slideshow`): baseline JPEG, every sampling layout up to 4:1:1 | verified in QEMU on eight images made with ffmpeg (4:2:0, 4:2:2 and 4:4:0 — the form its encoder writes a 4:4:4 source in —, a size not a multiple of 8, 320×240, 16×12): the pixels' digest as a decoder written from the specification gives it, itself within 4 levels of ffmpeg's decode; a progressive file is refused and said so, and a file cut short shows to where its data ends. Restart intervals are read as the specification says, but no test image has one |
| WAV files played (`play`, `jukebox`): PCM of 8, 16 and 24 bits, one or two channels, any rate from 8 to 96 kHz, brought to the controller's 48 kHz stereo | verified in QEMU on five tones made with ffmpeg (8, 22.05, 44.1, 48 and 96 kHz; 8, 16 and 24 bits; mono and stereo): in a recording of what the codec plays, each has its pitch, its length, the same level on both channels and no silent gap; the jukebox plays a folder's five in turn; a key goes on and Esc ends. Nothing was listened to, and the emulator's stream runs at about half its rate in wall-clock time (the recording is whole all the same) |

**exFAT** (`exfat.fd`): the file system of cameras, phones and
drives too large for FAT32, as Microsoft's specification lays it out (as
Linux's `exfat_raw.h` has it): the boot region and its checksum, one FAT,
the cluster heap, the up-case table, entry sets (a file's, its stream's,
its name's). Files contiguous and in chains, long names, names outside
ASCII, folders nested. `ls`, `cd`, `pwd`, `cat` and a program's `open`
read it, and mounted `rw` it is written. To make a test volume: `python
scripts/mkexfat.py exfatdisk.img 24` (it prints every file's digest).

**NTFS** (`ntfs.fd`; files that are there are written over and made longer (ru
 in QEMU); making and deleting one is written and in no test): Windows' own file system, as Linux's
ntfs3 headers have the layouts: the boot sector, the MFT and its fix-ups,
attributes resident and not, mapping pairs (runs, with holes for sparse
files), `$ATTRIBUTE_LIST` when a file's attributes do not fit one record,
a folder's index (`$I30`) in the root when it is small and otherwise as a
B-tree of INDX blocks, compressed files in units of 16 clusters (LZNT1).
A name is found through the tree as a search goes while it is ASCII or
Latin-1, and by walking every name otherwise. A file Windows encrypted
(EFS) is refused with a reason; `ntfs` shows the volume's "dirty" flag.
`$UpCase` is not read: names are matched without regard to case as far as
Latin-1 and shown as Latin-1 (other letters as `?`), so names in other
scripts show wrong, though their files are read right. To make a test
volume: `python scripts/mkntfs.py ntfsdisk.img 24 --check` (the check
reads it back with a second reader and compares 358 digests).

**The three are one thing to the rest of the kernel** (`rofs.fd`): a
volume of one of them is mounted, or none; the shell's file commands and
`copy` ask `rofs`, which asks the right one.

**Copying out** (`filetool.fd`): `copy <from> <to>` copies a file of the
mounted volume — FAT32 or one of these three — to another
disk's FAT32 volume (`copy README.TXT 1:README.TXT`), in stages of 256 KB
between the two mounts (one volume is mounted at a time), under a short
name when the name it is given is not one; the copy is then read back and
compared byte for byte. `copy <folder> <disk>:<name>` copies a folder with
everything in it (its names are listed first: about 8000 at once), a
folder of the short name being made on the other disk for each; a folder
that is there already is used as it is. Files copied get 8.3 names: a
long name is not kept by `copy`.

## A stick that does a job

`STARTUP.TXT` in the root of the volume mounted at boot says what the
machine is to do instead of waiting at the shell — a stick that is a
sign, a photo frame, a kiosk. Its lines:

```
# a comment
title Front desk                 what the menu is called
timeout 10                       how long the menu waits for a key (0: for ever)
default 1                        what starts when nothing was chosen (0: the shell)
entry Signage | elf sign.elf     a line of the menu, and the shell's command it runs
entry Slides | run slides.bin
entry Memory test | memtest quick
entry Shell |                    an empty command: the shell itself
loop no                          yes: the command is run again whenever it ends
watchdog 0                       with loop: a program ended and started again after so many seconds
```

In the menu: the arrows and Enter, or the number; Esc is the shell at
once. With `loop yes`, the shell comes back when Esc is pressed in the
pause before the program starts again, or when the program has ended at
once five times running (one that is not there is not started for ever).
`startup` shows the menu again; `startup <n>` runs entry `n` at once.

`view <file>` puts a JPEG or PNG image on the screen (enlarged by a whole
number when it is smaller than the screen, made smaller otherwise) and
prints the digest of the pixels it made; `slideshow [folder] [seconds]`
shows the JPEG images of a folder in turn (a key goes on, Esc ends). A
photo frame is then `entry Photos | slideshow photos 10` in the
start-up file, with `loop yes`. Pictures, here and in the browser, are read
by a program in ring 3 started for each one (`pictures` says how it did): a
picture made to break its reader breaks that program and nothing else.

`play <file>` plays a WAV file and `jukebox [folder]` the WAV files of a
folder in turn (a key goes on to the next, Esc ends): a jukebox is `entry
Music | jukebox music`. The sound is brought to what the controller plays
(48 kHz, 16 bits, two channels) by hand: one channel on both sides, the
rate changed between two of the file's frames, 8-bit samples centred,
24-bit ones cut to 16. `volume` and `mute` say how loud; `mp3 <file>` plays an
MP3 file.
The watchdog ends a program by its time, not by its silence, and only
ones the shell waits for as processes (`elf ...`): a program started with
`run` runs in the shell's own address space, where what ends it is an Esc
in the keyboard's ring — which the kernel takes in whichever context
ticks first, not safely from a thread.

`vault` keeps files on the stick encrypted (a FAT32 volume mounted `rw`):
`vault create [rounds]` makes one (the passphrase is asked for twice and
not shown; the key is derived from it by PBKDF2-HMAC-SHA256 with a random
salt, 60000 rounds unless said — about 10 s per 20000 rounds in the
emulator), `vault add <file>`, `vault list`, `vault remove <name>`,
`vault save` (writes the next generation whole into the other of
`VAULTA.VLT` and `VAULTB.VLT`, so that a save cut short leaves the one
before as it was), `vault close` (the key blanked), `vault open`, `vault
extract <name> [as <file>]`, `vault wipe YES`. A file goes through in
chunks of 64 KB sealed one by one (ChaCha20-Poly1305), so it can be of
any size; 100 entries at most, names of 63 letters at most. The passphrase
is not echoed, and nothing of it is written anywhere.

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

**The loader's menu** waits four seconds, and asks only the keyboard on the
machine's own controller (a keyboard on USB is the firmware's to read, and is
not asked). A key of 1 to 6 leaves a part of the start out this time — the
other processors, USB 3, sound, the disks, the PS/2 mouse, or the larger
display mode (1920 by 1200 at most) —, 0 all of them, T makes the kernel say
each step on the screen, Enter starts at once; with no key everything starts,
and none of it is kept.

**A first boot on a machine that is not the emulator** is meant to end with
the stick brought back: at the shell, `sysreport REPORT.TXT` writes what the
machine has (every PCI device with its registers, the ACPI tables, the disks,
USB, sound, the touchpad, the network cards, the battery, the lid, the heat,
the sleep states), and `acpidump ACPI.BIN` the firmware's tables as they are.
Both were run in the emulator only. `docs/roadmap.md` says what comes next.

This is as far as it goes today: **it has not been tried on a real
machine.** Two things are known about the first such try:

- **Secure Boot.** A stick made without a signature starts only with Secure
  Boot switched off in the firmware's setup. One made with
  `EFISIGN="<key.pem> <cert.pem>" bash scripts/mkusb.sh` (the key made by
  `scripts/sign-efi.py keygen`; it stays out of the tree and of the stick)
  signs both the loader and `kernel.bin`, and embeds the certificate's digest
  in the loader so a signed loader starts only a kernel signed with the same
  key (`boot/efi/verify.c`). Where the firmware's lists of keys are open (no
  key of the platform is set: Setup Mode), the loader's menu puts that key in
  once (key E), and from then on the machine starts only what Fides OS signed.
  In the emulator the signed stick enrolls its key and boots with Secure Boot
  on, an unsigned stick is refused by the firmware, and a tampered kernel is
  refused by the loader. Whether the Lenovo's setup can open its lists of
  keys is not known: if it cannot, Secure Boot has to be switched off there.
- The reference machine is a Lenovo 83JG (AMD Ryzen 7 250). Its parts
  and how far the kernel goes with each:

| Part | Driver | State |
|------|--------|-------|
| NVMe SSD (Samsung) | `nvme.fd` | verified in QEMU's NVMe device |
| USB (`1022:15b9`… xHCI) | `xhci.fd` | verified in QEMU's `qemu-xhci` |
| HD audio (`1022:15e3`, Realtek codec) | `hda.fd` | controller verified in QEMU; the codec's way to the speaker is found generically, untested on Realtek |
| Ethernet (`10ec:8168`) | `rtl.fd` | written again on December 20, 2026 (the PHY through the right register, the RTL8125's own registers); untested |
| PS/2 keyboard | `keyboard.fd` | verified |
| Display through the firmware | `framebuffer.fd` | verified under OVMF |
| Touchpad (I2C-HID), Wi-Fi (`10ec:b852`) | none | the touchpad: found only; Wi-Fi: the 802.11 station, WPA2 and the firmware loader exist (`wlan.fd`, `wpa.fd`, `fwload.fd`, run over a simulated radio), the RTL8852BE's own driver (rtw89) does not |

## Drivers added on November 28 and 29

| Module | For | How |
|--------|-----|-----|
| `nvme.fd` | NVMe solid-state disks | one admin queue, one I/O queue pair; the disk's message-signalled interrupt ends each wait, the processor halting meanwhile; read and write through `block.fd` |
| `ahci.fd` | SATA disks | ports reset one by one, identify, DMA reads and writes, each ended by the port's interrupt; `ahci` says where it stopped |
| `xhci.fd` | USB 3 host controllers | ports reset, each device addressed and described (through hubs: each port's route is in the slot's context, and a hub's ports are asked for a device, reset and given a feature by class requests); a boot keyboard and a boot mouse armed on their interrupt endpoints, a mass-storage device with its bulk endpoints (SCSI over USB: capacity, read, write); polled whenever a key or a move is looked for. `keyboard.fd` and `mouse.fd` take USB input as if it were PS/2 |
| `block.fd` | the machine's disks | every disk the same from here up: a number of 512-byte blocks; partition tables (MBR, EFI) read; one volume mounted at a time, read-only unless `mount` says `rw` |
| `hda.fd` | HD audio | a ring of commands to the codec and one of answers, the codec walked from the speaker's pin back to a converter, one output stream; each command ended by the codec's interrupt; `sound hz ms`, `hda` |
| `rtl.fd` | Realtek RTL8111/8168, RTL8125 | polled send and receive rings, through the driver interface since December 20, 2026 (rewritten: the PHY by PHYAR or OCP, the RTL8125's 32-bit interrupt registers). **Untested** |
| `rtl8139.fd` | Realtek RTL8139C+ | the C+ mode of the card: polled transmit and receive rings, in memory the kernel gives the device through the driver interface (`kv.fd`); the stack reaches the card through that interface only. The same file is built into the kernel and as a driver file (`drivers/rtl8139`, `scripts/mkdrv.py`). The emulator has the chip, so the whole IPv4 stack was exercised over it both ways; `rtl8139` says what the driver found |
| `devtab.fd` | the device table | what each driver serves (PCI ids, or a class) and, after the bus is scanned, which device it took; `devices` lists them and names the ones without a driver (`docs/drivers.md`) |
| `kv.fd` | the driver interface | the calls a driver makes on the kernel (its device, its registers, memory below 4 GB, text, time) and the calls a network card's driver gives back; a driver file has the same interface through a table of addresses (`drivers/kv.fd`) |
| `devload.fd` | driver files | a driver built on its own and signed as a kernel update is: read to its place, checked in five steps (the signature against the kernel's key among them), its entry called once; `devload`, or a line of STARTUP.TXT |
| `ipv6.fd` | IPv6 | the link-local address (watched for a duplicate), the global address from a router's advertisement, a neighbor cache with solicitations and advertisements, ICMPv6 echo (`ping6`), UDP (`udp6`, `udpecho6`) and a TCP client of one connection (`tcp6`); the packets are the packet program's (`services/packets/six.fd`), the commands and their waits are here |
| `wait.fd` | waiting for a device | a deadline in milliseconds and a pause between two reads of a register, never a count of reads; `wait_ms` |
| `ata.fd` | the ATA disk, by interrupt | the disk's own interrupt (IRQ14, routed by `intr.fd`) ends each wait: the processor halts while the disk works; every wait is bounded in time |
| `boot.fd` | the loader's note | `boot_keeps`, `boot_rsdp`, the `boot` command |
| `tlsclient.fd` | TLS 1.3 and TLS 1.2 | X25519 or secp256r1 with ChaCha20-Poly1305 or AES-128-GCM (AES-256-GCM in TLS 1.3), HKDF over SHA-256 or SHA-384, the extended master secret in TLS 1.2, the server's certificates checked to a root in `ROOTS.PEM` on the boot volume and its name against them, the server's signature in the handshake checked: `fetch https://host[:port]/path [file]`, `fetchv` (the same, printing what the handshake derived), `tls test` (66 vectors of `tlsvec.fd`). The protocol is in `services/secure/tlsproto.fd`, a program in ring 3 for each connection; this file is the kernel's side: the stream, the requests over it, names over it |
| `answers.fd` | what web servers answer | the kernel's side of the program that reads it (`services/answers/`: the head, the cookies, the chunks, the gzip), one for each answer; the browser, `fetch`, encrypted names, the clock's Date, printers, trackers, `mchat` and web sockets have theirs read so. It holds no memory grant; `answers` says how the program did |
| `packets.fd`, `cell.fd` | the network's packets | the kernel's side of the program that reads and builds them (`services/packets/`): the way into it and back, the frame handed over, the look at each frame that goes, the memory of connections, a new beginning when a call was ended |
| `bignum.fd`, `curve.fd`, `aesgcm.fd`, `rsa.fd`, `x509.fd`; `ecdsa.fd` and `chain.fd` in `services/secure/` | the parts of the TLS client, built into its program (the kernel keeps the first five for updates, encrypted disks, Wi-Fi, WireGuard and `ssh2`) | 16-bit limbs with Montgomery's product and powers (RSA keys to 4096 bits); X25519 (RFC 7748); secp256r1: ECDSA's signature checked and the point multiplied for the key exchange (not constant-time); AES-128, AES-256 and GCM (GHASH a nibble at a time); RSA signatures checked, PKCS #1 v1.5 and PSS with SHA-256; ECDSA on P-256 with SHA-256; DER, the fields of a certificate, its names, its time, and the roots read from PEM |
| `netproto.fd` | DHCP, DNS, servers | the whole DHCP exchange (address, mask, gateway, name server, lease), a name to an address by DNS (`resolve`), a datagram answered (`udpecho`) and a page served over TCP (`serve`); on a stack that now keeps what comes in over UDP, listens (`net.fd`) and is asked for frames while the shell waits |
| `intr.fd` | the I/O APIC | routes the timer, keyboard and mouse through it when ACPI gives one; the 8259 stays as the way in otherwise |
| `ext4.fd` | ext4 volumes, read-only | the superblock, the group descriptors, inodes, a file's blocks through extents or the old pointers, folders as lists of checked entries; `ls`, `cd`, `pwd`, `cat` on it and a program's `open`; `ext4` says what is mounted or why it was refused |
| `rng.fd` | random numbers | xorshift128+ seeded from the clock counter and the uptime; places a program's stack, heap and mapped pages; `random`, and system call 12 |
| `tick.fd`, `pcie.fd` | the platform of 2015 on (December 20, 2026) | the 1 ms tick from the local APIC's timer, measured by the PM timer, the HPET, CPUID 0x15 or the RTC, when the PIT is gated off; MCFG's configuration space and the extended capabilities; x2APIC in `apic.fd` |
| `e1000e.fd`, `igc.fd` | Intel Ethernet | 82571–82583 and I217–I219; 82575–I211 (igb) and I225/I226 (igc); through the driver interface, MSI by `intr.fd` |
| `usbnet.fd` | USB networking | CDC-ECM, CDC-NCM and RNDIS over `xhci.fd`'s bulk endpoints |
| `wpa.fd`, `wlan.fd` | Wi-Fi | WPA2's cryptography; the 802.11 station (scan, join, the 4-way handshake, CCMP, data frames) over a radio that is, so far, only the simulated `wlansim` |
| `fwload.fd` | device firmware | files of `FIRMWARE`, given only when their SHA-256 is in a list signed with the kernel's key (`scripts/mkfw.py`); `kv_fw_load` for a driver file |
| `quirks.fd`, `bus.fd`, `panicscr.fd` | what a new machine needs | SMBIOS read and quirks by model or PCI id; every device on PCI, USB and ACPI with its driver, and the hardware-compatibility lines of what has none (`buses`, `hcl`); a fault drawn into the framebuffer |
| `virtio.fd` | a virtual machine's devices (December 20, 2026) | virtio 1.0 over PCI: net (a card of the driver interface), blk (`vd0`), input (keyboard, mouse, tablet), rng; polled; `virtio` |
| `pixels.asm`, `pixels.fd`, `pixels_code.fd` | what draws (December 25, 2026) | fills, copies, compares and blends sixteen bytes at a time, shared between processors; assembled by `scripts/build-pixels.sh`; `fb test`, `fb bench` |
| `screens.fd`, `virtiogpu.fd` | several screens (December 25, 2026) | the desktop over screens side by side; the virtio-gpu card of a virtual machine, up to four screens or as the only display; `screens` |
| `usbhid.fd`, `hidq.fd` | any USB HID device | the report descriptor read into fields; keys, moves, absolute places, consumer keys, a gamepad's axes; `hid`, `hid test` |
| `xhci.fd` (UAS) | USB 3 disks | USB Attached SCSI: four pipes, streams on SuperSpeed, none at high speed; bulk-only if it will not come up |
| `sdhci.fd` | SD card readers | the SD host controller interface (class 08/05): a card brought up, four lines at 25 MHz, PIO; `sd0`; `sdhci` |
| `ehci.fd` | USB 2.0 controllers | taken from the firmware, ports reset, a high-speed stick as `ehci0` (bulk-only SCSI); no hubs, no periodic schedule; `ehci` |
| `uaudio.fd`, `sndout.fd` | USB audio | UAC1 and UAC2, 16-bit stereo at 48 kHz on the isochronous endpoint; `play` goes to it where there is no HD Audio; `uaudio` |
| `smbus.fd` | the chipset's SMBus | Intel i801/PCH, PIIX4, AMD FCH; addresses scanned, bytes read, the SPD of DDR3/4/5 decoded; written only on a virtual machine; `smbus`, `spd` |
| `userial.fd` | serial adapters on USB | FTDI, CDC-ACM, CP210x, CH340; 8N1, a speed set, a 4 KB ring; `userial` |

Each reports where it stopped if it does (`nvme`, `usb`, `hda`, `rtl`,
`rtl8139`), which is the first thing to read on real hardware.

## Memory

Two rules keep a program's pages and the kernel's own memory apart
(`vm.fd`, `user.fd`):

- The kernel reaches all of its memory at the address where it is, and a
  program's pages are mapped in the same tables, at the program's
  addresses. So no frame the kernel may hand out lies where a program can
  have a page. A program's pages are below 64 MB (its program) and between
  64 MB and 2 GB (its heap, its `mmap` pages, its stack); the page pool is
  the 32 MB the kernel always had, the RAM from 2 GB to 4 GB, and the RAM
  above 4 GB (which the kernel maps itself as the pool is first set up,
  up to 64 GB of it).
- The RAM that is the kernel's to use is known from whoever started the
  kernel (`boot.fd`): the firmware's memory map through the USB stick's
  loader, else the Multiboot information. With nothing known, the pool is
  the 32 MB. (What lies between 128 MB and 2 GB is not used for pages yet: a
  machine of 2 GB has the 32 MB only.) On a machine of 2.6 GB in the emulator it is 584 MB; on one
  of 5 GB, 3.1 GB, of which 2 GB lie above 4 GB (`bigheap5g`: a heap of
  1.7 GB, the whole window a program has).
- The kernel keeps 8 MB of the pool for itself (`VM_RESERVE_PAGES`). What
  a program asks for goes through `vm_alloc_page_user` and
  `vm_alloc_2m_user`, which give nothing once only the reserve would be
  left; the kernel's own allocations go on. The pool's bits and the count
  of pages given out are changed with interrupts off (since December 11,
  2026), so that the timer's switch of context cannot write one context's
  change over the other's; `jobs` prints both counts and a line when they
  differ. And the kernel does not
  start on a machine whose firmware keeps memory inside its own regions:
  the USB stick's loader refuses first and lists what is kept (its menu's
  `F` starts all the same, for a machine that is to be looked at), and
  the kernel asks the same of its own note of the map and stops the
  machine. One table of the regions serves both (`scripts/kernel-map.py`).

A program beside the shell has a heap as long as the memory allows, not
16 MB: `brk` maps what the break needs, in pages of 4 KB for the first
16 MB and in pages of 2 MB beyond, up to the `mmap` area. `spawn 16`
(`user/bigheap.asm`) grows one until the memory is gone, a page at a time,
and a copy of the program (fork) checks its copy of it: 578 MB on the
2.6 GB machine, all of it given back when the program ends. The page
tables of every address space are pages of the pool too, given back with
the process: nothing of the kernel sits at a fixed address where a
firmware might keep its own memory (a UEFI firmware kept its ACPI storage
where a fixed pool of page tables used to be, and every table taken from
the general pool instead was never given back).

The shell's commands run on a stack of 1 MB taken from the page pool, and
every thread on one of 128 KB, each with 16 KB below it that nothing maps
(`kstack.fd`), and what a program's calls into the kernel run on (64 KB
beside the shell, 55 KB in the foreground) has the same: a call chain
that goes past its stack is a page fault in that guard, said as an
overflow with where the code was called from, and it ends the command
or the thread as any fault does. `fault stack` shows it. The stacks are given back when they are not used, and wiped at
power-off with the rest of what the kernel used.

## Memory map

Every address the kernel keeps state at is named once, in
[kernel/layout.fd](kernel/layout.fd), with its size. The modules define
their constants from those names. `docs/architecture.md` explains the
layout. The kernel's image may be 12 MB (it is loaded at `0x1000000` and
the screen's back buffer lies at `0x1C00000`): a larger one is refused as
it is built (`scripts/kernel-size.sh`) and by the USB stick's loader.

## Hardware capabilities

Each `use` line in `kernel/shell.fd` names the hardware its module may
touch itself, as capability names the compiler checks: `Port` for I/O
ports, `PhysMem` for physical memory, `Irq` for interrupts on and off,
`Paging` for address spaces.

```fid
use serial with { Port };
use vm with { PhysMem, Paging, Irq };
```

This needs a compiler with [compiler-patch/](compiler-patch/README.md)
applied; one without it accepts the names and checks nothing.
`make check-caps` tells which kind of compiler is on the PATH.

On December 26, 2026, 184 of 230 modules hold a grant: 183 for physical
memory, 22 for ports, 8 for interrupts, 5 for address spaces; three hold one
they never call (`python3 scripts/capability-audit.py` says of each). Almost
every module needs `PhysMem` because the kernel's interfaces hand out raw
addresses; `docs/threat-model.md` has the numbers and `docs/editions.md` says
what that means for the design in `docs/fractal-vision.md`.

**The number to watch: 183.** That many modules read or write memory by
a raw address (150 on December 18, before the drivers and readers of the week
after; each is named in `scripts/physmem-grants.txt`). It falls when a module is given an
interface by the module that owns the memory: `dma` asks `pci.fd` for the
table of PCI devices and `wait` asks `isr.fd` for the uptime, the first two.
The compiler keeps the number true: a raw access in a module that holds no
grant stops the build ("Capability error: 'p_mem_read32()' requires 'PhysMem'
capability"). It is a rule kept when the kernel is built, not a wall while it
runs: in ring 0 every module still shares one address space. The rule for new
code: a module takes `PhysMem` only for what it must touch itself. The four
tests that would make "fractal" a fact are in `docs/fractal-vision.md`.

## Repository layout

```
kernel/           the kernel: shell.fd is the entry point, layout.fd the memory map
kernel/minimal.fd a second, 52-line kernel
boot/efi/         the USB stick's boot loader (C)
user/             the ring-3 programs (assembly)
extras/           sources outside the build (see extras/README.md)
compiler-patch/  a compiler change the kernel's `use` lines rely on
docs/             architecture, user guide, roadmap, editions, feature roadmap, long roadmap, command reference, fractal kernel vision
initrd/           mkinitrd.c: a RAM-disk packer (its binary is not kept)
iso/              the grub.cfg template
scripts/          build, boot test and QEMU scripts; mkusb, mkdisk, mkext4, mkexfat, mkntfs, netlab
scripts/qemu-regress.sh   the regression: ninety-four cases, one boot each (the power cut is two)
scripts/update-test.py    a kernel's update, start after start, the power cut at each write
scripts/release.py        a new version, signed and cut into parts for a web server
services/         the programs of ring 3 that read pictures, connections, answers, packets and pages
engine/           our own page reader; fidesweb.c, the host of WebKit; its README
scripts/tests/    the network test servers, clients of the kernel's own, jpeg/ (eight JPEG test images, a progressive one and one cut short) and wav/ (five WAV test tones); fatcut.py, what a power cut in the middle of a
write left on a volume
scripts/tests/wav_check.py  what a recording of the codec's output holds (the oracle of `play`)
scripts/jpegref.py  a JPEG decoder written from the specification: the oracle of `view`
Makefile
```

## Not in this kernel

Guard pages under the stacks of the other processors; a keyboard for programs beside
the shell; a socket API for programs (they get the kernel's mail and SMS
clients through the gate, not the stack; programs built for Linux have
sockets); S4 and the
modern idle sleep (S3 is entered and woken from in QEMU; the battery,
the lid and the temperature are read by name from the tables, not
watched: nothing sleeps on a lid closing or wakes on one opening); the Realtek RTL8168 Ethernet
chip (`rtl.fd`, written for it, untested: the emulator has no model of
it; the 8139C+ is driven by `rtl8139.fd`); a TCP server over IPv6; the
laptop's touchpad (`i2chid.fd` finds it, no pointer moves) and any Wi-Fi
chip (the station and WPA2 of `wlan.fd` run over a simulated radio only:
no chip's driver is written, so nothing is sent over the air); a folder made on an NTFS volume; a folder
indexed by hash on ext4 (it is read, not changed); TLS beyond one page at a time over HTTP/1.1 (TLS 1.3 and 1.2; no session is taken up again, no client certificate is sent, and records are read one at a time); progressive and arithmetic-coded JPEG; any
sound format but WAV and MP3; in WebKit's pages, sound, video, downloads and printing. The random source is sound only with a
processor's RDRAND: without one it is seeded by the clock's jitter, unique
but not secret against someone who can replay a boot. Nothing has been
tried on hardware other than QEMU.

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
