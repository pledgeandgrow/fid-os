# A driver's fault must not take the kernel down

## Context

You asked for Redox's guarantee: a driver that crashes ends itself, not the kernel.

Today (read in `kernel/isr.fd`, `docs/drivers.md`, `docs/threat-model.md`):
- A trap in a driver is only half-contained: the thread it ran in is ended or the shell drops the command. The driver is not restarted, so its device is dead until reboot.
- A stray write is not contained at all: every driver shares the kernel's one address space.
- The kernel already has the isolation half (a ring-3 process with its own address space, pre-emptive scheduling, a gate that checks every pointer) and the device half (the driver interface `kernel/kv.fd`, DMA memory below 4 GB, interrupt routing). Nothing joins them, and no Fid program has ever run in ring 3.

Goal: each driver becomes a ring-3 program with only its own device in reach. A fault, a stray write, a port it was not given, an endless loop or a panic in a driver ends that driver; the kernel goes on and starts the driver again.

## The design

- **Driver = a process.** Its own address space, kernel pages supervisor-only, SMEP/SMAP/NX on, as for programs today.
- **Device grants.** I/O ports through a per-driver permission map; device memory (BARs) mapped into its space only; DMA memory and shared pages mapped identity on both sides.
- **The kernel never trusts a driver.** Every length and index coming from shared memory is checked before use, like the gate checks pointers.
- **The kernel never waits without a deadline.** Data (frames) moves through rings in a shared page with no waiting; control (start, stop, set address) is a request with a timed reply.
- **Interrupts are recorded, not served.** The handler marks the driver's interrupt, masks the line, wakes the driver. Nothing of a device runs in interrupt context.
- **A dead driver is started again**, at a bounded rate; while it is down its device does not answer and everything else goes on.

## Round 1 (this approval): the kernel pieces and the first real driver

**Step 0 — base.** Apply the proven file work and browser fix to the working tree, confirm it matches the tested copy, commit as a checkpoint (no push). Your answer above.

**Step 1 — a Fid program in ring 3** (go/no-go).
- `scripts/mkdrvprog.py` builds a driver image with `fid emit --boot --load 0x10000`, reusing `scripts/mkdrv.py`'s entry discovery, and writes its bytes into a generated source file, as `scripts/build-user.sh` does for the test programs.
- `kernel/user.fd`: a new loader beside `pr_load_flat` (`pr_load_image`), a driver-side interface whose calls are system calls through `int 0x80`.
- Proof: a Fid program prints through the gate and exits. If the compiler's run time does something privileged in ring 3, the builder patches that byte pattern, as `mkdrv.py` patches the heap base; if that fails, I stop and report.

**Step 2 — device grants for a process.**
- I/O ports: raise the task segment's limit in the descriptor table and reload the task register once (a four-byte code stub, since the compiler's inline assembler has no `ltr`); `pr_switch` writes each context's map base.
- DMA block and shared pages: mapped with the existing `pr_map`.
- Driver-only system calls (numbers from 24): the calls a driver makes today through `kernel/kv.fd`, plus register, wait-for-interrupt, next request, reply.
- Interrupts: mask/unmask helpers in `kernel/intr.fd`; `net_irq_handler` records and wakes.

**Step 3 — a toy driver and the lifecycle.** `drivers/toy/`: registers, answers a request, and dies on demand in each way (a write to kernel memory, a division by zero, a port not granted, an overflow, an endless loop). A new module (the driver-program manager) starts drivers, notices a death through `pr_exit`/`proc_reap`, fails what was pending, restarts after a pause, and stops restarting after repeated deaths. Drivers get reserved process slots and a real blocked state (`sched.fd`), so waiting drivers cost no processor time and programs cannot starve them. Commands: `drivers` shows each driver's state; `driver crash NAME KIND` is the test handle.

**Step 4 — the RTL8139 network card as a program.** It already goes through the interface, so `kernel/rtl8139.fd` is used unchanged; a new entry file gives it its loop. `kv_nic_*` in `kernel/kv.fd` get a second backend (rings in a shared page). The ring-0 driver file of `devload` stays as it is until Round 5.

**Step 5 — proof, suite, checkpoint.**
- New suite case: each way of dying on the toy driver and on the real card; after each, the kernel answers, the driver is back, DHCP and a ping work; a file read between crashes; no kernel fault; free pool pages the same before and after.
- Existing cases over that card (`rtl8139`, `netclients`, `netservers`, `ipv6`) must pass; I measure the network before and after and report the cost. If a case slows past its limit, I add direct context hand-offs before going on.
- Two clean whole runs, then a checkpoint (no push). Documents updated: `docs/drivers.md`, `docs/architecture.md`, `docs/threat-model.md`, `docs/editions.md`, the roadmap.

All work in private copies, proven in QEMU only. Nothing here will have run on hardware.

## Later rounds (described, not built now; each with its own two whole runs)

2. **E1000** (the suite's default card): out of `net.fd` into its own module, then a program. From there every network case runs through a ring-3 driver.
3. **Storage**: a storage interface, then ATA, AHCI and NVMe as programs.
4. **USB and sound** as programs.
5. **Signed driver programs loaded from files** (replacing the ring-0 driver file), and an **IOMMU** so the device itself cannot write outside what it was given.

## What this will and will not guarantee after Round 1

- Holds for the RTL8139: a fault or stray write in the driver cannot touch kernel memory; the driver is restarted.
- Does not hold yet for storage, USB, sound or the PS/2 keyboard and mouse (still ring 0, later rounds).
- Does not stop a buggy driver from making its device write memory by DMA: that needs the IOMMU (Round 5). Redox has the same gap without one.
- Unchanged: a fault inside the kernel's own fault handler still halts the machine.

## Files

- Kernel: `kernel/user.fd` (loader, driver slots, blocked wait, I/O map switch, driver system calls), new `kernel/drvprog.fd`, `kernel/kv.fd`, `kernel/net.fd`, `kernel/intr.fd`, `kernel/sched.fd`, `kernel/isr.fd`, `kernel/shell.fd` (imports), `kernel/layout.fd`, generated `kernel/driver_images.fd`.
- Drivers: new `drivers/kv3.fd`, `drivers/rtl8139/main3.fd`, `drivers/toy/main.fd`; `kernel/rtl8139.fd` unchanged.
- Scripts and docs: `scripts/mkdrvprog.py`, `scripts/qemu-regress.sh`, the five documents.

## Verification

Each step gets its own QEMU probe before the next starts: the program in ring 3; a port allowed and a port refused; a shared page read and written from both sides; a request answered; each death survived with the pool unchanged; the real card driven, crashed and back. The validator of untrusted shared memory also gets a host check with `fid run`. Then the suite's cases, then the two whole runs.