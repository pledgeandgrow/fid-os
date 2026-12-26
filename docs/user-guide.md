# Fides OS User Guide

> Practical guide to booting, configuring, and working in Fides OS (December 26,
> 2026). What is listed here is built into the kernel and was run in QEMU, unless
> its line says otherwise; nothing
> has yet been verified on real hardware (see [Limits](#honest-limits)).
> Inside Fides OS, run `manual` (or `manual start|disks|net|security|desktop|live|keys`)
> for the offline reference.

---

## 1. First Boot & Setup

### Booting from a USB stick
- **UEFI (Secure Boot off)**: write a FAT32 EFI System Partition with
  `scripts/mkusb.sh` containing `EFI/BOOT/BOOTX64.EFI` and `KERNEL.BIN`.
- **UEFI with Secure Boot on**: sign both loader and kernel with
  `scripts/sign-efi.py` (`EFISIGN`), put the firmware in Setup Mode, and press
  `E` at the loader menu to enroll the Fides OS `db`, `KEK`, and `PK` keys.
- **If the loader says the firmware keeps memory inside the kernel's own**:
  it lists what is kept and where, and does not start the kernel: on a real
  machine that memory may be in use behind the kernel's back (a hang, or a
  sleep it does not come back from). Press `F` there to start all the same
  — on a machine that is to be looked at, not to work on — or switch the
  machine off. The kernel asks the same at its start and stops without
  that key. In the emulator only its Secure Boot firmware keeps such
  memory; whether a real machine's does has not been seen yet.
- **Default safety posture**: every detected disk is mounted **read-only**
  unless you explicitly run `mount <disk> <part> rw`.

### First-Run Setup (`firstrun` / `welcome`)
Run `firstrun` (or `welcome`) to step through:
1. **Keyboard layout**: `US` (QWERTY), `FR` (AZERTY with UTF-8 accents `é è ç à ù`),
   or `DE` (QWERTZ with UTF-8 accents `ü ö ä ß`).
2. **Display & Accessibility**: `1x` or `2x` HiDPI scaling, normal or
   **High-Contrast** theme, and optional audio confirmation cues.
3. **Time zone** (December 22, 2026): `+01:00`, `-05:00`, `+05:30` — Enter keeps
   what is shown (UTC until it is told); the clock is shown in it from then.
4. **Volume & Brightness defaults**.
5. **Saving `FIDES.CFG`**: on a writable volume, settings are saved to
   `FIDES.CFG` and restored automatically on future boots (`settings load` /
   `settings save`); the time zone is kept in it too (`zone=`).

---

## 2. Live Mode (Amnesia)

To run entirely from memory and leave no trace on the USB stick or internal disks:

- `toram` — copies the mounted boot volume block-for-block into RAM, remounts
  the copy, and detaches the USB stick so it can be physically unplugged.
- `toram crypt` — copies the mounted volume into an **AES-256-XTS-PLAIN64**
  encrypted RAM disk backed by an ephemeral key generated at boot.
- `toram keep` — copies the volume into RAM as `toram` does, but keeps the USB
  stick attached and notes every block written in the copy, so that the session
  can be kept: `session` shows how much changed and what happens at the end,
  `session save` writes the changes back to the stick now, `session discard YES`
  throws them away, and `session keep`, `session forget` and `session ask` say
  what is written back at power-off (everything, nothing, or what you answer to
  a question). The last three are lines of `STARTUP.TXT` too, under `toram
  keep` (the copy is read-only until `mount 1 0 rw`). With `toram crypt`
  the copy is encrypted in memory, and nothing of it is written back.
  (December 11, 2026; run in QEMU on December 12.)
- `STARTUP.TXT` — add `toram` (or `toram keep`, with `session keep`,
  `session forget` or `session ask`), `panickey on`, `proxy <ip> <port> only`, or
  `doh <ip> <host> /dns-query 443` to apply them automatically before the shell
  prompt.
- **Shutdown wipe**: `poweroff`, `reboot`, and the panic key
  (`Ctrl+Alt+Backspace`, when armed via `panickey on`) zero the memory pages
  used by the kernel before stopping the machine.

---

## 3. Graphical Desktop, Settings & Accessibility

The machine starts in its desktop. The **bar** at the top has the Fides menu
(this computer, settings, lock, text console, restart, power off), the window in
front, and at the right how the windows lie, how open the network is (`Open`,
`Firewall`, `Offline`), the network card, the volume (a click mutes it), the
battery and the clock; the pointer on one of them says more. The **dock** at the
bottom opens Files, the browser, notes, the Terminal and the settings. The
browser and the notes take the whole screen; `Esc` ends them.

Rather have the text console? `Alt+Q`, the word `exit` in the Terminal, or *Text
console* in the Fides menu goes there, and `desktop [idle-lock-minutes]` comes
back (`desktop 0` never locks by itself; the lock needs a passphrase set once
with `Alt+L`). `settings start text`, then `settings save`, makes the machine
start there. `Esc` pressed while it starts does so once.

### Windows & Shortcuts
| Shortcut / Control | Action |
|---|---|
| `Tab` | Next window |
| `Alt+T` | Windows side by side, or free again |
| `Alt+arrows`, `Alt+1` to `Alt+4` | Window to a half or a quarter of the screen, or all of it |
| `Alt+M` | Window to the next screen, where there are several |
| `Alt+S` | Settings |
| `Alt+H` | Everything twice as large, or normal |
| `Alt+C` | High contrast (black, white and yellow, a larger pointer) |
| `Alt+K` | On-screen keyboard |
| `Alt+W` | Next colour (a JPEG or PNG by the right button's menu) |
| `Alt+L` | Lock (a passphrase is chosen the first time) |
| `Alt+N` | New folder in the Files window, when the volume is writable; the window's menu has it too |
| `Alt+Q` | Leave for the text console |
| The mouse's wheel | Scrolls the list of the Files window, three names a step |
| `Ctrl+C` / `Ctrl+V` | Copy / paste (`clip`) |
| `Ctrl+Z` | Undo the last delete, rename or move |
| `Esc` | Close a menu or a question; it never leaves the desktop |

**Deleting in Files**: *Move to trash* (the right button's menu) moves the
file or folder into the trash at once, with no question; `Ctrl+Z` puts it
back. Open the `TRASH` folder to see what is there: its menu has *Put back*,
*Delete for good...* and *Empty trash...*, and those two ask first. On NTFS,
which has no trash, *Move to trash* asks before it deletes for good.

A command typed in the Terminal runs behind the windows and its text comes out
there. One that takes longer and reads keys has the whole screen until it ends.

A battery at 20 % or at 10 % while it discharges brings a warning, once at
each, until the adapter is plugged in: a toast on the desktop, a line in the
shell (December 22, 2026).

The colours of the desktop, of the browser and of the console come from one
table since December 22, 2026 (`kernel/theme.fd`): **light by default**, with
one colour of accent; `theme dark` and `theme hc` (high contrast) change all
three together, and `amber`, `green`, `blue` are the console's own. When the
volume has a font (`FONT.TTF`), the writing of the desktop and of the
browser's bars is drawn in it, as the pages of the browser are.

### Settings Window (`Alt+S` or `settings` command)
Adjust with mouse clicks or keyboard (`Up`/`Down` to pick a row, `Left`/`Right`
or `Enter`/`Space` to change):
- **Volume** (`-`, `+`, `Mute`) — controls HD Audio output scaling (`volume`, `mute`).
- **Brightness** (`-`, `+`) — sends ACPI `_BCM` when a laptop backlight device
  is present (`bright`).
- **Keyboard** (`US`, `FR`, `DE`) — immediate layout switch (`keymap`).
- **Size** (`Normal`, `Large`) — switches the desktop between native resolution
  and a 2× magnified logical canvas.
- **Contrast** (`Normal`, `High Contrast`) — switches both desktop and console
  to high-contrast colors (`theme hc`).
- **Theme** (December 22, 2026) — `Light`, `Dark`, `High contrast`, `Amber`,
  `Green`, `Blue`, one click each: one table for the desktop, the console and
  the browser.
- **Time zone** (December 22, 2026) — `<` and `>` an hour at a time; a click
  elsewhere in the row (or `Enter`) adds or takes the half hour.
**Sounds** (`Off`, `On`) — short PC speaker confirmation tones on window
  switches and setting changes.
- **Colour** — the desktop's (`settings wall 0..3`).
- **Starts in** (`Desktop`, `Text console`) — what comes after the start
  (`settings start desktop|text`).
- **Time zone** — an hour back or on, with the half hour by Enter or a click.
- **Keep these** — writes `FIDES.CFG` when a writable volume is mounted: plain
  lines of `name=value`, among them `start`, `wall`, `tile`, `theme` and `zone`.

---

## 4. Disks, Partitions & Filesystems

- **The trash and undo**: `rm` and `rmdir /s` move what they delete into
  the folder `TRASH` of the volume (a user's own `USERS/<NAME>/TRASH`).
  `trash` lists it, `trash restore <n>` puts one back, `trash empty` deletes
  it all for good. `undo` takes back the last delete, rename or move.
  `rm --now` and `rmdir /s --now` delete for good at once. NTFS has no trash.
- **Inspect disks**: `disks` lists ATA, SATA (AHCI), NVMe, USB, RAM, and LUKS
  mapped (`cryptN`) disks.
- **Mount**: `mount <disk> <part> ro` (or `rw`). Supported: **FAT32** (read/write,
  LFN), **exFAT** (read/write), **ext4** (read/write), **NTFS** (files that are
  there are read, written over and made longer; making and deleting one is
  written and in no test, so keep a copy).
- **FAT32 integrity (`fsckfat`)**: `fsckfat` scans the mounted FAT32 volume for
  lost (orphan) clusters, cross-links, loops, and size mismatches; `fsckfat fix YES`
  on a writable volume reclaims orphan clusters left by interrupted writes.
- **Automatic USB hot-plug (`usbauto`)**: enabled by default — plugging in a USB
  stick attaches it and auto-mounts its first partition read-only (`usbauto off`
  disables; `usbscan` probes manually).
- **Partition editor (`parted`)**:
  - `parted <d> list` — displays MBR, GPT (with CRC32 status & UTF-16 names),
    and raw volume filesystem/LUKS/BitLocker signatures.
  - `parted <d> check` — validates MBR or primary + backup GPT headers,
    entry-table CRC32s, LBA bounds, and overlap checks.
  - `parted <d> mklabel mbr|gpt YES` — writes a fresh MBR or protective MBR +
    primary & backup GPT.
  - `parted <d> mkpart <slot> <start_mb> <size_mb> [fat32|efi|linux|swap|ntfs|luks|hex] YES`
  - `parted <d> rm <slot> YES`, `parted <d> boot <1-4> on|off YES`,
    `parted <d> type <slot> <type> YES`.
- **Format**: `format <disk> <part> fat32|exfat YES` (FAT32 requires ≥ 33 MB;
  exFAT accepts any size). With `part` 0 the whole disk is made one volume,
  as the first partition of a new table: `mount <disk> 1 rw` mounts it.
- **Installing on a disk (`install`)**: with the system running from the
  stick, `install <disk> YES` puts Fides OS on one of the machine's disks so
  the machine starts from it. Everything on the disk is erased; the command
  without `YES` says that, and stops. A GPT goes on the disk: an EFI system
  partition of 64 MB (slot 1) and the rest of the disk as one data partition
  (slot 2), both made FAT32 volumes. The loader (`EFI/BOOT/BOOTX64.EFI`), the
  kernel (`KERNEL.BIN`) and, when the stick has them, the files of Secure
  Boot (`FIDES.CER`, `FIDES.PK`, `ENROLL.EFI`) are copied from the stick and
  every copy is read back and compared byte for byte; `STARTUP.TXT` and
  `README.TXT` are not copied, so an installed system boots straight into the
  shell. The steps are said on the console as they are done; a difference in
  a copy is said, and the install is called unfinished (run the line again to
  begin anew). Start the installed system from the firmware's one-time boot
  menu; with Secure Boot kept on, enroll the key first by starting from the
  stick once and pressing `E` at the loader's menu. The data partition is an
  empty FAT32 volume for files (`mount <disk> 2 rw` mounts it), and the stick
  can be taken out afterwards. (December 18, 2026; run in QEMU under OVMF,
  including a second boot from the installed disk alone.)
- **Rescue assistants**: `guide rescue`, `guide backup`, `guide wipe`, plus
  `clone`, `wipe`, `badblocks`, `carve`, `diskhash`.
- **What one program may do (`grant app`)**: a file beside a program, named as
  the program with `.CAP` for its extension (`HELLO.BIN` has `HELLO.CAP`), says
  in words what the program may be given: `console` (the console and the
  keyboard), `files`, `readonly` (its files read only), `memory`, `network`, or
  `all`. What the file does not name is not given, whatever `grant` says; what
  it names is given only if `grant` gives it too. `grant app NAME console files`
  writes the file (`grant app NAME` alone shows it). A program without one is
  given what `grant` gives every program. The file is read when the program
  starts; a copy a program makes of itself has what its parent's file gave.
  Each thing such a program is refused is in the ledger under its name.
  This is for programs that run in ring 3 (`run`, `spawn`, `elf`), not for the
  shell's own commands; the program's file is named without a slash, as a
  file of the volume is (`run HELLO.BIN`). (December 11, 2026; run in QEMU
  on December 12.)

---

## 5. Disk Encryption, Passwords, Contacts & TPM

### LUKS1 Disk Encryption (`luks`)
Standard LUKS1 (`aes-xts-plain64`, `sha256`, PBKDF2-HMAC-SHA256, 4000-stripe
AFsplit/AFmerge), interoperable with Linux `cryptsetup`:
- `luks dump <disk> [part]` — inspect LUKS1 header (or detect BitLocker `-FVE-FS-`).
- `luks format <disk> <part> [passphrase] YES` — create a 512-bit AES-256-XTS LUKS1 volume.
- `luks open <disk> <part> [passphrase]` — unlock and attach transparent block
  device `cryptN`; then `mount <N> ro|rw` with the partition `luks open` names
  (0 for a volume that fills the disk, as one made elsewhere; 1 after
  `format <N> 0 fat32 YES` here).
- `luks close [disk]` — unmount, detach, and zero all expanded AES round keys in RAM.
- `luks status` — list active encrypted mappings.
- `luks seal <disk> <part> [passphrase]` — keeps the volume's key sealed to
  this machine's TPM 2.0, to the way the machine started; from then on
  `luks open <disk> <part> tpm` unlocks it with no word typed, and only on this
  machine started as it was then. `luks unseal <disk> <part>` takes the seal
  off. The passphrase opens the volume all along. After an update of the kernel
  or a change in the firmware's keys the seal opens nothing: seal again.
  **Whoever can start the machine as it was then opens the disk without any
  word**: this is for a disk that is to open only here, not a second factor.
  (December 11, 2026; run in QEMU on December 12 against a TPM emulator
  written here: a volume with a file on it sealed, opened by the TPM after a
  restart and the file read, refused after a PCR changed. A real TPM was
  never seen.)

### Authenticated Password Store (`pass`)
`PASS.FDB` uses RFC 8439 ChaCha20-Poly1305 AEAD (`FPW2`) with PBKDF2-HMAC-SHA256
(4096 rounds) and a fresh random salt + nonce on every write:
- `pass add <site> <user> [password] [master]` — prompts hidden when omitted.
- `pass gen <site> <user> [len] [master]` — generates a random password via `cr_random`.
- `pass list [master]` — lists sites and usernames only (**never** prints passwords).
- `pass get <site> [master]` — reveals one password and copies it to the clipboard.
- `pass del <site> [master]`, `pass passwd [old] [new]`, `pass lock`.
- In the browser (December 22, 2026), `L` fills the page's form for logging in
  from the store: the word of passage of the account kept for the page's site,
  and its name in the field before it. Nothing is sent until you send it. When
  no master phrase is kept for the session, it is typed at the browser's bar
  (shown as stars) and kept for the session as `pass` keeps it, until
  `pass lock`.

### A Second Factor at Login (`passwd totp`)
On a stick with users, a user may have a second factor: the code of an
authenticator (a key or a program that shows six digits which change every
thirty seconds). Its secret is kept in the users' file, sealed under a key made
from the passphrase, so the file alone does not give it.
- `passwd totp` — makes a secret, asks the passphrase, shows the secret to put
  into the authenticator, and asks for the code it shows.
- `passwd totp <secret in base32>` — with the secret another device or a
  printed sheet has (ten to twenty bytes).
- `passwd totp off` — removes the second factor (the passphrase is asked).

At login the code is asked after the passphrase; the step before and the step
after are taken too, and each wrong code makes the next try wait twice as long
(half a minute at most). The clock must have a date (`ntp`, or `clock set`):
without one nobody with a second factor is let in. If the authenticator is
lost, a copy of the stick's users' files (`USERS.A`, `USERS.B`) is the only way
in: keep the secret somewhere safe. A passphrase changed seals the secret again
under the new one. Each login, each refusal and each logout is in the
ledger under the name typed. (December 11, 2026; run in QEMU on December 12:
enrolled, two wrong codes refused, the right one let in, then taken off.)

### Encrypted Contacts (`contacts`)
`CONTACTS.FDB` is sealed with RFC 8439 ChaCha20-Poly1305 (`FDB2`) and prompts
hidden for the session passphrase:
- `contacts add <phone> <email> <name...>`, `contacts list`, `contacts find <text>`,
  `contacts edit <n> <phone> <email> <name...>`, `contacts del <n>`, `contacts lock`.

### What a Program Can Do: its Label (`abilities`)
Before a program runs, Fides OS reads its code and lists every request it
can make of the kernel: the screen, the keyboard, files, more memory, the
network, other programs. That list is its label, and the kernel holds the
program to it: a request that is not on the label is refused, even one the
program builds while it runs.
- `abilities PROG.ELF` (or `abilities 1` for a built-in program) shows the
  label without running it.
- `run`, `spawn` and `elf` print it as one line before the program starts:
  `label: can use the screen; cannot use the keyboard, files, ...`
- On the desktop, opening a program in Files asks *Run NAME?* and shows what
  it can and cannot use.
- A refused request is said once and kept in `ledger`.

A program whose requests the label cannot read (it computes them) says so
and is not held to a label; `grant` and its `.CAP` file still apply. The
label is the most a program can do: a request in its code that it never
makes still shows.

### TPM 2.0 (`tpm`) & Signed Updates (`update`)
- `tpm` — queries TPM 2.0 TIS registers at `0xFED40000` (family, manufacturer,
  firmware, and boot measurement in PCR 8).
- `tpm pcr [0..23]`, `tpm extend <n> <text>`, `tpm rand [1..32]`, `tpm measure`.
- `update check <file>` / `update apply <file>` — verifies an Authenticode-signed
  `KERNEL.BIN` against the running kernel's embedded signing certificate before
  putting it beside `KERNEL.BIN`. The next start tries it once: if it comes up
  it is kept (and the one before as `KERNEL.OLD`), if not the machine goes back
  to the one before by itself.
- `update auto <https address>` — looks there for newer versions and does the
  same with them by itself (`update auto off` stops it, `update now` looks at
  once). Off until you give an address: there is no server of ours yet.
- `update back` — the version of before the last update.

---

## 6. Networking, Privacy & Browser

- `dhcp` — configure IPv4, netmask, gateway, and DNS server.
- **DNS over HTTPS (`doh`)**:
  `doh on <ip> <host> [/dns-query] [443]` sends RFC 8484 `POST` DNS queries over
  TLS 1.3 and blocks plaintext UDP port 53 (`doh off` restores UDP DNS).
- **SOCKS5 / Tor Gateway (`proxy`)**:
  `proxy <gateway-ip> 9050 only` sends `fetch` and `browse` connections through
  a separate local SOCKS5/Tor gateway by domain name (no local DNS lookup) and
  enables the firewall to block every other packet, including IPv6.
- **Firewall & MAC spoofing**: `fw on`, `fw off`, `fw kill`, `macspoof random`.
- **HTTPS (`fetch`) & Modern Browser (`browse`)**:
  - TLS 1.3 (and, since December 17, 2026, TLS 1.2) on X25519 or secp256r1,
    `TLS_CHACHA20_POLY1305_SHA256`, `TLS_AES_128_GCM_SHA256`,
    and `TLS_AES_256_GCM_SHA384`; RSA (SHA-256/SHA-384, PKCS#1 v1.5 and PSS) and
    ECDSA (P-256 and P-384: both met real signatures on December 22, 2026, in
    the chain example.com sends)
    against `ROOTS.PEM` (on every stick since December 22, 2026: the
    certificates every browser trusts by default, `assets/roots/ROOTS.PEM`;
    `tls roots` says how many this volume holds),
    with clock sanity checks (`clock`, `ntp`). Servers are
    asked for gzip, and an answer so sent is made plain. Each secure
    connection is held by a program of its own, outside the kernel (`tls
    programs` says how they did): a server that breaks it ends that
    connection and nothing else. So is each answer, with its cookies and its
    gzip (`answers` says how those programs did).
  - **Multi-tab browsing** (up to 6 tabs): `t` or `Ctrl+T` opens a new tab, `Ctrl+W`
    closes the active tab, `Ctrl+Tab` / `Ctrl+Shift+Tab` and `Alt+1`–`Alt+6` switch
    tabs, or click tabs and their `x` button.
  - **On modern sites** (with `WEBKIT.PAK`, below) letters are the page's, and the
    browser's keys are with Ctrl; the single-letter keys of the next lines are for
    the small engine's pages. `fides:keys` lists both.
  - **Navigation & forms**: `Tab` / `Shift+Tab` (or `Right` / `Left`) walks through
    links, form fields (`text`, `password`, `checkbox`, `radio`, `<select>`,
    `<textarea>`, `<button>`), and `<audio>`/`<video>` players; `Enter` activates,
    toggles, edits, submits (`GET` or `POST`), or plays media; `E` edits text fields;
    `U` or `Ctrl+L` types in the address field at the top (`Ctrl+V` pastes); `R` reloads;
    `Backspace`/`B` and `F` move through history; `H` opens the start page; `j` shows
    the page's JavaScript `console.log` output; `Esc` leaves.
  - **The toolbar, the start page, search** (December 22, 2026): under the tabs
    there is a bar with four buttons (back, forward, the page again, the start
    page), the lock (shut on a page that came over a secure connection, open on
    one that came in plain http), the address field, and at the right end the
    flame of Fire. An address is typed in the field where it is shown: what was
    typed, `BOOKMARKS.TXT` and `HISTORY.TXT` suggest the rest (`Tab` takes it;
    `Esc` puts the page's address back). Words that are not an address are
    looked for: `search` says where (DuckDuckGo's results page in plain HTML by
    default; `search ADDRESS` changes it, with `%s` where the words go). The
    start page (`H`) has a form to look for words, the bookmarks as favourites,
    where you have been, and the keys behind a link (`fides:keys`).
  - **For a person's privacy, without being asked** (December 22, 2026): no
    referrer is ever sent. A site's cookies are kept for that site's own pages
    only. What a page asks of a host on the list of trackers (`adblock`) is not
    asked for at all (`D`, or a click on the lock, lets them be asked for on
    one site; the bar at the bottom counts them). That choice and the names
    added with `adblock add HOST` are kept in `ADBLOCK.CFG` on the volume
    from one session to the next, when the volume can be written to
    (`adblock del HOST` takes a name off); the list in the kernel holds 362
    names (December 22, 2026). Every request says
    `Sec-GPC: 1`. An address in plain http is tried first the secure way; the
    plain way is gone only where the host takes no secure connection, and a
    certificate that is not trusted is an error, never a reason to go plain.
    `X`, or the flame, is Fire: every tab but one, the cookies, `HISTORY.TXT`,
    the addresses typed and what was written in forms are forgotten; the
    bookmarks stay. (`browse -l` says in lines when it fetched a page the
    secure way, and what it did not ask for.)
  - **Find, the size of the text, the source, bookmarks** (December 16, 2026):
    `/` looks for a word on the page and marks every place of it (`N`: the next,
    `Shift+N`: the one before, `Esc`: done looking); `=` and `-` make the text
    larger and smaller (`0`: the usual); `Ctrl+U` shows the page as it came, its
    source; `m` keeps the page's address in `BOOKMARKS.TXT`, which the home page
    (`H`) lists. On the console, `browse -l -f WORD`, `-z N` and `-b` do the same
    and say it in a line.
  - **JavaScript, Cookies, WebSockets & CSS**: bounded ECMAScript-subset interpreter
    (`js`, `js -f <file.js>`) with live DOM (`getElementById`, `querySelector`,
    `innerText`/`innerHTML`/`style`, `onclick`, `fetch()`, `document.cookie`),
    session cookie jar (`cookies`), RFC 6455 WebSocket client (`ws`), CSS Flexbox /
    Grid / box panels / descendant selectors, `<audio>` (WAV/MP3) and `<video>`
    (MJPEG/AVI) playback.
  - **Keeping a page** (December 11, 2026; run in QEMU on December 12): `p`
    writes the page as a PDF file (its text as text, its pictures and its
    links); `o` keeps the page in a file with everything it fetched
    (`PAGE.FPG` by default), to read again with no network: `browse
    offline:PAGE` opens it and asks nothing of a network while it is open,
    and `g` loads the page from the network instead.
  - **While a page comes, and going back** (December 22, 2026; run in QEMU):
    the bar at the bottom says what a load is doing: looking a name up,
    connecting, securing the line, waiting for the answer, and then how many
    bytes have come of how many (`Receiving 65,536 of 400,000 bytes 16%`).
    Pages you have been to are kept in memory, as much as the machine has
    room for (4 MB in all on the emulator's class of machine; a picture
    larger than the room a page is fetched into is not kept), so `Backspace`
    and `F` show a page again at once, where you left it on it, without
    asking its server again. A page gone to anew is fetched. The mouse's
    wheel scrolls the page. (`browse -l` ends with a `progress:` line.)
  - **Choosing and copying text** (December 22, 2026; run in QEMU): drag
    over the page's words with the mouse, or press `Ctrl+A` for all of them
    (what is chosen is shown on a coloured ground); `Ctrl+C` copies what is
    chosen to the clipboard, and the bar says how many letters (`clip` shows
    it on the console). A click on a word of a link follows the link.
  - **Logging in from the password store** (December 22, 2026; run in QEMU):
    `L` fills the page's form for logging in from `pass`: the word of passage
    of the account kept for this site, and its name in the field before it.
    Nothing is sent until you send the form. When no master phrase is kept
    for the session, it is typed at the bar, shown as stars, and kept for the
    session (`pass lock` ends that).
  - **Saving a file** (December 22, 2026; run in QEMU): `Ctrl+S` saves on the
    volume the file a link goes to (the link chosen with `Tab`, or the one
    under the pointer), the picture under the pointer, or else the page as it
    came. The name is asked for, and nothing is run.
  - **A site's icon** (December 22, 2026; run in QEMU): when a page names an
    icon in its head (a JPEG or a PNG, also the first one inside an `.ico`),
    it is shown at the left of the address field and of the page's tab.
  - **What a page may ask for**: a page of the Web is given no file of the
    machine, and a page of the disk (opened as `browse PAGE.HTM`) is
    answered by no network. A script's numbers are whole numbers of 64 bits: one
  that would not fit stops the script, and the page's console says so (since
  December 17, 2026; until then such a line, or a number of twenty figures
  from a server, stopped the machine).
- **A file from one machine to another (`drop`)**: on the local network, sealed
  and signed from end to end. On the machine that waits, `drop receive`; on the
  other, `drop send FILE` (or `drop send FILE ADDRESS`). Four words are shown
  on both machines: the one who receives checks they are the same and answers
  `y`; nothing of the file is sent before that. A machine in between would
  show different words on the two. The file is kept under a plain name only
  (never a path), and only if the volume has no file of that name. (December
  11, 2026; run in QEMU on December 12 in both directions, against a
  receiver and a sender written in Node. The words come from a list of this
  system's own, not the PGP word list.)
- **Scripts (`js -f FILE.JS words`)**: a JavaScript file run from the shell,
  with the object `sys`: `sys.run("ls -l")` runs a command line and gives what
  it said; `sys.read("NAME")` and `sys.write("NAME", text)` read and write a
  file; `sys.args` holds the words after the script's name; `sys.time()` the
  time since the start. It is a subset of the language (no classes, promises,
  exceptions), slow, and stopped after a million steps. (December 11, 2026.)
- **What the machine did (`ledger`)**: a record in memory of connections
  opened, names asked of a name server, files written, USB disks attached,
  programs started and what they were refused, scripts and faults, each with its
  time. `ledger` shows the last forty, `ledger all` everything, `ledger save`
  writes them to `LEDGER.TXT`, and at power-off they are written there by
  themselves, before a kept session is written back to its stick. Logins are
  recorded too: who was let in, who was refused and why, a second factor made
  or taken off, a logout. Nothing is signed, and what went over a connection
  is not recorded. (December 11, 2026; run in QEMU on December 11 and 12.)
- **Pictures and documents**: `shot SCREEN.JPG` and `shot SCREEN.PDF` keep the
  screen as a JPEG or as a one-page PDF; `topdf IN OUT.PDF [a4|letter]` makes a
  PDF of a text file, a JPEG or a PNG. (December 11, 2026.)
- **Printing (`printer`, `print`) & Bluetooth (`bt`)**:
  - `printer set <ip> [port] [raw|ps|ipp]` or `printer usb`, then `print <file>`
    (Raw TCP/9100, PostScript/TCP, IPP/631 verified in QEMU; USB printer built).
  - `bt [reset|scan|lescan|test]` — USB Bluetooth HCI (`0xE0/0x01/0x01`); `bt test`
    verified in QEMU (real USB Bluetooth silicon not tested).
- **Audio recording (`record`)**: `record <file.wav> [seconds]` captures 48 kHz
  stereo WAV from the HD Audio input stream (verified in QEMU; live hardware mic
  not tested).

---

## 7. Honest Limits

- **QEMU only**: nothing has yet been tested on real hardware (including the
  target Lenovo 83JG laptop — Wi-Fi, touchpad, Radeon GPU, real TPM, USB
  printers/Bluetooth dongles, hardware microphones, and Secure Boot on real
  firmware remain unverified).
- **Modern sites** need the file `WEBKIT.PAK` at the top of the mounted volume and
  a machine with 3 GB of memory at least (4 GB and more for several heavy sites).
  The file is not part of the system: `scripts/webpack.py` makes it from a WebKit
  you have. Then letters typed are the page's, and the browser's keys are with
  Ctrl (L address, T new tab, W close, Q leave, H start page, E secure mode;
  Ctrl+Shift+Delete forgets everything). No downloads, printing, sound or video
  on such pages yet.
- **Browser without that file, and in secure mode**: supports an HTML + CSS subset (Flexbox, Grid, boxes, descendant
  selectors), JPEG/PNG, full GET/POST forms, session cookies, multi-tab browsing,
  `<audio>` (WAV/MP3) and `<video>` (MJPEG/AVI), RFC 6455 WebSockets, and a
  bounded ECMAScript-subset JS engine with live DOM. It is **not** a full modern
  browser engine (no JS ES6+ classes/promises/async/Canvas/WebGL/WASM, no H.264/VP9/AV1
  video, no frames/iframes), and has a unique handmade fingerprint (not equivalent
  to Tor Browser). **A page's script asks of the network its own origin only**
  (since December 12, 2026): what it asks of another origin is a GET without
  the person's cookies, read only when that server says any page may. Files of
  the machine are kept from every page of the Web (`file://`), and a page of
  the disk is kept from every network.
- **Text encoding and fonts**: ASCII (full printable 32–126) + Latin-1 Supplement
  (Western European accents) + `€` in the kernel's bitmap font; with a TrueType
  font as `FONT.TTF` on the volume mounted (every stick has one since
  December 22, 2026: Roboto, of `assets/fonts`) every
  character the font has — Greek, Cyrillic, Chinese with a font that has
  it — as the font draws it,
  without kerning, shaping (Arabic and the Indic scripts come out letter by
  letter), hinting or right-to-left order.
- **Accessibility**: 2× logical canvas, high-contrast theme, keyboard
  navigation, window snapping/drag-and-drop, and audio cues are implemented;
  there is no voice screen reader (TTS).
- **Disk encryption**: LUKS1 (`aes-xts-plain64`) is implemented and verified;
  LUKS2 JSON headers and BitLocker decryption are not implemented (BitLocker is
  detected only).
- **Filesystem repair**: `fsckfat` checks and reclaims orphan FAT32 clusters
  (verified in QEMU); exFAT/ext4/NTFS `fsck` tools are not yet implemented.
- **The TPM's sealing** (`luks seal`): tried only against a TPM emulator
  written here; a real TPM's answers were never seen. A disk sealed to a
  machine opens for whoever can start it as it was: it is not a second factor.
- **The ledger** is not signed: whoever can write the volume can change
  `LEDGER.TXT`. It says a connection was opened, not what went over it.
- **The secure drop's words** are four words (32 bits) from a list of this
  system's own: they show a machine in between, and are no password.
- **Kept pages** hold everything the page and its scripts fetched by `GET`
  while it was shown and what answered well (at most 128 things, 32 MB), in
  plain: look at the file before you give it to anyone. Nothing sent by `POST`
  is kept.
