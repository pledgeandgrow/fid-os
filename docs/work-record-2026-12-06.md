# Work record — 6 December 2026

What one session did on 6 December 2026, written down when the user asked it
to stop. Everything is uncommitted, on `main`, on top of `9c72872`. The truth
of each feature is in `docs/feature-roadmap.md` and
`docs/command-reference.md`; this page says how it got there, what was seen,
and what is still open.

## The request

"Finish this completely":

- 22–24, 31 (the firewall and kill-switch, MAC spoofing, the RAM wipe, ext4
  write): built before, a run owed.
- 82, 87, 91–94, 96, 100 (WireGuard, TPM 2.0, SSH transport, SFTP, IMAP and
  SMTP over TLS, Matrix, BitTorrent, `ssh2 -D`): each needs a peer, a server
  or a device.
- 131–140 (the developer tools): among them the on-device Fid REPL, a
  disassembler, `git clone`, and YAML, TOML and jq.

## What ran in QEMU, and what it showed

Nothing has run on hardware. Every peer below is a server written for the
test, in Python, in WSL next to QEMU. So each run shows that the kernel and
that server agree; it does not show that the kernel agrees with a real
WireGuard, `sshd`, homeserver, mail server or BitTorrent swarm.

| Item | Build | Against | Seen |
|---|---|---|---|
| 22–24, 31: `firewall`, `killswitch`, `macspoof`, `ramwipe`, ext4 write | before 15:49 | none | Behaved as built. |
| 91, 92: SSH-2.0 and SFTP | 17:07 | `scripts/tests/sshserver.py` | Refused before `trust` (no password sent); `trust` wrote `KNOWN_HOSTS`; a command run; a shell of four lines ended with status 0. SFTP: `ls`, `get` of 12000 bytes, a second `get` under a taken name refused, `put` of 150000 bytes, `get` of 30 bytes. |
| 93, 94: Matrix, SMTP and IMAP over TLS | 17:49 (5087616 bytes) | `scripts/tests/matrixserver.py`, `scripts/tests/mailserver.py` | A mail of 113 bytes sent on the implicit-TLS port (4650) and on the STARTTLS one (4651); `imap list`, `select` (3 messages), `fetch`, `save` (104 bytes, read back). `mchat login`, `send`, `read`. |
| 82: WireGuard | 18:21 (5089088 bytes) | `scripts/tests/wgpeer.py` | The fifteen lines of `wg test`; a handshake refused while no pre-shared key is set; pings answered through the tunnel; keys made new when due; four inline re-keys under `wg debug`. |
| 96: BitTorrent | 18:45 (5425536 bytes) | `scripts/tests/btserver.py` | 150000 bytes in 5 pieces, the file's SHA-256 equal to the seeder's; a file in memory stops after one piece. |
| 134: jq | 19:04 (5548036 bytes) | the cases file | **Failed on every query** (below). |

The transcripts are under
`C:\Users\pledg\AppData\Local\Temp\fides-docgen\` (`wk_ssh/run-170755.txt`,
`wk_lab/run-174936.txt` and `chain1.log`, `wk_wg3/run-182227.txt`,
`wk_bt/run-184559.txt`, `wk_jq/run-190820.txt`). The system cleans that
place, and the run of 22–24 and 31 left no transcript there, so its details
were not re-read for this page.

### Faults the runs found, and what fixed them

- **WireGuard, a re-key started by a packet going out wrote over that
  packet.** `wgq_initiate()` sent through the stack's own buffers, so the
  ping that asked for the re-key never left (`kernel/wireguard.fd`). The
  packet is now copied to its own 8 KB (`WGQ_OUT`) before anything else.
- **WireGuard, the keys of the session before were saved after they had been
  replaced**, so a reply to a packet sent on the old keys right after a
  handshake failed its tag. `wgq_session_new()` is now called before the new
  keys are derived.
- **BitTorrent, 174 bytes were lost inside a 16 KB block.** The real cause:
  `ts_poll` (`kernel/tcpstream.fd`) cut a segment down to the free room of the
  stream's buffer and dropped the rest. It now leaves the rest in the socket's
  receive buffer. Found on the way and fixed too: the TCP receive path
  (`kernel/net.fd`) acknowledged a whole segment of which only 4096 bytes had
  been taken.
- **SFTP said `init failed`** in the first two runs (16:53, 17:00) and worked
  in the third (17:07). `kernel/ssh2.fd` carries that time; what changed is
  not written down here beyond that.

Two "failed its tag" packets seen in one WireGuard log came from an older
build: two of this session's runs had overlapped. The launchers now take a
lock, and never start while another QEMU runs.

### Not run again since

SSH/SFTP and mail/chat ran at 17:07 and 17:49. `net.fd` and `tcpstream.fd`
changed after that (about 18:40) for BitTorrent. Both should be run once more
on a later build.

## Built, and not working: jq (134)

`kernel/jq.fd`, `kernel/jsonval.fd`, `kernel/yamlval.fd` and
`kernel/tomlval.fd` compile (the build of 19:04). Its first run, at 19:08,
failed everywhere:

- `jq` alone printed its usage.
- Every query ended in `jq: error: S`.
- Every file on the disk gave `jq: cannot read the file (…)`.
- `jq test` gave `jq test: cannot read the cases file ()`.
- `jq '[.[] @ select(. > 1)]' A1.JSN` never reached jq: the kernel's shell
  took `>` for a redirect and wrote a file (295 bytes) under the rest of the
  line. A query with `>` has to come from a file (`jq -f`).

So nothing of jq is verified, the YAML and TOML readers have never run, and
the roadmap keeps 134 at `[~]`. Ready for when it works: 585 cases
(`scripts/tests/jqcases.py`, run in WSL where PyYAML is; they write
`JQCASES.TXT`) and `scripts/tests/jqref.py`, the same language in Python
that made the expected answers. The twin answers all 585; the kernel answers
none yet. The launcher is `go_jq.sh` (below).

## Files

New modules for jq: `kernel/jsonval.fd` (the JSON value tree),
`kernel/jq.fd`, `kernel/yamlval.fd`, `kernel/tomlval.fd`. New in
`scripts/tests/`: `wgpeer.py` and `wgref.py` (a WireGuard responder and the
protocol written from its page), `wgvectors.txt`, `btserver.py`,
`mailserver.py`, `matrixserver.py`, `sshserver.py`, `jqref.py`,
`jqcases.py`, and the test keys `sshhostkey.pem` and `tlspki/` (made for
these tests; they are not secrets).

Changed in a line here and there, in files that the other session works in:

- `kernel/net.fd`: the TCP receive path acknowledges only what was taken.
- `kernel/tcpstream.fd`: `ts_poll` keeps the rest of a segment.
- `kernel/shell.fd`: four grants, `use jq with { PhysMem };`, and the same
  for `jsonval`, `yamlval` and `tomlval`.
- `kernel/filecmds.fd`: the `jq` entry.
- `kernel/torrent.fd`: a temporary trace taken out.
- `scripts/tests/wgvectors.txt`: the replay-window line.

Documents changed by this page's writing: `docs/feature-roadmap.md`
(items 22–24, 31, 82, 87, 91–94, 96, 134), `docs/command-reference.md`
(rows `firewall`, `killswitch`, `macspoof`, `ramwipe`, `poweroff`, `wg`,
`ssh2`, `pop3`, `torrent`; new rows `sftp`, `mchat`, `smtps`, `imap`, `jq`)
and `docs/long-roadmap.md` (a status note on five lines). `README.md` was
not changed: its counts of commands do not include `sftp`, `mchat`, `smtps`,
`imap` and `jq`.

## Not done

- **TPM 2.0 (87):** nothing built. Found: WSL has no `swtpm`, and none may
  be installed without the user's approval; QEMU 8.2.2 there has `tpm-tis`.
- **Not started:** the x86-64 disassembler (132), `bsdiff`/`bspatch` (136),
  `git clone` over `git://` (133), the Fid REPL (131), the debugger (138),
  the rest of `pkg` (140), and `ssh2 -D` (100).
- **Not run:** the 33-case regression (`scripts/qemu-regress.sh`) on none of
  these builds; SSH/SFTP and mail/chat after the stream-layer change; jq.

## Seen on the way, and not changed

- The kernel's shell treats `>` as a redirect inside quotes.
- `python -I scripts/command-list.py --check docs/command-reference.md`
  reports that the dispatch hides `poweroff` and `reboot`, which are the
  kernel's own.
- The host was close to its commit limit at 18:06 (one run failed with
  `fork: File too large`).

## How the runs were made

All of it is in `C:\Users\pledg\AppData\Local\Temp\fides-docgen\`, and may
be gone. `bb.sh` builds `kernel.bin` from a private copy of `kernel/`
(`btree/`), so that a half-written file of the other session neither breaks
the build nor is broken by it. `run.sh` boots one build in `wk_<name>` and
types commands; `waitrun.sh` waits until no QEMU runs on either side;
`afterreg.sh` also waits for the other session's regression to be over;
`chain1.sh` runs launchers one after another (`go_wg.sh`, `go_bt.sh`,
`go_lab.sh`, `go_ssh.sh`, `go_jq.sh`), each behind a lock directory.
`peer.sh <name>` starts the servers in WSL. A build that matters is frozen
first (`kbin-1747.bin`, `kbin-b.bin`, `kbin-c.bin`, `kbin-d.bin`,
`kbin-e.bin`) and run through `KBIN=<file>`. Never two QEMUs at once; a
foreground run under ten minutes. The disk builder takes names of at most
eight letters and an extension of at most three (`D1.JSN`, not `D1.JSON`).
