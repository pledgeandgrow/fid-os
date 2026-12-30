# Fides OS — Threat model

> State on December 26, 2026; what has a date was so on that day. The levels (run in QEMU, built,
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
behalf ends the program, not the kernel. (Whether a fault is a program's is known
for each context by itself since December 25, 2026. Before, a shell command that
faulted while a program beside it slept in a call was taken for the program, and
the machine went round in faults without end.)

**The permission file** (December 11, 2026; run in QEMU on December 12): a
file beside a program, named as it is with `.CAP`, narrows what it may be
given below what `grant` gives. A program whose file said only `network`
printed nothing, and each thing it asked for was refused and written in the
ledger under its name; a copy it made of itself was refused the same. With
`console` in its file its lines came, and its file was refused. It gives
nothing that `grant` does not give. A program whose file does not exist is
not started, and nothing is written of it.

**Not there:** no file permissions by user beyond the stick's login; the
permission file is read from the volume when the program starts, so whoever
can write the volume decides what a program is given, up to what `grant`
gives; a program's network and file access is checked by the gate, not
confined after.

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
- **What a page may ask for** (`webget.fd`, December 11, 2026; run in QEMU on
  December 12, read from the page's own text): a page of the Web is given no
  file of the machine (`file://`), and a page of the disk, opened by its file
  name, is answered by no network. The server saw no request for what the
  disk page's script and picture asked of it.
- **The connection kept, and the cache of a page's parts** (`webget.fd`,
  December 23, 2026; run in QEMU by the case `kept`), each with its rule:
  the connection is kept only for the next file of *the same place* (scheme,
  port and host), is closed before any other connection is made, by `kept
  off` and by Fire, carries no POST, and is given up at its first failure;
  the cache answers a page's parts only (never a page), only with what the
  server says is fresh (`max-age`, `Expires`), never `no-store`, `no-cache` or
  an answer varying by another field than `Accept-Encoding`, lives in memory
  for as long as the browser is open, is forgotten by Fire, and never answers
  a script's asking of another origin. The server of the test saw three
  fetches over one connection, and a page loaded again ask only for what it
  was not answered from memory.

**Not there, and known:**

- **A page's script asks the network for its own origin only** (since December
  12, 2026: `wg_same_origin` in `webget.fd`; run in QEMU by the case `browser`).
  Until then a page's script could read another origin with `fetch()` and send
  what it read on, and open a `WebSocket` to it (both were run, then stopped).
  Now a GET to another origin is sent without a body and without any of the
  person's cookies, and its answer is not read
  unless that server says any page may (`Access-Control-Allow-Origin`); a POST
  to another origin is not sent; a socket is opened to the page's own origin
  only, and not at all when `grant network` is off. A page of the Web reads
  nothing of the disk (not by `file:///`, an image or a sheet) and has no
  `sys`; a page of the disk asks nothing of a network. Esc stops a page being
  loaded and a script that does not end; a load ends by itself after five
  minutes; a server's answer that is cut off is an error, not half a page.
  Still so: that GET is sent (with no cookie), so the local network and the
  machine's own ports can be asked by a page's script, as by any browser's,
  though nothing of what they answer is read.
- **Threads of a Linux program run beside the kernel** (December 24, 2026): on
  several processors one thread can change what another's call was given while
  the kernel reads it. What a call is given is copied first and looked at
  after, and lists of buffers are looked at again as they are used. Tried
  with a thread that writes over the arguments of bad calls, about 177,000 of
  them, on the emulator's processors and on KVM's: the kernel stood. The
  other processors never run the kernel's calls.
- **Programs built for Linux have the network** (December 24, 2026), when
  `grant` and their permission file leave it to them. What they send goes
  through the same gate, and to port 53 nothing goes while `doh` is on. **A
  program that listens is reached from the network**: nothing asks the user
  first. Their TCP starts at random numbers and ports, takes a reset only at
  the exact next number, and keeps no memory for a connection that is only
  half open. Their calls were given some 210,000 hostile ones
  (`scripts/tests/linux/hostile.c`), and the kernel stood; the packets that
  come to this TCP were not fuzzed.
- Inbound packets are not filtered: the stack answers what it knows (ARP,
  ICMP echo, a TCP connection) and refuses the rest.
- A TCP packet that is not a new connection leaves whatever its port.
- The **network stack runs in kernel space and was never fuzzed**: its
  parsers for ARP, IP, TCP, UDP and ICMP take what the card brings. This is
  the kernel's most exposed surface, and the one that was hardened least.
- DNS goes in the clear by default, except in two verified modes:
  - **DNS over HTTPS (`doh`)**: since December 8, 2026, `doh on <ip> <host> [path] [port]` (and `doh` in `STARTUP.TXT`) sends RFC 8484 `POST` queries over TLS 1.3 and sets `np_doh_only` fail-closed so plaintext UDP/53 queries are refused (verified in QEMU against a local OpenSSL DoH server with a packet capture confirming 0 UDP/53 packets).
  - **SOCKS5 / Tor gateway (`proxy <gateway> <port> only`)**: `fetch` and `browse` give the proxy the site's name (nothing here looks it up), and the firewall refuses every other packet including IPv6 (verified in QEMU by wire capture on December 7, 2026).
- **TLS 1.3**: since December 8, 2026, supports X25519, `TLS_CHACHA20_POLY1305_SHA256`, `TLS_AES_128_GCM_SHA256`, and `TLS_AES_256_GCM_SHA384`, with certificate chain verification for RSA (SHA-256 / SHA-384, PKCS#1 v1.5 and PSS) and ECDSA (P-256 and P-384) against `ROOTS.PEM` (verified against live OpenSSL servers in QEMU). Since December 22, 2026 every stick ships with the root program of Mozilla (146 roots, `assets/roots/ROOTS.PEM`, taken from the list Node carries; `scripts/mkroots.py check` holds a file against what the kernel reads): what is trusted is that program's decision, and a file of one's own takes its place (`bash scripts/mkusb.sh <file>=ROOTS.PEM`). Not checked of a root: its own end day and the day from which Mozilla distrusts it (a PEM file carries neither); not checked of a certificate: key usage and `basicConstraints`.
- No built-in Tor client (only an external SOCKS5/Tor gateway via `proxy`), no DNS over TLS (853).
- **Pages and scripts are read outside the kernel** since December 26, 2026
  (`services/pages/`, `kernel/pages.fd`): the page, its style sheets and its
  scripts by a program in ring 3, one for each page, with no file, no network
  and no device; what it gives back is checked before it is drawn.
  **Modern sites are read by WebKit** (`WEBKIT.PAK`), as Linux programs in
  ring 3 that see the pack's files and not the person's. **WebKit's own sandbox
  is off**: it needs parts of Linux that are not here. A page that takes over
  the program that reads it has the network, the memory files of the other
  programs of the engine, and the kernel's calls for Linux programs to try,
  which are many and young. The pack is not signed. Secure mode (Ctrl+E) uses
  the small engine, with no script.
  WebSocket framing, feeds and JSON, and the sound and video containers are
  no longer read in ring 0: they moved to ring-3 readers in Batch 8
  (services/websocket/, services/jq/, services/rss/, services/mp3/,
  services/wav/, services/avi/). Every table is bounded and `fuzzread` has
  exercised `html`, `css`, `inflate`, `http` and `wav`; those are bounds and
  sample fuzzing, not a sandbox or proof.
  **Pictures are the first to have left** (December 24, 2026): PNG and JPEG
  files are read by a program in ring 3, one for each picture, with no file,
  no network and no device (`services/pictures/`, `kernel/pictures.fd`). What
  a picture that takes it over could do is give wrong colours for itself; for
  a video, for the frames after it in the same file.
  **Secure connections are the second** (December 25, 2026): the records, the
  handshake, the keys and the servers' certificates are in a program in ring 3,
  one for each connection, with no file, no network of its own and no device
  (`services/secure/`, `kernel/tlsclient.fd`). What this does not do: a server
  that took its program over could say anything of **its own connection**,
  that its certificate was good among it. So could someone in the middle who
  has a fault to use in what is read before the certificate is checked: that
  page would then be shown as the site's. It would reach no other connection,
  no file and no memory of the kernel.
  **The answers of web servers are the third** (December 25, 2026): the head,
  the cookies, the chunks and the gzip of each answer are read by a program in
  ring 3 started for it (`services/answers/`, `kernel/answers.fd`). A server
  that took it over could say what it likes of its own answer, as it can
  anyway: another site's cookie is refused by the kernel, which looks at the
  domain itself, and no text with the end of a line in it goes into a request.
  Every program here is as alone as the others, and none is proven: what is
  bounded is what it reaches.
  **The packets are the fourth** (December 25, 2026): frames, ARP, IPv4, ICMP, UDP,
  TCP, IPv6, and the answers of DHCP and name servers are read by a program in
  ring 3 (`services/packets/`, `kernel/packets.fd`). Unlike the others it is
  **one for the whole network**: a packet that took it over would have all
  traffic that is not encrypted, could change it, answer names wrongly and
  break connections — what somebody on the same wire can do too. It would
  have no file, no key, no memory of the kernel or of another program, and it
  could not send under another address, in a form the firewall cannot read, or
  past the firewall and the kill-switch: the kernel looks at each frame itself.
  It could also be slow: a call has a second before it is ended.
  Still read in the kernel: feeds and JSON; the tunnel's
  datagrams (`wireguard.fd`), Wi-Fi's own frames (`wifi.fd`, `wpa.fd`), the
  lines and messages of the small clients (`ssh2`, mail, chat, torrents, web
  sockets), and an archive opened from a volume.
  **Moved out of ring 0 (Batch 8):** the tunnel's datagrams
  (services/wireguard/), Wi-Fi's own frames (services/wifi/, services/wpa/),
  the lines and messages of the small clients (services/ssh/, services/mail/,
  services/chat/, services/torrent/), and an archive opened from a volume
  (services/zip/). Each has a ring-3 reader and a `fuzzread` mutated-input
  suite.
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
the screen. Since December 9, 2026 the stacks taken from the page pool are
wiped too (`kstack.fd`: a thread's whole, the shell's below the frames in
use); read back from the emulator's monitor that day.

**Not there, and known:**

- **LUKS1 disk encryption & encrypted RAM disk (`luks`, `toram crypt`)** (December 8, 2026; verified in QEMU against Python `cryptography`): standard LUKS1 (`aes-xts-plain64`, `sha256`, PBKDF2-HMAC-SHA256, 4000-stripe SHA-256 AFsplit/AFmerge) mounts transparent encrypted block devices (`BLK_CRYPT`), and `toram crypt` encrypts the Live RAM disk with an ephemeral 512-bit AES-256-XTS key from `cr_random` (which now properly reads CPU `RDRAND`, and `RDSEED` only when CPUID leaf 7 reports it, plus mixes 32 B of TPM 2.0 RNG at boot when a TPM is present).
- **Still not there**: LUKS2 JSON headers, BitLocker decryption (BitLocker `-FVE-FS-` is detected only), and an installer that provisions an encrypted boot/system disk automatically. The RAM wipe does not reach pages still in use, the two heaps, the frames in use on the stack it runs on, the fixed stacks of threads that had no pages for one, the other processors' stacks, or memory the firmware used; zeroing does not erase cold-boot remnants.

### D. A fault in a kernel module, or a module replaced

**What stands:** the hardware grant checked by the compiler
(`compiler-patch/`): a module cannot use a port, physical memory, paging or
interrupt instructions it was not granted at the entry module's `use` line.
Since December 23, 2026 the hole also only shrinks: `scripts/physmem-grants.txt`
names every module that takes memory by a raw address, and no kernel is built
(`make`, the suite, `qemu-try.sh`, `mkusb.sh`) while a module holds the grant
that is not named there (`python3 scripts/capability-audit.py --check`); a
name is struck when a module loses the grant. And a **service that is a
program** (`kernel/service.fd`; December 16 and 23, 2026) runs in ring 3 in an
address space of its own, its code read-only to it: each way it can die was
made to happen in QEMU, and after each the kernel answered and the service
came back (the suite's case `service`). It is the road by which hostile input
is to leave ring 0; pictures are on it since December 24, 2026 (`kernel/pictures.fd`), secure connections and the answers of web servers since December 25 (`kernel/tlsclient.fd`, `kernel/answers.fd`), and packets since the same day (`kernel/packets.fd`), pages and their scripts since December 26 (`kernel/pages.fd`).

**What does not stand:** anything between modules that still share one address space and call each other directly. Measured on December 26, 2026 (`python -I -B scripts/capability-audit.py`):

| | |
|---|---|
| Modules with zero hardware capabilities (`nothing`) | 46 (20 on December 18, 2026) |
| Modules holding a hardware grant | 184 of the kernel's 230 modules |
| Of these, modules that take memory by a raw address (`PhysMem`) | 183 (150 on December 18): each is named in `scripts/physmem-grants.txt` |
| Modules granted what they never call | 3 (`net`: `Irq`; `perm`: `IO` and `FS`; `sndout`: `PhysMem`) |

Most remaining kernel subsystems still require `PhysMem` because shared buffers and drivers operate on physical addresses in one ring-0 address space. The count falls when a module is given an interface by the module that owns the memory (`dma` asks `pci.fd` for the table of PCI devices, `wait` asks `isr.fd` for the uptime): the compiler refuses a raw access in a module that holds no grant, so the count cannot go down by a line removed. It is a rule kept when the kernel is built, not a wall while the kernel runs. Drivers that have a device are not services yet (the design was run on December 16, 2026 with the RTL8139 as a program, and is to be rebuilt on `service.fd`); the pages and packets the kernel reads are not either (`docs/fractal-vision.md`).

**Kernel stack headroom** (measured December 8, 2026 via timer-tick RSP sampling): the boot stub places the kernel stack at `0x85000..0x90000` (44 KB), with shell buffers (`LM_REDIR_NAME_BUF` at `0x84000`, `LM_CHAIN_BUF` at `0x83000`, `LM_VAR_EXPAND_BUF` at `0x81000`, `LM_INPUT_BUF` at `0x80000`) immediately below `0x85000`. Because Fid compiler frames can be large (up to ~4.6 KB per function), a shell command enters with only ~4.4 KB free above `0x85000`. `browse`, `browse -l`, `ws`, and `js` now switch onto a shared 512 KB pool stack (`kernel/bigstack.fd`, verified with 0 dips below `0x85000`); however, other deep shell commands (such as `fetch` / TLS paths) still run on the 44 KB kernel stack and can dip below `0x85000` into shell buffers until the whole shell is moved to a larger stack.

**Since December 9, 2026** the whole shell runs on a stack of 1 MB from the
page pool and every thread on one of 128 KB, each with 16 KB below it that
nothing maps (`kstack.fd`): a call chain that goes past its stack is a page
fault in that guard, said as an overflow with where the code was called
from, and ends the command or the thread there. The page fault and the
double fault are taken on stacks of their own. Verified in QEMU that day:
the overflow of the shell's stack and of a thread's (`fault stack`,
`fault stackthread`, `fault stackprobe N`), and a power-off after it. The
kernel stacks of the programs got guards the same day (64 KB for a
program beside the shell, 55 KB in the foreground, which had 8 KB). Made
to happen in QEMU the same day, in a private build with one page for a
program's kernel stack (the tree's keeps 64 KB): each program's first call
into the kernel went past it, was said as an overflow, and the program was
ended with the kernel up. Not yet: the other processors' stacks.

**The readers under changed bytes** (`fuzzread`): run in QEMU on December 7 and 8, 2026, each to its end or its time: frames 60,000 rounds, TCP segments 60,000, certificates 58,816, a program's segments 11,520 and 51,072, pages, style sheets and deflated streams 20,000 each, PNG images 5,000, JPEG images 968, and `http`, `wav`, and `tlsrec` 100 rounds each (December 8). Three faults were found and repaired (the PNG chunk count never reset; an ELF header whose addition overflowed and stopped the machine; a JPEG block asking for more bits than a JPEG has, which did the same). The class is worth saying: an overflow in a reader stops the whole machine, since nothing isolates it. (Closed on December 28, 2026: the kernel's panic handler, `shell.fd`'s `k_panic`, drops the faulting command or ends the faulting thread on a checked-arithmetic panic instead of halting — and every number read of typed or file input is bounded by `num_read_bounded` or a cap besides. The `overflow` case proves it.) On December 24, 2026 the picture reader, by then a program in ring 3, was given 13,000 changed JPEG and 13,000 changed PNG files, 10,100 of them in one run of the final kernel: none ended it, none held it. The first long run did stop the kernel, and not by a picture: the kernel made the address of its "a service ended" function into a function again at each end, 16 bytes of the compiler's heap each time that nothing gives back, and the 8,193rd reader's end wrote over the scheduler's state. It is made once now, and the case `pictures` reads that heap. On December 25, 2026 the program of the secure connections was given whole answers of a server (TLS 1.2 and 1.3, damaged before they are sealed and signed, so that the damage reaches the readers behind the keys: `scripts/tests/tls_flights.py`), 2,250 of them, 7,300 rounds of changed bytes, and more than 50,000 changed certificates. One fault that ended the program was found (an answer with no key share: address 2 was read; in ring 0 that read went through, and its number was believed) and repaired; after it none did. Not yet heavily fuzzed: WebSocket/JS parsers, and MP3/AVI decoders.

**Devices and memory above 4 GB** (found December 8, 2026, with `toram`): the USB storage driver gave the device 32-bit addresses, so a page of the pool above 4 GB was written at its low half, in the kernel's own tables. It is repaired, and so are the ring bases AHCI, the sound controller and the RTL8168 were given with their upper half as 0; those repairs have not been exercised above 4 GB.

**Drivers as files** (December 8, 2026; `docs/drivers.md`): a driver built on its own and signed with the kernel's own key (the key that signs updates) is loaded by `devload`, after its signature, its trailer and the place it goes to are checked; run in QEMU on December 8. The signature says who made the file, and nothing more: a loaded driver runs in the kernel's ring with the kernel's whole memory in its reach, the interface (`kv.fd`) being what it is given and not a fence around it, and its fault is the machine's. Three modules more hold `PhysMem` for this (`devtab`, `kv`, `devload`, each used; the audit counted 141 modules with a grant at 18:20 that day). Not there: a key of drivers' own, a list of revoked files, a version check.

**A service that is a program** (December 16, 2026, as a driver; December 23, 2026; `kernel/service.fd`, `kernel/user.fd`, `services/`, `scripts/mkprog.py`; `docs/architecture.md`, "Services"): a program built by the compiler runs in ring 3, in an address space of its own, its image read from a file of the volume (`NAME.FSP`: a header the kernel looks at, and a sum of its bytes; signed by nobody). What such a program can reach is its own memory: a write into the kernel's, a division by zero, an overflow, a port it was not given, a recursion past its stack, a read of an address nothing maps, a jump into its heap and a write into its own code each ended only it, in QEMU, and the kernel went on and started it again; three deaths in a row leave it stopped. It has none of a program's calls (a program that made all forty of the service calls got -1 each time), and what it shares with the kernel is read by the kernel as numbers only. What it does not give yet: of the readers of hostile input only those of pictures (since December 24, 2026) and of secure connections (December 25) run there, so a hostile page or packet is still a kernel fault; a service's file is not signed; a request is trusted to come from the kernel's own commands (no program can make one). Since December 28, 2026 a whole PCI device can be a service's — config space, BAR and interrupt (`svc_pcfgr`/`svc_pcfgw`/`svc_mmio`/`svc_irq`, `service load ... dev|cls`), and two drivers run that way: the PC speaker and the NVMe disk, each restarted after its own crash and quiesced at its death (the bus-master bit is cleared first, so a dead driver cannot write into freed pages).

**What would change it** (`docs/fractal-vision.md`): interfaces that hand a
module what it asked for instead of its address, so that `PhysMem` can be
taken back module by module; the readers of hostile input — the engine of the
browser first — as programs of their own, and drivers in a domain of their own reached by
messages; then a fault in one ends that one. The first is begun (the kept
list), and the second is done for what the network brings (the suite's cases
`pictures`, `secure`, `answers`, `packets` and `pages`).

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

A kernel signed with the running kernel's key can be written over `kernel.bin` from the system itself (`update check`, `update apply`; run in QEMU on December 8, 2026): the kernel keeps the digest of its key under its own signature, and checks the new file as the loader checks a kernel. Since December 8, 2026, when a TPM 2.0 TIS device is present at `0xFED40000`, `tpm.fd` extends the running kernel prefix SHA-256 into PCR 8 at boot and mixes 32 B of TPM RNG into `crypt.fd` (verified in QEMU `-device tpm-tis` with a local swtpm-protocol peer; not tested on real TPM hardware). Since December 26, 2026 the new kernel is tried once and the one before is started again if it does not come up, an older version is refused as an update (`update back` alone goes back, to the one this volume ran before), and newer ones can be fetched by the machine (`update auto`): the server need not be trusted, it can only keep an update back. Not there yet: a version counter in the TPM (who holds the disk can still put an older signed kernel on it), updates of the loader, EFI loader measurement into PCR 0–7, or TPM-sealed LUKS keys.

Under a firmware with SMM (OVMF's Secure Boot firmware in the emulator, and every PC that has Secure Boot) the memory map reserves 0x30000-0x50000: until December 8, 2026 the FAT32 file system's tables stood there and the system's own stick was not mounted. They are pages of the page pool now. Other fixed places of the kernel (0x810000-0x1a10000 under that firmware) lie in memory its map says the firmware keeps: the emulator left them alone, and real hardware may not. Since December 9, 2026 the kernel does not start there: the USB stick's loader refuses first and lists what is kept and where (its menu's `F` starts all the same), and the kernel asks the same of its own note of the map and stops the machine (`boot_kept_gate`). Run in QEMU on both the emulator's firmwares that day; what a real machine keeps has not been seen.

## The compiler and the build

The kernel is compiled by a compiler that calls itself unstable. Since
December 7, 2026 `scripts/repro-build.sh` shows that one revision builds the
same kernel, loader and stick image twice on one machine, unsigned and signed
(`docs/reproducible-builds.md`); it has not been compared between two machines,
the compiler itself is not built the same way, and no release is signed or
frozen. What runs on a machine still cannot be tied to what was reviewed.

## Weaknesses, in the order of what they expose

1. The network stack and some readers (web sockets, feeds, sound) run in kernel space, and the modern web engine runs without its own sandbox (see above); the readers were run under changed bytes since December 7, 2026 (`http`, `wav`, `tlsrec` added December 8), three faults found and repaired; JS/WebSocket/MP3/AVI parsers and full TLS handshakes are not yet deeply fuzzed, and other deep shell commands outside `bigstack.fd` still share the 44 KB kernel stack (B, D).
2. Most kernel modules still share one ring-0 address space with `PhysMem` (46 modules hold no grant; 183 of the 184 with one take memory by a raw address; the list of them is kept and may only shrink since December 23, 2026); a program can run outside it as a service: the readers of pictures, secure connections, web answers, packets and, since December 26, 2026, pages and scripts do (D).
3. Boot security and TPM measurement have been verified in QEMU only, never on real hardware; `STARTUP.TXT` is not signed or measured (E).
4. The RAM wipe is partial; LUKS1 and `toram crypt` exist, but there is no LUKS2/BitLocker decryption or automated encrypted system-disk installer (C).
5. Remaining stubs and limits: the desktop's lock is the desktop's (a restart is not stopped); `wifi` finds its device and no more; USB Bluetooth and USB printer drivers have not been tested on real hardware; the browser's same-origin rule is young (since December 12, 2026, run in QEMU by the case `browser`: a page's script asks of the network its own origin only; until then it read what any site answered, and reached the local network) and it has a unique handmade fingerprint; nothing has had an outside security audit. Each is in `docs/command-reference.md`.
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
