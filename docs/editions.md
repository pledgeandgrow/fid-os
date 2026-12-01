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
| **Live** from a USB stick, on any PC | Tails | Nothing: all in memory, the disks untouched unless the user says otherwise |

The names of the two editions and of the Live way of running are not chosen.

## The 1.0 test

"Good enough that someone who uses Linux switches to it." For 1.0 that is all
of this, on the Lenovo 83JG and not only in the emulator:

| Needed | Today |
|---|---|
| Boots from USB, and installs | USB boot runs in QEMU under OVMF, with Secure Boot off; never on a real PC. There is no installer. |
| The laptop's hardware works | Keyboard and NVMe run in QEMU. The touchpad and Wi-Fi are probes. Sleep is written by the second session. |
| Reaches the network safely | E1000, DHCP, DNS and TCP run in QEMU; the RTL8168 is not verified. The firewall and kill-switch block no packet. |
| Reads and writes the files people have | FAT32, and ext4 read, run in QEMU. Writing on exFAT and on ext4 (files and folders made, written, renamed, deleted) is built, by the two sessions. NTFS is read-only. |
| Can be worked in | A shell with 102 commands that run, completion, history, variables and pipes; programs in ring 3. A basic editor (built). A browser with text, links and images, without JavaScript or forms (built on December 1, late, not run). No package format in use, no compiler on the machine. |
| Is private by default, and says what it does | Disks read-only unless mounted otherwise (run). The firewall, the kill-switch, the address set in the card and the RAM wipe at power-off are built and not run. Tor is not there. |
| Can be believed | A threat model and a `SECURITY.md` are written (December 1, evening) and reviewed by nobody. Nothing else: no reproducible builds, no signed release. |

Not close on the first two rows and the last two; part of the way on the rest.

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

**A name without the thing.** Read these before relying on them:
- The desktop's lock screen opens with any Enter press.
- `contacts` is a plain text file; `pass` is a keystream without
  authentication, and `pass list` prints every password.
- `usbnet` is a stub; `wifi` finds its device and does no more; `sniff` writes
  a file header and captures nothing; `ssh2` stops after the first exchange.

## Transparency

- **Small, and said plainly.** 131 kernel source files, about 64,900 lines of
  Fid. The batch of December 1 is 52 modules, about 10,700 lines, with 183
  command words, each described with its limits in `docs/command-reference.md`.
- **Not there.** Reproducible builds (nothing checks that the compiler's
  output is the same twice); an address to report a fault to (`SECURITY.md`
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
granted. In `shell.fd` today 124 modules hold a grant: 123 may touch physical
memory, 17 may use ports, 2 may change paging, 4 may control interrupts; none
holds one it never calls (`scripts/capability-audit.py` says of each). On
December 1, 62 grants that were never called were taken back.

**Where it falls short:**
1. **Memory is open to almost everything.** 123 modules of 124 may read and
   write any physical address, because the kernel's own interfaces hand out
   raw addresses: the typed line at `INPUT_BUF_ADDR`, a file's reference at
   `LM_FS_REF`, and 32 KB at `LM_GAME_SCRATCH` that every tool uses as its
   scratch. The memory map in `layout.fd` is one global table. Of the five
   principles, "no global state" is the furthest from the code.
   `docs/threat-model.md` has the numbers.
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
   on December 1, evening, and not run: the firewall and the kill-switch
   enforced, the address set in the card, memory wiped before the machine
   stops. Still to do: a lock screen with a passphrase, and running them.
3. Boot on the real laptop: Secure Boot, NVMe, touchpad, Wi-Fi, sleep.
4. An installer, a Live image, and packages with public-key signatures.
5. Run writing on exFAT and on ext4 in QEMU; write NTFS.
6. Reproducible builds; an address in `SECURITY.md`; a review from outside;
   and the network stack fuzzed as the system-call gate was.
7. Then Premium: a simpler desktop, games.

## Related documents

- `docs/fractal-vision.md`: the design
- `docs/threat-model.md`: what is protected, from whom, what stands and what does not
- `SECURITY.md`: what counts as a fault, and how to report one
- `docs/roadmap.md`: what is in the kernel, by level
- `docs/feature-roadmap.md`: 250 features with the true mark of each
- `docs/long-roadmap.md`: the large subsystems
- `docs/command-reference.md`: the commands of December 1, with their limits
