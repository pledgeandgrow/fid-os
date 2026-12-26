# Fides OS — Fractal Kernel Vision

> A kernel where the same patterns repeat at every scale. Zoom in, zoom out —
> the structure is self-similar. A process is a kernel. A kernel is a process.

## Status

State on December 26, 2026.

**What is real today**

- Hardware grants, checked when the kernel is built: 184 modules hold one
  (`use x with { Port, PhysMem, Irq, Paging }` in `kernel/shell.fd`), and the
  compiler refuses a module a call it was not given.
- Programs are outside the kernel: ring 3, an address space of each, a gate
  with grants (`kernel/user.fd`).
- Most kernel faults end the thread or the command, not the machine.

**What is only the name**

- The commands, file systems, network stack and drivers run in ring 0, in one
  address space, by direct calls: a fault in any of them is a kernel fault.
  (What strangers send is read outside them since December 24 to 26, 2026:
  pictures, secure connections, web answers, packets and pages, each by a
  program in ring 3 — `kernel/service.fd`, `services/`.)
- 183 of the 184 modules with a grant take memory by a raw address. The
  interfaces between modules hand out addresses, so the grant confines
  nothing. Since December 23, 2026 the number may only go down: the names
  are kept in `scripts/physmem-grants.txt`, and no kernel is built while a
  module holds the grant that is not named there.
- The five phases exist as tables and functions with self-test commands
  (`caps`, `capfs`, `capcon`, `capnet`, `capkbd`, `capfb`, `caprtc`,
  `cappci`, `msg`, `msgfs`, `msgcon`, `msgproc`, `vmproc`, `domains`,
  `domtest`, `drivers`, `drvtest`, `drvtest2`). None of them changes how the
  kernel runs. They are to be deleted as the service manager takes their
  place (`service.fd` is real: its gate, its restarts and its requests are
  what the tables of phases 2, 4 and 5 were the name of).

| Phase | What exists | What is missing |
|-------|-------------|-----------------|
| 1. Capabilities | `capability.fd`: a global table of 128 entries, create, check, grant, revoke; gated wrappers for the console, disk, network, keyboard, framebuffer, RTC and PCI; the compiler's check of the grants in `shell.fd` | The checks of the table run only in the `cap*` tests. Every real path calls the subsystem directly, a handle is a plain integer, and the table is ordinary memory |
| 2. Messages | `msg.fd`: 8 endpoints of 15 messages, send and receive | No waiter: both are non-blocking, and the "servers" are functions the test calls in the same thread. (Real for one case: a request to a service and its answer, through a shared page, with a wait and a deadline: `service.fd`.) |
| 3. Address spaces | `vm.fd`, `user.fd`: page tables of each process, switched at each change of thread; programs run in ring 3 in them | No kernel module runs outside the kernel's own tables: programs, and services (`service.fd`), only |
| 4. Domains | `domain.fd`: 16 rows with a parent, a capability mask and a memory range | Nothing owns a scheduler, a heap or endpoints; the rows are written and read back |
| 5. Drivers | `driver.fd`: 8 rows with a domain, an endpoint and a state | No execution context; `driver_send` queues into the driver's own ring. (The real thing is `service.fd`: a program in ring 3, with a manager that starts it again when it dies; a driver that has a device is not yet one.) |

The first real step was on the language side: the bare-metal intrinsics take
hardware capabilities in the compiler, granted per module (`compiler-patch/`),
so that a module cannot touch a device the root did not grant it. That is
the "no ambient authority" principle, checked at compile time. The tables
above would then have something to enforce.

## What is a Fractal Kernel?

A fractal kernel has **self-similarity at every level of scale**. The same
architectural patterns, interfaces, and security model apply whether you're
looking at the whole OS, a single subsystem, or a single process.

Like a mathematical fractal: zoom in or zoom out, the structure looks the same.

## The Five Principles

### 1. Self-Similarity

The kernel, a subsystem, and a process all follow the same structure:
- A **capability space** — what they're allowed to access
- A **scheduler** — how they manage time
- A **memory manager** — how they manage space
- A **message interface** — how they communicate

A process can host its own "kernel" for its children. The same syscall
interface the kernel exposes to processes, a process can expose to its
children. Nest as deep as you want.

```
Kernel (root capability domain)
  ├── Process A (has capabilities: console, network)
  │     ├── Child A1 (has capabilities: console only)
  │     └── Child A2 (has capabilities: network only)
  ├── Process B (has capabilities: disk, filesystem)
  │     └── Child B1 (has capabilities: disk sector 0-100)
  └── Driver: E1000 (has capabilities: MMIO 0xFEB80000, IRQ)
```

### 2. Capability-Based Security

No ambient authority. No hardcoded addresses. A module or process can only
access what it was explicitly given.

- The E1000 driver gets a capability to MMIO range 0xFEB80000
- The filesystem gets a capability to disk sectors 0-1000
- The shell gets a capability to the console
- A process gets capabilities from its parent at fork time

**No global state.** The current 80+ hardcoded addresses in the architecture
doc are the anti-pattern. Each capability domain manages its own resources.

### 3. Uniform Message Passing

The same protocol for communication at every level:
- Kernel ↔ driver
- Driver ↔ driver
- Process ↔ process
- Process ↔ kernel
- Parent process ↔ child process

Not direct function calls. A message has: sender capability, receiver
capability, operation, payload. The protocol doesn't change with scale —
that's what makes it fractal.

### 4. Recursive Composability

A process can be a "kernel" for its children:
- It can schedule them (cooperative or preemptive)
- It can give them capabilities (subset of its own)
- It can isolate them (separate address space or capability-restricted)
- It can receive their messages and route them

The syscall interface is the same at every level:
```
fork()      → create child capability domain
exec()      → load code into a domain
send()      → send a message to a capability
recv()      → receive a message on a capability
map()       → map memory within your domain
unmap()     → unmap memory within your domain
```

### 5. No Global State

Every level manages its own resources:
- Each capability domain has its own heap (not a global heap at 0x300000)
- Each process has its own page tables (not identity-mapped shared space)
- Each subsystem has its own state (not hardcoded at 0x160000, 0x190000, etc.)

The kernel bootstraps the root capability domain. Everything else is spawned
from it, with explicit capabilities passed down.

## Four Tests of the Word

The word is a fact only when these can be shown, each one in the suite. Until
then it is the name of a direction.

1. **The same code in another place.** A component (a file system, a disk
   driver) runs unchanged inside the kernel's binary and outside it in ring 3,
   with only the module that carries its calls swapped, and its callers do
   not change.
2. **A group is a component.** The network stack, or a whole desktop, wrapped
   up, has the same kind of interface from outside as one driver, and can be
   nested inside another group.
3. **Nothing global.** A component reaches only what it was handed: memory,
   devices, the ones it may talk to. A picture of the whole system and a
   picture of one leaf are drawn with the same lines.
4. **One rule for failure at every level.** A driver, a file system or a
   subsystem that dies is restarted or routed around by its parent, the same
   way each time.

A fractal kernel always has a bottom: the hardware is flat (memory, interrupt
lines, ports), and something must hold the root. The real meaning is a root
small enough to read in a day, with everything else the same shape. This is in
the microkernel family; what is its own is that nothing changes with the
level.

## The Rule for New Code (December 18, 2026)

A new module reads or writes no memory by a raw address when the module that
owns that memory can give it an interface. It takes `PhysMem` for what it
must touch itself (its own device's registers, the pages it manages) and for
nothing else. A new module talks to the others by their functions, never by
an address one of them handed out.

## The Number to Watch

**183** modules take memory by a raw address on December 26, 2026 (150 on
December 18; 184 modules hold a grant in all). The rise is of new modules, each
named in `scripts/physmem-grants.txt`. The count is the compiler's: with a raw access
put back into a module that holds no grant, the build stops with
`Capability error: 'p_mem_read32()' requires 'PhysMem' capability (not granted to module ...)`.

- December 18: `dma` asks `pci.fd` for the kernel's table of PCI devices
  (`pci_dev_vendor`, `pci_dev_packed`) instead of reading it at its address;
  `wait` asks `isr.fd` for the uptime (`timer_ticks32`) instead of reading the
  counter at its. Two modules fewer.

The count falls by giving a module an interface, never by taking a grant
away: every one of them calls for memory today, so each one is a change to
how the module is given what it uses. A module freed of the grant is one that
could be moved out of the kernel's address space without a line of its memory
access changing. The grant is a rule kept when the kernel is built, not a wall
while it runs: in ring 0 every module still shares one address space, and a
module without the grant still calls functions that touch memory.

## Current Architecture vs. Fractal Ideal

| Principle | Current State | Gap |
|-----------|--------------|-----|
| Self-similarity | Flat modules with `use` imports — one level, no nesting | No recursive structure — can't host a kernel inside a process |
| Capability-based | The grants are checked when the kernel is built; 183 modules still take memory by a raw address, and the interfaces hand out addresses | No capability confines anything while the kernel runs |
| Uniform messaging | Direct function calls (`con_putc`, `e1000_send_frame`) | No message-passing protocol — modules are statically linked |
| Recursive composability | A program has page tables of its own and `fork()` copies them | No process can be a kernel for its children |
| No global state | Every address is a constant in `layout.fd` | The entire memory layout is global state |

## What the Current Architecture Actually Is

A **modular monolithic kernel** — modular in source (230 modules),
monolithic in runtime (one address space, one binary, direct calls).

This is a legitimate design (Linux is this), but it's not fractal. The
modularity is a source-code organization, not a runtime architecture.

## Path to Fractal (Incremental)

This is a fundamental redesign, not a refactor. But it can be done
incrementally. The order below is the one of December 18, 2026; the phases
are those of the table above.

**Changed on December 23, 2026:** the road that comes first is the service.
`kernel/service.fd` runs a program built by the compiler in ring 3, in an
address space of its own, keeps it running and talks to it through a shared
page; each way it can die was made to happen and ended only it (the suite's
case `service`). In that order: the engine of the browser as a service (then
a hostile page ends a process, not the kernel), then the readers of packets
and of files, then the drivers that have devices; the exercise tables of
phases 2, 4 and 5 (`msg.fd`, `domain.fd`, `driver.fd`,
`capability_enforce.fd`) are deleted as it takes their place. The order of
December 18 follows, as it still holds for what is not a service.

1. **Interfaces instead of addresses.** The modules that own memory stop
   handing out its address and give a function instead, module by module,
   starting with those that touch the least: the number above goes down, each
   step with the whole regression run. (Begun: the number may only go down,
   `scripts/physmem-grants.txt`.)
2. **One subsystem by messages.** A message protocol (sender, receiver,
   operation, payload) and one subsystem — the file system — asked by it from
   the shell's commands. The pattern proven there, then the others.
3. **Drivers outside the kernel.** Each driver a program in ring 3 with only
   its device in reach, started again when it dies, its device unable to write
   where it was not told (an IOMMU). The half that is a service is in this
   tree (`service.fd`); the half that has a device (the RTL8139, run as a
   program on December 16, 2026) is to be rebuilt on it.
4. **A process that is a kernel to its children.** The same six calls at every
   level; a process that gives its children a subset of what it holds.

### What was called the phases (November 28)

- Phase 1: Capability System (foundation)
- Phase 2: Message Passing (one subsystem as proof)
- Phase 3: Per-Process Page Tables (isolation) — done for programs: each runs
  in page tables of its own in ring 3, a fault in one ends it and not the kernel
- Phase 4: Recursive Processes (the fractal moment) — `fork`, `exec` and
  `wait` exist for programs; a process is not yet a kernel to its children
- Phase 5: Driver Isolation (fully fractal) — a service that is a program is
  in this tree (`service.fd`); a driver that has a device is not yet one

## Blockers

Of November 28, all three are gone: user mode exists (the gate, SMEP, SMAP),
a page fault is handled, and the compiler checks the hardware grants.

What blocks now:

1. **Interfaces hand out raw addresses.** Until they give functions instead,
   the grant confines nothing (the number above).
2. **No message between two modules on a real path.** `msg.fd` is an exercise.
3. **No driver outside the kernel in this tree.**
4. **DMA is not confined.** A driver that can program its device can make it
   write anywhere until an IOMMU does the confining; the emulator has one of
   each kind (`intel-iommu`, `amd-iommu`) to build against.

## Non-Goals

- **Not a microkernel** (to begin with) — microkernels put everything in user
  space. Fractal kernels can start monolithic and decompose incrementally.
- **Not a unikernel** — unikernels compile everything into one binary with
  no protection. Fractal kernels have isolation at every level.
- **Not an exokernel** — exokernels expose hardware directly. Fractal kernels
  abstract at every level, but the abstraction is the same at every scale.

## References

- **seL4** — capability-based microkernel with formal verification
- **Fuchsia/Zircon** — capability-based, message-passing kernel
- **Barrelfish** — multikernel (per-core kernels, message passing)
- **HelenOS** — capability-based, microkernel, hierarchical
- **Genode** — the nearest neighbour: a recursive tree of components where
  each is given only what its parent hands it, and a subsystem is a parent
