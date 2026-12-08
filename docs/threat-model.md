# Fides OS — Threat model

> State on December 1, 2026, in the evening. The levels (run in QEMU, built,
> hardware) are those of `docs/roadmap.md`. Nothing in this document has been
> reviewed by anyone outside the project.

## What is protected

- **What the user has on their disks**: files on FAT32, exFAT, ext4 and NTFS
  volumes.
- **What the user types and keeps in a session**: passphrases, keys, the
  clipboard, the memory files.
- **The machine's identity on a network**: the card's address, the name server
  asked, what is connected to.
- **The fact of what was done**: traces left in memory and on disks.
- **The kernel itself**: its code and its data.

## Who it is protected from

| | Adversary | What they can do |
|---|-----------|------------------|
| A | A program running on the system | Anything a ring-3 program can: call the gate, hand the kernel addresses |
| B | Another machine on the network | Send packets; answer; watch what leaves |
| C | Someone who gets the machine afterwards | Read disks; chill memory; read what is on the screen |
| D | A fault in a kernel module, or a module replaced | Run in the kernel, with what the kernel may do |
| E | Someone who can change what is loaded before boot | Change the stick, the loader, the firmware |

Not in this model: physical attacks while the machine is in use, side
channels (time, power), compromised firmware.

## By adversary: what stands, what does not

### A. A program

**Run in QEMU** (the README's table has the cases): each program in an
address space of its own; code never writable, data never executable; SMEP
and SMAP where the processor has them; every address a program hands the
kernel checked page by page; what each program was granted asked at the
system-call gate; the gate under 150,000 hostile calls; a fault on a program's
behalf ends the program, not the kernel.

**Not there:** no file permissions by user beyond the stick's login; a
program's network and file access is checked by the gate, not confined after.

### B. The network

**Built on December 1; run in QEMU on December 6, and against a capture of the emulator's wire on December 7:**

- The **firewall** (`firewall on`, `netfilter.fd`): asked of every packet
  where it leaves, at three places (the frame, IPv4, IPv6; every send path
  was checked to go through them). A connection this machine opens only to a
  port on a list; UDP only to a port on a list, or in answer to a datagram
  that came in; ICMP and ICMPv6 out; on the wire only ARP, IPv4 and IPv6.
- The **kill-switch** (`killswitch on`): the card's transmitter and receiver
  are stopped and every send is refused.
- The card's **address changed in the card** (`macspoof`, or `privacy yes` in
  STARTUP.TXT), and the E1000 no longer takes every unicast frame.

**Not there, and known:**

- Inbound packets are not filtered: the stack answers what it knows (ARP,
  ICMP echo, a TCP connection) and refuses the rest.
- A TCP packet that is not a new connection leaves whatever its port.
- The **network stack runs in kernel space and was never fuzzed**: its
  parsers for ARP, IP, TCP, UDP and ICMP take what the card brings. This is
  the kernel's most exposed surface, and the one that was hardened least.
- DNS goes in the clear to the name server DHCP named, except with `proxy <gateway> <port> only`: then `fetch` and
  `browse` give the proxy the site's name (nothing here looks it up), and the firewall refuses every other
  question. `only` lets TCP to the proxy's port alone leave, asks for no other address on the wire (ARP), and lets
  the broadcast question for an address of one's own (DHCP) through; a line of STARTUP.TXT sets it at boot. This
  was shown by the capture of the emulator's wire on December 7, 2026: with `only`, 57 packets left the card after the first connection and every one was TCP to the proxy's port (pages fetched by address and by a name the proxy looked up itself), while `resolve`, `ping`, `ntp` and IPv6 were refused; with the kill-switch on, nothing left; without `only` the same commands put a DNS question, pings, NTP datagrams and IPv6 on the wire. At start-up two frames of IPv6 (asking whether the
  link-local address is taken) leave, on the local wire. Only the commands tried were tried: no mail, torrent,
  WireGuard or SSH client was, and the proxy was a SOCKS5 server of the test, not a Tor gateway.
- No Tor, no VPN, no DNS over TLS.
- The **browser's readers run in kernel space and were never fuzzed**: the page
  (`webdoc.fd`), its style sheets since December 7, the HTTP answer and the TLS
  1.3 handshake take what a site sends. Every table of them is bounded and a page
  is cut where they are full; that is a limit, not a proof.
- **The time comes from unsigned sources** (`ntp`, the Date line of a site; `timesync.fd`, December 7): whoever
  answers is believed. It can make a certificate that was valid on another day pass; it cannot make one. A clock
  that says nothing now fails a certificate's dates (until December 7 it let every one through).
- The firewall is a rule on what the kernel's protocols send, not a sandbox:
  kernel code that calls the card itself is stopped only by the kill-switch.

### C. Someone who gets the machine afterwards

**Run in QEMU:** disks are read-only unless mounted otherwise.

**Run in QEMU (December 8, 2026):** `toram` copies the stick whole into memory and mounts the copy in its place: nothing is written to the stick, and it can be taken out while the copy is still read (the copy is block for block the stick's).

**Run in QEMU (December 6, 2026):** a **RAM wipe at every power-off and reset**
and at `panic` (`ramwipe.fd`): the card stopped; the memory files deleted;
every free page of the pool taken (and so zeroed); the clipboard; 63 named
buffers (7.3 MB) that hold what was read, what was typed, the vault, the keys,
the screen.

**Not there, and known:**

- The wipe does not reach pages still in use, the two heaps, kernel threads'
  stacks, the other processors' stacks, or memory the firmware used.
- Zeroed is not gone: memory keeps a remnant after the power goes.
- No disk encryption: the vault is one file; a disk left with the machine can
  be read.
- What the user wrote to a disk is there.
- No LUKS, no BitLocker, no encrypted system disk: the vault and `encrypt` are formats of Fides OS's own, and the processor's random instruction is not used.

### D. A fault in a kernel module, or a module replaced

**What stands:** the hardware grant checked by the compiler
(`compiler-patch/`): a module cannot use a port, physical memory, paging or
interrupt instructions it was not granted at the entry module's `use` line.

**What does not stand:** anything between modules. They share one address
space and call each other directly. Measured on December 1
(`python3 scripts/capability-audit.py`):

| | |
|---|---|
| Modules holding a hardware grant | 124 of the kernel's modules |
| of which may touch physical memory | 123 |
| may use I/O ports | 17 |
| may control interrupts | 4 |
| may change address spaces | 2 |
| Direct memory accesses in the kernel | 7,169 |
| in the 47 command modules alone | 1,206: 461 of the typed line, 49 of the file reference, 87 of the shared scratch area, 609 others |
| Modules granted what they never call | 0 (62 such grants were taken back on December 1) |

Almost every module needs `PhysMem` because the kernel's own interfaces hand
out raw addresses: the typed line at `INPUT_BUF_ADDR`, the file's reference at
`LM_FS_REF`, 32 KB of shared scratch at `LM_GAME_SCRATCH`. A module allowed to
read the typed line may rewrite the kernel. The entry module may use whatever
it grants. On December 1 every module held only what it calls; that is as far
as this mechanism goes without a change of the interfaces.

**The readers under changed bytes** (`fuzzread`): run in QEMU on December 7 and 8, 2026, each to its end or its time: frames 60,000 rounds, TCP segments 60,000, certificates 58,816, a program's segments 11,520 and 51,072, pages, style sheets and deflated streams 20,000 each, PNG images 5,000, JPEG images 968. Three faults were found and repaired (the PNG chunk count never reset; an ELF header whose addition overflowed and stopped the machine; a JPEG block asking for more bits than a JPEG has, which did the same). The class is worth saying: an overflow in a reader stops the whole machine, since nothing isolates it. Not yet under changed bytes: the TLS handshake, HTTP headers, the sound decoders.

**Devices and memory above 4 GB** (found December 8, 2026, with `toram`): the USB storage driver gave the device 32-bit addresses, so a page of the pool above 4 GB was written at its low half, in the kernel's own tables. It is repaired, and so are the ring bases AHCI, the sound controller and the RTL8168 were given with their upper half as 0; those repairs have not been exercised above 4 GB.

**What would change it** (`docs/fractal-vision.md`): interfaces that hand a
module what it asked for instead of its address, so that `PhysMem` can be
taken back module by module; drivers in a domain of their own reached by
messages; then a fault in one ends that one.

### E. Before boot

An unsigned stick (the default of `scripts/mkusb.sh`) requires Secure Boot
switched off and checks nothing before starting.

A signed stick (`EFISIGN="<key.pem> <cert.pem>" bash scripts/mkusb.sh`) signs
both `BOOTX64.EFI` and `kernel.bin` with Fides OS's own key
(`scripts/sign-efi.py`), and embeds the certificate's SHA-256 into the loader
under its own signature (`boot/efi/verify.c`). Where the firmware knows that
key (in Setup Mode the loader's menu puts `db`, `KEK` and `PK` in once with
key `E`), the firmware verifies the loader and refuses an unsigned one, and
the signed loader verifies `kernel.bin` and refuses a changed or unsigned
kernel. Both were verified in QEMU under OVMF only; never on real hardware.
`STARTUP.TXT` (if present on the stick) is still not signed or measured.

A kernel signed with the running kernel's key can be written over `kernel.bin` from the system itself (`update check`, `update apply`; run in QEMU on December 8, 2026): the kernel keeps the digest of its key under its own signature, and checks the new file as the loader checks a kernel. Not there: a version number, a rollback from the loader, a measurement by a TPM.

Under a firmware with SMM (OVMF's Secure Boot firmware in the emulator, and every PC that has Secure Boot) the memory map reserves 0x30000-0x50000: until December 8, 2026 the FAT32 file system's tables stood there and the system's own stick was not mounted. They are pages of the page pool now. Other fixed places of the kernel (0x810000-0x1a10000 under that firmware) still lie in memory its map says the firmware keeps: the emulator left them alone, and real hardware may not.

## The compiler and the build

The kernel is compiled by a compiler that calls itself unstable. Since
December 7, 2026 `scripts/repro-build.sh` shows that one revision builds the
same kernel, loader and stick image twice on one machine, unsigned and signed
(`docs/reproducible-builds.md`); it has not been compared between two machines,
the compiler itself is not built the same way, and no release is signed or
frozen. What runs on a machine still cannot be tied to what was reviewed.

## Weaknesses, in the order of what they expose

1. The network stack and the browser's readers in kernel space: under changed bytes since December 7, 2026, three faults found and repaired; the TLS handshake, HTTP headers and the sound decoders not yet (B, D).
2. Every module may write any memory (D).
3. Boot is unsigned and unmeasured (E).
4. The RAM wipe is partial, and disks are not encrypted (C).
5. Names that still promise more than the code: the desktop's lock is the
   desktop's (a restart is not stopped); `contacts` is plain text; `pass` is not authenticated and
   prints every password; `usbnet` is a stub; `wifi` finds its device and no
   more. Each is in `docs/command-reference.md`.
6. No review from outside; reproducible builds shown on one machine only, and
   the compiler that builds the kernel has changes that are not committed.

## Routing through Tor: what it would take

Not built. Three ways, from the least to the most work:

1. **A Tor gateway on the network** (a second device running Tor, as Whonix
   does): the system only has to be leak-proof, which is the firewall and the
   kill-switch of December 1 (shown so for the commands tried, by the capture of December 7: with `only`,
   nothing but TCP to the gateway's port leaves the card). No new cryptography in the kernel. Needs the
   second device, and tests against the real Tor network.
2. **A SOCKS port on a Tor daemon elsewhere**: the kernel's clients would send
   names to the proxy instead of resolving them here. The stream layer
   (`tcpstream.fd`) takes addresses, not names: that has to change first, and
   the TLS client with it.
3. **A Tor client in the kernel**: the onion protocol needs cryptography the
   kernel lacks (SHA-1, SHA-512, Ed25519 signatures, AES-CTR), a directory
   consensus parser, circuits and streams, and then testing against the real
   network. Months of work by an earlier estimate, each part wanting its own
   review.

Decisions that are the project's to take: which way; and whether a test
machine may contact the real Tor network.

## Outside review

Not something the project can do for itself. A reviewer is asked for only
once there is something to review against: this document, `SECURITY.md`, the
command reference, a frozen release and reproducible builds. Today the first
three exist; the last two do not.
