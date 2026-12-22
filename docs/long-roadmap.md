# Fides OS — Long-Term Roadmap (Major Subsystems)

These are large, multi-week / multi-month subsystems moved out of the short-term feature roadmap so they can be designed, tested, and verified on real hardware one at a time.

## Graphics & Display
- TrueType / OpenType anti-aliased vector font rasterizer — the TrueType part is built (December 2026; feature roadmap 51); OpenType of CFF outlines, hinting and shaping are not
- Multi-monitor / external HDMI & DisplayPort modesetting (DRM/KMS-style)
- Hardware-accelerated 2D/3D GPU drivers (AMD Radeon 780M / Intel Xe)
- Video player (H.264 / VP9 / MJPEG with A/V sync) and screen recorder

## Media & Codecs
- Full FLAC lossless audio decoder (Rice coding + LPC + fixed predictors)
- OGG Vorbis / Opus audio decoder
- Full animated GIF & WebP decoders
- MIDI synthesizer & `.mid` player (FM/wavetable synth to HDA)

## Privacy, Anonymity & Cryptography
- Native Tor onion-routing client (directory consensus, 3-hop circuits, `.onion`); `docs/threat-model.md` says the three ways to route through Tor and what each needs
- Full WireGuard VPN tunnel (Noise_IKpsk2, BLAKE2s, UDP transport, routing) — built December 2026; run in QEMU against a peer written for it, not against a real WireGuard (feature roadmap 82)
- DNS-over-HTTPS (DoH) & DNS-over-TLS (DoT) integrated into `net.fd`
- OpenPGP key generation, signing, and asymmetric encryption
- TPM 2.0 PCR measurement & sealed-key unsealing
- Plausible-deniability decoy hidden vault volume

## Networking & Protocols
- Full SSH-2.0 encrypted transport (`NEWKEYS`, ChaCha20-Poly1305, Ed25519/password auth, PTY) — built with password auth and a shell channel, December 2026; run in QEMU against a server written for it (91)
- SFTP / SCP secure file transfer client — SFTP built and run in QEMU against a server written for it; SCP not built (92)
- Full IMAP/POP3/SMTP email client over TLS 1.3 — SMTP and IMAP over TLS built and run in QEMU against a server written for it; POP3 is plain still (94)
- BitTorrent peer-wire & DHT client — the peer wire with one peer of an HTTP tracker built and run in QEMU against a seeder written for it, in the suite's case `torrent` since December 17, 2026; no DHT (96)
- Live PCAP packet sniffer wired into `net.fd` RX/TX paths
- Full Git client over HTTPS (packfile, clone, commit, push)

## Hardware & Drivers (2015–2026 Laptops)
- Full Realtek RTL8852BE Wi-Fi 6 driver (`rtw8852b_fw.bin` load + 802.11ax + WPA2/WPA3-SAE)
- Intel Wi-Fi (`iwlwifi` AX200/AX210/BE200) driver
- Bluetooth HCI over USB (HID + A2DP audio)
- USB Audio Class (UAC1/UAC2) & USB Video Class (UVC) webcam
- SD / microSD PCIe card reader (SDHCI) & Thunderbolt / USB4 PCIe tunneling
- ACPI S3 Suspend-to-RAM & lid-close sleep/wake
- CPU frequency scaling (AMD P-State / Intel HWP) & fan/thermal profiles

## Filesystems, Storage & Recovery
- Full ext4 write (inode/block allocation, directory creation, journaling)
- NTFS write support
- Btrfs, APFS, and ZFS read-only drivers
- LUKS2 & BitLocker volume unlock
- Software RAID-0/1/5 assembly (`mdadm`)
- SMB/CIFS & NFS network filesystem client
- Windows Registry hive reader & UEFI NVRAM `efibootmgr`

## Developer & Emulation
- On-device Fid compiler / full language REPL
- Full x86-64 disassembler & interactive `gdb`-style process debugger
- Chip-8 & Game Boy (GB/GBC) emulator

## Games & Visual Demos (Low Priority)
- Tetris, Minesweeper, Chess with AI, Pong, Breakout, Hangman, Wordle, Battleship, Blackjack, Memory Game, Maze
- Conway's Game of Life, Plasma, Starfield, ClockFB
