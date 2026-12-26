# Fides OS — The plan for a first product: a secure browsing PC

> Written December 24, 2026, for the year 2027. This is a plan, not a record:
> nothing in it is done unless the text says so. What is built, and how far it
> was run, is in `roadmap.md` and `feature-roadmap.md`.

## The product

**A small wired PC that does one thing: browse the web, and forget everything
at the end of each session.** It is sold ready to use, with Fides OS installed
and updates included.

- **For:** reception desks, libraries, waiting rooms, shared desks, visitors.
- **Default mode:** a full modern engine, run as a Linux program that the
  kernel keeps away from the rest of the system.
- **Secure mode:** Fides OS's own browser with scripts off. Some pages will
  not look right, and the screen says so.
- **The promise to test, not to assume:** after a restart, nothing of the last
  session is left on the machine.

**Not in the first version:** laptops, Wi-Fi, Bluetooth, printing, several
screens, films from paid services that need copy protection, installing other
applications. No sale for banking, medical or safety use.

**Why a wired mini PC.** Wi-Fi has no chip driver, the touchpad is only found,
and battery and sleep have never run on a real machine. A wired desktop needs
none of them, and its picture can come from the display the firmware sets up.

## Where it starts from

| Needed for the product | Today |
|---|---|
| Runs on a real PC | **Never tried.** Everything ran in the QEMU emulator only |
| Wired network | Intel cards of three families ran in the emulator; Realtek gigabit is written and has never run |
| Installs on a disk | `install` ran in the emulator |
| Refuses a changed system | Signed start with the project's own key ran in the emulator |
| Updates | Since Dec 26: fetched by the machine, tried once, and back to the version before if it fails. No server yet; the loader and the engine are not updated |
| Forgets a session | `toram`, and the choice to keep or discard, ran in the emulator |
| Linux programs | Shell tools, threads, signals and pipes run, and since Dec 24 the network (curl, wget). Their threads run on up to 8 processors. **No display**, 24 programs, some 900 threads |
| A modern browser engine | Since Dec 26 WebKit shows GitHub, YouTube, Wikipedia and others in the emulator, scripts on. **Its own sandbox is off**; no video, no downloads; the build used is a test build that we cannot give out |
| Trust | A threat model and a security policy exist. No outside review, no address to report a fault to |

## The three things that can sink it

1. **The engine may need more of Linux than we can build in time.** It is
   proved or dropped in the first three months, before the product work.
2. **The engine's own walls.** Chromium keeps websites apart with Linux's
   process namespaces and system-call filters (`seccomp`). Fides OS has
   neither. Switching that protection off would leave one bad site free to
   read what the engine holds for another. **We do not sell with it off.**
3. **Updates never stop.** Chrome has moved to a new version every two weeks,
   with security fixes every week. A secure browsing PC that falls behind is
   not secure. This is the largest running cost, for as long as one is in use.

## The year

Two tracks run side by side in the first half, because either can stop the
project: **A, the real PC** and **B, the engine**.

### Stage 1 — Prove it (January to March)

| Track | Work |
|---|---|
| A | First start on the PC here, then buy two identical units of the chosen mini PC |
| A | Wired network, disk, keyboard, mouse, sound and restart on that model; each fault found becomes a test |
| A | Install, signed start and a power cut while writing, on the real disk |
| B | Network calls for Linux programs: TCP, UDP, local sockets, `epoll`, timers (done Dec 24, in the emulator) |
| B | Shared memory files, and a place on the disk for large files (the first done Dec 26; large files are in memory only) |
| B | A real `curl` fetches an https page (done Dec 24); then the engine turns a page into a picture (done Dec 26, in a window, in the emulator) |

The B track is ahead: what is left of it before the gate is an engine that may be
given out, its sandbox, and the same on the real PC.

**Gate 1, March 31.** All of these, or the plan changes:
- 14 days running on the real PC with no crash and no damaged file.
- The engine draws five well-known sites to a picture, scripts on.
- A written list of what the engine still asks for that Fides OS lacks.

*If the engine fails here:* run it with a small Linux inside a virtual machine
that Fides OS controls. That is less work on compatibility, but it needs a
virtual machine monitor and it ships Linux too. *If the PC fails here:* change
model once, before any customer is promised anything.

### Stage 2 — A browser people can use (April to June)

- A window that shows what the engine draws, with keyboard, mouse, clipboard
  and sound.
- Programs on every processor of the machine. Video in software needs it.
- Process namespaces and system-call filters, so the engine's own protection
  is on.
- The default and secure modes behind one simple switch.
- A fixed list of 50 sites, checked at every engine update.

**Gate 2, June 30**, on the real PC:
- 45 of the 50 sites can be used for their main task.
- An eight-hour session without a restart; a 1080p video plays smoothly.
- The engine starts with its protection on.

*If it fails:* no product this year. Release a free public preview with the
secure mode, and decide again at the end of September.

### Stage 3 — A product, not a demo (July to September)

- **Updates:** two copies of the system on the disk; a new one that does not
  start goes back to the old one by itself. An engine fix reaches customers
  within 72 hours of its release.
- **Recovery:** back to a clean system in under ten minutes from a stick.
- **The session:** wiped at the end, checked by reading the disk afterwards.
- **For the owner:** home page, allowed sites, idle time, language and keyboard.
- **Outside security review** of the start-up chain, the network code, the
  updates and the wall around Linux programs. Book it in April.
- A list of every bundled part with its licence, and an address to report
  security faults to.

**Gate 3, September 30:**
- No serious finding of the review left open.
- 100 updates in a row, 20 of them cut by pulling the plug, all recover.
- 30 days on five PCs without anyone touching them.

### Stage 4 — Paid pilot (October to December)

- Two or three customers, five to ten PCs in all, a signed agreement that says
  "pilot", and a normal PC ready as a replacement.
- One place for support, an answer the same working day.
- Every fault counted. No new features until the pilot ends.

**Gate 4, mid-December. General sale only if:**
- At least two customers want to keep it and pay the full price.
- Fewer than one fault a month per PC needs a visit or a call.
- The legal file for the countries of sale is complete.

## Law and licences

- **EU, if sold there:** the Cyber Resilience Act. Its reporting duty has
  applied since September 11, 2026: an exploited fault is reported within
  hours, not weeks. The whole law applies from **December 11, 2027**, the very
  end of this plan. Operating systems and browsers are, as we read it, among
  the "important" products with stricter checks. Ask a lawyer in January.
- **The engine:** its licence notices go with the product. The names and logos
  of Chrome and Firefox are not ours to use.
- **Video:** H.264 and AAC may need patent licences.
- **Our own code** is under the MIT licence, so anyone may copy it. What is
  sold is the ready PC, the updates and the support.
- **The name:** check that "Fides" is free to use for software before
  printing it on anything.

## What costs money

No figures here: none has been quoted yet. Ask for the first three in January.

1. The outside security review, probably the largest single bill.
2. A lawyer for the EU law, the pilot agreement and the name.
3. Insurance for a product sold to businesses.
4. Two test PCs now, three more in summer, then the pilot's.
5. A build machine for the engine and a server for updates.

## The first 30 days

| When | You | In the code |
|---|---|---|
| Dec 24–31 | Agree on the product above | Full test run on the current system; network calls for Linux programs begin |
| Jan 1–10 | Start the Lenovo from a stick, with nothing on it that matters, and bring back its report | Faults from that report; local sockets, `epoll`, timers |
| Jan 11–17 | Choose and buy two identical mini PCs | `curl` fetches an https page in the emulator |
| Jan 18–24 | Talk to five possible customers; ask what they use now and what it costs them | Shared memory files; larger files on disk |
| Jan 25–31 | Lawyer and review quotes; allow the engine's download | First try of the engine without a window; list what is missing |

**Choosing the mini PC:** a wired Intel card of the e1000e or igb families is
the safest guess: one chip of each has run in the emulator, though not the
I219 most office PCs have. A model with only a
Realtek card waits for the Lenovo's test, whose card is one.

## Rules for the year

- A feature that no gate needs waits until after the pilot.
- "Works" means on the real PC. The emulator finds faults; it proves nothing
  to a customer.
- The whole test suite passes before each gate, on the same build that is
  judged.
- A missed gate is not moved by more than two weeks. After that, its "if it
  fails" is what happens.

## Sources

Read December 24, 2026:

- [CMS, on the reporting duty of the Cyber Resilience Act](https://cms.law/en/int/legal-updates/ready-respond-report-the-cyber-resilience-act-s-reporting-regime-is-here)
- [Chrome's two-week release cycle](https://developer.chrome.com/blog/chrome-two-week-release)
- [Chromium's Linux sandbox](https://chromium.googlesource.com/chromium/src/+/2e58032c7960fdd40ce5b2107761e78ab31bf474/docs/linux_sandboxing.md)
