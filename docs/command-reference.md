# Fides OS — Commands of the December 1 batch

State on December 1, 2026. The kernel's own commands, the ones that were run
in QEMU, are in the README's "The shell". This is the rest: 183 command words
in `kernel/filecmds.fd`'s `filecmds_dispatch`, which the shell asks before its
own chain, and `home` and `desktop`, which it asks in `shell.fd`.

**Level of every command here: built.** Each compiles into the image and was
read. None was run in QEMU or on a machine, unless its row says otherwise. The
levels are those of `docs/roadmap.md`.

**A second session is at work on this batch while this is written**, running
and repairing it; what it has changed is in the source, and a row here may be
behind it by a few hours. `python3 scripts/command-list.py --check` keeps the
list of names true; the descriptions are a reading of the code on December 1.

**A command here hides a command of the kernel's own that has the same name.**
`filecmds_dispatch` runs first. Today that is true of `poweroff` and `reboot`,
which now go through `power.fd` (volumes put away, `\_PTS` called, then the
ACPI call); the README's "verified" line for those two names is about the
kernel's earlier commands, which these replace. Three others of this batch hid
commands too (`date`, `free`, `music`) and were removed the same day.

## How this list was made, and how to check it

`python3 scripts/command-list.py --check docs/command-reference.md` reads the
dispatch out of the source and names any word this document does not mention,
and any word that hides one of the kernel's own commands.
`python3 scripts/command-list.py` prints each word with its function, the
module that defines it and the function's length.

## Files, disks, volumes

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `mv`, `ren` (`mv <old> <new>`) | Renames a file or folder, or moves it into another folder, on the volume mounted: FAT32 with long names, exFAT, or ext4 (through the ext4 writer of the second session). Refused on a volume mounted read-only, when the target exists, and when a folder would go into its own child. |
| `rmdir /s` (`rmdir /s <folder>`) | Deletes a folder with everything in it. No question is asked. |
| `df` | The room on the volume mounted and in memory. |
| `exfat ok` | Marks an exFAT volume that was not put away cleanly, so that it can be written to. |
| `format` (`format <disk> <part> <fat32\|exfat> YES [name]`) | Writes a partition table (when `part` is 0: the whole disk) and an empty FAT32 or exFAT volume. Everything on that partition is lost. Esc aborts. Never run: not on a disk that matters until it has been. |
| `umount` | Puts the volume away cleanly and unmounts it. |
| `usbscan` | Looks at the USB ports once: a stick plugged in is attached as a disk, one removed is detached and, if it was mounted, put away. Nothing looks at the ports by itself. |
| `eject` (`eject <disk>`) | Puts the volume away, sends a USB stick its "stop unit" command and forgets it. |
| `files` | A file manager in text: list a folder, enter folders, view an image, play a WAV or MP3, preview a text file, make a folder, rename, move, delete (after `y`). |
| `stat` (`stat <file>`) | Size and reference number of a file. |
| `cp` (`cp <src> <dst>`) | Copies one file on the mounted volume, up to 1 MB. |
| `truncate` (`truncate <file> <bytes>`) | Shrinks a file. |
| `mkzero`, `mkrand` (`mkzero <file> <kb>`) | Make a file of zeros, or of random bytes, up to 1 MB: test files. |
| `mbrdump` (`mbrdump <disk>`) | Decodes the four entries of a disk's MBR. |
| `secpeek` (`secpeek <disk> <lba>`) | 512 bytes of a disk sector as hex. Reads any sector of any disk, including a mounted one. |
| `secfind` (`secfind <disk> <text>`) | Looks for an ASCII string in the first 2048 sectors of a disk. |
| `disksum` (`disksum <disk> [sectors]`) | SHA-256 of the first N sectors of a disk (64 by default, 4096 at most). |
| `du` | The files of the current folder with their sizes. Folders are not entered. |
| `isoinfo` (`isoinfo <file.iso>`) | The volume id and size of an ISO image. No browsing. |
| `untar` (`untar <file.tar>`) | Extracts the plain files of a tar archive up to 2 MB. Names are written as they are in the archive. No directories, no gzip. |
| `badblocks` (`badblocks <disk>`) | Reads the first 8192 sectors of a disk and counts the errors. |
| `gptinfo` (`gptinfo <disk>`) | Three fields of a disk's GPT header. Reads only. |
| `sync` (`sync <src> <dst>`) | Copies one file when the destination is missing or has another size. |
| `parted` (`parted <disk> list`, `mklabel mbr YES`, `mkpart <1-4> <start_mb> <size_mb> YES`, `rm <n> YES`) | Makes and removes MBR partitions. Every `mkpart` is of type FAT32 (0x0C). No GPT is written. |
| `unzip` (`unzip <archive.zip>`) | Extracts the files of a zip archive (stored and deflate, CRC-32 checked): archive up to 4 MB, one file up to 2 MB, onto the mounted volume. |
| `zip` (`zip <out.zip> <file>`) | Puts one file into a zip archive, uncompressed. |
| `edit` (`edit <file>`) | A text editor: arrows, typing, Backspace, Enter, F2 saves onto the mounted volume, Esc leaves (twice if there are changes). Up to 64 KB. No Delete key, no search. |
| `notes` | Opens `NOTES.TXT` in the editor. |
| `wc`, `head`, `tail`, `nl`, `rev`, `strings`, `hexdump`, `cmp`, `tr` | On the first 64 KB of a file: counts; the first or last lines; line numbers; each line reversed; runs of printable characters; a hex dump; the first differing byte of two files; one character replaced by another (`tr <c1> <c2> <file>`). |
| `find` (`find <part>`) | Names of the current folder that contain the text, whatever the case. |
| `grep` (`grep <text> <file>`) | The lines of a file that contain the text, with their numbers. |
| `diff` (`diff <a> <b>`) | Prints each line of two files where they differ, by line number. |

## Home screen, desktop, guides

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `home` | A menu for the keyboard: the file manager, the three guides, the memory test, the disks and a USB scan, eject, back to the shell. |
| `guide` (`guide rescue`, `guide backup`, `guide wipe`) | Asks for the arguments one at a time and runs `copy`, `clone` or `wipe` with them. Esc leaves. |
| `desktop` | A desktop on the framebuffer (32 bits per pixel, up to 1024 by 1024): four fixed windows (Files, Terminal, Virtual Keyboard, System Info), Tab or a taskbar click brings one to the front, a bottom bar with the clock, a right-click menu, four solid wallpaper colours (W), text at 1x or 2x (H), a lock screen (L). Stops: no window moves or is resized; the `[-] [+] [X]` boxes and the menu's lines do nothing when clicked; the Files window lists names and nothing in it is clickable; the Terminal takes a line and Enter copies it to the clipboard, no command runs; the virtual keyboard's letters are drawn, not pressed; the lock screen opens with any Enter press, so it protects nothing. The pointer follows the I2C touchpad and the arrow keys; whether the PS/2 mouse moves it was not checked. |
| `clip` (`clip <text>`, `clip`) | The clipboard: up to 4 KB, set from the command line, printed. Only the desktop's Terminal line puts anything in it; no editor or shell line can paste it. |
| `vt` (`vt 1` to `vt 4`) | Four screen buffers of text, changed by this command (not by Alt and a function key). All four share the one shell. |
| `keymap` (`keymap us`, `fr`, `de`) | Sets a variable that nothing reads: no key changes. |
| `theme` (`theme dark`, `amber`, `green`, `blue`) | Recolours every character on the screen once. What is written afterwards has the old colours. |

## Images and sound

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `mp3` (`mp3 <file>`) | Plays an MPEG-1 Layer III file (mono, stereo, joint stereo; 32, 44.1 or 48 kHz), changed to 48 kHz for the controller. Up, Down, `+`, `-`, `m` as in `play`, Esc ends. The tables and conventions of the long blocks were measured against FFmpeg before the code was written; the short-block bands are from the standard and were not measured, and the whole decoder has never been compared with FFmpeg's output. |
| `volume`, `mute` (`volume 70`, `volume +`, `mute`) | How loud the HD audio stream is, and silence: done in software when the stream is filled. |
| `shot` (`shot <file.png>`) | The framebuffer as a PNG (24-bit RGB, not compressed), up to 1280 by 1024, onto the mounted volume. |
| `record` (`record <file.wav>`) | Writes one second of silence as a WAV file. Nothing is recorded: there is no input path from a microphone. |
| `mixer` | Prints the volume and three numbers (bass, treble, balance). It changes nothing and takes no argument. |
| `tracks` | The names of the `.mp3` and `.wav` files of the current folder. |
| `bmpview`, `gifview` | The size in pixels of a BMP or GIF file, read from its header. No image is decoded or shown. |
| `flac` | Sample rate, channels and bits of a FLAC file, read from its header. Nothing is decoded. |

## Security and privacy

Read this table before relying on any of it. Several names promise more than
the code does; the rows say exactly what is there.

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `firewall` (`firewall on`, `firewall off`, `firewall allow tcp\|udp <port>`, `firewall deny tcp\|udp <port>`, `firewall`) | On: a connection this machine opens only to a port on the list (TCP 80, 443, 22 at the start); UDP only to a port on its list (53, 67, 68, 123, 546, 547), or in answer to a datagram that came in; ICMP and ICMPv6 out; on the wire only ARP, IPv4 and IPv6. Asked of every packet where it leaves (`netfilter.fd`, from the frame sender, the IPv4 sender and the IPv6 sender; every send path was checked to go through them, and the rules were checked on 30 sample packets in a Python model). Not run. Stops: inbound is not filtered; a TCP packet that is not a new connection leaves whatever its port; kernel code that calls the card itself is stopped only by the kill-switch. The lists are in memory, gone at reboot. |
| `killswitch` (`killswitch on`, `killswitch off`, `killswitch`) | On: the card's transmitter and receiver are stopped (the E1000's enable bits, the Realteks' command register) and every send is refused; who answered last is forgotten. Off: the mode there was before. Built after reading the emulator's models of the E1000 and the 8139; not run. |
| `macspoof` (`macspoof`, `macspoof reset`) | A random, locally administered address written into the card (the E1000's first receive-address register; the six address bytes of the RTL8168 and the 8139) and used by the stack from then on. The E1000 no longer takes every unicast frame, so frames to the old address are no longer taken. `reset` gives back the address there was when `macspoof` first ran. `privacy yes` in STARTUP.TXT does it at each start. Checked against the emulator's source; not run. The RTL8168 has no emulator model: its sequence is the Linux driver's, untried. |
| `pass` (`pass add <site> <user> <password> <master>`, `pass list <master>`) | A store of lines `site:user:password` in `PASS.FDB`, under a keystream derived from the master phrase (PBKDF2 with HMAC-SHA256, 1000 rounds). A four-byte mark at the start shows when the phrase is wrong. Stops: not authenticated (a changed byte inside a line changes that line in silence); `pass list` prints every password; every word is typed on the command line, in the open. |
| `sign` (`sign <file> <key>`) | SHA-256 of the key and the file's bytes together, printed as hex. Nothing is written, there is no `verify`, and it is not a signature anyone else can check. |
| `encrypt`, `decrypt` (`encrypt <file> <pass>`, `decrypt <file.ENC> <pass>`) | A file sealed with ChaCha20-Poly1305; the key from the passphrase by PBKDF2 (1000 rounds, the file's random 12-byte nonce as the salt); the tag is checked before anything is written. Files up to 1 MB. Output `<file>.ENC`, and `<name>.ENC.DEC` on the way back. |
| `ramwipe` | On a machine that goes on: every free page of the pool taken (and so zeroed) and given back, the 32 KB scratch area and the clipboard zeroed. Pages in use, the memory files and what was typed are kept. The full wipe runs by itself at power-off and at reset (see `poweroff`). Not run. |
| `shred` (`shred <file>`) | Rewrites a file with random bytes (up to 1 MB) and deletes it. The rewrite may land in new clusters and leave the old ones as they were. |
| `stripmeta` (`stripmeta <in.jpg> <out.jpg>`) | Copies a JPEG without its APP1 to APP15 segments (EXIF, XMP, ICC). Up to 2 MB. |
| `totp` (`totp <secret>`) | Six digits, HMAC-SHA256 over the number of 30-second steps since 1970, counted from the clock chip's date and time (taken as UTC). The hash is SHA-256, not the SHA-1 of most authenticators: it matches only an account set to SHA-256. The secret is given as raw letters, not as the base32 that services hand out. |
| `fim` | SHA-256 of each file of the current folder (its first 64 KB), printed. No snapshot is saved, so nothing is detected later. |
| `carve` (`carve <disk>`) | Reports JPEG, PNG, PDF and ZIP signatures in the first 4096 sectors of a disk. Nothing is recovered. |
| `panic` | Puts the volume away, wipes everything the kernel used (as `poweroff` does below), and powers off by ACPI. It is a typed command, not a hotkey. Not run. |
| `pwaudit` (`pwaudit <password>`) | Length, character classes, an estimate of the entropy, and whether the word is on a list of 30 common passwords. |
| `socks5` (`socks5 <proxy_ip> <port> <host> <dport>`) | Speaks to a SOCKS5 proxy: the greeting and a CONNECT request; prints the proxy's answer and closes. It tells whether a host can be reached through a proxy something else runs. No onion routing. |
| `wg` (`wg genkey`) | Prints a Curve25519 private key and its public key, in the form WireGuard's keys take. No tunnel is made. |
| `splitkey` (`splitkey <secret> <N> <K>`), `joinkey` (`joinkey <x> <hex> ...`) | Shamir's sharing over GF(256): a secret of up to 64 characters (no spaces) in N shares of which any K give it back. The shares are typed by hand. The arithmetic was checked in Python (300 reconstructions from any K shares in any order); the kernel code was not run. |
| `entropy` | 32 bytes: SHA-256 over the generator's output mixed with the timer's count. The generator reads the time stamp counter, so this is not hardware entropy; RDRAND, RDSEED and the TPM are not read. |
| `tpm` | Says whether a device answers at 0xFED40000 and prints its vendor and device ids. Nothing else is asked of it. |
| `strace` (`strace on`, `strace off`) | Prints the number and first two arguments of every system call a ring-3 program makes. |

## Power

`power.fd` is being worked on by a second session; these rows say what is in
the file today.

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `battery` | Battery percentage and state, AC, lid and thermal zone, read from ACPI by the usual method names (`_BST`, `_BIF`, `_PSR`, `_LID`, `_TMP`). On a machine whose tables use other names, "not reported". |
| `sleep`, `suspend` | Puts the volumes away and tries ACPI S3, with a wake vector set. Written by the second session. |
| `poweroff`, `reboot` | Put the volumes away, call `\_PTS` when the tables are loaded, then the ACPI call. Before the machine goes, everything the kernel used is wiped (`ramwipe.fd`: the card stopped, the memory files deleted, every free page of the pool taken, the clipboard and 63 named buffers, about 7.3 MB; interrupts off meanwhile). Not reached: pages still in use, the two heaps, kernel threads' stacks, memory the firmware used. This runs for every way of going off, the kernel's own `poweroff` included, because it is in `acpi.fd`. Slows a power-off by the time the free pages take. Not run. They replace the kernel's earlier `poweroff` and `reboot`. |

## Network

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `lanscan` | Prints the ARP cache: the hosts pinged so far. It scans nothing. |
| `portcheck` (`portcheck <ip> <port>`) | One TCP connection attempt, and "open" or "closed". |
| `ssh` (`ssh <ip> [port]`) | Opens TCP, sends a banner line, prints what comes back. No key exchange, no login, no shell. |
| `ssh2` (`ssh2 <ip> [port]`) | Exchanges SSH-2.0 identification lines, sends a `KEXINIT` proposal (curve25519-sha256, chacha20-poly1305), and reads the length and type of the reply. No key is agreed, nothing is encrypted, no authentication, no terminal. |
| `chat` (`chat <ip> <port>`) | Lines typed and lines received over a plain TCP connection. Esc closes it. |
| `pop3` (`pop3 <ip> <port> <user> <pass>`) | Plain POP3: `USER`, `PASS`, `STAT`, `QUIT`, each answer printed. **The password travels unencrypted.** No IMAP, no TLS. |
| `rss` (`rss <file.xml>`) | The `<title>` entries of a feed file on the disk. Nothing is fetched. |
| `torrent` (`torrent <file.torrent>`) | Tracker, name and length from a torrent file. No peers, no download. |
| `sniff` (`sniff <out.pcap>`) | Writes the 24-byte header of a libpcap file. No packet is captured. |
| `traceroute` (`traceroute <ip>`) | Three ICMP echoes and the time each took. No hop by hop: the time to live is not varied. |
| `socksd` (`socksd [port]`) | A SOCKS5 relay for IPv4 CONNECT, one connection at a time, on port 1080 by default; Esc stops it. |
| `echosrv` (`echosrv [port]`) | A TCP echo server, one connection at a time; Esc stops it. |
| `udpsend` (`udpsend <ip> <port> <message>`) | One UDP datagram. |
| `wol` (`wol <AA:BB:CC:DD:EE:FF>`) | A Wake-on-LAN magic packet, 102 bytes, through the E1000 send path. Refused while the firewall or the kill-switch is on (it is not IP or ARP). |
| `share` (`share [port]`) | Answers every TCP connection with one fixed line of text. No file is served. |
| `bookmarks` (`bookmarks add <url>`, `bookmarks`) | A list in `BOOKMARKS.TXT`. No command reads it. |
| `ifconfig` | Whether the stack is up, and the six MAC bytes in memory. No address, mask or gateway. |
| `arpclear` | Empties the ARP cache. |
| `adblock` (`adblock on`, `off`) | A flag that nothing reads. |
| `bright` (`bright 70`) | Stores a number. Nothing reaches the display. |
| `cpuinfo` | Memory figures and the ACPI thermal reading. No CPU identification, no frequency. |
| `usbnet` | Always says that there is no adapter. A stub: no USB Ethernet is written. |
| `wifi` | Finds a Realtek Wi-Fi device on the PCI bus, maps its registers and prints two of them. No firmware is loaded, nothing is scanned or joined. |
| `touchpad` | Probes the Intel and AMD I2C controllers for an I2C-HID touchpad and says what it found. Movement from it reaches only the desktop's pointer. |

## Reading, writing, reference

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `read` (`read <file>`) | A pager (Up, Down, Space, q) for a text file. For a PDF it shows the strings it finds in parentheses: nothing comes out of a compressed stream. Markdown gets no formatting. |
| `browse` (`browse [address]`) | A browser on the graphics screen (a framebuffer of 320 to 1024 pixels each way; without one it says so). Fetches a page into memory (`https://` through the TLS client, `http://` by plain HTTP of its own, a name without a way from the volume mounted), lays it out (text, headings, lists, tables, links, rules, quotations, program text, JPEG and PNG images in their places), and draws it a screen at a time: Down/Up, PageDown/PageUp and Space, Home/End; Tab or Right and Left choose a link, Enter follows it, Backspace or B goes back, F forward, U asks for an address (without a way it is taken to be on the Web), R fetches again, H is the browser's own page, Esc leaves. Built on December 1, late; **not run**. Checked only in a Python model of the layout (a written page, a broken one, one generated of 485 KB). Stops: no JavaScript, style sheets, forms, frames, video, mouse, cookies or tabs; characters beyond ASCII are written as their nearest ASCII; GIF, BMP and SVG images show as a box with their alternate text; at most 12 images and 2 MB a page; addresses of at most 2 KB and hosts of at most 60 characters (the TLS client's limit); the history is in memory, gone at exit; HTTP error pages are shown as they are with their status in the bar. The fingerprint is the same for every user (one user agent, one client). |
| `csv` (`csv <file.csv>`) | The first 32 KB of a file in columns of 14 characters, 24 rows. |
| `calc` (`calc <expression>`) | Whole numbers, `+ - * / % ( )`, and `0x` for hexadecimal. |
| `repl` | Expressions of whole numbers with 26 variables (`a` to `z`): `let a = 5`, `a * 3 + 1`. Not the Fid language. |
| `budget` (`budget add +100 pay`, `budget add -25 food`, `budget`) | A ledger in `BUDGET.TXT` with its balance. |
| `pomodoro` (`pomodoro [minutes]`) | A countdown of 25 minutes by default, a tone at the end, Esc cancels. |
| `journal` (`journal add <text>`, `journal`) | `JOURNAL.TXT`, each line with the date and time. Plain text. |
| `todo` (`todo add <text>`, `todo`) | `TODO.TXT`, one line per task. No priority, no date. |
| `contacts` (`contacts add <name phone email>`, `contacts`) | `CONTACTS.TXT`, one line per contact. **Plain text, not encrypted.** |
| `convert` (`convert <n> <from> <to>`) | km and miles, kg and pounds, Celsius and Fahrenheit, GB, MB and KB, in whole numbers. |
| `manual` | A list of commands by area. |
| `cal` | The month's calendar, today marked with `*`. The date is unpacked from the clock's two words as `clock.fd` writes them, and the weekday table was checked against 3000 dates in Python; the command itself has not been run. |
| `timer` (`timer <seconds>`) | A countdown of up to an hour, a tone at the end, Esc cancels. |
| `typing`, `worldclock`, `morse` | Words per minute on one sentence; the time in five zones with fixed offsets (no summer time); Morse for letters. |
| `base64`, `hexenc`, `urlenc` (`base64 enc <text>`, `dec`) | Encoded and decoded on the command line. |
| `rot13` (`rot13 <text>`) | Letters moved by thirteen. |
| `crc32`, `adler32`, `fnv1a` (`crc32 <file>`) | Three checksums of a file, read in pages of 4 KB. |
| `uuid` | A version 4 UUID from the generator. |
| `pwgen` (`pwgen [len]`) | A password from 67 characters (no 0, O, 1, l, I), 16 by default. As random as the generator is, which reads the time stamp counter. |
| `passphrase` | Five words drawn from a list of sixteen: about 20 bits. A demonstration, not a passphrase to use. |
| `ini` (`ini <file> <key>`) | The value of `key=value` in a text file, the first 16 KB. |
| `ascii` | The printable ASCII characters with their numbers. |
| `bits`, `prime`, `gcd`, `fib`, `stats`, `ipcalc`, `chmod_calc`, `httpcode`, `portinfo`, `bmi`, `dice` | Number and text tools: binary form; factors; greatest common divisor and least common multiple; Fibonacci; count, sum, mean, minimum and maximum; IPv4 network, mask, broadcast and host count; Unix permission bits from an octal; eleven HTTP status codes; eleven well-known ports; body mass index; `dice 2d6`. |

## System, diagnostics, development

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `sysreport` | Memory, disks, USB, audio, the touchpad, the firewall flags and the battery, on the screen. Saves no file. |
| `triage` | `sysreport`, `cpuinfo` and `efiboot` one after the other. |
| `efiboot` | Looks for `EFI/BOOT/BOOTX64.EFI` on the volume mounted and checks that it begins with `MZ`. Nothing is repaired. |
| `tasks`, `top` | Memory as a bar, and the process table read at offsets that were not checked against `sched.fd`. Redrawn after a key. `k` zeroes a table slot without telling the scheduler: do not press it on a process that matters. |
| `pixeltest` | Fills the framebuffer with red, green, blue, white, black; a key moves on, Esc leaves. |
| `keytest` | The scancode and character of each key pressed. Esc leaves. |
| `audiotest` | Three tones: 440, 880, 1320 Hz. |
| `uptime`, `uname`, `hostname` (`hostname [name]`) | Time since boot in days, hours, minutes, seconds; a line about the system; the name of the machine, kept until reboot. |
| `banner` (`banner <text>`), `countdown` (`countdown <sec> [message]`), `stopwatch` | A framed line of capitals; a countdown that ends with the message and a tone; a stopwatch where Space marks a lap and Esc ends. |
| `diskbench` (`diskbench <disk>`) | Reads 2 MB of a disk and gives KB/s. |
| `elfinfo` (`elfinfo <file>`) | The header of an ELF64 file and its loadable segments. |
| `jsonfmt` (`jsonfmt <file.json>`) | Prints JSON with line breaks and indentation, the first 32 KB. It does not check that the JSON is well formed. |
| `rg` (`rg <pattern> <file>`) | Lines that match a small pattern language: `^`, `$`, `.`, `*`. |
| `bpatch` (`bpatch <file> <offset_hex> <byte_hex>`) | Changes one byte of a file, up to 1 MB, and writes it back. |
| `minicom` | A terminal on the serial port COM1 (0x3F8): what comes in is printed, what is typed goes out, Esc leaves. The port is not configured. |
| `mempeek` (`mempeek <hex_addr>`) | 128 bytes of memory as hex. An address that is not mapped ends the command with a fault. |
| `pkg` (`pkg verify <file.fpkg> <key>`, `pkg install ...`) | Checks a package's HMAC-SHA256 against the key given and, with `install`, writes its one payload file onto the volume. The key is a shared secret typed on the command line, not a public-key signature. |
| `git` (`git status`, `git hash <file>`) | Prints `.git/HEAD`; prints a file's blob hash as Git defines it, with SHA-256. Not a Git client: nothing is cloned, committed or pushed. |
| `hex` (`hex <file>`) | A hex viewer (Up, Down, Esc). F2 writes the unchanged buffer back: nothing can be edited. |
| `vt` | See "Home screen, desktop, guides". |

## Games and effects

| Command | What it does, and where it stops |
|---------|----------------------------------|
| `games2` | 2048, played with the arrows. |
| `tictactoe`, `guess`, `rps` | Noughts and crosses against the first free square; guess a number from 1 to 100; rock, paper, scissors. |
| `mandelbrot` | The fractal on the framebuffer, 32 colours; any key leaves. Slow: each pixel is computed in software. |
| `matrix` | Green characters at random places for 30 seconds. |
| `metronome` (`metronome <bpm>`), `piano` | A tone at the given rate (40 to 240); keys `A S D F G H J K` as the notes from C4. |
| `nato`, `quote` | The NATO alphabet for a word; one of five quotations. |
