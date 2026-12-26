# Security policy

State on December 26, 2026.

## Supported versions

None. Nothing has been released: the kernel is developed on the `main` branch,
nothing is run on hardware other than an emulator, and no build of it is
signed. There is nothing to be supported yet.

## What counts as a security fault

`docs/threat-model.md` says what the system tries to protect and from whom. A
fault is a way to defeat one of those, for example:

- a program in ring 3 reaching memory that is not its own, or what it was not
  granted;
- a packet that makes the kernel fault, or leave the machine where the
  firewall or the kill-switch says nothing leaves;
- something of the user's left in memory or on a disk after power-off where
  the documentation says it is not;
- a file a program of the user's (a document, a picture, a font, a disk image,
  a certificate) that makes the kernel fault or write past a buffer;
- a signed update or driver file that is taken with another key, or changed
  by a byte, or with a file of the system's put in its place;
- a command doing something else than `docs/command-reference.md` says.

## What does not count, today

These are known and written down, not faults to report:

- the names that promise more than the code (the threat model's list, and the
  command reference's);
- kernel modules not isolated from one another: 46 modules hold no hardware
  grant, and 183 of the other 184 remain in one ring-0 address space with
  `PhysMem` (the grants are checked when the kernel is built and confine
  nothing while it runs: README, "Hardware capabilities");
- a driver that programs its device to write anywhere by DMA (no IOMMU is
  used);
- Secure Boot on an unsigned stick, or `STARTUP.TXT` on a signed stick (with
  `EFISIGN`, the loader and `kernel.bin` are signed and verified in QEMU, not
  yet tried on real hardware);
- anything that needs physical access to a running machine;
- a time server or a site's Date line that lies (the time is not signed): it can make a certificate that
  was valid on another day pass, not make one; a clock that says nothing fails a certificate's dates since
  December 7, 2026;
- WebKit's own sandbox being off, and `WEBKIT.PAK` not being signed
  (`docs/threat-model.md`, B). A page that reaches the person's files, or the
  kernel, is a fault all the same.

These **are** faults since the readers left the kernel (December 24 to 26,
2026): a picture, a secure connection, a web server's answer, a packet, a page or
a script that makes the kernel fault. Each is read by a program in ring 3, and may
end that program alone. What is still read in the kernel, where a fault is known
to be possible: feeds and JSON, web sockets' frames, MP3 and AVI files, archives,
fonts, and the file systems. `fuzzread` puts readers under changed bytes.

## How to report

**There is no address yet.** Until the maintainers publish one, do not put
the details of a fault in a public issue: open an issue that says what it
concerns and that you have details, and wait to be asked where to send them.
(A maintainer: publish an address in this section, or switch on private
vulnerability reporting for the repository; until then the first way is the
only one.)

## For a reviewer

Nobody outside the project has read the code yet. What a first reading
should go to, in order:

1. **The gate.** `syscall()` in `kernel/user.fd`: the checks on every pointer
   a program hands over (`user_ok`, `user_ok_write`, the SMAP windows of
   `kernel/vm.fd`), and the capability word each program carries.
2. **The fault paths.** `exc_page_fault` in `kernel/isr.fd` and what it calls:
   what a fault of the kernel ends, and what it leaves undone
   (`docs/architecture.md`, the section on faults).
3. **The signatures.** `up_signed_part` in `kernel/update.fd` (updates and
   driver files), `boot/efi/verify.c` (the loader), `scripts/sign-efi.py` (what
   it puts into a kernel and what it never puts on a stick).
4. **The readers of what comes from outside.** The file systems
   (`kernel/ext4.fd`, `exfat.fd`, `ntfs.fd`, `vfs.fd`), the fonts
   (`kernel/truetype.fd`), the archives
   (`kernel/zip.fd`), the tables of the firmware (`kernel/aml.fd`). Then the
   programs of ring 3 and, more than them, what the kernel does with their
   answers: `kernel/pictures.fd`, `tlsclient.fd`, `answers.fd`, `packets.fd`,
   `pages.fd` with `webdoc.fd`, `webengine.fd`. And the calls of the programs
   built for Linux (`kernel/linux.fd`), the largest surface of all.
5. **The keys and their arithmetic.** `kernel/bignum.fd`, `curve.fd`,
   `rsa.fd`, `ecdsa.fd`, `aesgcm.fd`, `sha384.fd`: where a value that comes
   from the wire is turned into a size, a count or an index.
6. **What is promised against a power-off.** `kernel/ramwipe.fd`,
   `kernel/amnesia.fd`, and `docs/threat-model.md`'s list of what the wipe
   does not reach.

To see it run: build the kernel with the compiler (`fid emit kernel/shell.fd
--boot --load 0x1000000 -o build/kernel.bin`), then `bash
scripts/qemu-regress.sh CASE` for a case of the suite, or `bash
scripts/qemu-try.sh "command"` for a boot by hand;
`scripts/fuzzreplay.py` replays what `fuzzread` found. A
report that comes with the line typed, the file offered and the log received
is the one that can be acted on at once.

## What to expect

The project is small and unpaid: a report will be read, and answered, but
there is no period fixed for a fix, and no bounty.
