# Fides OS — Editions, 1.0, and direction

> Decisions of December 1, 2026, and what the code has of them. The levels
> (run in QEMU, built, hardware) are those of `docs/roadmap.md`.

## What the system is for

One code base, two editions, two ways of running.

| | For | What comes first |
|---|---|---|
| **Community** edition | Developers, people who work with AI models, industry | Secure, and anonymous. The base. |
| **Premium** edition | A general public | Built on Community: simpler to use, with games. |

- Security and anonymity belong to the base, so both editions have them.
  Whether Premium may give up some of them for ease of use is undecided, and
  is not a concern for now.
- Nothing of Premium is written. The games were moved to
  `docs/long-roadmap.md`.

| Way of running | Like | What is left when the machine stops |
|---|---|---|
| **Installed** on a disk | Windows | Everything: the system and the user's files |
| **Live** from a USB stick, on any PC | Tails | Nothing: all in memory, the disks untouched unless the user says otherwise. Run in QEMU on December 8, 2026: `toram` (and `toram crypt`, which wraps the RAM disk in an ephemeral AES-256-XTS-PLAIN64 key) copies the stick into memory at boot (via `STARTUP.TXT`) or at a command, and leaves the stick removable; what is written afterwards is in RAM and gone with power-off. Not yet: sticks larger than available RAM, or an automated persistent encrypted volume wizard. |

The names of the two editions and of the Live way of running are not chosen.

## The 1.0 test

"Good enough that someone who uses Linux switches to it." For 1.0 that is all
of this, on the Lenovo 83JG and not only in the emulator:

| Needed | Today |
|---|---|
| Boots from USB, and installs | USB boot runs in QEMU under OVMF: unsigned with Secure Boot off, or signed (`EFISIGN`, loader + `kernel.bin` verified, key enrollment from the loader's menu `E` in Setup Mode). Never tried on a real PC (a PC whose setup cannot clear its Secure Boot keys needs Secure Boot switched off). The installer is the shell's `install` command (December 18, 2026): with the system running from the stick, `install <disk> YES` erases the disk named, puts a GPT on it with an EFI system partition of 64 MB and a data partition, makes both FAT32, copies the loader and the kernel over and reads every copy back. Run in QEMU under OVMF in two boots (the install onto a blank disk, then the machine started from that disk alone, a file written on the data volume); not tried on a real disk. |
| The laptop's hardware works | Keyboard, NVMe, USB and the sound controller run in QEMU, and S3 sleep; the display is the firmware's own mode (1920 by 1200 tried on December 7, 2026). The touchpad's driver (`i2chid.fd`) has never run (no emulator has a touchpad), Wi-Fi is a probe, the Realtek Ethernet is written and untested, and there is no driver for the graphics chip. None of it on the laptop. |
| Reaches the network safely | E1000, DHCP, DNS, TCP, IPv6 and TLS 1.3 run in QEMU (a page over `https` on December 7, 2026); the RTL8168 is not verified. The firewall and the kill-switch are real since December 1 and ran in QEMU on December 6. The clock is set from a time server or the site's Date line before a connection over TLS when it cannot be right, and a clock that says nothing fails a certificate's dates (December 7, 2026; run in QEMU). |
| Reads and writes the files people have | FAT32, exFAT and ext4 are written and read back, in QEMU, by tools written from their specifications; on NTFS files that are there are written, and making one is in no test. No volume that a camera, a phone or Windows wrote has been tried. |
| Can be worked in | A shell with 102 commands that run, completion, history, variables and pipes; programs in ring 3. A basic editor (built). A browser with text, links, images and forms, and a part of style sheets (run in QEMU on December 6 and 7, 2026); since December 26, WebKit for today's sites, in QEMU, from a file that is not part of the system. No package format in use, no compiler on the machine. |
| Is private by default, and says what it does | Disks read-only unless mounted otherwise (run). The firewall, the kill-switch, the address set in the card and the RAM wipe at power-off ran in QEMU on December 6. Tor is not in the kernel: `proxy` carries connections through a SOCKS5 proxy (ran in QEMU on December 6 with one of the test); the gateway itself is not set up. With `only` (also a line of STARTUP.TXT) nothing but TCP to the gateway's port leaves the card: shown by a capture of the emulator's wire on December 7, 2026. |
| Can be believed | A threat model and a `SECURITY.md` are written (December 1, evening) and reviewed by nobody. A signed stick is verified in QEMU (loader and kernel; December 7). Nothing else: no reproducible builds, no signed release, no fuzzing but of the system-call gate, no outside review. |

Not close on the first row and the last two; part of the way on the rest.

## Security and privacy: what is real

Three lists, by level.

**Run in QEMU** (the README's table has the cases): programs in ring 3, each
in an address space of its own; SMEP and SMAP; every address a program hands
the kernel checked page by page; the stack and heap placed anew on every run;
a fault ends the program, not the kernel; the system-call gate under 150,000
hostile calls; disks read-only unless mounted otherwise.

**Built, not run** (December 1; `docs/command-reference.md` has each one):
the firewall asked of every packet where it leaves and the kill-switch that
stops the card; the address changed in the card; the wipe of what the kernel
used at every power-off and reset; writing on exFAT and on ext4, `format`, the
long names of FAT32, `encrypt`/`decrypt` (ChaCha20-Poly1305, the key by
PBKDF2), `splitkey`/`joinkey` (arithmetic checked in Python), `stripmeta`,
`shred`.

**A name without the thing (remaining stubs on December 8, 2026).** Read these before relying on them:
- `wifi` finds its PCIe device; the 802.11 station runs over a simulated radio only (`usbnet` is real since December 20); `record` was rewritten on December 8 and records.
- BitLocker (`-FVE-FS-`) is detected by `luks dump` / `parted` only (no BitLocker decryption); LUKS2 JSON headers are not implemented (LUKS1 `aes-xts-plain64` is verified).
- (Fixed and verified in QEMU on December 6–8, 2026: desktop lock uses a real salted passphrase digest, `contacts` uses ChaCha20-Poly1305 AEAD `FDB2`, `pass` uses ChaCha20-Poly1305 AEAD `FPW2` with hidden prompts and `pass list` no longer prints passwords, `sniff` captures real Ethernet frames, and `ssh2`/`sftp` speak SSH-2.0.)

## Transparency

- **Small, and said plainly.** 232 kernel source files, about 151,000 lines of
  Fid (December 26, 2026). The batch of December 1 is 52 modules, about 10,700 lines, with 183
  command words, each described with its limits in `docs/command-reference.md`.
- **Not there.** Builds shown to be the same on two machines (on one they are:
  `docs/reproducible-builds.md`); an address to report a fault to (`SECURITY.md`
  says there is none); releases signed and measurable; a review from outside.
- A claim the project cannot make yet: "more secure than Linux". What can be
  said today is narrower and true: a kernel small enough to read, programs
  isolated from it and exercised against hostile calls in the emulator, and a
  capability model that is beginning to be real (next section). What the Fid
  language itself guarantees is stated on its own site, not here.

## The fractal model, and how far the code is

The design is `docs/fractal-vision.md`: the same structure at every scale,
no authority a module or process was not given, messages at every level, no
global state.

**What exists in the code:** hardware capabilities granted to a module by the
entry module's `use` lines and checked by the compiler
(`use serial with { Port };` in `shell.fd`). A module cannot use a port
instruction, physical memory, paging or an interrupt instruction it was not
granted. In `shell.fd` on December 26, 2026 184 modules hold a grant: 183
may touch physical memory, 22 may use ports, 5 may change paging, 8 may
control interrupts; 3 hold one they never call (`net`: `Irq`; `perm`: `IO`
and `FS`; `sndout`: `PhysMem`) (`scripts/capability-audit.py` says of each). Since
December 23, 2026 they are named in `scripts/physmem-grants.txt` and no
kernel is built while a module holds the grant that is not named there: the
number may only go down. On December 1, 62 grants that
were never called were taken back; on December 18, `dma` and `wait` gave the
memory grant back, asking `pci.fd` and `isr.fd` for what they read at
addresses before.

What runs outside the kernel's address space, since December 23, 2026: a
**service** (`kernel/service.fd`), a program built by the compiler in ring 3
that the kernel keeps running — each way it can die ends it alone. Since
December 24 to 26 the readers of pictures, secure connections, web answers,
packets and pages are such programs, and WebKit runs as a Linux program.

**Where it falls short:**
1. **Memory is open to almost everything.** 183 modules of 184 may read and
   write any physical address, because the kernel's own interfaces hand out
   raw addresses: the typed line at `INPUT_BUF_ADDR`, a file's reference at
   `LM_FS_REF`, and 32 KB at `LM_GAME_SCRATCH` that every tool uses as its
   scratch. The memory map in `layout.fd` is one global table. Of the five
   principles, "no global state" is the furthest from the code.
   `docs/threat-model.md` has the numbers, and `docs/fractal-vision.md` keeps
   the number to watch and the rule for new code.
2. **The tables enforce nothing.** `capability.fd`, `msg.fd`, `domain.fd` and
   `driver.fd` are exercises with self-test commands, as the vision document
   says: every real path calls the subsystem directly.
3. **No messages between modules.** One binary, one address space, direct
   calls; a driver that faults is a kernel fault.
4. **A grant is all or nothing.** A module allowed to read the typed line may
   also rewrite the kernel.

**What follows, in the order the vision document proposes:** interfaces that
hand out what a module asked for (the line, a file, a scratch page) instead of
its address, so that `PhysMem` can be taken back module by module; capability
checks on the real paths; one subsystem reached by messages; drivers in a
domain of their own.

## Recommended order to 1.0

A recommendation, not a decision:

1. Run and repair the batch of December 1 in QEMU (a second session is doing
   this), and remove what does not earn its name.
2. Make the privacy claims true where the packets and the cards are. Written
   on December 1, evening, and run in QEMU on December 6, 2026: the firewall
   and the kill-switch enforced, the address set in the card, memory wiped
   before the machine stops (`docs/work-record-2026-12-06.md`). The lock
   screen asks for a passphrase since December 7 (run on December 8). Still
   to do: all of it on the machine, and a tool that reclaims what a power
   cut leaves on a volume.
3. Boot on the real laptop: Secure Boot, NVMe, touchpad, Wi-Fi, sleep.
4. The installer on a real machine (the `install` command of December 18, 2026 does the work in QEMU: the install onto a blank disk through OVMF, then the machine started from that disk), a Live image, and packages with public-key signatures.
5. Writing on exFAT and on ext4: run in QEMU since December 6. NTFS: a case
   for a file made and deleted, and folders.
6. Reproducible builds; an address in `SECURITY.md`; a review from outside;
   and the network stack fuzzed as the system-call gate was.
7. Then Premium: a simpler desktop, games.

## Using the Tor network: through a gateway

The kernel does not speak to Tor and has no Tor client: it never contacts the network's directories or relays itself. A machine that does (a Tor gateway: a small computer or a virtual machine running Tor on the local network) is used as a service, in one of two ways.

**A gateway that is the network's router.** All of its traffic goes through Tor (the "Tor router" setups). Nothing is set on Fides OS: its route is the gateway. What leaves is the connection, not the name of the site. Limits: Tor carries TCP only, so nothing over UDP works through it (a name lookup by UDP, QUIC): such traffic fails, or, if the gateway passes it on outside Tor, is a leak to look for before trusting the setup.

**A gateway with a SOCKS5 port** (Tor's own, 9050 by default). On Fides OS:

    proxy 192.168.1.20 9050 only

From then on `fetch` and `browse` connect through it and give it the site's *name*: nobody between the machine and the gateway learns it, and `.onion` names are resolved by the gateway, as any other. With `only`, the firewall refuses every other packet (every other command, and IPv6), so nothing goes round the gateway by mistake; the proxy's port is allowed. `proxy` says which is set; `proxy off` connects directly again. The setting is for one session: STARTUP.TXT does not take it yet.

What this does not cover: nothing verifies that the gateway runs Tor: it is trusted as a router is. The browser's fingerprint is one, fixed (the same on every machine), and a page can still tell what the browser is and what it lacks. And a page that is loaded over plain `http://` is readable by the exit relay, as anywhere.

Run in QEMU on December 6 and 7, 2026 against a SOCKS5 proxy of the test
(a capture of the emulator's wire: nothing leaves the card but to the proxy's
port); never against Tor itself, and never on the machine.

## Related documents

- `docs/fractal-vision.md`: the design
- `docs/threat-model.md`: what is protected, from whom, what stands and what does not
- `SECURITY.md`: what counts as a fault, and how to report one
- `docs/roadmap.md`: what is in the kernel, by level
- `docs/feature-roadmap.md`: some 295 features with the true mark of each
- `docs/long-roadmap.md`: the large subsystems
- `docs/command-reference.md`: the commands, with their limits
