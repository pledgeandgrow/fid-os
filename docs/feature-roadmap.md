# Fides OS — Feature Roadmap (150 items)

Status of each line, as written in the code on 2026-12-01:

- `[x]` written, and it does what the line says
- `[~]` partly there: the note says what exists and what is missing
- `[ ]` not built, or only a name

Nothing on this list has been run in QEMU or on real hardware, unless its note
says otherwise. Several `[~]` items are commands whose names promise more than
they do (`firewall`, `macspoof`, `record`, `share`): read the notes before
relying on them.

## 1. Desktop, UI & Window Management (1–10)
- [~] 1. Real movable/resizable windows in `desktop.fd` — `desktop` draws four windows and brings the focused one to the front (Tab, or a click on the taskbar). The `[-] [+] [X]` buttons are drawn but do nothing; no window can be dragged or resized.
- [~] 2. Graphical File Manager window — the Files window lists the first 8 names of the current folder; nothing in it is clickable. The text-mode `files` command is the browser.
- [~] 3. Graphical Terminal window — a line can be typed in it, and Enter copies the line to the clipboard. No command is run.
- [~] 4. System tray / taskbar — four fixed tabs and the clock. No battery, volume or network indicator.
- [~] 5. Right-click context menu — a menu opens (Copy Term, Paste Clip, Wallpaper, HiDPI, Virt Kbd, Lock Screen), but clicking an entry does nothing; the same actions are on keys (W, H, K, L). No Copy / Paste / Rename / Delete / Properties.
- [~] 6. Wallpaper picker — W cycles four solid colours. No image can be loaded.
- [~] 7. Screen lock — L covers the screen, and any Enter press uncovers it. There is no passphrase and no idle timer; it is not a security control.
- [~] 8. Global clipboard — `clip <text>` stores up to 4 KB and `clip` prints it; the desktop's Enter copies its line there. The editor, reader, browser and the shell's line cannot paste it.
- [ ] 9. On-screen virtual keyboard — three key rows are drawn in a window; clicks on them do nothing.
- [x] 10. HiDPI / font-size scaling — H in `desktop` switches its own text between 1x and 2x.

## 2. Everyday Apps & Media (11–20)
- [ ] 11. Audio recorder — `record <file.wav>` writes one second of silence (48 kHz, 16-bit). Nothing is taken from a microphone.
- [ ] 12. Sound mixer / equalizer — `mixer` prints the volume and three numbers; it changes nothing and takes no arguments.
- [ ] 13. Music player UI — `tracks` lists the .mp3 and .wav names of the current folder (`music` is the kernel's own command, a melody; a `music` of this batch hid it and was renamed). No playlist, progress, shuffle, repeat or ID3.
- [ ] 14. Image gallery & photo editor — not built.
- [ ] 15. BMP & GIF decoder — `bmpview` and `gifview` print a file's size in pixels; no image is decoded or shown.
- [ ] 16. FLAC / OGG decoder — `flac` prints the sample rate, channels and bits read from the header; nothing is decoded. No OGG.
- [~] 17. Contacts — `contacts add ...` appends a line to CONTACTS.TXT and `contacts list` prints it. Plain text, not encrypted.
- [~] 18. To-Do list — `todo add ...` appends a line to TODO.TXT and `todo list` prints it. No priorities, no due dates.
- [x] 19. Unit converter — `convert <val> <from> <to>`: km/mi, kg/lb, c/f, gb/mb/kb, whole numbers only.
- [~] 20. Games pack — `games2` plays 2048. No Tetris, Minesweeper, Chess or Checkers.

## 3. Privacy, Security & Forensics (21–30)
- [x] 21. Key derivation for `encrypt`/`decrypt` and `pass` — PBKDF2 with HMAC-SHA256, 1000 rounds (the file's 12-byte nonce as the salt for `encrypt`, a fixed salt for `pass`). `pass` itself is a weak store: lines under a keystream, not authenticated, and `pass list` prints every password.
- [~] 22. Firewall & kill-switch in `net.fd` — built on December 1, evening, not run. `netfilter.fd` is asked of every packet where it leaves (the frame sender, the IPv4 sender, the IPv6 sender; every send path was checked to go through them, and the rules on 30 sample packets in a Python model). On: a connection this machine opens only to a listed port, UDP only to a listed port or in answer, ICMP out. The kill-switch stops the card's transmitter and receiver. Not there: inbound filtering; a TCP packet that is not a new connection leaves whatever its port.
- [~] 23. MAC spoofing in the NIC drivers — built on December 1, evening, not run. `macspoof` writes the address into the card (the E1000's receive-address register, which the card now goes by because it no longer takes every unicast frame; the six address bytes of the RTL8168 and the 8139); `privacy yes` in STARTUP.TXT does it at each start. The RTL8168 has no emulator model: its sequence is the Linux driver's, untried.
- [~] 24. RAM wipe on shutdown — built on December 1, evening, not run. `ramwipe.fd` runs at every power-off and reset and at `panic`: the card stopped, the memory files deleted, every free page of the pool taken, the clipboard and 63 named buffers wiped. Not reached: pages in use, the heaps, kernel threads' stacks, memory the firmware used; and zeroed is not gone.
- [~] 25. File shredder — `shred <file>` rewrites the file with random bytes (up to 1 MB) and deletes it. The rewrite may land in new clusters and leave the old ones as they were.
- [x] 26. EXIF stripper — `stripmeta <in.jpg> <out.jpg>` drops the APP1–APP15 segments (EXIF, XMP, ICC).
- [~] 27. TOTP — `totp <secret>`: six digits, HMAC-SHA256 over the steps of 30 s counted from the clock chip's date and time (taken as UTC; repaired by the second session on December 1). SHA-256, not the SHA-1 of most authenticators, and the secret is raw letters, not base32: it matches only an account set to SHA-256.
- [~] 28. File integrity — `fim` hashes the files of the current folder and prints the digests. No snapshot is saved or compared.
- [~] 29. File carver — `carve <disk>` reports JPEG, PNG, PDF and ZIP signatures in the first 4096 sectors (2 MB). Nothing is recovered.
- [ ] 30. Steganography — not built.

## 4. Filesystems, Storage & Recovery (31–40)
- [~] 31. Full ext4 write — built by the second session on December 1 and wired through `rofs.fd`: a file or folder can be made, written, renamed and deleted (`ext4_make_file`, `ext4_make_dir`, `ext4_write_at`, `ext4_delete`, `ext4_delete_tree`, `ext4_rename`). Not run by this session; README and `docs/roadmap.md` still describe ext4 as read-only at the level run.
- [ ] 32. NTFS write — not built.
- [~] 33. ISO-9660 — `isoinfo <file.iso>` prints the volume id and size. No browsing.
- [~] 34. TAR — `untar <file.tar>` extracts the plain files of a ustar archive up to 2 MB. No directories, no gzip.
- [ ] 35. Disk image loopback mount — not built.
- [~] 36. Bad-sector scanner — `badblocks <disk>` reads the first 8192 sectors (4 MB).
- [ ] 37. GPT partition editor — not built. `gptinfo <disk>` prints three header fields; `parted` makes and removes MBR partitions only.
- [ ] 38. Encrypted persistent partition — not built.
- [~] 39. Sync — `sync <src> <dst>` copies one file when the destination is missing or has another size.
- [~] 40. Disk usage — `du` lists the files of the current folder with their sizes. Folders are not entered.

## 5. Networking, Hardware & Developer Tools (41–50)
- [ ] 41. `keymap` in `keyboard.fd` — not built. `keymap fr|de` changes a variable that nothing reads.
- [~] 42. Live fetch in `browse` — built on December 1, late, **not run**: `browse [address]` fetches a page (https through the TLS client, http, or a file), lays it out with its links and images, and follows links (`webget.fd`, `webdoc.fd`, `browser.fd`; the layout checked in a Python model). Not there: forms, cookies, a history kept from one run to the next, characters beyond ASCII. `bookmarks add|list` keeps a list in BOOKMARKS.TXT that the browser does not read.
- [ ] 43. USB Ethernet — not built. `usbnet` is a stub that always says there is no adapter.
- [ ] 44. NTP — not built.
- [ ] 45. LAN file server — not built. `share [port]` answers every connection with one fixed line of text.
- [ ] 46. DNS cache & hosts blocker — not built. `adblock on|off` sets a flag that nothing reads.
- [ ] 47. SSH-2.0 transport — not built. `ssh <ip> [port]` opens TCP, sends a banner line and prints what comes back.
- [ ] 48. Backlight control — not built. `bright <0-100>` stores a number; nothing reaches the hardware.
- [ ] 49. CPU info — not built. `cpuinfo` prints memory figures and the ACPI thermal reading; no CPUID, no frequency.
- [ ] 50. Script runner — not built (there is no `run` command).

## 6. Window Manager, Graphics & Accessibility (51–60)
- [ ] 51. TrueType / anti-aliased vector font renderer
- [ ] 52. Window snapping & tiling layouts (left/right half, quad split)
- [ ] 53. Multi-monitor / external HDMI/DP framebuffer output
- [ ] 54. Drag-and-drop files between desktop windows
- [ ] 55. Notification center & toast popups (USB plug-in, low battery, copy done)
- [ ] 56. Quick launcher / command palette (`Ctrl+Space` fuzzy search for apps & files)
- [ ] 57. Screen magnifier / zoom lens (accessibility)
- [ ] 58. High-contrast & colorblind-safe UI palettes
- [ ] 59. Animated boot splash screen with progress bar
- [ ] 60. Screen recorder (capture framebuffer frames to MJPEG/AVI)

## 7. Productivity & Office Suite (61–70)
- [ ] 61. Full spreadsheet app with formulas (`SUM`, `AVG`, `MIN`, `MAX`, cell references)
- [ ] 62. Rich text / Markdown live-preview editor
- [ ] 63. Presentation / slide deck viewer (`.fdeck` / Markdown slides)
- [x] 64. Personal finance / budget ledger (`budget [add <+/-amt> <note>|list]`) — running balance saved in `BUDGET.TXT`.
- [x] 65. Pomodoro focus timer (`pomodoro [min]`) — live countdown with Esc cancel and HDA tone.
- [ ] 66. Offline dictionary / thesaurus lookup
- [ ] 67. Scientific & programmer calculator (trig, log, bitwise, IEEE-754 float)
- [ ] 68. Mind-map / outline note tree viewer
- [~] 69. Daily journal (`journal [add <entry>|list]`) — RTC date-stamped entries saved to plain-text `JOURNAL.TXT` (not encrypted).
- [ ] 70. QR code generator (display URL/Wi-Fi/text as QR on framebuffer)

## 8. Media, Creative & Audio (71–80)
- [ ] 71. Pixel-art / raster paint app (`paint`) with brush, fill, shapes, PNG export
- [ ] 72. SVG vector icon & diagram renderer
- [ ] 73. Full FLAC lossless audio decoder (rice coding + LPC + fixed predictors)
- [ ] 74. OGG Vorbis / Opus audio decoder
- [ ] 75. MIDI synthesizer & `.mid` player (software FM/wavetable synth to HDA)
- [ ] 76. Audio waveform visualizer & spectrum analyzer during playback
- [ ] 77. Podcast / audiobook player with bookmark & resume-position saving
- [ ] 78. Photo slideshow with Ken Burns pan/zoom & EXIF caption overlay
- [ ] 79. Basic video player (MJPEG / raw YUV / GIF animation with frame pacing)
- [ ] 80. Batch image resizer & format converter (JPEG/PNG/BMP)

## 9. Privacy, Anonymity & Cryptography (81–90)
- [~] 81. Tor / onion routing — not built as such. `socks5 <proxy_ip> <port> <host> <dport>` makes the SOCKS5 greeting and a CONNECT request, prints the proxy's answer, and closes: it tells whether a host is reachable through a SOCKS5 proxy that something else has to run.
- [~] 82. WireGuard — `wg genkey` prints a Curve25519 private key and its public key, in the form WireGuard's keys take. No tunnel, handshake or BLAKE2s.
- [ ] 83. DoH / DoT — not built: the TLS client has no call that returns a response body.
- [ ] 84. OpenPGP — not built: the kernel can verify RSA signatures but cannot sign or generate keys (`sign` is a keyed SHA-256 printed as hex, which is not OpenPGP).
- [x] 85. Shamir's Secret Sharing — `splitkey <secret> <N> <K>` (a secret of up to 64 characters, without spaces) and `joinkey <x> <hex> ...`, over GF(256). The arithmetic was checked in Python (300 reconstructions from any K of N shares, in any order); the kernel code has not run.
- [ ] 86. Hardware entropy mixer — not built. `entropy` prints a hash of the generator's output and the timer's count; the generator is itself read from the time stamp counter, so this is not hardware entropy, and RDRAND, RDSEED and the TPM are not read.
- [~] 87. TPM 2.0 — `tpm` says whether a device answers at 0xFED40000 and prints its vendor and device ids. No PCR measurement, no unsealing.
- [~] 88. Panic — `panic` (a typed command) puts the volume away, wipes everything the kernel used (as `poweroff` does: `ramwipe.fd`), then powers off. The Ctrl+Alt+Backspace hotkey is not wired; pages in use, the heaps and kernel stacks are not wiped.
- [ ] 89. Decoy / hidden vault — not built.
- [~] 90. Password auditor — `pwaudit <password>`: length, character classes, an entropy estimate, and a check against a 30-word list of common passwords. Not a breach corpus.

## 10. Networking & Communications (91–100)
- [~] 91. Full SSH-2.0 interactive client — `ssh2 <ip> [port]` exchanges SSH-2.0 banners and RFC 4253 `SSH_MSG_KEXINIT` packets (proposing `curve25519-sha256` + `chacha20-poly1305@openssh.com`); `NEWKEYS`, encrypted transport, auth, and PTY are not yet built.
- [ ] 92. SFTP / SCP secure file transfer client (depends on encrypted SSH-2.0 transport)
- [~] 93. IRC / Matrix / plain-TCP chat client — `chat <ip> <port>` is an interactive plain-TCP / IRC line client over `tcpstream.fd` (Esc disconnects). No Matrix.
- [~] 94. Email client (IMAP/POP3 read + SMTP send with TLS) — `pop3 <ip> <port> <user> <pass>` speaks plain-TCP POP3 (`USER`/`PASS`/`STAT`/`QUIT`); no IMAP or TLS POP3S.
- [~] 95. RSS / Atom feed reader — `rss <file.xml>` parses `<title>` entries from a local RSS/Atom XML file. No automatic fetching.
- [~] 96. BitTorrent lightweight client — `torrent <file.torrent>` parses bencoded tracker, name, and length; no peer wire or downloading.
- [~] 97. Packet sniffer / Wireshark-lite — `sniff <out.pcap>` writes a valid 24-byte libpcap v2.4 Ethernet header; live packet capture into the file is not wired.
- [~] 98. Traceroute & MTR-style hop latency monitor — `traceroute <ip>` sends 3 ICMP Echo probes and prints approximate RTT; per-hop TTL=1..30 is not yet parameterized in `ipv4_send`.
- [x] 99. Wake-on-LAN magic packet sender — `wol <AA:BB:CC:DD:EE:FF>` sends a 102-byte magic packet (EtherType `0x0842`) via `e1000_send_frame`.
- [~] 100. Dynamic port forwarding / local SOCKS5 proxy — `socksd [port]` is a local SOCKS5 TCP relay for IPv4 `CONNECT` (default port 1080, Esc stops).

## 11. Hardware & Drivers (101–110)
- [ ] 101. Full Realtek RTL8852BE Wi-Fi 6 driver (firmware load + 802.11ax + WPA2/WPA3)
- [ ] 102. Intel Wi-Fi (`iwlwifi` AX200/AX210/BE200) driver
- [ ] 103. Bluetooth HCI over USB (keyboards, mice, audio)
- [ ] 104. USB Audio Class (UAC1/UAC2) for USB-C headsets & DACs
- [ ] 105. USB Video Class (UVC) webcam capture
- [ ] 106. SD / microSD card reader driver (SDHCI PCIe)
- [ ] 107. Thunderbolt / USB4 hot-plug & PCIe tunneling support
- [ ] 108. ACPI S3 Suspend-to-RAM & lid-close sleep/wake
- [ ] 109. CPU frequency scaling (AMD P-State / Intel HWP power-saver vs performance)
- [ ] 110. Fan speed & thermal profile control (quiet / balanced / full)

## 12. Filesystems, Storage & Backup (111–120)
- [ ] 111. Btrfs read-only support (rescue modern Linux/SteamOS installs)
- [ ] 112. APFS read-only support (rescue macOS drives)
- [ ] 113. ZFS read-only pool inspector
- [ ] 114. LUKS2 / BitLocker volume header inspector & unlock support
- [ ] 115. Software RAID-0/1/5 read-only assembly (mdadm)
- [ ] 116. Deduplicating encrypted backup snapshots (Restic-style)
- [ ] 117. Smart disk-to-image compressor (`clonez` with deflate/zstd)
- [ ] 118. File-system checker & repair (`fsck` for FAT32 and exFAT)
- [ ] 119. Undelete tool for FAT32 / exFAT (recover recently deleted entries)
- [ ] 120. Network drive mount (SMB/CIFS or NFS client)

## 13. Diagnostics, Recovery & Forensics (121–130)
- [ ] 121. Full memory stress test (walking ones, Rowhammer, address-line patterns)
- [ ] 122. CPU stress & thermal throttling benchmark
- [x] 123. GPU / display dead-pixel & color tester (`pixeltest`) — cycles full-screen R/G/B/W/B on 32-bpp framebuffer.
- [x] 124. Keyboard tester (`keytest`) — prints live scancode hex and ASCII for every key pressed.
- [x] 125. Audio frequency-sweep tester (`audiotest`) — plays 440 -> 880 -> 1320 Hz via `hda_tone`.
- [ ] 126. Battery wear-level & discharge-curve analyzer
- [ ] 127. Windows Registry hive reader (offline password/key/config recovery)
- [ ] 128. UEFI NVRAM boot-order editor (`efibootmgr`)
- [ ] 129. Live disk hex-editor with GPT/MBR/FAT/ext4 structure templates
- [x] 130. Automated PC triage (`triage`) — runs `sysreport`, `cpuinfo`, and `efiboot` in one command.

## 14. Developer & Power-User Tools (131–140)
- [~] 131. Interactive Fid REPL / mini-compiler on-device — `repl` is an interactive integer expression & 26-variable (`a..z`) REPL; not a Fid compiler.
- [~] 132. x86-64 disassembler & ELF inspector — `elfinfo <file>` parses ELF64 headers and `PT_LOAD` program headers. No x86-64 disassembler yet.
- [~] 133. Built-in Git client — `git status` inspects `.git/HEAD` and `git hash <file>` computes the Git blob SHA-256 object hash; HTTPS clone/push is not built.
- [~] 134. JSON / YAML / TOML formatter & query tool — `jsonfmt <file.json>` pretty-prints JSON. No YAML/TOML or `jq` query language.
- [x] 135. Regular-expression search engine (`rg-lite`) — `rg <pattern> <file>` supports `^`, `$`, `.`, `*` with line numbers.
- [~] 136. Binary patcher & `bsdiff` / `bspatch` — `bpatch <file> <off_hex> <byte_hex>` patches a byte in a binary file. No `bsdiff`/`bspatch`.
- [x] 137. Serial console terminal (`minicom`) — interactive COM1 (`0x3F8`) serial terminal (Esc exits).
- [~] 138. Process debugger & register/memory inspector — `mempeek <hex_addr>` dumps 128 bytes of mapped memory as hex; no breakpoints or register stepping.
- [x] 139. System call tracer (`strace on|off`) — live syscall logging inside `user.fd`'s `syscall()` dispatcher (`[strace] nr=... a1=... a2=...`).
- [~] 140. Package / app bundle manager — `pkg <verify|install> <file.fpkg> <key>` verifies HMAC-SHA256 signed `.fpkg` bundles and installs the payload via `fs_write_file`.

## 15. Games, Education & Extras (141–150)
- [ ] 141. Playable Tetris on framebuffer
- [ ] 142. Playable Minesweeper (mouse + keyboard)
- [ ] 143. Playable Chess with simple minimax AI opponent
- [ ] 144. Playable Breakout / Pong / Space Invaders arcade pack
- [ ] 145. Chip-8 / Game Boy (GB) emulator for retro ROMs on the stick
- [x] 146. Typing speed & accuracy trainer (`typing`) — computes WPM and accuracy %.
- [ ] 147. Flashcard / spaced-repetition study app (Anki-lite)
- [x] 148. World clock (`worldclock`) — prints UTC, New York, Paris, Dubai, and Tokyo from RTC.
- [x] 149. Morse code encoder (`morse <text>`) — International Morse code output.
- [x] 150. Built-in offline manual (`manual`) — categorized Fides OS command reference.

---

## 16. Shell & Text Processing Utilities (151–165)
- [x] 151. `wc <file>` — count lines, words, and bytes
- [x] 152. `head <file> [n]` — print first N lines (default 10)
- [x] 153. `tail <file> [n]` — print last N lines (default 10)
- [ ] 154. `sort <file>` — sort lines alphabetically
- [ ] 155. `uniq <file>` — filter adjacent duplicate lines
- [x] 156. `tr <c1> <c2> <file>` — translate a character in a file
- [ ] 157. `cut <delim> <field> <file>` — extract a column from delimited text
- [x] 158. `rev <file>` — reverse characters on each line
- [x] 159. `nl <file>` — print file with line numbers
- [x] 160. `strings <file>` — extract printable ASCII strings (>= 4 chars) from a binary file
- [x] 161. `hexdump <file> [len]` — non-interactive hex + ASCII dump
- [x] 162. `cmp <file1> <file2>` — byte-by-byte compare reporting first differing offset
- [ ] 163. `split <file> <kb>` — split a large file into numbered chunks
- [ ] 164. `join <out> <p1> <p2>` — concatenate files into one output file
- [ ] 165. `tee <file>` — echo text to both console and a file

## 17. Encoding, Hashing & Data Formats (166–180)
- [x] 166. `base64 <enc|dec> <text>` — Base64 encoder and decoder
- [x] 167. `hexenc <enc|dec> <text>` — Hex string encoder and decoder
- [x] 168. `urlenc <enc|dec> <text>` — URL percent-encoding tool
- [x] 169. `rot13 <text>` — ROT13 cipher utility
- [x] 170. `crc32 <file>` — IEEE 802.3 CRC-32 checksum of a file
- [x] 171. `adler32 <file>` — Adler-32 checksum of a file
- [x] 172. `fnv1a <file>` — 64-bit FNV-1a hash of a file
- [x] 173. `uuid` — generate a random RFC 4122 v4 UUID
- [x] 174. `pwgen [len]` — generate a random strong password (letters, digits, symbols)
- [x] 175. `passphrase` — 5-word Diceware-style passphrase generator
- [x] 176. `ini <file> <key>` — read a key from an `.ini` / `.conf` file
- [~] 177. `env [set|get|list]` — the kernel's shell already keeps variables (`vars`, run in QEMU; `docs/roadmap.md`). No `env` command was added.
- [ ] 178. `alias [name=cmd]` — command alias table
- [~] 179. `history` — the kernel's shell already keeps a command history (`docs/roadmap.md`). No `history` command was added.
- [x] 180. `ascii` — print compact 32..126 ASCII reference table

## 18. File, Disk & Rescue Helpers (181–195)
- [ ] 181. `tree [depth]` — indented directory tree listing
- [x] 182. `stat <file>` — show file size and ref
- [x] 183. `cp <src> <dst>` — same-volume file copy (up to 1 MB)
- [ ] 184. `touch2 <file>` — create empty file (shell already has `touch`)
- [x] 185. `truncate <file> <bytes>` — shrink a file to N bytes
- [x] 186. `mkzero <file> <kb>` — create a zero-filled test file of N KB
- [x] 187. `mkrand <file> <kb>` — create a random-filled test file of N KB
- [x] 188. `mbrdump <disk>` — decode all 4 MBR partition entries (bootable, type, LBA, size)
- [x] 189. `secpeek <disk> <lba>` — hex dump of a 512-byte disk sector
- [x] 190. `secfind <disk> <text>` — search first 2048 sectors for an ASCII string
- [ ] 191. `label <disk> <part>` — read volume label from FAT32 / exFAT boot sector
- [x] 192. `disksum <disk> [sectors]` — SHA-256 of the first N sectors of a disk
- [ ] 193. `fatinfo` — print mounted FAT32 BPB geometry
- [ ] 194. `exfatinfo` — print mounted exFAT geometry
- [ ] 195. `fsckfat` — read-only FAT32 cluster-chain & cross-link checker

## 19. Math, Science & Programmer Tools (196–210)
- [ ] 196. `base <val> <from_base> <to_base>` — convert between bases 2, 8, 10, 16
- [x] 197. `bits <val>` — show binary bits, popcount, hex
- [x] 198. `prime <n>` — primality test & prime factorization
- [x] 199. `gcd <a> <b>` — greatest common divisor & least common multiple
- [x] 200. `fib <n>` — Fibonacci sequence generator
- [x] 201. `stats <n1 n2 ...>` — count, sum, mean, min, max of integer list
- [x] 202. `ipcalc <ip> <cidr>` — IPv4 subnet mask, network, broadcast, host count
- [x] 203. `chmod_calc <octal>` — decode Unix `rwxr-xr-x` permission bits
- [ ] 204. `errno <n>` — lookup standard POSIX errno descriptions
- [x] 205. `httpcode <n>` — lookup HTTP status code meanings
- [x] 206. `portinfo <n>` — lookup well-known TCP/UDP service ports
- [ ] 207. `color <hex>` — preview a 24-bit RGB color swatch on the framebuffer
- [x] 208. `bmi <kg> <cm>` — quick BMI calculator
- [ ] 209. `loan <principal> <rate> <months>` — simple monthly payment estimator
- [x] 210. `dice <NdM>` — tabletop dice roller (e.g. `2d6`, `1d20`)

## 20. Networking, System & Diagnostics (211–225)
- [x] 211. `uptime` — formatted uptime (days, hours, minutes, seconds)
- [x] 212. `free` — the kernel's own command (`docs/roadmap.md`). A second `free` of this batch hid it and was removed on December 1.
- [ ] 213. `lspci` — clean PCI bus/device/vendor/class listing (shell already has `pci`)
- [ ] 214. `lsusb` — list attached xHCI USB devices & storage units (shell already has `usb`)
- [ ] 215. `dmesg` — ring buffer of recent kernel status messages
- [x] 216. `uname` — print OS name, version, architecture
- [x] 217. `hostname [name]` — get/set local hostname
- [x] 218. `ifconfig` — display active MAC & network status
- [ ] 219. `netstat` — list active TCP/UDP socket slots
- [x] 220. `arpclear` — flush the ARP neighbor cache
- [x] 221. `echosrv <port>` — TCP echo server for network testing (Esc stops)
- [x] 222. `udpsend <ip> <port> <msg>` — send a single UDP datagram
- [x] 223. `banner <text>` — render framed uppercase banner
- [x] 224. `countdown <sec> <msg>` — countdown with custom completion message
- [x] 225. `stopwatch` — live stopwatch with lap times (Space = lap, Esc = stop)

## 21. Audio & Reference Extras (245–250)
- [x] 245. `nato <text>` — NATO phonetic alphabet speller
- [x] 248. `quote` — offline stoic / engineering quote of the day
- [x] 249. `metronome <bpm>` — HDA audio metronome (Esc stops)
- [x] 250. `piano` — playable keyboard-to-HDA-tone mini piano (keys A..K, Esc exits)
*(Games and visual demos moved to `docs/long-roadmap.md`.)*
