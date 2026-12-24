# Plan: hostile input leaves ring 0 — the engine as a process, and the memory grant taken back

## Context

You chose two weaknesses to focus on: the browser is not for today's web, and isolation is unfinished. Three read-only surveys show they share one root: **hostile input (pages, scripts, packets, files) is handled by ring-0 code that can write any address.**

Measured today:
- **176 of 198 kernel modules** hold the memory grant (`PhysMem`). The compiler already refuses a raw access in a module without it (a build error), so the *proof* is free; the conversion is the cost. Two modules were freed this way on December 18 (`dma.fd`, `wait.fd`).
- **85 modules face hostile input:** 36 network (29,000 lines), 20 decoders (29,000), 29 disk and filesystem (22,000). No checked buffer type exists: a frame or a page travels from the network card to the HTML reader as a raw pointer and a length at every hop.
- **Ring 3 cannot host the new engine:** 24 calls, no shared memory, no display, no mouse, no wall clock, 4 processes, no floating-point state saved at a context switch, and no Fid program has run there in this tree. The ring-3 work of December 16 (Fid programs in ring 3, shared memory, blocked waits, a restart manager) was never committed and its copies are gone — but my notes keep its whole design and lessons.
- The new engine (38,000 lines, proven on the host) has no kernel import and a 12-function memory boundary (`engine/mem.fd`): it was written to be a user-mode process.
- The "fractal" tables enforce nothing: `msg.fd`, `domain.fd`, `driver.fd` are called only by their own tests; `capability_enforce.fd` has no caller.

**Approach:** hostile input leaves ring 0 by two roads. Code that is being rewritten anyway (the engine) moves out as a process. Code that stays loses the grant through a checked buffer interface. The restart manager and the request path become the real driver/message machinery; the exercises are deleted.

**Your decisions today:** kernel side first; replace the exercise tables and delete them.

---

## Stage 0 — lock the hole (days)

- `scripts/capability-audit.py` gets `--check` and a kept list (`scripts/physmem-grants.txt`, the 176 names). The kernel build fails if a module gains the grant or a new one takes it; a name may only be struck. Wired into the build (`Makefile`) and into the suite's kernel build in `scripts/qemu-regress.sh`.
- The unchecked single-address reads in today's page path get bounds checks (`wd_c` in `kernel/webdoc.fd:353`, `br_r64` in `kernel/browser.fd:310`) — cheap insurance until those modules are replaced.

## Stage 1 — ring 3 can host a real program (2–3 weeks)

Rebuilt into the tree from the December 16 design, in a private copy first:

1. **`kernel/user.fd`** — `pr_load_image` (a service's pages at 128 MB and above: the kernel's low memory is mapped inside a process's tables); service slots beside the 4 program slots; **floating-point state saved and restored at every switch** and initialised at a process's start (hand-assembled bytes if `asm!` cannot encode them, as `ltr` was done); a wall-clock call.
2. **`scripts/mkprog.py`** (rebuild of `mkdrvprog.py`): `fid emit --boot --load`, `main` found as `scripts/mkdrv.py` finds it (signature `BAF4000000EEF4EBFD`), the run time's heap base moved as mkdrv patches it; the image is a file on the RAM disk, not a hex literal (the engine will be megabytes).
3. **Service calls from 24:** shared memory (a block mapped into one process only, not executable — reuse `pr_map` and `kv_dma_alloc`), wait blocked and wake, next request and reply, a print for probes. The gate both ways: a service gets none of a program's 24 calls, a program none of the service calls.
4. **`kernel/sched.fd`** — a real blocked state for processes, `kthread_wake`.
5. **New `kernel/service.fd`** — the restart manager: states none/running/to-start-again/stopped; a restart 200 ticks after an end; three ends within 2,000 ticks of a start leave it stopped; requests as words in a shared page with a sequence number and a 500-tick deadline; a missed deadline ends the service and it starts again.
6. **`services/toy/main.fd`** — registers, answers, dies on demand in each way.
7. **A probe for the engine:** the bare run time's heap is a bump with no free; a service that allocates for a long time measures what the run time itself uses, to decide whether it needs a real allocator before the engine moves in.

**Proof (QEMU, new suite case `service`):** the toy dies by a bad write, a division, an overflow, a port not given, an endless loop, a stack overflow, an exit; after each the kernel answers and the toy answers the next request; three in a row leave it stopped, `service start` brings it back; two programs using doubles beside it keep exact results; the pool's free pages are unchanged. Then `core fuzz files smap bigheap bigheapram bigheap5g rtl8139 devload` on that kernel, **two whole runs** (about an hour and a half each), the documents, and a checkpoint on your word — this work was lost once.

## Stage 2 — the engine as a service (2–3 weeks, starts when `service` passes)

- **New `kernel/engine.fd`:** the browser's client. Page bytes go to the engine through shared memory; it answers with what it built. As layout lands on the host (Stage 4), it paints into a shared pixel buffer and the kernel's desktop composites it as a window; keys and mouse travel to it as events in a ring. New calls for that: `present`, `next event`; more slots when a process per site comes.
- **`engine/mem_os.fd`:** the Fides OS form of `engine/mem.fd`, same names.
- `kernel/webdoc.fd` and `kernel/js.fd` are **deleted** the day the engine passes the case `browser`; until then they stay, hardened.
- **The exercises go:** `msg.fd`, `domain.fd`, `driver.fd`, `capability_enforce.fd` deleted; `kernel/service.fd` keeps the design's names (`driver_register/start/stop`); `docs/fractal-vision.md` rewritten to say what is real.

**Proof (suite case `engine`):** a page from the lab's server goes through the engine process; a fuzzed page that killed the old reader kills only the engine, the page says its script was stopped, the engine is back. *This is the proof for both weaknesses: a hostile page is a dead process, not a kernel fault.*

## Stage 3 — the grant taken back, hostile readers first (starts with Stage 2; first tranche 4–6 weeks; the three classes about 3 months)

- **New `kernel/buf.fd`:** a checked byte buffer by handle — `buf_alloc`, `buf_len`, `buf_get8/16/32/64`, `buf_put…`, `buf_free`; an index out of range reads nothing and is counted. Only `buf.fd` holds the grant. The form is settled on the first module (`zip.fd`: input, output and scratch as handles; the module's own state in fixed-size module arrays).
- **Order:**
  1. Decoders that stay in ring 0 and take a buffer: `zip`, `jpeg`, `png`, `wav`, `mp3`, `truetype`, `jsonval`, `yamlval`, `tomlval`, `pdf`.
  2. The network's input path: `eth_handle_frame`, `arp_handle`, `icmp_handle`, `tcp_handle` in `net.fd`; `ipv6`, `netproto`, `tcpstream`; then `tlsclient`'s record layer, `webget`'s header reader, `ssh2`, `websocket`, `wireguard`, `wpa`.
  3. Disk readers: `fs.fd` (FAT32), `ext4`, `exfat`, `ntfs`, the partition readers in `block`/`storops`.
- `webdoc`, `js` and `browser` are **not** converted: the engine process replaces them.
- **Proof per module:** remove the grant; the compiler's `Capability error` lists every access to convert; the kernel builds; the name is struck from the kept list; the module's suite cases and `fuzz` pass. The network's cost is measured before and after the first tranche (`netcases.sh`).
- **Target:** 176 modules with the grant, down to about 91 (the three hostile classes at zero).

## Stage 4 — the engine to today's web (host first; the long pole)

Per the approved plan of December 17, each piece carried into the ring-3 engine the day its host proof passes: computed values, then layout and painting against Chrome (2–3 months); the script engine against Node (2–3 months); events and the page's interfaces (1–2 months); formats after.

## Stage 5 — drivers as services (after Stage 3's network tranche)

`rtl8139` as a program (rebuilt from the notes; its intermittent fault, one run in sixteen, found first), then E1000 out of `net.fd`, then storage and USB.

---

## What this does not give

- **DMA stays unconfined** (no IOMMU): a buggy driver's device can still write memory.
- **About 91 modules keep the grant** (core, desktop, console, drivers with device memory): later rounds.
- **Nothing runs on hardware.**
- **Chromium quality stays years away**; a page of today's web laid out and responding in the OS remains around the middle of 2027 — now *outside the kernel*.

## Rules kept

- Work in a private copy under `AppData\Local\fides-stable`, never Temp; applied to the working tree when proven. The other session's four kernel diffs (`browser.fd`, `desktop.fd`, `mouse.fd`, `webdoc.fd`) are left alone and merged when they land.
- Nothing committed without your word; no downloads; nothing on hardware.
- Heavy host work never beside a whole run.

## Verification

- **Every stage:** its new suite case in QEMU, then the existing cases of what changed (`scripts/qemu-regress.sh`, 70 cases; `netcases.sh <copy> [cases]` for chosen ones), then two whole runs in a frozen copy (`scripts/stable-check.sh freeze`, the harness's `copyruns.sh`).
- **Stage 0:** the build fails when a module gains the grant.
- **Stage 1:** case `service` as above.
- **Stage 2:** case `engine` as above, and `browser` keeps its checks.
- **Stage 3:** the compiler's capability error per module; `capability-audit.py --check`; `fuzz` and the subsystem's cases.
- **Documents** (`architecture.md`, `threat-model.md`, `fractal-vision.md`, `drivers.md`, `editions.md`, README, `feature-roadmap.md`) brought up to date with each stage.

## First on approval

Stage 0, then Stage 1 items 1–6 in a fresh copy of the tree as it builds now.