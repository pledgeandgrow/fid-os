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
- [x] 1. Real movable/resizable windows in `desktop.fd` — rewritten December 2; **run in QEMU on December 6**, each step judged by the pixels of a screenshot: a click brings a window to the front, it is dragged by its title bar, resized by the grip at its corner, maximized, restored, minimized, shown again by its tab, closed and opened by its tab; Tab moves to the next window shown. The first run found three faults, repaired that day: the grip made a window jump to its smallest size (the pointer's distance was counted from the origin of the screen), a click shorter than a drawing of the screen was never seen (mouse.fd now remembers the buttons let go), and a line typed quickly lost letters (every key that waits is taken, then the screen is drawn once). Nothing of it has run on hardware.
- [~] 2. Graphical File Manager window — rewritten December 2; **run in QEMU on December 6**: a click selects, a double click opens a text file in the reader, Enter opens, the arrow keys move the selection, PageDown turns the page; Rename and Delete are answered in the bar at the top of the screen and do what they say (the disk was read back afterwards); Properties opens the System info window; an image opened here stays on the screen until a key; the window follows a `cd` typed at the terminal. Not exercised: the scroll bar, PageUp. Repaired that day: PageDown twice left nothing but `..` on show; a long name was drawn over the window's edge (cut now, and marked `>`); an image stayed for an instant only. Still as written: the shell's current folder (128 entries at a time, with sizes), `..` goes up, anything else is read. No icons, no copy or move, no file past the 128th.
- [~] 3. Graphical Terminal window — rewritten December 2; **run in QEMU on December 6**: the end of the kernel's text screen, and a line to type; Enter gives the line to the shell as if it were typed at its prompt, a chain with `;` included (`cd PICS ; ls`); Control+V pastes what Files copied; the reader takes the screen and gives it back. Not had here: a pipe, and `name=value`. Repaired that day: every second character was left out (a cell of the screen is a character and its colour), the right part of each line was cut off (a line is folded now), and the cursor's blink drew the whole screen twice a second. Leaving the desktop left its last picture on the screen: the console's is put back now. `desktop` is refused there by the code, not exercised. Keys go to this line only while the Terminal is in front (see 10 and the note on the desktop's letters).
- [~] 4. System tray / taskbar — rewritten December 2; **run in QEMU on December 6**: the tabs (the one of the window in front marked; a click shows a window, or hides the one in front) and the clock; `BAT --`, `VOL 100` and `NET --` with no battery, no address and the firewall off. Not exercised: a battery's percent, the card's address, `FW` or `KILL`. At twice the size of the characters the tray's text stays small (none of its words fits a tray 30 pixels high).
- [~] 5. Right-click context menu — rewritten December 2; **run in QEMU on December 6**: the right button opens it where the pointer is, with Copy first while the Terminal is in front; Next wallpaper, *Wallpaper image...* (a JPEG was loaded), Rename... (typed in the bar at the top), Delete (y in that bar) and Properties do what they say, and a click elsewhere closes it. Not exercised in the menu itself: Copy, Paste, Open, Characters 1x/2x, Virtual keyboard, Lock screen (each was run through its key or click: Control+C, Control+V, a double click, H, K, L).
- [~] 6. Wallpaper picker — rewritten December 2; **run in QEMU on December 6**: W goes through the colours (slate, midnight and ocean were seen; forest lies between) and the menu's *Next wallpaper* does the same; *Wallpaper image...* asks for a JPEG or PNG file of the volume (8 MB at most), turned by its EXIF orientation and stretched to the screen (not kept in proportion): PHOTO.JPG filled it, windows and all on top. It stays until the desktop is left. A PNG made with Python's zlib (8-bit RGB) was refused: the decoder reads PNGs of some forms only.
- [x] 7. Screen lock — rewritten December 2; **run in QEMU on December 6**: L covers the screen; the first time a passphrase is asked for (not shown); a wrong one is refused ("That was not it.") and the right one opens it; Esc does not leave while locked; after `desktop 1` a minute without a key or a click locked it by itself; the desktop entered again asked for a new passphrase (the old one is not kept). The digest is a salted PBKDF2 one, as the code says (the arithmetic was not looked at). Limits: the lock is the desktop's, not the kernel's: nothing stops a restart, and a key the kernel handles itself is not blocked.
- [~] 8. Global clipboard — built December 2; **run in QEMU on December 6**: Control+V pastes into the shell's line, the editor, the browser's address bar and a field of its forms, and the desktop's terminal; the editor's Control+C, Control+X and Control+V copy the line of the cursor, cut it and paste it; the desktop's Control+C copies the file selected in Files. Not exercised: the browser's own copy. The reader takes no text, so it has nothing to paste into. The editor draws its whole screen after each key: on the emulator's slow serial line, keys typed faster than that were dropped.
- [x] 9. On-screen virtual keyboard — three key rows and space, paste and Esc in a window (K, or the menu); **run in QEMU on December 6**: clicks on its keys type into the terminal's line. Its Esc leaves the desktop.
- [x] 10. HiDPI / font-size scaling — **rewritten and verified in QEMU with screenshots on December 8, 2026**: `Alt+H` (and the Desktop Settings window `Alt+S` / `settings scale 1|2`) renders `desktop.fd` into a true half-resolution logical canvas `(dt_pw/2, dt_ph/2)` and magnifies it 2×2 to the framebuffer in `dt_present()`, eliminating all 2× text clipping and overprinting. Not yet tested on real hardware.

## 2. Everyday Apps & Media (11–20)
- [~] 11. Audio recorder — **rewritten and verified in QEMU on December 8, 2026**: `record <file.wav> [seconds]` captures 48 kHz 16-bit stereo PCM from the HD Audio input stream (`hda.fd` ADC nid 4, pin 5) into a WAV file (`record MIC.WAV 1` -> 192,044 B WAV). QEMU's default virtual mic delivers silent samples unless connected to a host audio input, so live hardware microphone capture is unverified.
- [ ] 12. Sound mixer / equalizer — `mixer` prints the volume and three numbers; it changes nothing and takes no arguments.
- [ ] 13. Music player UI — `tracks` lists the .mp3 and .wav names of the current folder (`music` is the kernel's own command, a melody; a `music` of this batch hid it and was renamed). No playlist, progress, shuffle, repeat or ID3.
- [ ] 14. Image gallery & photo editor — not built.
- [ ] 15. BMP & GIF decoder — `bmpview` and `gifview` print a file's size in pixels; no image is decoded or shown.
- [ ] 16. FLAC / OGG decoder — `flac` prints the sample rate, channels and bits read from the header; nothing is decoded. No OGG.
- [x] 17. Contacts — **hardened and verified in QEMU on December 8, 2026**: `contacts add <phone> <email> <name…>`, `list`, `find <text>`, `edit <n> <phone> <email> <name…>`, `del <n>`, `lock`; sealed in `CONTACTS.FDB` (`FDB2`: RFC 8439 ChaCha20-Poly1305 AEAD authenticating the 16-byte header with random 12-byte nonce via `cr_random`), verified against independent Python `cryptography` decryption.
- [~] 18. To-Do list — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `todo add <1-3> <yyyy-mm-dd|-> <text…>`, `list` by priority then date with the late ones marked, `done <n>`: records sealed in TODO.FDB under the master phrase.
- [x] 19. Unit converter — `convert <val> <from> <to>`: km/mi, kg/lb, c/f, gb/mb/kb, whole numbers only.
- [~] 20. Games pack — `games2` plays 2048. No Tetris, Minesweeper, Chess or Checkers.

## 3. Privacy, Security & Forensics (21–30)
- [x] 21. Key derivation & authenticated password store (`encrypt`/`decrypt` and `pass`) — **rewritten and verified in QEMU on December 8, 2026**: `PASS.FDB` uses `FPW2` (RFC 8439 ChaCha20-Poly1305 AEAD with fresh 16-byte random salt + 12-byte random nonce per write, PBKDF2-HMAC-SHA256 4096 rounds); `pass list` prints sites/usernames only (never passwords), `pass get` reveals one password and copies to clipboard, `pass gen`/`del`/`passwd`/`lock` and hidden prompts supported; verified against independent Python `cryptography` decryption.
- [~] 22. Firewall & kill-switch in `net.fd` — built on December 1, evening; run in QEMU on December 6 (that run's transcript is no longer kept on disk). `netfilter.fd` is asked of every packet where it leaves (the frame sender, the IPv4 sender, the IPv6 sender; every send path was checked to go through them, and the rules on 30 sample packets in a Python model). On: a connection this machine opens only to a listed port, UDP only to a listed port or in answer, ICMP out. The kill-switch stops the card's transmitter and receiver. Not there: inbound filtering; a TCP packet that is not a new connection leaves whatever its port.
- [~] 23. MAC spoofing in the NIC drivers — built on December 1, evening; run in QEMU on December 6 (that run's transcript is no longer kept on disk). `macspoof` writes the address into the card (the E1000's receive-address register, which the card now goes by because it no longer takes every unicast frame; the six address bytes of the RTL8168 and the 8139); `privacy yes` in STARTUP.TXT does it at each start. The RTL8168 has no emulator model: its sequence is the Linux driver's, untried.
- [~] 24. RAM wipe on shutdown — built on December 1, evening; run in QEMU on December 6 (that run's transcript is no longer kept on disk). `ramwipe.fd` runs at every power-off and reset and at `panic`: the card stopped, the memory files deleted, every free page of the pool taken, the clipboard and 63 named buffers wiped. Not reached: pages in use, the heaps, kernel threads' stacks, memory the firmware used; and zeroed is not gone. December 9, 2026: the stacks taken from the page pool since that day (the shell's and the threads', `kstack.fd`) are wiped too, a thread's whole and the shell's below the frames in use (read back from the emulator's monitor); the fixed stacks of threads that had no pages for one are not.
- [~] 25. File shredder — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `shred <file>` rewrites the file where it lies (FAT32: its own clusters, the chain followed to its end; the other volumes: its place), random bytes then zeros, and deletes it: the old clusters are the ones rewritten. A copy elsewhere (a snapshot, a solid-state disk's free-space cache) is not reached.
- [x] 26. EXIF stripper — `stripmeta <in.jpg> <out.jpg>` drops the APP1–APP15 segments (EXIF, XMP, ICC).
- [~] 27. TOTP — rewritten December 2: RFC 6238 with HMAC-SHA-1, six and eight digits, the secret as base32 or raw. The arithmetic was checked against the standard's own test values in a Python model; **not run** on the machine.
- [~] 28. File integrity — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `fim` hashes the files of the current folder (whole, SHA-256); `fim save` writes them to FIM.TXT; `fim check` says same, CHANGED, new or GONE. Nothing signs FIM.TXT.
- [~] 29. File carver — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `carve <disk> [mb]` (64 MB by default) recovers JPEG, PNG, PDF and ZIP files (1 MB and 100 files at most) as CARVE001.JPG and so on into the current folder; Esc stops.
- [ ] 30. Steganography — not built.

## 4. Filesystems, Storage & Recovery (31–40)
- [~] 31. Full ext4 write — built by the second session on December 1 and wired through `rofs.fd`: a file or folder can be made, written, renamed and deleted (`ext4_make_file`, `ext4_make_dir`, `ext4_write_at`, `ext4_delete`, `ext4_delete_tree`, `ext4_rename`). Run in QEMU on December 6 (that run's transcript is no longer kept on disk); README and `docs/roadmap.md` still describe ext4 as read-only at the level run.
- [~] 32. NTFS write — **built and verified in QEMU on December 8, 2026** (`kernel/ntfs.fd`): supports resident and non-resident file overwrite/append on writable NTFS mounts (verified persistent across reads and unmount/remount on `one.txt`). Not tested on real Windows NTFS volumes or with directory/index-tree creation.
- [~] 33. ISO-9660 — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `isoinfo`, `lsiso <image> [path]`, `catiso <image> <path> [out]`: the volume's name, maker, date and size; a folder's entries with their sizes; a file copied out (32 MB at most). Rock Ridge, Joliet and El Torito are not read. The walk of a folder's records was checked line for line against a Python model on an image made for it (two faults found that way).
- [~] 34. TAR — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `untar <file.tar|tar.gz|tgz>`: plain files and folders (16 MB at most), ustar prefixes, GNU long names and pax `path=` read; links, devices and paths that leave the folder are left out and counted. Checked against archives Python's own `tarfile` made in its three formats, in a model.
- [ ] 35. Disk image loopback mount — not built.
- [~] 36. Bad-sector scanner — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `badblocks <disk> [start] [mb]`: the whole disk (or from a sector, for so many MB), 64 sectors at a time and one by one where that fails; the bad ranges listed, progress every gigabyte, Esc stops.
- [x] 37. GPT & MBR partition editor — **rewritten and verified in QEMU on December 8, 2026**: `parted <disk> list|check|mklabel mbr|gpt YES|mkpart ...|rm ...|boot ...|type ...` writes and validates protective MBR plus primary & backup GPT headers/tables (CRC32s, UTF-16LE names, overlap rejection, filesystem/LUKS/BitLocker detection); verified against independent Python CRC32 & GPT checks.
- [~] 38. Encrypted persistent partition — **LUKS1 + `toram crypt` built and verified in QEMU on December 8, 2026** (`luks dump|format|open|close|status` standard LUKS1 `aes-xts-plain64` + `BLK_CRYPT`, verified two-way against Python `cryptography`, and `toram crypt` ephemeral encrypted RAM disk). Still missing: automated encrypted system-disk installer and LUKS2/BitLocker unlock.
- [~] 39. Sync — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `sync <src> <dst>`: a file or a whole folder tree (eight deep, 292 entries a folder) copied where the destination is missing, or differs by its size or by its SHA-256; folders made as needed; a file 32 MB at most.
- [~] 40. Disk usage — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `du [folder]`: every file by its size and every folder by the total of what is in it (entered eight deep), the largest first, with the total and the counts.

## 5. Networking, Hardware & Developer Tools (41–50)
- [x] 41. `keymap` in `keyboard.fd` — **verified in QEMU on December 8, 2026**: `keymap us|fr|de` switches immediately with UTF-8 Latin-1 accents (`FR`: `é è ç à ù`, `DE`: `ü ö ä ß Ü Ö Ä`) across shell, console, desktop, and browser (no dead keys or AltGr).
- [x] 42. Live fetch & modern browser (`browse`, `js`, `ws`, `cookies`) — **verified in QEMU on December 6, 7, and 8, 2026**: HTTP/HTTPS (TLS 1.3), redirects, session cookies (`cookies`), `POST` forms (`application/x-www-form-urlencoded`) with text/password/checkbox/radio/`<select>`/`<textarea>`/`<button>`/hidden inputs, up to 6 multi-tabs (`t`/`Ctrl+T`, `Ctrl+W`, `Ctrl+Tab`, `Alt+1..6`, click/close, synced tab titles), CSS Flexbox/Grid/box panels/descendant selectors (`nav > a`, `.hero .sub`, `.card p`), bounded ECMAScript-subset JS engine (`js.fd`, verified across 27 scripts + step/stack/recursion bounds) with live DOM (`getElementById`, `querySelector`, `innerText`/`innerHTML`/`style`, `onclick`, `fetch()`, `document.cookie`), RFC 6455 WebSocket client (`ws`, Ping→Pong + echo verified), `<audio>` (WAV/MP3 over HDA, verified 0.36 s 441 Hz recording) and `<video>` (MJPEG/AVI on framebuffer), running on `bigstack.fd`'s shared 512 KB command stack (0 kernel-stack dips). **December 12, 2026 (QEMU, the case `browser`)**: a page's script reads its own origin only (before: it read another origin and sent what it read on), Esc stops a page being loaded and a script that does not end, five minutes end a load, a server's answer that is cut off is an error, cookies keep `Path`, `Secure`, `Max-Age` and `Expires`, and a script is told when a page's room for strings, for scripts or for console lines is full. Not a full ES6+/Canvas/WebGL/H.264 engine; not run on real hardware.
- [ ] 43. USB Ethernet — not built. `usbnet` is a stub that always says there is no adapter.
- [x] 44. NTP — `ntp <server>` (SNTP over UDP) and `clock` (`kernel/timesync.fd`), December 7, 2026: run in QEMU against a time server of the test (the clock set; refusing, wrong and stale answers refused; the time asked for by itself before a connection over TLS, from the site's Date line too, through a proxy). Not tried on the Internet.
- [ ] 45. LAN file server — not built. `share [port]` answers every connection with one fixed line of text.
- [ ] 46. DNS cache & hosts blocker — not built. `adblock on|off` sets a flag that nothing reads.
- [ ] 47. SSH-2.0 transport — not built. `ssh <ip> [port]` opens TCP, sends a banner line and prints what comes back.
- [~] 48. Backlight control — **wired to ACPI `_BCM`/`_BQC` and verified in QEMU on December 8, 2026** (`bright [0-100|+|-]`, Settings window, `FIDES.CFG`); not yet tested on a real laptop backlight device.
- [ ] 49. CPU info — not built. `cpuinfo` prints memory figures and the ACPI thermal reading; no CPUID, no frequency.
- [ ] 50. Script runner — not built (there is no `run` command).

## 6. Window Manager, Graphics & Accessibility (51–60)
- [ ] 51. TrueType / anti-aliased vector font renderer
- [x] 52. Window snapping & tiling layouts (left/right half, quad split) — **built and verified in QEMU on December 8, 2026** (`kernel/desktop.fd`: left/right half, quadrant, and top-maximize snapping; not tested on real hardware).
- [ ] 53. Multi-monitor / external HDMI/DP framebuffer output
- [~] 54. Drag-and-drop files between desktop windows — **built on December 8, 2026** (`kernel/desktop.fd`: Files-to-Terminal drag-and-drop); not yet exercised end-to-end by mouse drag in QEMU.
- [ ] 55. Notification center & toast popups (USB plug-in, low battery, copy done)
- [ ] 56. Quick launcher / command palette (`Ctrl+Space` fuzzy search for apps & files)
- [ ] 57. Screen magnifier / zoom lens (accessibility)
- [x] 58. High-contrast & accessibility controls — **built and verified in QEMU with screenshots on December 8, 2026**: `theme hc`, desktop `Alt+C` High-Contrast palette (black/white/yellow + large yellow pointer), true 2×2 HiDPI canvas (`Alt+H`), interactive Settings window (`Alt+S`: volume, brightness, keymap, scale, contrast, PC-speaker audio cues, `FIDES.CFG`), and `firstrun` setup wizard. No voice screen reader (TTS).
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
- [~] 69. Daily journal (`journal [add <entry>|list]`) — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `journal add <entry>` seals JOURNAL.FDB with ChaCha20-Poly1305 under a master phrase asked for once a session (PBKDF2-HMAC-SHA-256, 1000 rounds; secstore.fd), each entry with the date and the time; a wrong phrase is told by the tag and nothing is shown or changed.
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
- [~] 79. Basic video player (MJPEG / AVI) — **MJPEG/AVI decoder built and verified in QEMU on December 8, 2026** inside the browser (`kernel/mediaplay.fd`: `<video>` plays MJPEG/AVI streams on the framebuffer with progress bar and Esc/Q/Space stop); no standalone shell `playvideo` command, raw YUV, or animated GIF yet.
- [ ] 80. Batch image resizer & format converter (JPEG/PNG/BMP)

## 9. Privacy, Anonymity & Cryptography (81–90)
- [~] 81. Tor / onion routing — not Tor, and the kernel still speaks nothing of it. What exists: `proxy <gateway> <port> [only]` sends every connection of `fetch` and `browse` through a SOCKS5 proxy, giving it the site's name to look up itself (`.onion` names too), and with `only` the firewall refuses every other packet; with a Tor gateway on the local network that is the way to use Tor as a service (docs/editions.md). **Run in QEMU on December 6 against a SOCKS5 server of the test, not Tor**: five fetches by name through it (a `.onion` name among them, each CONNECT on the server's log); with `only` a direct connection was refused, and `proxy off`, or `proxy` set again without `only`, made connections direct again (a firewall the user had switched on themselves stays on). The other commands connect directly (unless `only` was given); nothing verifies that the gateway runs Tor; the setting is for one session (STARTUP.TXT does not take it). **December 7, 2026**: `only` lets TCP to the proxy's port alone leave (not everything to its address, as until then), asks for no other address on the wire, and is a line of STARTUP.TXT; shown by the capture of the emulator's wire on December 7, 2026: with `only`, 57 packets left the card after the first connection and every one was TCP to the proxy's port (pages fetched by address and by a name the proxy looked up itself), while `resolve`, `ping`, `ntp` and IPv6 were refused; with the kill-switch on, nothing left; without `only` the same commands put a DNS question, pings, NTP datagrams and IPv6 on the wire. Still not Tor, and no Tor gateway was tried.
- [~] 82. WireGuard — a tunnel. `wg genkey` and `wg pubkey`; `wg setkey <private key>`, `wg psk <64 hex digits>`, `wg up <peer ip> <port> <peer's public key>`, `wg route <net>/<bits>`, `wg down`, `wg debug on|off`, and `wg test` (BLAKE2s, HMAC, ChaCha20-Poly1305, X25519 and the replay window). Run in QEMU on December 6 against a peer written for it (`scripts/tests/wgpeer.py`): the fifteen lines of `wg test`, a handshake refused while no pre-shared key is set, pings answered through the tunnel, keys made new when due (six handshakes the peer left unanswered while a ping went through on the keys there were, then two new sessions), and four inline re-keys under `wg debug`. Two faults were found by that run and fixed: a re-key started by a packet going out wrote over that packet, and the keys of the session before were saved after they had been replaced. Not run against a real WireGuard, nor on hardware. One peer at a time; no configuration file.
- [~] 83. DoH / DoT — **RFC 8484 DNS over HTTPS built and verified in QEMU on December 8, 2026**: `doh on <ip> <host> [path] [port]` (and `STARTUP.TXT` `doh`) sends DNS queries via TLS 1.3 `POST /dns-query` and sets `np_doh_only` fail-closed (wire capture confirmed 0 UDP/53 packets). DoT (port 853) is not built.
- [ ] 84. OpenPGP — not built: the kernel can verify RSA and ECDSA signatures in X.509/TLS (`sign` is a keyed SHA-256 printed as hex, not OpenPGP).
- [x] 85. Shamir's Secret Sharing — `splitkey <secret> <N> <K>` (a secret of up to 64 characters, without spaces) and `joinkey <x> <hex> ...`, over GF(256). The arithmetic was checked in Python (300 reconstructions from any K of N shares, in any order); the kernel code has not run.
- [x] 86. Hardware entropy mixer — **fixed and verified in QEMU on December 8, 2026**: `crypt.fd` fixed the inverted RDRAND/RDSEED check (verified on `-cpu qemu64,+rdrand` without RDSEED) and `cr_mix_entropy` mixes 32 B of TPM 2.0 RNG at boot when a TPM is present.
- [~] 87. TPM 2.0 — **driver built and verified in QEMU on December 8, 2026**: `kernel/tpm.fd` speaks TPM 2.0 TIS Locality 0 MMIO (`0xFED40000`), measures the kernel prefix into PCR 8 at boot, mixes TPM RNG into `crypt.fd`, and implements `tpm [info|startup|pcr|extend|rand|measure]`; verified against QEMU `-device tpm-tis` + local swtpm-protocol peer. Not yet tested on real TPM hardware; no TPM key unsealing yet.
- [~] 88. Panic — built December 2; **not run**. `panic`, and a key: with `panickey on` in STARTUP.TXT, Control+Alt+Backspace does the same wherever the keyboard is read (keyboard.fd keeps the keys as their codes come; the panic runs where the ring is read, not in the interrupt). Off by default. Pages in use, the heaps and the other processors' stacks are still not wiped (ramwipe.fd says so).
- [ ] 89. Decoy / hidden vault — not built.
- [~] 90. Password auditor — rewritten December 2; **not run**: until it runs in the emulator, none of it is known to work. `pwaudit <password> [wordlist]`: length, character classes, an entropy estimate, and whether the word is one of 30 common passwords, a common word with digits, four neighbouring keys, four of the same character, digits only, or under eight characters; with a word-list file (read line by line, any size), whether it is in it and on which line. Still not a corpus of breached passwords.

## 10. Networking & Communications (91–100)
- [~] 91. SSH-2.0 client — `ssh2 <user>@<host> <port> <pass> [<command...>]`: curve25519-sha256, the host's key (RSA, rsa-sha2-256) checked against `KNOWN_HOSTS` and refused while it is not in it (no password sent), `ssh2 trust <user>@<host> <port>` writing it once the key's SHA-256 is printed, ChaCha20-Poly1305, password auth, one command or a shell (a line typed here runs there; Esc closes it). Run in QEMU on December 6 against `scripts/tests/sshserver.py`: refused before `trust`, the command run, a shell of four lines ended with status 0. Password only: no public-key auth. Not against a real `sshd`, nor on hardware.
- [~] 92. SFTP over the SSH-2.0 transport — `sftp <user>@<host> <port> <pass> <ls|get|put> [remote] [local]`. Run in QEMU on December 6 against `scripts/tests/sshserver.py`: `ls`, `get` of 12000 bytes (its SHA-256 then printed by the kernel's `sha256`), a second `get` under a name that is taken refused, `put` of 150000 bytes, `get` of 30 bytes to a name in the root. One file at a time. SCP is not built. Not against a real `sshd`, nor on hardware.
- [~] 93. Chat — `chat <ip> <port>` is an interactive plain-TCP / IRC line client over `tcpstream.fd` (Esc disconnects). `mchat login <host> <port> <user> <pass>`, `mchat send <room> <message...>`, `mchat read <room>` speak Matrix Client-Server v3 over TLS 1.3. Run in QEMU on December 6 against `scripts/tests/matrixserver.py` (login, a message sent, the room's last messages read). No end-to-end encryption, no sync, no media. Not against a real homeserver, nor on hardware.
- [~] 94. Email — `pop3 <ip> <port> <user> <pass>` is plain POP3 (`USER`/`PASS`/`STAT`/`QUIT`). `smtps <host> <port> <from> <to> <file> [user] [pass]` sends over TLS, from the first byte (implicit TLS) or after STARTTLS; `imap <host> <port> <user> <pass> <list|select|fetch|save> [box] [num] [file]` reads over TLS. Run in QEMU on December 6 against `scripts/tests/mailserver.py`: a message of 113 bytes sent on the implicit-TLS port and on the STARTTLS one, `list`, `select` (3 messages), `fetch` of one, `save` of another (104 bytes, read back with `cat`). One plain-text message at a time: no attachments, no several accounts, no POP3 over TLS, nothing kept. Not against a real mail server, nor on hardware.
- [~] 95. RSS / Atom feed reader — rewritten December 2; **run in QEMU on December 6**: the `<title>` entries of a feed fetched over HTTP, eight fetches in a row, five of them through the SOCKS5 proxy by name. Repaired that day: every second fetch came back empty (the length in `Content-Length` was read as 0). Not exercised: a feed on the disk, one over https, Atom. No dates, no link followed, nothing kept.
- [~] 96. BitTorrent client — `torrent <file.torrent> [out_file]` with a torrent of one file: the HTTP tracker asked for peers, the peer wire protocol with the first peer that answers, blocks of 16 KB, each piece's SHA-1 checked and written to the file at once. Run in QEMU on December 6 against `scripts/tests/btserver.py`: 150000 bytes in 5 pieces, the SHA-256 of the file equal to the seeder's; written under the name given, or the torrent's own; a file in memory (`/name`) stops after one piece with a message (48 KB at the most). Two faults were found by that run and fixed in the stream layer: a segment longer than the socket's receive buffer was acknowledged whole, and `ts_poll` dropped what did not fit into the stream's buffer. Not built: several files in one torrent, a UDP tracker, magnet links, seeding, encryption, DHT or PEX, a download resumed. Not against real peers, nor on hardware.
- [~] 97. Packet sniffer / Wireshark-lite — rewritten December 2; **run in QEMU on December 2**; not run again on December 6, when the TCP close changed. `sniff <out.pcap>` keeps every Ethernet frame received and every frame sent (the E1000's path; a Realtek card's sends are not asked) in a libpcap file (8 MB at most); Esc stops and writes it; the hooks sit in net.fd where each frame passes.
- [~] 98. Traceroute & MTR-style hop latency monitor — rewritten December 2; **run in QEMU on December 6**: `traceroute 10.0.2.2` printed `1  10.0.2.2  1 ms  1 ms  2 ms, reached`. The emulator's network has the one hop, so a longer way was not seen. `traceroute <ip>`: 30 hops at most, three probes each, the time to live set hop by hop (net.fd: `ip_ttl_out`); who says the packet went too far (ICMP 11) or answers it (ICMP 0) is kept by net.fd with the probe's sequence number and the tick. An address only, not a name; nothing kept for an MTR-style run.
- [x] 99. Wake-on-LAN magic packet sender — `wol <AA:BB:CC:DD:EE:FF>` sends a 102-byte magic packet (EtherType `0x0842`) via `e1000_send_frame`.
- [~] 100. Dynamic port forwarding / local SOCKS5 proxy — `socksd [port]` is a local SOCKS5 TCP relay for IPv4 `CONNECT` (default port 1080, Esc stops).

## 11. Hardware & Drivers (101–110)
- [ ] 101. Full Realtek RTL8852BE Wi-Fi 6 driver (firmware load + 802.11ax + WPA2/WPA3)
- [ ] 102. Intel Wi-Fi (`iwlwifi` AX200/AX210/BE200) driver
- [~] 103. Bluetooth HCI over USB (`bt`) — **built to spec; HCI self-tests verified in QEMU on December 8, 2026** (`kernel/bluetooth.fd`, USB Class `0xE0/0x01/0x01` over `xhci.fd`): `bt test` passed 5/5 command/event framing & BD_ADDR checks in QEMU. Real USB Bluetooth silicon is untested (QEMU 8.2.2 removed virtual `usb-bt-dongle`).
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
- [~] 114. LUKS1 / BitLocker volume support — **LUKS1 (`aes-xts-plain64`, `sha256`, 4000-stripe AFsplit/AFmerge) built and verified two-way in QEMU on December 8, 2026** against Python `cryptography` (`luks dump|format|open|close|status`). BitLocker (`-FVE-FS-`) is detected only (not unlocked); LUKS2 JSON headers not implemented.
- [ ] 115. Software RAID-0/1/5 read-only assembly (mdadm)
- [ ] 116. Deduplicating encrypted backup snapshots (Restic-style)
- [ ] 117. Smart disk-to-image compressor (`clonez` with deflate/zstd)
- [~] 118. File-system checker & repair (`fsckfat`) — **FAT32 built and verified in QEMU on December 8, 2026** (`kernel/fsck.fd`): `fsckfat` detects orphan clusters, loops, cross-links, bad links, and size mismatches; `fsckfat fix YES` reclaims orphan clusters (verified reclaiming 4 orphan clusters on a synthetic volume). exFAT/ext4/NTFS `fsck` not yet built.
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
- [~] 134. JSON / YAML / TOML — `jsonfmt <file.json>` pretty-prints JSON. `jq` (`kernel/jq.fd`, `jsonval.fd`, `yamlval.fd`, `tomlval.fd`) was **repaired and verified in QEMU on December 8, 2026** for chained postfix selectors (`.items[1].name`), `-r` raw strings, pipe filters (`@` in shell), and error reporting. The full 585-case corpus (`scripts/tests/jqcases.py`) and YAML/TOML `-y`/`-t` modes have not yet been run end-to-end.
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
- [x] 150. Built-in offline manual (`manual [start|disks|net|security|desktop|live|keys]`) + `docs/user-guide.md` — topic-based offline Fides OS user guide verified in QEMU on December 8, 2026.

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
- [~] 177. `env [set|get|list]` — built December 2; **run in QEMU on December 2**: `env` shows the shell's variables, as `vars` does (one is set with `name=value`). Programs have no environment of their own, so there is nothing else to set or get.
- [ ] 178. `alias [name=cmd]` — command alias table
- [~] 179. `history` — built December 2; **run in QEMU on December 2**: `history` prints the commands typed before (the last sixteen the shell keeps), the oldest first; Up and Down recall them. It does not run one.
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
- [x] 195. `fsckfat` — iterative FAT32 cluster-chain, cross-link, and orphan-cluster checker & repair (`fsckfat [fix YES]`, verified in QEMU on December 8, 2026)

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
- [~] 251. The readers under changed bytes (`fuzzread`; `kernel/fuzzer.fd`) — run in QEMU on December 7 and 8, 2026: frames 60,000 rounds, TCP segments 60,000, certificates 58,816, a program's segments 11,520 and 51,072, pages 20,000, style sheets 20,000, deflated streams 20,000, PNG 5,000, JPEG 968, and `http`, `wav`, and `tlsrec` 100 rounds each (December 8), each to its end or its time, with no write outside what was given. It found the PNG chunk count never reset, an ELF header addition overflow, and a JPEG bit-count overflow (all three repaired). Not yet heavily fuzzed: full TLS handshakes, WebSocket/JS parsers, MP3/AVI decoders.
- [~] 252. `toram`: the stick copied into memory at a command or from STARTUP.TXT, the stick then removable — **run in QEMU on December 8, 2026**, block for block; it found three faults of the USB storage driver (the block count's byte, 32-bit addresses, an answer not checked), repaired (`docs/command-reference.md`).
- [~] 253. `update check|apply <file>`: a kernel signed with the running kernel's key, checked as the loader checks it, then written over KERNEL.BIN — **run in QEMU on December 8, 2026**, and the written kernel starts under the Secure Boot firmware where only Fides OS's key is known.
- [~] 254. Reproducible builds (`scripts/repro-build.sh`, `docs/reproducible-builds.md`) — the kernel, the loader and the stick image the same bytes from two builds, unsigned and signed, on one machine; on December 8, 2026 two builds of one tree in two directories gave the same kernel (5,904,512 bytes). Not compared between two machines.
- [~] 255. The keyboard layouts in the key translation (`keymap us|fr|de`, ASCII) — Run in QEMU on December 8, 2026: `keymap fr` turns the typed line to AZERTY (q gives a, w gives z, m the comma, ; an m) and `keymap de` to QWERTZ (y gives z, z gives y); each is typed again with the keys of the layout in force, and back to US; a name that is no layout prints the usage and changes nothing.
- [~] 256. The desktop's keys with Alt, and a letter typed with Files in front and a letter typed with Files in front going to the Terminal — **run in QEMU on December 8, 2026**, with the lock's whole path.
- [x] 257. Small letters on the screen. Until December 8, 2026 each lowercase letter of the font was a copy of its capital, and every line on the screen was in capitals (`ls` read as `LS`). They are of their own now, five rows high on the capitals' baseline (**run in QEMU on December 8, 2026**: the console, the desktop's windows and its Terminal). The virtual keyboard's window is wide enough for its words.
- [~] 258. Whole addresses to the devices. The USB storage driver gave the device 32-bit addresses (found with `toram`, repaired); AHCI's command list and FIS area, the sound controller's three rings and the RTL8168's two had their upper half written as 0, and are written as the pages' since December 8, 2026. Those pages come from the first 32 MB of the pool at boot, below 4 GB, so the repair has not been exercised: no emulator has an RTL8168.
- [x] 259. The system's own volume under Secure Boot. The FAT32 file system's tables stood at 0x40000-0x43FFF, inside 0x30000-0x50000, which a firmware with SMM keeps to itself: under OVMF's Secure Boot firmware every read there came back as all ones and the stick was not mounted. They are pages of the page pool since December 8, 2026 (**run under that firmware**: the volume mounted and was read). The kernel's other fixed places (0x810000-0x1a10000 under the same firmware) still lie in memory its map says the firmware keeps: they went untouched in the emulator, and are to be moved before a first boot on real hardware with Secure Boot.
- [x] 260. A power cut in the middle of a write (`cutwrite`, `cutboot`; `scripts/tests/fatcut.py`). A 4 MB file is being copied on a FAT32 volume when the machine is stopped from the monitor and closed paused; the volume as left is mounted by the next boot, read and written to. **Run in QEMU on December 8, 2026**: the file beside the copy is byte for byte as it was and no chain of clusters crosses another; the copy is not there, and 1,185 clusters it had taken belong to no file. `fsckfat fix YES` (`kernel/fsck.fd`, verified in QEMU later on December 8) now detects and reclaims orphan FAT32 clusters; a file whose write was cut remains lost, as on any FAT32 volume.
- [x] 261. A soak (`soak`). Eight rounds of files made and removed, four programs started at a time, a kernel fault answered, and a program that takes all the memory it can and gives it back. **Run in QEMU on December 8, 2026**: 8,173 pages of the pool free at each of sixteen counts, no panic, no program failed. Half an hour, most of it the typer waiting out its time while programs print.
- [~] 262. The device table and the driver interface (`kernel/devtab.fd`, `kernel/kv.fd`, `drivers/kv.fd`; `devices`; `docs/drivers.md`). Every driver built in says what it serves (PCI ids, or a class; the ids are Linux's `e1000` and `r8169` tables), each device on the bus is matched once at the start, and the ones without a driver are counted and named. A driver asks the kernel for its device, its registers and memory below 4 GB through a fixed set of calls and gives its own calls back; the stack reaches the 8139 through them only, and the same file is built into the kernel and as a driver file. **Run in QEMU on December 8, 2026**: six devices listed, four without a driver; DHCP, a name resolved and a ping answered over the 8139 through the interface; the suite's `rtl8139`, `netclients`, `netservers`, `ipv6`, `keys` and `socks` cases pass on that kernel. Of the whole suite on a copy of the tree at 16:31, 34 of 36 cases passed: the two that failed are `ext4` and `uefi`, which passed at 03:30 the same day on a kernel of 5,904,512 bytes and are not in the network or the drivers. Both failed by time (`ext4` stopped at line 240 of a 300-line file; `uefi` printed the start's help only to its end in the case's 200 s), and both pass on a copy of the tree at 18:28 with everything in it: on that tree the boot from a signed stick under UEFI reaches its first prompt in under 21 s. No whole run of the tree with all three steps yet: its new case and the two that failed were run in groups (`devload`, `tools`, `uefi`, `ext4`). Only that one driver is on the interface: the E1000 (inside `net.fd`), the RTL8168 and the storage, USB and sound drivers reach into the kernel as before, and only a network card has calls to give. Nothing has run on any machine but the emulator.
- [~] 263. A driver as a file (`scripts/mkdrv.py`, `drivers/rtl8139`, `kernel/devload.fd`; `devload`). The 8139 driver built on its own for one address, with a trailer, signed as a kernel update is; loaded by `devload <file>` (the administrator alone) or by a line of STARTUP.TXT, after five checks: a key held and none loaded, the file on a volume, its signature, its trailer, and the place free; then its entry is called once. **Run in QEMU on December 8, 2026** on a signed stick: three bad files refused by name with nothing loaded (not signed, another key, a byte changed after signing), the right one loaded and the network run through its code, a second load refused, and the load at the start; the suite's `devload` case repeats it. The memory test was moved above the place a driver file goes to (it wrote over it: `tools` now says 175 MB). Not done: a driver as a program of its own (its device alone in its reach, a fault survivable); a key of drivers' own, revocation, a version check; more than one file in a start; an unload; a device that appears after the start. A loaded driver runs as the kernel does: the signature says who made the file, and nothing more.
- [~] 264. What one program may be given (`grant app NAME ...`; a file `NAME.CAP` beside a program; `kernel/user.fd`). The file narrows what a program is given below what `grant` gives; a copy the program makes of itself has the same; each refusal is in the ledger under its name; a program whose file is not there is not started and not recorded. **Run in QEMU on December 12, 2026** (a claim of December 11 was wrong: that boot named the file `/HELLO.BIN`, which is no file of the disk). Not there: whoever can write the volume decides what a program is given.
- [~] 265. The ledger (`ledger`, `ledger all`, `ledger save`, `ledger auto`; `kernel/ledger.fd`). A record in memory of connections opened, names asked, files written, USB disks, faults, programs and what their permission file gave or refused, scripts, and since December 12 each login let in, refused or logged out and each second factor made or taken off. **Run in QEMU on December 11 and 12, 2026.** Not signed; what went over a connection is not recorded; it is lost with the machine unless saved (by itself at power-off, when the volume can be written to).
- [~] 266. Documents (`topdf IN OUT.PDF`, `shot X.JPG`, `shot X.PDF`, the browser's `p`; `kernel/pdf.fd`, `kernel/jpegenc.fd`). **Run in QEMU on December 11, 2026** for a text file, a JPEG, a PNG and the screen, **and on December 12** for a page of the Web: two A4 pages, rendered with their text, colours, pictures and link. Found on December 12 and repaired, in the page of the browser only: a rectangle glued to the operator before it, the pictures not named in the page's resources (no reader showed them), and the colours written a hundred times too large (the coloured text came out white). Not kept: the page's own fonts and what it looked like on the screen. `qpdf`'s own decoder calls one small picture corrupt that three others read.
- [~] 267. The secure drop (`drop send FILE [ADDRESS]`, `drop receive [seconds]`; `kernel/drop.fd`). **Run in QEMU on December 12, 2026**, in both directions against a receiver and a sender written in Node: files of 2554 and of 80509 bytes (21 records) sent and found identical there; one refused by the receiver before anything went; received and kept, refused on either side, two names that were no plain name refused, and a name the volume already has refused. Never between two machines of this system. The words are four (32 bits) of a list of this system's own: they show a machine in between and are no password.
- [~] 268. A disk sealed to the machine (`luks seal`, `luks open <disk> <part> tpm`, `luks unseal`; `kernel/tpmseal.fd`; `scripts/tests/tpmemu.py`, a TPM written here). **Run in QEMU on December 12, 2026**: a LUKS volume of 96 MB with FAT32 and a file on it sealed; after a restart unlocked by the TPM and the file read; after PCR 8 was extended refused, in words; the passphrase opened it all along. A volume whose keyslot lies where the record would go is refused by `seal`, its bytes unchanged. **A real TPM was never seen**: the codes it is expected to answer are in the kernel as the writer remembers them. Whoever can start the machine as it was then opens the disk: it is not a second factor. Found the same day and repaired: a whole disk's `format` told of the wrong partition to mount, and the sealing module's "the TPM said no" could never be printed.
- [~] 269. A second factor at login (`passwd totp [secret | off]`; `kernel/perm.fd`). **Run in QEMU on December 12, 2026**: enrolled with a code a Python model of RFC 6238 made, the users' file written and read back, two wrong codes refused at login with a longer wait each time, the right one letting the user in, then taken off and the passphrase alone asked. Found the same day and repaired: the sealed secret lay under its tag in its record (no second factor could ever have been opened), its length was kept nowhere, and the users' file did not read back. The emulator's clock runs faster than real time, which the test allows for.
- [x] 270. JavaScript as the shell's scripting language (`js -f FILE.JS words` with `sys`; `kernel/js.fd`). **Run in QEMU on December 11, 2026.** A subset of the language, slow.
- [~] 271. Keeping a page (`o`, `browse offline:NAME`, `g`; `kernel/offline.fd`) and what a page may ask for (`webget.fd`). **Run in QEMU on December 12, 2026**: a page of the Web kept with its two pictures, each identical to what the server sent; opened from the file it listed as the live page, its script was given what the file had, the server saw no request, and `g` fetched it again; a page of the Web was refused a file of the machine; a page of the disk was refused the Web. **Not there: no same-origin policy** (a page's script reads what any site answers, and reaches the local network).
- [~] 272. Keep or forget a session (`toram keep`, `session save | discard YES | keep | forget | ask`, and the same from `STARTUP.TXT`; `kernel/amnesia.fd`). **Run in QEMU on December 12, 2026**: `save` wrote the changed blocks to the stick; `discard` threw them away; `keep` had them written at power-off, the ledger first; `ask` asked, and wrote on `y` and not on `n`; from `STARTUP.TXT`, the same. Found that day and repaired: nothing written in a copy was ever noted, and the shell's own `poweroff` and `reboot` never asked for the session. The copy of a 64 MB volume needs memory above 2 GB. Three boots under a loaded host lost keys right after the copy while the screen was still drawing its lines, and one went silent in the middle of the copy: not understood.
- [x] 273. Less asked of the disk for the file work (`kernel/vfs.fd`, `kernel/fs.fd`). **Run in QEMU on December 13, 2026**: the FAT's sector read last kept for the next entry (a megabyte read: 2047 reads of a sector, now 16; 5.5 s, now 3.1); a chain given back a sector of the FAT at a time in every copy (a megabyte removed: 6145 commands, now 37; 14.2 s, now 0.11); the count of the free clusters kept until the FAT changes and bounded to the volume's clusters (`df` on the suite's volume of 40 MB said 1.42 MB free where 1.10 is); the reader's kept place tied to the FAT's generation, so that a file made where another was does not read that other's cluster (shown on the host with the kernel's functions as they were, and cured there: not staged in the emulator). The case `fatfull` asks `df` three times (10 checks); on the host, 96 checks (one for a change of the FAT falling in the reading of a sector, which the first form of this work would have kept as good). All in the emulator's clock, on nothing but QEMU.
- [ ] 274. The file work left: clusters read in runs when a chain lies one after another (a command a cluster is what remains; in the emulator a sector costs the same whatever the command holds, so it would show little there and should matter on a stick); the look for a free cluster a sector at a time; exFAT written a sector to a command.
- [x] 275. A server whose page was cut by Esc is told at once (`kernel/browser.fd`). **Run in QEMU on December 13, 2026**: while the browser waits for a key it asks the card for what it brought in (`net_idle_poll`, as the shell and the desktop do); on the emulator's wire the server's first byte after the kernel's FIN was answered with a reset in the same millisecond, and the server said the client went away about six seconds after Esc with the cut page still shown (six pages, each left on the screen for twenty seconds after that). Before, the bytes waited in the card and the resets went out together when the browser was left (twelve pages of twelve on the tree as it was), and the suite's check of it passed or failed by a second: the second whole run of the file work alone missed it. The case `browser` now asks the server itself while the cut page is still shown (`scripts/tests/driptold.py`; 92 checks). All in the emulator, on nothing but QEMU.

*(Games and visual demos moved to `docs/long-roadmap.md`.)*
