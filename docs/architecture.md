# Fides OS — Architecture

> A bare-metal x86-64 kernel in Fid, built by `fid emit --boot` into a
> Multiboot 1 and 2 image. Started directly (`qemu -kernel`, GRUB) it runs
> on the compiler's own boot code; from a USB stick a small loader hands it
> the machine after the firmware. Exercised in QEMU on both paths; see
> "Testing".

## 1. Boot

Two ways in, one kernel:

```
  QEMU -kernel or GRUB                          a USB stick on a UEFI PC
       │  loads the image at 0x1000000               │  the firmware starts \EFI\BOOT\BOOTX64.EFI
       ▼                                            ▼
  the compiler's boot code                     boot/efi/loader.c (C)
       │  saves the loader's magic at 0x520          │  watchdog off; notes the firmware's display
       │  and its info pointer at 0x528              │  reads \kernel.bin, leaves the firmware's services
       │  page tables: PML4 0x70000, PDPT 0x71000,   │  writes a Multiboot 2 information structure
       │  PDs 0x76000-0x79FFF                         │  (the display, the memory map, the ACPI root),
       │  (the first 4 GB identity-mapped,            │  leaves the kernel a 64-byte note at 0x58000,
       │  2 MB pages, flags 0x83)                     │  goes down to 32-bit protected mode, enters
       │  user tables 0x72000-0x75FFF                 │
       │  TSS at 0x4000, stack top 0x90000            ▼
       │  IDT at 0x1000, every @interrupt(N)     the compiler's boot code
       │  function on its vector, PIC remapped,      │  (the same as at left, from its own entry on)
       │  IRQ0 and IRQ1 unmasked                     ▼
       ▼                                       kernel/shell.fd :: main()
  kernel/shell.fd :: main()
```

What `main()` starts, in order: the consoles, the scancode ring and the
shift and caps state, the heap, the tables of threads, processes, files,
history and statistics, the scheduler, the network tables; the FAT32
volume and the initrd if an ATA disk answers; the PCI scan and ACPI; then
the display as the loader left it (mapped where it is, above 4 GB if
need be), interrupts through the I/O APIC when ACPI gives one, the NVMe
disk and its EFI partition (read-only), the USB controller, the sound
controller, the gate for user programs and their address space, the
memory filesystem, and the other processors the ACPI tables name.

Nothing is needed from a disk before the prompt: with none, the file
commands say so and everything else works.

The loader's note (`LM_BOOT_INFO`, 0x58000): a magic at `[0]`, at `[8]`
where the firmware's memory map was copied to, `[16]` its size, `[24]`
the size of one entry, `[32]` the ACPI root pointer. `boot.fd` reads it:
the page pools never give out a page the firmware still holds, `acpi.fd`
takes the root pointer from it before searching, and `boot` reports where
the firmware's memory lies on the kernel's fixed tables.

## 2. Memory

One file names every region: `kernel/layout.fd`. The table below is
the part of it a reader needs most (that file is the source of truth, and has
more;
`python scripts/layout-check.py` checks the regions do not overlap).

| Address | Name | Size and use |
|---------|------|--------------|
| `0x600` | `LM_SCANCODE_RING` | 16 × 8 bytes: scancodes from the keyboard to the shell |
| `0x680` | `LM_SCANCODE_HEAD` | 1 byte: next slot to write |
| `0x688` | `LM_SCANCODE_TAIL` | 1 byte: next slot to read |
| `0x689` | `LM_KBD_SHIFT` | 1 byte |
| `0x68A` | `LM_KBD_CAPS` | 1 byte |
| `0x68B` | `LM_KBD_EXTENDED` | 1 byte: next scancode is 0xE0-prefixed |
| `0x690` | `LM_TIMER_TICKS` | 1 byte: IRQ0 count, wraps at 256 |
| `0x695` | `LM_INITRD_LOADED` | 1 byte |
| `0x696` | `LM_INITRD_NUM_ENTRIES` | 4 bytes |
| `0x6A0` | `LM_MOUSE_STATE` | 7 bytes: dx, dy, buttons, packet byte, x sign, y sign, moved |
| `0x6B0` | `LM_MOUSE_CURSOR_X` | 4 bytes |
| `0x6B4` | `LM_MOUSE_CURSOR_Y` | 4 bytes |
| `0x6C0` | `LM_SHM_NEXT` | 8 bytes: shared-memory bump pointer (unused) |
| `0x6F0` | `LM_AUDIO_FREQ` | 4 bytes |
| `0x6F4` | `LM_AUDIO_ON` | 4 bytes |
| `0x6F8` | `LM_NOTE_TABLE` | 48 × 4 bytes: note frequencies |
| `0x7C0` | `LM_MELODY_BUF` | melody being played |
| `0x8000` | `LM_AP_TRAMPOLINE` | 4 KB: real-mode code that brings another processor into long mode (`ap_trampoline.asm`) |
| `0x10000` | `LM_USER_PROGRAM` | 8 KB: the user program |
| `0x12000` | `LM_USER_STACK` | 8 KB of stack; the pointer starts at its top, 0x14000 |
| `0x14000` | `LM_USER_HEAP` | 48 KB, to 0x1FFFF: `brk` moves in it |
| `0x50100` | `LM_NET_MAC` | 6 bytes: the card's address |
| `0x50200` | `LM_PRINT_BUF` | 16 bytes: digits of print_dec / print_hex |
| `0x50400` | `LM_NET_IP_BUF` | 4 KB: IPv4 header + payload of the frame being sent |
| `0x51000` | `LM_NET_PKT_BUF` | 4 KB: an ICMP, UDP, TCP or DHCP packet being built |
| `0x53000` | `LM_HTTP_BUF` | 256 bytes: HTTP request (tcp command) |
| `0x58000` | `LM_BOOT_INFO` | 64 bytes: the loader's note (boot.fd) |
| `0x80000` | `LM_INPUT_BUF` | 256 bytes: the shell's input line |
| `0x80100` | `LM_INITRD_NAME_BUF` | 256 bytes: initrd entry name |
| `0x81000` | `LM_VAR_EXPAND_BUF` | 512 bytes: line after $var expansion |
| `0x83000` | `LM_CHAIN_BUF` | 256 bytes: line saved for `a ; b` |
| `0x84000` | `LM_REDIR_NAME_BUF` | 256 bytes: `> file` target name |
| `0xB8000` | `LM_VGA_TEXT` | 80 × 25 × 2 bytes |
| `0x140000` | `LM_INITRD_BUF` | 1.25 MB reserved; only sector 10 is read |
| `0x150000` | `LM_PCI_TABLE` | 256 × 16 bytes |
| `0x160000` | `LM_PROC_TABLE` | 64 × 64 bytes: process descriptors |
| `0x170000` | `LM_SIGNAL_TABLE` | 64 × 8 bytes: signal handlers |
| `0x180000` | `LM_PIPE_TABLE` | 15 × (16 + 4096) bytes, ends at 0x18F0FF |
| `0x190000` | `LM_FD_TABLE` | 16 × 32 bytes |
| `0x1A0000` | `LM_E1000_TX_DESC` | 16 × 16 bytes |
| `0x1A0100` | `LM_E1000_RX_DESC` | 16 × 16 bytes |
| `0x1A0200` | `LM_E1000_TX_BUF` | 16 × 1518 bytes, ends at 0x1A619F |
| `0x1AE100` | `LM_ARP_CACHE` | 16 × 16 bytes: [ip:4][mac:6][pad:6] |
| `0x1AE200` | `LM_PING_STATE` | 24 bytes: echo id, seq, send tick, BOOTP reply flag, reply flag, reply ip |
| `0x1AE300` | `LM_PING_STATS` | 12 bytes: sent, received, sum of round trips |
| `0x1AE400` | `LM_DHCP_BUF` | 300 bytes |
| `0x1AE700` | `LM_UDP_SOCKET_TABLE` | 8 × 32 bytes |
| `0x1AE600` | `LM_TCP_SOCKET_TABLE` | 4 × 40 bytes |
| `0x1AF700` | `LM_TCP_FLAGS` | 16 bytes: connect flag, recv flag, recv length |
| `0x1B0000` | `LM_FB_INFO` | 64 bytes: address, size, cursor |
| `0x1B1000` | `LM_FB_FONT` | 96 × 16 bytes |
| `0x1C0000` | `LM_SLAB_META` | 4 × 16 bytes |
| `0x1C0100` | `LM_SLAB_ARENA` | to 0x1C4000 (exclusive) |
| `0x1C4000` | `LM_TCP_RECV_BUF` | 4 × 4 KB |
| `0x1C8000` | `LM_E1000_RX_BUF` | 16 × 2048 bytes, ends at 0x1CFFFF |
| `0x1D0000` | `LM_VAR_TABLE` | 32 × 64 bytes: [name:32][value:32] |
| `0x1D1000` | `LM_CAPTURE_BUF` | 8 KB: output captured for `\|` and `>` |
| `0x1D3000` | `LM_PIPE_INPUT_BUF` | 4 KB: the previous command's output |
| `0x1D4000` | `LM_PIPE_INPUT_LEN` | 8 bytes |
| `0x1D5000` | `LM_CAPTURE_FLAG` | 1 byte |
| `0x1D5008` | `LM_CAPTURE_LEN` | 8 bytes |
| `0x1D6000` | `LM_HIST_COUNT` | 4 bytes |
| `0x1D6004` | `LM_HIST_INDEX` | 4 bytes |
| `0x1D6100` | `LM_HIST_ENTRIES` | 16 × 128 bytes |
| `0x1D7000` | `LM_TMPFS_TABLE` | 1280 × 8 bytes: the pages the memory filesystem keeps its names in (tmpfs.fd) |
| `0x1D9800` | `LM_FS_REF`, `LM_FS_SIZE` | 8 bytes each: the file `fs_lookup` found (fs.fd) |
| `0x1E0000` | `LM_CAP_TABLE` | 128 × 32 bytes |
| `0x1E1000` | `LM_MSG_ENDPOINTS` | 8 × 1 KB: [head:8][tail:8][count:8][max:8][15 × 64] |
| `0x1E3000` | `LM_MSG_FS_BUF` | 4 KB: file data crossing a message |
| `0x1E4000` | `LM_MSG_SCRATCH` | 4 KB: the test commands' buffers |
| `0x1F0000` | `LM_BUDDY_BITMAP` | 128 bytes: 1024 pages |
| `0x1F2000` | `LM_BUDDY_FREE_LISTS` | 11 × 8 bytes |
| `0x1F2100` | `LM_BUDDY_NEXT` | 1024 × 4 bytes |
| `0x1F8000` | `LM_PAGE_POOL_BITMAP` | 1024 bytes: one bit a page of the page pool |
| `0x200000` | `LM_PROGRAM_BUF` | 64 KB, to 0x20FFFF: the first 64 KB of a program's file while it is loaded: an ELF's headers (its segments are read from the file a page at a time, so a program may be of any size), or a flat binary, 64 KB at most, whole (`LM_SHM_BASE` names the same address for shared memory, which nothing uses) |
| `0x210000` | `LM_DOMAIN_TABLE` | 16 × 64 bytes |
| `0x220000` | `LM_DRIVER_TABLE` | 8 × 48 bytes |
| `0x230000` | `LM_PROC_PML4_DIR` | 64 × 16 bytes |
| `0x300000` | `LM_P_MALLOC_HEAP` | 64 KB, reserved for the compiler's bump allocator |
| `0x310000` | `LM_PAGE_BITMAP` | 8 bytes, one per page_alloc page |
| `0x311000` | `LM_KHEAP_START` | heap_alloc: 28 KB, bump + free list, to 0x317FFF |
| `0x318000` | `LM_PAGE_FIRST` | page_alloc: 8 pages of 4 KB, to 0x31FFFF |
| `0x320000` | `LM_SCHED_STATE` | 24 bytes: quantum, current context, the shell context's saved rbp, in-irq0 flag, 32-bit uptime in milliseconds |
| `0x340000` | `LM_KTHREAD_STACKS` | 16 × 4 KB; each thread's return address sits at the top of its stack |
| `0x352000` | `LM_DISK_CACHE` | 8 × 520 bytes |
| `0x360000` | the user programs' interrupt stack | 8 KB, top at `LM_USER_INT_STACK_TOP` 0x362000 |
| `0x362100` | `LM_USER_CTX` | 64 bytes: what returning from a program to the kernel needs |
| `0x362200` | `LM_USER_BRK` | 8 bytes: the program's break |
| `0x362300` | `LM_USER_FDS` | 8 × 64 bytes: the program's open files |
| `0x362600` | `LM_USER_CAPS` | 4 × 8 bytes: its capabilities (console, keyboard, files, memory) |
| `0x362700` | `LM_USER_NAME` | 64 bytes: a file name copied in from a program |
| `0x362900` | `LM_PROC_BUF` | 512 bytes: what a read of a /proc file is made into |
| `0x380000` | `LM_AP_STACKS` | 112 KB: 7 stacks of 16 KB for the other processors |
| `0x3A0000` | `LM_AP_STATE` | 8 × 64 bytes: up, the job, its result, its ticks, the IPIs |
| `0x3A0200` | `LM_AP_IDS` | 8 × 8 bytes: local APIC IDs, the bootstrap processor first |
| `0x3B0000` | `LM_TS_BUF` | 64 KB: 4 × 16 KB, what each socket's stream has gathered (tcpstream.fd) |
| `0x3C0000` | `LM_TS_STATE` | 4 × 32 bytes: bytes gathered, the stream ended |
| `0x3D0000` | `LM_SMTP_BUF` | 16 KB: the message being sent (smtp.fd) |
| `0x3D4000` | `LM_SMTP_LINE` | 512 bytes: a line of the dialogue |
| `0x3D5000` | `LM_SMTP_CFG` | 192 bytes: the user, the password, the sender |
| `0x3E0000` | `LM_SMPP_PDU` | 512 bytes: a PDU being sent or read (smpp.fd) |
| `0x3E1000` | `LM_SMPP_CFG` | 192 bytes: the system id, the password, the system type |
| `0x400000` | `LM_BUDDY_BASE` | the buddy allocator's 1024 pages of 4 KB, to 0x7FFFFF |
| `0xC80000` | `LM_KTHREAD_TABLE` | 1024 × 128 bytes: thread control blocks |
| `0xCA0000` | `LM_KSTACK_TABLE` | 1025 × 16 bytes: the stacks taken from the page pool, the shell's and the threads' (`kstack.fd`) |
| `0xCA5000` | `LM_USER_CALLS` | 1025 × 8 bytes: whether each context is in the kernel's side of a call |
| `0x1000000` | `LM_KERNEL_LOAD` | the kernel image: 12 MB at most, to `LM_GFX_BACKBUF`. A larger one is refused as it is built (`scripts/kernel-size.sh`, by every script that builds a kernel or makes a stick) and by the USB stick's loader, which has the same map (`scripts/kernel-map.py`); nothing checked before December 9, 2026 |
| `0x1C00000` | `LM_GFX_BACKBUF` | 4 MB: the screen's back buffer (`framebuffer.fd`), to 0x1FFFFFFF. It was at `0x1800000`, which left the image 8 MB; from `0x2000000` up is the page pool's, so this is the highest place it could go |
| `0x2000000` | `LM_PAGE_POOL` | 8192 pages of 4 KB (32 MB), to 0x3FFFFFF: `vm_alloc_page` |
| `0x2A0000` | `LM_DEVTAB` | 8 KB: the device table, what each driver serves and which device it took (`devtab.fd`). `0x2A2000` `LM_DEVIF`, 4 KB: the driver interface (`kv.fd`); `0x2A3000` `LM_DEVLOAD`, 4 KB: what the loader of driver files knows (`devload.fd`) |
| `0x4000000` | `LM_DRV0` | 16 MB, to 0x4FFFFFF: where a driver file is loaded (`devload.fd`); its last page (`0x4FFF000`) is the driver's records |
| `0x6000000` | `LM_TENSOR_ARENA` | 32 MB: the tensors of `ttest` (`tensor.fd`), made afresh by each run of the command, to 0x7FFFFFFF |

Below `0x600` is the boot code's (`0x500` the IDT descriptor, `0x510` the
exception error code, `0x520/0x528` the loader's magic and info pointer),
`0x1000` the IDT, `0x4000` the TSS, `0x70000-0x79FFF` the kernel's page
tables and the user tables, and the boot loader's stack grows down from
`0x90000`. The kernel's start runs on it; at the end of that start the shell
takes a stack of its own from the page pool (`kstack.fd`), and the boot
loader's stack is then what the page fault and the double fault are taken
on (stacks of their own: IST). Everything the shell keeps between `0x10000`
and `0x84000` is at least 44 KB below the top of it.

The four drivers of November 28 (NVMe, USB, sound, the Realtek chip) keep
their rings, contexts and buffers in pages of the page pool, not in the
map: they need whole, blank, 64-byte-aligned pages, and more of them than
a fixed region would spare.

## 3. What the kernel relies on in the compiler

- **Calling convention.** A Fid function receives its first argument in
  `rdx`; the compiler's `p_*` intrinsics take theirs in `rcx`, `rdx`, `r8`,
  `r9` (the Windows x64 order). `kthread_create` builds a new thread's
  first frame with its argument in `rdx` for that reason.
- **`@interrupt(N)`** wires a function to vector N. Its prologue pushes the
  general registers (the error code of vectors that have one goes to
  `0x510`), its epilogue is `mov rsp, rbp; pop rbp; pop regs; iretq`. There
  is no `swapgs` and no separate stack (IST 0). The scheduler's context
  switch is built on that epilogue (section 4).
- **`asm!`** is assembled by the compiler; `in` and `out` take 64-bit
  general registers only, and `clobber(..)` does nothing in a bare build.
  It must sit in an `unsafe` block.
- **Bare builds** have no register allocation and no optimizer: every
  local lives in a slot of the frame, and every function is emitted, used
  or not. The borrow checker is off in no-stdlib builds.
- **String literals** live in the image and are UTF-8: `\xNN` of a byte
  128 or more makes two bytes, so binary data is kept as text and decoded:
  hexadecimal for the small built-in programs, six bits a letter for the
  programs of `services/` (since December 26, 2026).
- **Module-level names are global to the program**, private or not: a
  private name of one module that another also defines is a clash. The
  newer modules prefix theirs (`xhci_`, `x_`, `h_`, `rtl_`).

## 4. Interrupts, time, threads, processors

- **Exceptions** (`isr.fd`): vectors 0, 6, 8, 13 and 14 print what happened
  (`CR2`, the error code, `RBP`, `RSP`), walk the frame chain and halt
  when the kernel is at fault. A fault in a user program ends the program
  and tells the shell. The handlers for vectors with an error code store
  it at `0x510` first, so page 0 is mapped supervisor in the user tables.
  The page fault (14) and the double fault (8) are taken on stacks of their
  own (IST 1 and 2, in what was the boot loader's stack) once the shell has
  changed over to a stack of its own (`kstack.fd`): a handler is never
  short of room because the stack it was called on is full.
- **The controller** (`intr.fd`): when ACPI's MADT gives an I/O APIC, the
  local APIC is enabled and the timer, keyboard and mouse interrupts are
  routed through it; otherwise the 8259 pair stays the way in. The first
  is what QEMU's machines have on both boot paths (verified there); the
  fallback has not been exercised. `intr_eoi()` ends an interrupt on
  whichever is in use; every handler calls it. The LAPIC's
  timer and inter-processor interrupts are used by `smp.fd`.
- **IRQ0, the PIT timer** (`isr.fd: irq0_handler`): 1000 Hz since
  `pit_init` (the firmware leaves 18.2 Hz). It counts ticks, keeps the
  32-bit millisecond uptime at `LM_SCHED_STATE + 20`, wakes sleeping
  threads, and switches context when the running context's slice is over,
  or when it has exited or gone to sleep. It saves the interrupted context
  by storing its `rbp` and loads the next context's `rbp` into `rcx` just
  before returning; the epilogue then restores the next context from
  wherever its own frame left off. A flag keeps a nested irq0 from
  switching. While a user program runs, it also takes what a USB keyboard
  has sent (the program may never ask itself) and looks for Esc, which ends
  the program.
- **Kernel threads** (`sched.fd`): up to 1,024 threads (16 until December
  24, 2026, 62 until December 26), created with
  an entry function and one argument, scheduled round-robin with the shell
  (`kthread_create`, `kthread_yield`, `kthread_sleep`, `kthread_join`,
  `kthread_exit`). `kt` runs two threads that print and sleep.
- **Stacks** (`kstack.fd`): the shell's commands run on a stack of 1 MB
  taken from the page pool at the end of the kernel's start, and every
  thread on one of 128 KB taken when the thread is made; below each lie
  16 KB that nothing maps. (Half a stack, and half again, down to 32 KB
  for a thread, when the pool has no run of pages that long; with no run
  at all one of the first sixteen threads keeps to the fixed 4 KB stack of
  its slot, and any other is not made.) A call
  chain that goes past its stack is a page fault in that guard: said as
  an overflow, with where the code was called from, and it ends the
  thread or the command as any fault does. Before December 9, 2026, it
  wrote over what lay below a stack of 44 KB (the shell) or 4 KB (a
  thread), and nothing said so. A thread's stack is given back when its
  slot is joined or used again, or when the shell next waits for a key
  (`kthread_stacks_sweep`: a program beside the shell is never joined);
  at power-off the stacks are wiped with the rest (`ramwipe.fd`).
  `fault stack`, `fault stackthread` and `fault stackprobe N` show it;
  `fault df` puts the stack pointer where nothing is mapped and raises an
  exception whose frame cannot be pushed: in the emulator that comes as a
  page fault at the push, taken on the page fault's own stack, and the
  command is dropped (the machine used to reset); the double fault's own
  handler is still not exercised, the emulator raising none.
  What a *program's* calls into the kernel run on has a guard too: a
  program beside the shell has a kernel stack of 64 KB with 16 KB of
  guard below it, taken with the process and given back with it
  (`user.fd`: `pr_kstack`; `jobs` says where while it runs), and a
  program in the foreground has the fixed one, 55 KB since that day
  (8 KB before), with a guard below it in the foreground program's own
  table (`LM_USER_INT_STACK_GUARD`). The pool's first extent is in pages
  of 4 KB from the kernel's start on (`vm_split_extent_a`: 16 pages of
  the pool are its tables), because the directories of a program beside
  the shell are copies of the kernel's made after that: a page not
  mapped in the kernel's tables is not mapped in a program's either.
- **Other processors** (`smp.fd`): the ACPI MADT names them; each is
  started with an INIT and two SIPIs at `LM_AP_TRAMPOLINE`, where
  `ap_trampoline.asm` takes it from real mode to long mode and into
  `ap_main`. A processor enables its own local APIC (it ignores
  inter-processor interrupts until then) and idles until `smp_job` gives it
  work; `smp test` counts primes on all of them, `smp ipi` passes a token
  round. The GDT keeps 64-bit code at selector 0x08 because the IDT's gates
  select it. **Threads of Linux programs run on them** (December 24, 2026):
  the kernel's own code stays on the first processor, so what its modules
  keep needs no lock; the others run ring 3 only. Each has its own tables
  (the kernel's memory, and the entry of the program it runs), page 0, task
  segment, way in for `syscall` and stack for a double fault. The timer gives
  a thread that waits in ring 3 to a processor that has none (`lx_cores`,
  `cores_send`); a call, a fault or a request to come back leaves the thread
  on its own kernel stack, and the first processor goes on from there. Before
  pages are taken away or made read-only, the program's other threads are
  called back (`lx_home`), so no processor keeps an old entry. After a sleep
  to memory the processors are started again (`cores_wake`), and the first
  one's registers for `syscall` and no-execute are put back
  (`cpu_msrs_back`): until that day a Linux program hung after a sleep.
- **The keyboard** (`keyboard.fd`): each scancode goes into a 16-entry
  ring; `kbd_read_scancode` halts the CPU while the ring is empty. A USB
  keyboard's reports are turned into the same Set-1 scancodes whenever a
  key is looked for (`kbd_usb_step`, through `xhci.fd`). Shift, Caps Lock
  and `0xE0` extended scancodes are tracked; the US layout is mapped by
  `scancode_to_ascii`.
- **The mouse** (`mouse.fd`): the PS/2 controller is programmed at boot
  and its interrupt let through; a USB mouse's reports are applied the
  same way when the pointer is looked for.

Nothing is shared between threads except memory: the print helpers' digit
buffer, the input line and the FAT buffer are single-context scratch, so
kernel threads should only print (as `kt`'s do) until those are guarded.

## 5. Console and shell

- `vga.fd`: 80×25 text at `0xB8000` with scrolling. `serial.fd`: COM1.
  `console.fd` writes to both, holds the input line, the capture buffer
  (8 KB, for `|` and `>`), `print_dec`, `print_hex`, `print_hex8`,
  `con_puts`. `framebuffer.fd` mirrors the text onto the display the boot
  loader left (a Multiboot 2 framebuffer tag) or onto the mode it sets
  itself through the Bochs VBE interface.
- `shell.fd`: the loop, the command tables, `shell_dispatch`. The tables
  of names and descriptions are one source for `help` and for Tab
  completion. `shell_script.fd`: variables, `$name` expansion, the pipe
  input buffer, command chaining.
- The line of the shell (December 22, 2026; run in QEMU): Left, Right, Home,
  End and Delete move in it and take out a letter (`console.fd` keeps where
  the next letter goes); Tab completes what is begun — a command's name,
  then a file's name in the folder shown — and a second Tab lists the
  choices; `help COMMAND` gives that command's line, a word that is no
  command is answered with the names nearest to it, and at boot one line
  of hint is shown (`help`, `manual`, `home`) where the whole list of
  commands was. The mouse's wheel, which the drivers (PS/2 in `mouse.fd`,
  USB in `usbhid.fd`, virtio in `virtio.fd`) parsed and nothing read, now
  turns a page of the browser, the list of the desktop's Files window (three
  names a step) and the console's lines that have gone from the screen
  (`hist_buf` in `console.fd`; a key typed returns to the lines of the
  moment). The desktop's Settings
  window has a row for the theme and one for the time zone (the shell's
  `theme` and `clock zone`, kept in `FIDES.CFG` by `settings save`), its
  Files window makes a folder (`Alt+N`), and a battery at 20 per cent and at
  10 is said in the corner of the screen (`power_bat_check` in `power.fd`).
- Lines of two contexts never interleave (`console.fd`): the shell's
  context writes straight out (a typed key is echoed at once, and a
  prompt is not the end of a line), while each kernel thread — a program
  beside the shell — gathers what it says in a line buffer of its own
  (`LM_CON_LINES`, 16 × 320 bytes) and the line goes out whole. A thread's
  line is held while the shell has a line begun and not ended
  (`con_open`), and goes out as soon as that line ends. `con_flush` ends
  the running context's line: the shell calls it before it waits for a
  key, a thread before it waits for anything and at its end. irq0 does
  not switch contexts while a line is being written (`con_busy`).

- The start-up file (`shell.fd`): `STARTUP.TXT` in the root of the volume
  mounted at boot is read before the loop starts. Its entries (a name and
  a shell command) are kept in a page of the pool; the menu draws them
  with the one pointed at marked, counts down `timeout` seconds, and takes
  the arrows, Enter or a number (Esc: the shell). The command chosen is
  run as if typed (`shell_run_line`: the line into the input buffer, then
  the dispatch). With `loop yes` it is run again whenever it ends (a
  pause of 2 s, in which Esc gives the shell back; a program ending at
  once five times running gives it back too). `watchdog <seconds>` starts
  a kernel thread per run that sleeps until the time is up and then asks
  the foreground process to end (`PR_KILL`, as `end` does): the process
  ends at its own next tick, from the frame of its own interrupt. Not an
  Esc put in the keyboard's ring: the timer takes that in whichever
  context ticks first and ends *that* context as if it were the program
  (section 14).

## 6. Memory management (`kalloc.fd`, `vm.fd`)

| Allocator | Range | Use |
|-----------|-------|-----|
| the compiler's `p_malloc` | 0x300000-0x30FFFF | a bump allocator that never frees; only the compiler allocates from it (function records for `fn as i64`) |
| `heap_alloc` / `heap_free` | 0x311000-0x317FFF | first-fit free list, then bump; 8-byte size headers |
| `page_alloc` / `page_free` | 0x318000-0x31FFFF | 8 whole pages, one bitmap byte each |
| buddy allocator | pages 0x400000-0x7FFFFF | orders 0-10 over 1024 pages; `buddy` tests it |
| slab allocator | 0x1C0000-0x1C3FFF | four classes of 16, 32, 64 and 128 bytes; `slab` tests it |
| `vm_alloc_page` / `vm_free_page` | 0x2000000-0x3FFFFFF, and the RAM from 2 GB to the top of what lies below 4 GB | the page pool, two extents, a bitmap a page (1: taken), and the first page that may be free remembered; blanked when given: the memory filesystem, the drivers' rings and buffers, the page tables of every address space, the kernel stacks of processes, the programs' pages |

The page pool never gives out a page the firmware still holds
(`boot.fd`), and the RAM it takes is what the firmware let go of (the
USB stick's loader's copy of the memory map) or what the Multiboot
information says is available (`boot_ram_find`; nothing known, and the
pool is the 32 MB it always was). The kernel's fixed tables below 64 MB
cannot move out of the firmware's way: `boot` says when one lies on
memory the firmware keeps, and so does the kernel once, when it starts
(`boot_warn_fixed`). A pool of page-table pages used to sit at a fixed
address (0x810000-0x8FFFFF); it is gone — a UEFI firmware (OVMF's) keeps
its ACPI storage there, and the tables taken from the general pool instead
were never given back.

Since December 9, 2026, the kernel does not start on a machine whose
firmware keeps memory inside its own regions. The USB stick's loader
refuses first, listing what is kept and where, and its menu's `F` starts
all the same; the kernel asks the same of its own note of the map and
stops the machine (`boot_kept_gate` in `boot.fd`) unless starting all the
same was asked for there. One table of the regions serves both, the
kernel's (`boot.fd`), made into the loader's header by
`scripts/kernel-map.py`. The emulator's Secure Boot firmware keeps two of
the regions (the tools and the image) and the plain one none; what a real
machine's firmware keeps has not been seen.

The pool keeps a reserve for the kernel (`VM_RESERVE_PAGES`: 2048 pages,
8 MB). What a program asks for — its heap, its stack, what it maps, a copy
of itself, its files in the memory filesystem — is asked for by
`vm_alloc_page_user` and `vm_alloc_2m_user`, which give nothing once only
the reserve would be left; every other allocation is the kernel's own and
goes on. Until December 9, 2026, a program could take the last page, and
the kernel's next one was refused with it.

A program's limit is the count of pages given out (`vm_taken`), and `jobs`
prints the pages free by the bitmaps and by that count, and a line when
the two differ. On December 11, 2026, they did after the heap case in one
of two whole runs: the count was 3072 pages, six pages of 2 MB, too high,
and the heap program had gone on into the reserve. The bits of the pool
and that count were each changed by a read, a change and a write, and the
timer's switch of context (a thousand times a second) can fall between the
read and the write while the shell's context gives an ended program's
pages back; what the running program took meanwhile is written over.
Made to happen at will in a private build (a switch forced into that
window once), it gave just that: the count too high by what the program
took in the slice it ran (ten pages of 2 MB), the bitmaps whole, the heap
program on to 576 MB; with the switch forced before every one of the
shell's give-backs and the change made as it is since that day, the two
counts stayed equal. Since that day the five places that change the bits
or the count (`vm_alloc_page`, `vm_free_page`, `vm_alloc_2m`,
`vm_free_2m`, `vm_alloc_pages`) do so with interrupts off (`vm_lock`,
`vm_resume`), for a few hundred instructions each, the zeroing outside; a
run of pages is looked for from the first page that may be free, so that
the looking is short. The suite refuses that line in every case. And the
shell's wait for a key holds the kernel's lock (`user_lock`, user.fd)
while it gives an ended program back, as every other caller of that code
does: the pool is safe at the pool itself, and the rest of the give-back
(the process's places in the table of capabilities) is not cut through
either. Other state that the shell's context and a program's thread both
change (the compiler's heap, the tables of the memory filesystem, what a
command typed while a program runs beside the shell touches) has no such
care yet.

Why the pool takes nothing between 64 MB and 2 GB: the kernel reaches its
memory at the address where it is, and a program's pages are mapped in the
same tables, at the program's addresses (its heap from 64 MB, its `mmap`
pages and its stack below 2 GB). A frame of the pool inside that range
would be shadowed, in the tables of whichever program had a page at that
address, by the program's page — and the kernel, going to its own, would
find the program's. So no frame is.

All mappings are 2 MB pages in the boot code's tables, which cover the
first 4 GB. `vm_map_identity(addr, len)` maps a range beyond them (a
display or device registers above 4 GB, where a machine with much memory
puts them) with new tables, pages of the page pool. `vm_map` and
`vm_unmap` change one PD entry of the kernel's tables and fail outside
the 4 GB; `vm` remaps an unused page and back.

A per-process address space is a PML4 copied from the kernel's lower half,
allocated from the page pool, which `vm_destroy_address_space` returns.
`vm_map_user` maps a user page into one, giving that address space
private copies of the PDPT and PD it would otherwise share with the
kernel, so the page exists there only.

Three protections of the processor are used, each switched on once at the
user layer's init where the processor has it (`user.fd`):

- **No execute**: EFER.NXE (`vm_enable_nx`) lets a table entry's top bit
  say that a page is not to be executed. `PTE_ADDR` leaves that bit out
  when a frame's address is taken from an entry.
- **SMEP and SMAP** (`vm_enable_smep_smap`: CPUID leaf 7's ebx, bits 7
  and 20; CR4 bits 20 and 21): the kernel may not execute a page of ring
  3, nor read or write one. Around each place the kernel does read or
  write a program's memory, the AC flag says SMAP is not to look
  (`vm_user_access_begin`, `vm_user_access_end`: the flags word pushed,
  changed and popped). `vm` says whether they are on.
- **A different place every run**: `rng.fd`'s `random64` (xorshift128+,
  seeded from `rdtsc` and the uptime) moves an ELF program's stack by up
  to 16 MB below 2 GB, the gap before its heap by up to 1 MB, and its
  `mmap` area by up to 16 MB. It is not a cryptographic source.

## 7. User programs (`user.fd`, `user_programs.fd`, `elf.fd`)

A program runs at privilege level 3 in an address space where the kernel
is mapped supervisor-only. Two ways:

- *Foreground* (`run N`, `run /file`): one program at a time in the user
  tables (0x72000-0x75FFF): its 8 KB at 0x10000, an 8 KB stack ending at
  0x14000, a 48 KB heap to 0x1FFFF, whatever it maps with `mmap` at
  0x20000; page 0 is mapped supervisor (exception handlers store the error
  code there). The shell waits; `exit` or a fault rewrites the interrupt
  frame to return to where the program was started.
- *Beside the shell* (`spawn N`, `spawn /file`, and `elf /file` in the
  foreground): a *process*, up to four. Each is a kernel thread of
  `sched.fd` whose time is spent in ring 3. The page tables of ring 3 are
  at one place (`p_enter_user_mode` loads 0x72000), so the entry of their
  first 512 GB is swapped for each process at the context switch
  (`pr_switch`, called by the timer's handler in `isr.fd`, which also puts
  the process's kernel stack of 16 KB in the TSS and loads CR3): under it
  are the process's own three tables (512 GB, 1 GB, 2 MB), copies of the
  kernel's where the kernel has them. An ELF program's segments go where
  their addresses say (under 1.75 GB, and never over the kernel's own
  memory: `pr_load_elf` asks `boot.fd`'s one table of it since December 23,
  2026 — in a process's tables the kernel is where it is, and a page of
  the program's over it would be read as the kernel's own), its stack is 16 pages below 2 GB,
  its heap (16 MB, mapped as `brk` needs it) 16 MB after the program, its
  `mmap` pages from 0x70000000 — each moved by a random number of pages
  on every run (section 6). A flat binary keeps the foreground
  layout. `elf.fd` reads the headers and checks each segment against the
  file; `user.fd` places them.

What a program may do to its pages: a segment executable and not
writable, or writable and not executable (the processor's no-execute bit,
EFER.NXE, enabled at init), never both — a segment that is both is not
loaded. The stack, the heap and `mmap` pages are never executable, for a
flat binary too (its own two pages are writable and executable: nothing
says which bytes are its code).

The gate is `int 0x80` (its descriptor an interrupt gate with `sti` at
once: a program's `read` and `sleep` need the timer). Its dispatcher
(`user.fd`) offers:

| Number | Call |
|--------|------|
| 0 | `exit(code)` |
| 1 | `write(fd, text, len)` — if the console was granted |
| 2 | `read(fd, buf, len)` — one key, if the keyboard was granted (a process beside the shell has none) |
| 3 | `getpid()` — 1 in the foreground, the number `jobs` lists for a process |
| 4 | `ticks()` |
| 5 | `brk(delta)` |
| 6 | `mmap(len)` — pages from the pool, not executable |
| 7 | `sleep(ticks)` |
| 8 | `open(name, flags)` — 8 descriptors, if files were granted |
| 9 | `close(fd)` |
| 10 | `mail(to, text, len)` — if the network was granted |
| 11 | `sms(from, to, text)` |
| 12 | `random()` — the kernel's source (`rng.fd`), for a program's own seed |
| 13 | `fork()` — a copy of the program beside the shell; 0 in the copy, its number in the parent |
| 14 | `exec(name)` — the program in the file put in the place of this one, which keeps its number |
| 15 | `wait(pid)` — sleeps until that program has ended; answers its code |

The last three are for a program beside the shell: in the foreground
there is one address space and no numbers, and they answer -1.

Each process has its own descriptors, capabilities and break (one page of
the pool per process, `PR_*` in `user.fd`); the foreground program keeps
the fixed places. `user_prepare` (foreground) and `pr_grant_caps` (a
process) derive the capabilities from the kernel's root ones with
`grant_cap`, as `grant` leaves them; `may(slot, perm)` is asked at the
gate.

Surviving a program. Every pointer the kernel is handed is checked against
the program's pages (`proc_range_ok`, page by page, and that it may be
written where the kernel writes). Should the kernel fault anyway on a
program's behalf (`user_in_call`), or the program fault in ring 3, the
program is ended: the frame is made to return to the kernel (foreground)
or to `kthread_exit` (a process), and the shell says what was tried. The
kernel's side of a call holds `user_lock`: the timer's handler switches
contexts only outside it (a call that waits lets go of it). A process's
pages and tables go back to the pool from the shell (`proc_reap`) once
the scheduler has found its thread done.

A process is one page of the pool with its tables, its break, its open
files, its capabilities, its name and the pages that are its own
(`PR_*`); it is looked up by its number (`pr_by_pid`: running, ended, or
ended and given back — not one that was exec'd away, whose record is
"gone" once its memory is given back).

`fork` (`pr_fork`) makes a new process and copies into it, page by page,
everything the parent has in ring 3, with the same permissions; its open
files are copied, its capabilities derived anew. The copy is a thread of
the scheduler's whose first switch-in returns to ring 3 with the
parent's registers, as they were in its interrupt frame (a copy of the
frame, 160 bytes, at the top of the thread's stack), `rax` 0. `exec`
(`pr_exec`) loads a file of the disk as `spawn` would — flat or ELF —
into a fresh process that takes over the calling thread and its number
and open files; the interrupt frame of the call is made to enter the new
program from its first instruction, with the tables, the kernel stack in
the TSS and CR3 changed meanwhile; the old record is given back from the
shell. `wait` (`pr_wait`) lets go of `user_lock` and halts until the
process is no longer running, then answers its exit code (a program the
kernel ended answers -11).

Surviving the kernel. A fault in the kernel's own code no longer halts
the machine when there is a context to drop (`kernel_fault` in
`isr.fd`): in a kernel thread the thread is ended (`thread_fault_end`);
on the shell's stack — inside a command, or between two — the frame is
made to return to the start of the shell's loop (`shell_fault_frame`,
`shell_restart_addr`), and one line says where the fault was. Nothing of
what the faulting code had done is undone. A fault before the shell has
noted where to restart (it does so just before its loop starts), or
inside the handler itself, ends the machine as before. `fault thread`
and `fault shell` show the two.

`run N` starts one of the fifteen built-in programs (kept as hexadecimal
text, decoded into place). `spawn N` starts one beside the shell; `jobs`
lists them with how each ended and the pages of the pool still free;
`end N` stops one (from the timer's handler, at its next tick). `Esc`
ends a foreground one. `grant console off` takes from the next programs
started what it names; `run 8` shows the refusals. `fuzz` (13) sends the
gate 150,000 calls with arguments chosen to be refused — addresses of
kernel memory, of nothing mapped, negative lengths, descriptors nobody
opened — and some that should work; the kernel must answer each one and
stay up. It found one hole on its first run (a `mmap` page not yet
mapped passed a range check; `legacy_range_ok` now walks the tables).

### Programs built for Linux (`linux.fd`, December 24, 2026)

A program built for Linux on x86-64 runs as it is, unchanged, from a mounted
ext4 volume, with the loader (`ld-linux-x86-64.so.2`) and the C library it was
built for. The kernel answers the calls it makes; none of Linux's code is in it.

- **Where it lives.** In one entry of the top table, 0x7F8000000000 to
  0x7FFFFFFFFFFF, swapped with the program at each switch. Nothing of the
  kernel's is there and the kernel never reads or writes through a program's
  address: it walks the program's tables to the page (`lx_at`), so a wrong
  address is an error of the call (EFAULT). A program that must be at an
  address of its own choosing (an ELF of type EXEC, 0x400000 as a rule) is
  refused: the kernel's own memory is there. Distributions build almost
  everything position-independent; Ubuntu's `python3` is an exception.
- **The entry.** `syscall` goes to a page of machine code made at the first
  use, which builds the frame an interrupt would and joins the handler of
  interrupt 0x81.
- **Memory.** Areas (thousands for a program, kept in order), whose pages come
  when they are touched. A page of a file is read once and shared by all who map it; a
  copy (`fork`) shares its parent's pages; whoever writes first gets a copy
  of the page. A page that can be written and executed is refused, by `mmap`
  and by `mprotect`.
- **Processes and threads.** `fork`, `vfork`, `execve` (scripts with `#!`
  too), `wait4`; threads (`clone`) with `futex`; signals with handlers, masks
  and an alternate stack. 24 programs at a time, 900 threads beside their
  first ones. The threads run on up to eight processors (section 4); what they
  ask of the kernel is served one call at a time, on the first.
- **Files.** The mounted volume is `/`, and is only read. `/tmp` and
  `/dev/shm` can be written (the memory file system, `tmpfs.fd`: folders,
  names changed, files as large as the memory allows).
  `/dev/null`, `zero`, `urandom`, `tty`; `/proc/self/exe`. Pipes, `poll`, the
  console as a terminal.
- **Sockets.** Between programs (AF_UNIX): streams, datagrams and packets,
  by `socketpair`, by a name in `/tmp` or an abstract one; open files sent
  along (SCM_RIGHTS), and who sent them. TCP and UDP over IPv4, as a client
  and as a server; `/etc/resolv.conf` names the machine's own name server, so
  the C library's resolver works as it is. IPv6 answers EAFNOSUPPORT.
- **Waiting.** `poll`, `select`, `epoll` (level, edge, one-shot, lists in
  lists), `eventfd`, `timerfd`, `alarm` and `setitimer`. Who waits says for
  what, and is woken when it comes (December 26, 2026: until then it looked
  again every millisecond).
- **Memory given to another program.** `memfd_create`, with its seals, and
  files of `/dev/shm`, mapped by several programs at once and sent through a
  socket; the registers of AVX are kept for each thread.
- **What it may do** is what Fides' permissions leave it (the permission file,
  `grant`): the console, the keyboard, files, memory, the network. What it
  sends goes through the firewall as the kernel's own does, each connection
  is in the ledger, and port 53 is closed to it while `doh` is on.
- **Not there:** a file of a disk mapped to be written back, IPv6, raw
  sockets, a display, and what Linux's own walls between programs are made of
  (process namespaces, filters of system calls). A call the kernel does not have
  answers ENOSYS; `linux trace unknown` names each. `linux waits` says what
  each thread waits for.

What was found on the way, and cured in the kernel: an address made into a
function takes 16 bytes of the compiler's own heap (0x300000) that nothing
gives back, and the kernel did so at each thread's start and each program's
end; after some thousands the records went over the scheduler's state. The
addresses are now asked for once. `vm_alloc_pages` left interrupts off when it
found no room at the end of the pool. A directory of an ext4 volume opened by
its path listed its parent's names first.

**The TCP of these programs** (`net.fd`, `nc_*`) is new, beside the small one
of the kernel's own clients, which sends one segment and waits. This one has a
window of 128 KB each way (window scaling), keeps what comes out of order,
sends again what is lost (three equal answers, or a clock that follows the
connection's own times), slows down when the network loses, and starts each
connection at a number and a port nobody can guess. 128 connections and 64
UDP sockets at a time, for all programs. `linux net` says how much was sent
again; `linux net lose 20` throws away one segment of every 20 that come, for
the tests. While a packet is made or taken in, the timer changes no thread
(`net_hold`).

**The clock ran fast, and does not any more.** The kernel's count of
milliseconds, by which everything waits, made two thousand a second in QEMU
from the moment the interrupts came through the I/O APIC: QEMU raises the
PIT's line again in the middle of a period, and its I/O APIC takes that for
another tick. The count is now checked a second time there (`tick_recheck`,
`tick.fd`), and the local APIC's timer takes over if the PIT is off by half;
`tick` says so. Whether a real machine ever does this is not known. A thread
that gave its turn away also counted as a millisecond, on any machine
(`sched_raise`, `sched.fd`). Times this project measured before December 24,
2026 with its own clock in QEMU are up to twice too long.

### Services: programs in ring 3 that the kernel keeps running (`service.fd`, `services/`)

Since December 16, 2026 (as drivers that were programs), and December 23,
2026 as a service whose image comes from a file. A **service** is a program
built by the compiler for bare metal at one address and run in ring 3 in an
address space of its own: a fault, a stray write, a port it was not given or
a run of its stack ends that service alone, and the kernel goes on. The
kernel keeps it running and talks to it through a page they share. Nothing
that reads a page or a packet is a service yet: the browser's readers are
still the kernel's (`docs/fractal-vision.md` says what is real).

**Its file.** `scripts/mkprog.py` builds `services/<name>/main.fd` with
`services/svc.fd` (`fid emit --boot --load 0x8000000`), finds `main` as
`scripts/mkdrv.py` finds it, moves the run time's heap base to where the
kernel puts a service's, and writes `build/service/<NAME>.FSP`: a header of
64 bytes (the mark `FSP`, the entry, the heap, the length of the image, how
many of its first bytes are code, the version of the calls, a sum of its
bytes) and the bare image. The kernel looks at the header before it starts
anything, and a file whose sum is not what its header says is not started.

**Where it lives** (`kernel/user.fd`, `SVC_...`): its image at 128 MB (16 MB
of room), the page that enters it at 144 MB, the run time's heap — a bump,
without an end — of 8 MB above, and a stack of 1 MB with its top at 192 MB:
all above the kernel's own memory, which every process's tables map for ring
0 at the address where it is. `service load NAME FILE` reads the file once,
straight into pages of the pool that the kernel keeps (`kernel/service.fd`);
each start maps the image's **code** into the new process — the same pages,
read-only and executable — and copies its **data** into pages of the
process's own (not executable): what a service cannot write cannot be
changed by it, and every start begins from the same bytes. A service is
started again from the pages the kernel keeps, without reading the file
again; `service unload` gives them back.

**What it takes from the pool** (measured December 23, 2026): loaded and not
started, the toy keeps 7 pages (6 of its image, 1 of the list of them), and
`service unload` gives them back; its record in the table of processes is one
page more, kept as a program's is and used again by the next service in its
place. A service that runs holds about 2,380 pages,
9.3 MB: its heap of 8 MB and its stack of 1 MB are mapped whole at each
start, whether a byte of them is touched or not. A start, a death, a restart
and a round of the manager's leave nothing behind: the pool had as many pages
free after a second round of loading, starting and letting go as after the
first. Not made: a heap mapped as a service touches it, and one sized by its
image's header. The engine needs both, for it needs more than 8 MB.

**What it may call** (`services/svc.fd`; the gate: numbers from 24, and for a
service only; a service gets none of a program's 24 calls): print (bounded),
ports within those it was given (a map of its own, `drv_tss_init`), a block
of shared memory (at most 2 MB, at the same address on both sides, in its
space alone, not executable), saying where the page it shares with the
kernel is, waiting for a request or its device's interrupt — blocked, with
no time of the processor — the milliseconds since the kernel started, and
the time of day in milliseconds since 1970. No display, no window and no
event yet: the engine's calls come with it.

**The manager** (`kernel/service.fd`, a thread of its own; the table
`LM_SERVICES`): `service load | start | stop | unload | crash | req | waits`,
and `services`. Told by `user.fd` when the process of a service ended
(`pr_on_service_end`), it stops the device the service had (a function of
ring 0 that the loader gives) and starts the service again 200 ms after an
end; three ends each within 2 s of its start, or 20 starts that could not be
made, leave it stopped until `service start`. A request is four words in the
shared page (what is asked, two numbers, and the request's number written
last) and an answer (the service's word, then the request's number written
last); who asks waits at most 500 ms, and a service that has not answered is
ended and started again. What a service writes there is read as numbers,
never as an address or a length.

**Proof:** the suite's case `service` (`services/toy`: it answers sums and a
sum in doubles, and dies on demand in each way; two copies of the program
`fpsse` hold the sixteen SSE registers beside it while it sums — a service's
floating-point state is kept as a program's is, `kernel/sched.fd`).

### A service that is a program of Fid, held to its label; the engine as a service (`engine.fd`, `engine/service/`, December 23, 2026)

Two things were added to the host above:

- **A service that is an ELF program of Fid** (`scripts/mkfidprog.py`; the
  toy `services/toyelf`). `service load NAME FILE` takes an ELF file as well
  as an FSP image (its magic is told): the whole file is kept in pages of the
  pool, and at each start it is loaded as a program beside the shell is
  (`pr_load_elf`, `pr_src_kept` in `user.fd`). Its heap is the break's, not
  8 MB mapped whole: **the break is call 29** (`svc_brk`; `SVC_VERSION` and
  `SVC_CALLS_VERSION` are 4, and the two must agree). And **it is held to
  the calls its file says**: the label `scripts/mkfidprog.py` writes
  (`PT_SAID`) is read from the kept pages at each start (`abil_scan_file`
  with `ab_kept0`, `ab_kept1`), and `syscall` refuses it any other before the
  service's own gate does — the first rule of privacy written for the
  engine: a service's file says what it may call, and nothing else is open
  to it. `service start NAME` looks for `NAME.FSP`, then `NAME.ELF`.
- **The engine's core as that service.** `engine/service/main.fd` is the
  page reader (`engine/htmltok.fd`, `htmltree.fd`, `htmlmodes.fd` over
  `dom.fd`) as a program in ring 3: it takes two blocks by `svc_dma` (ASK,
  64 KB, and PAGE, 2 MB), gives the kernel its request page by
  `svc_register`, and waits. A request is `0 WHERE` (answered with where a
  page goes) or `1 READ(len)` (answered with the bytes of the answer, at
  ASK + 64: the tree as lines of text and their print, as the hosted reader
  makes them; or -100 the page is longer than the block, -103 no room for
  the tree, -104 no room for the answer). `kernel/engine.fd` is the kernel's
  client and holds no memory grant (`scripts/physmem-grants.txt` is
  unchanged): `fs.fd` reads the page straight into the engine's block,
  `service.fd` makes the request and waits 30,000 ticks for a page
  (`sv_request_in`), `console.fd` writes what came. `engine FILE [MS]`:
  the page in a file of the volume, read by the engine; `MS` is for the
  tests of a page too slow for it.

**What this stands for:** the reading of a page — untrusted input — is in a
process of ring 3 with an address space of its own: a page that faults it
ends it, and the manager starts it again; a page too slow for it ends it
too (the case `engine` gives the time as shorter than the page takes: "no
answer in 1 ms: ended … started again"), and the kernel goes on and reads
again. This engine reads a page's tree and no more, and the browser does not
use it: since December 26, 2026 pages are read by the program of
`services/pages/` and, for modern sites, by WebKit (section 10).

**Proof:** the suite's cases `svcelf` (a toy that is an ELF program: its
label; its break grown by a MB and written at both ends; write, wx, nx,
loop, exit, stack and row each end it and it is started again, three in a
row leave it stopped; a file that says less than its code calls is refused
its wait) and `engine` (the tree of a page, the same print as the host's
reader; a page too long; a page too slow).

## 8. Disk and files

- `block.fd`: every disk the kernel has a driver for is the same thing
  from here up — a number of 512-byte blocks that can be read and, unless
  mounted read-only, written (`blk_read`, `blk_write`, up to 2048 at a
  time). The drivers are asked by kind: `ata.fd` (IDE), `ahci.fd` (SATA),
  `nvme.fd`, `xhci.fd` (USB sticks). What is on a disk is read from its
  first blocks: a volume that starts there (FAT32's boot sector, NTFS's
  or exFAT's, or ext4's superblock a kilobyte in), or a partition table (MBR: four
  entries at the end of the first block; EFI: a header in the second
  block and a list of entries after it). One partition is mounted at a
  time, read-only unless `mount <disk> <partition> rw` says otherwise;
  `fat32_automount` mounts the first volume `disk_fs_init` reads (FAT32,
  ext4, exFAT or NTFS), read-only. The tables are pages of the pool.
- `ata.fd`: the primary ATA channel in PIO mode (LBA28), its first drive
  only: one sector or up to 64 with one command, each wait bounded in time
  (`wait.fd`); `ata_identify` for the disk's size. Every write ends with a
  flush of the disk's cache, and a flush is waited for thirty seconds of the
  kernel's clock where a command's data has three: it is the one wait that a
  slow medium, or under an emulator a busy host's disk, stretches into
  seconds (December 17, 2026: a copy of 4 MB was given up at a flush while
  the host's disk was busy; made again with sixteen writers flushing the
  host's disk, and with the longer wait three copies of three ended whole,
  flushes of up to 5.8 seconds beside them). A wait that ends, and an error
  the disk reports, are said on the console — how long it kept busy, its
  error register, after which command — unless a drive is only asked whether
  it is there.
- `ahci.fd`: SATA disks behind an AHCI controller (class 01, subclass
  06): BAR5 for the registers, the controller put into AHCI mode (with
  the BIOS hand-over), each port with a device stopped, identified and
  started with a command list and a command table of its own; reads and
  writes by DMA (`READ DMA EXT`, `WRITE DMA EXT`), one command at a time,
  each ended by the port's interrupt. `ahci` says where it stopped.
- `nvme.fd`: the first NVMe disk (class 01, subclass 08): its registers in
  BAR0, the admin queue (2 entries) for identify and for making one I/O
  queue pair (2 entries each), which takes the reads and writes. One
  command at a time, each ended by an interrupt the queue posts.
- `xhci.fd`: USB mass storage as well as keyboards and mice (section 11).
- `vfs.fd`: FAT32 with folders and paths: a path may be relative to the
  current directory and hold `.` and `..`; files of any size up to 16 MB
  are made, replaced and deleted, folders made and removed; names are
  matched by their short form (8.3, any case) and their long form where a
  file has one (a file made here has both when its name needs it). A file too
  large to hold is written through `fat_writer_begin`, `fat_writer_write`
  and `fat_writer_end` as its data comes (`filetool.fd`, `vault.fd`,
  `tlsclient.fd`): in runs of consecutive free clusters, whole clusters
  straight from what came — 64 sectors to a disk command — when that is
  the kernel's own memory below 2 GB, and through a 4 KB buffer otherwise
  (a disk command takes one address); less than a cluster is held until
  more comes. The FAT is changed one sector at a time in a page of the
  pool and written to every copy of it at the end of each call, and the
  entry is made at the end. A file made from memory whole
  (`fat32_create_file`: `cp`, what the commands save) is written the same
  way. A free cluster is looked for among the volume's clusters only
  (`fat_cluster_limit`): a FAT is sized in whole sectors and has entries
  past the last cluster the volume has room for, which were taken for
  free ones — so a volume filled to its end left the clusters given back
  unused until it was mounted again (the case `fatfull`).
  Since December 13, 2026 less is asked of the disk for the same work, and
  nothing kept of the FAT outlives a change of it. The sector of the FAT
  read last is kept for the next entry asked (`fat_rc_buf`, `fat_rc_sec`):
  128 entries share a sector and a file is read a cluster at a time, so
  reading a megabyte asked for 2047 FAT sectors and asks for 16. A chain is
  given back a sector of the FAT at a time, in every copy of it
  (`fat_free_chain`, `fat_free_flush`): removing a megabyte asked for 4096
  reads and 2049 writes of one sector and asks for 19 reads and 18 writes
  (without the page for the other copies' sector, entry by entry as
  before, `fat_free_chain_each`). The count of the free clusters is kept
  from the last counting (`fat_free_kept`) — the file manager asks for it
  at every key — and takes the volume's own clusters only: `df` said 1.42
  MB free on the suite's volume of 40 MB, which has 1.10. All of it is
  dropped at one function, `fat_fat_changed`, called by every writer of the
  FAT (`fw_fat_flush`, `fat32_write_fat`, `fat_free_flush`) and when a
  volume is mounted (`fat32_init`). A number counted up there is the FAT's
  generation, which the reader that keeps its place in a chain keeps too
  (`fs.fd`: `fs_c_gen`): a file made where another was, with the same first
  cluster, read on from that other's chain (it did: shown on the host with
  the functions as they were). In QEMU, by the kernel's clock: a megabyte
  read with `sha256` 5.5 s, now 3.1; copied 7.9 s, now 6.3; removed 14.2 s,
  now 0.11. What is left is a cluster to a command — the megabyte's data is
  2049 commands — and in the emulator a sector costs about 1.2 ms whatever
  the command holds. On the host with the functions as they are (`fid
  run`), 96 checks: a chain given back (one and two copies of the FAT, out
  of order, a loop, a write that fails, after the writer of files, without
  the page), the sector kept (dropped even by a change that falls in the
  reading of it), the count, the generation, the reader's place; on the tree
  as it was, 7 of 74 fail.
  The volume's
  boot sector must be the first block of what is mounted, with 512-byte
  sectors and 1 to 8 sectors per cluster;
  `fat32_init` refuses anything else. Everything goes through one cluster
  buffer, so any read replaces what it holds — all but the FAT's sector kept
  for the next entry asked, which is in a page of its own. A file marked read-only on
  the disk is left alone, and nothing is written on a volume mounted
  read-only.
- `ext4.fd`: ext2, ext3 and ext4 volumes, read-only. The superblock a
  kilobyte into what is mounted gives the block size (1, 2 or 4 KB), the
  inode size and where the group descriptors are; each descriptor names
  its group's inode table. A file's blocks are found through its extents
  (a tree of runs, any depth) or, without them, the old pointers (12
  direct, then single, double and triple indirect). A directory is read
  as a linear list of entries whatever its size — a large one is indexed
  by a hash tree on the disk, but its leaf blocks are such lists — with
  every entry checked (its length, its name) before it is believed; a
  name is matched as written, then without regard to case. A symlink is
  listed, not followed. Nine pages of the pool are the reader's buffers,
  used one at a time: the shell's file commands hold `user_lock` while
  they run, so that a program's `open` never finds them half-used.
  Nothing is written, and the journal is not replayed: what is mounted
  is shown as it was before the writes a journal still holds (`ext4`
  says when the volume was not unmounted cleanly). Volumes with features
  the reader does not know are refused (`ext4_init`: compression, meta
  block groups, a file's data inside its inode, encryption, blocks in
  clusters), and `ext4` says so.
- `rofs.fd`: the other file systems — ext4, exFAT, NTFS; the name is of the
  time when none was written — are one
  thing from here up. Each has the same face (an init that says of what is
  mounted whether it is its own; a lookup answering a number that stands
  for the file, with its size in a variable; a read from that number; the
  commands `ls`, `cd`, `pwd`, `cat`; and a listing of a folder's names one
  by one, for `copy`); `rofs_kind` says which is mounted, and the shell's
  file commands and `fs.fd` ask here.
- `exfat.fd`: exFAT, as Microsoft's specification lays it out
  (checked against Linux's `exfat_raw.h`): the boot region and its
  checksum, one FAT, the cluster heap, the up-case table, entry sets. The
  name of a file is compared without regard to case as far as Latin-1.
  Its buffers are fixed regions of the memory map (`LM_EXFAT`,
  `LM_EXFAT_BUF`), the cluster buffer being the largest the kernel reads.
- `ntfs.fd`: NTFS, as Linux's ntfs3 headers have the layouts.
  The boot sector gives the cluster size, where the MFT begins and the
  sizes of an MFT record and of an index block; the MFT's own runs are
  found in its first record. A file is an MFT record: its unnamed `$DATA`
  is resident (in the record) or a run list of mapping pairs; its
  attributes may lie in other records through `$ATTRIBUTE_LIST` (the
  lowest part of the stream is looked for there when the record has none).
  Sparse files are runs with holes; compressed files are read unit by unit
  (16 clusters) through an LZNT1 decoder written from Linux's `lznt.c`;
  encrypted ones are refused. A folder is an index (`$I30`): its root is
  resident in the record, the rest INDX blocks (with fix-ups like a
  record) forming a B-tree; a name is searched through the tree by the
  order of the keys (upper-case UTF-16 as far as Latin-1), and by a walk
  through every name when the search finds nothing. Every buffer is
  bounds-checked and every count taken from the disk is checked against
  its extent before it is used; its pages are the pool's, made once the
  sizes are known. `ntfs_why` and `ntfs_read_why` say where a volume or a
  read was refused.
- `filetool.fd`: `copy`. One volume is mounted at a time, so a copy from
  a disk to another changes the mount for each stage (256 KB) it reads,
  and again for each it writes, and mounts the source again afterwards;
  the stages are two halves of `LM_CLONE_BUF`. A name that is not of the
  short form gets one (`REPORT~1.TXT`, the number rising until it is
  free). A folder is listed whole first (the names in pages of the pool,
  the walk's place in `LM_TOOL_FILE`), for no listing survives a change of
  mount; then its files are copied one by one down the tree, a folder
  being made on the destination for each. Every copy is read back and
  compared byte for byte.
- `vault.fd`: an encrypted vault as two files of a FAT32 volume
  (`VAULTA.VLT`, `VAULTB.VLT`), each a whole generation: a header (the
  salt, the count of rounds), the directory sealed, then the files' records
  in chunks of 64 KB sealed one by one. The key is PBKDF2-HMAC-SHA256 of
  the passphrase and the salt (`crypt.fd`); the cipher ChaCha20 with a
  Poly1305 tag; each sealing has a nonce of its own from the random
  source, the directory's associated data being the header it goes with
  and a chunk's its file's name, its number and whether it is the last.
  `vault save` writes the next generation into the file not in use, so a
  save cut short leaves the one before whole; `vault open` takes the later
  generation whose directory opens. The passphrase is read from the
  keyboard without being shown.
- `crypt.fd`: SHA-256, HMAC, PBKDF2, ChaCha20, Poly1305 and the AEAD of
  RFC 8439, written from the specifications and tested by `cipher` against
  answers made elsewhere (twenty tests); `sha256 <file>` gives a file's
  digest. The random source is the processor's RDRAND (RDSEED for the
  state) when there is one, a ChaCha20 generator seeded by the clock's
  jitter otherwise — unique in both cases, secret only in the first. The
  two instructions are reached through short pieces of machine code.
- `disktool.fd`, `memtest.fd`: the technician's stick. `identify`, `smart`
  (ATA by its task file, through AHCI; NVMe by its log pages), `diskhash`,
  `clone` (64 blocks at a time, the copy read back), `wipe` (passes of
  zeroes, ones, a pattern and random bytes, each read back), `erase` (NVMe
  Format NVM; ATA security erase is written but the emulator has no model
  of it), and `memtest` (the memory above the kernel's own that the
  firmware does not keep, quick or whole).
- `view.fd`: `view` and `slideshow`, a picture of the volume on the
  screen; `pictures.fd`: the kernel's side of the picture reader, which is
  a program in ring 3 (below, "A reader"). The reader's `jpeg.fd` does
  baseline JPEG (sequential, Huffman, 8 bits): the segments up to the scan
  are checked against their lengths before anything in them is used, each
  block's coefficients come through the canonical Huffman code, are
  dequantized, and go through a fixed-point inverse cosine transform in two
  passes (a 16.16 basis; the sums stop at the last coefficient that is not
  zero); the samples of one row of blocks are kept and read where the
  frame's sampling puts them. The data ending early leaves the rest of the
  image grey, as the specification says. `scripts/jpegref.py` is the same
  arithmetic in Python: `view` prints the digest of the pixels for it.
- `wav.fd`: a WAV file played through a stream of `hda.fd` that runs
  for good over the ring of pages (16 pages of 1024 frames), a page
  filled again as soon as the stream's position says it has been left
  (always the page after the last filled, up to the one before the one
  playing: at most 15 pages ahead). The file goes through 64 KB at a time,
  each piece a whole number of frames and begun with the frame before it,
  and is brought to the controller's one format (48 kHz, 16 bits, two
  channels) by hand: linear between two of the file's frames where its
  rate puts an output frame. When its data is all in the ring, the fifteen
  pages after are made silent and the stream is stopped once it has left
  the last page with sound (the codec's buffers are given 350 ms). A
  folder's files are listed first, then played one by one.
- `tmpfs.fd`: the memory filesystem: files and folders of whole pages from the
  pool, as large as the memory allows.
- `fs.fd`: the name space. `/name` is a memory file, or one of
  `/proc/version`, `/proc/uptime`, `/proc/meminfo` (made when read); a
  name with no slash is on the disk, relative to the current folder —
  through `vfs.fd` for a FAT32 volume, through `rofs.fd` when a volume
  of ext4, exFAT or NTFS is the one mounted (`disk_fs_init` tells which
  it is). `fs_dir_open` and `fs_dir_next` give a folder's names one by
  one, whichever is mounted.
  `write /file text` makes a memory file of one line.
- `initrd.fd`: the RAM disk of `initrd/mkinitrd.c`, read from sector 10
  (one sector), listed by `ils` and `itree`, printed by `icat`.

## 9. Processes and the tables (`syscall.fd`, `sched.fd`, `user.fd`)

- Kernel threads (`sched.fd`): 62, each on a stack of its own (`kstack.fd`), started by
  `kthread_create` with a frame the timer's handler can return to; the
  handler saves the interrupted context's frame pointer in its slot and
  loads the next one's (`mov rbp, rcx`, then the epilogue's `iretq`), by
  the quantum (3 ticks) among the shell and the ready threads; `sleep`
  blocks one until its tick. A user program beside the shell is such a
  thread (section 7): for it the handler also swaps the tables of ring 3,
  the kernel stack in the TSS and CR3 (`pr_switch`).
- Process descriptors: 64 of 64 bytes, `[pid][state][entry][pml4][parent
  pid][nice]`. `fork` gives a child descriptor its own address space;
  `kill` marks it a zombie and destroys that; `wait` reaps it. `ps` and
  `procs` list the table; `nice` sets a level, which `proc_next_by_priority`
  reads. These are bookkeeping beside the real user programs (section 7);
  the `fork`, `exec` and `wait` a program can really use are system calls
  13 to 15 (section 7).

## 10. Network (`net.fd`, `netproto.fd`, `tcpstream.fd`, `smtp.fd`, `smpp.fd`, `tlsclient.fd`)

- `net.fd`: the E1000 (QEMU's default NIC): PCI discovery, BAR0 for the
  registers, MAC from the EEPROM, 16 TX and 16 RX descriptors; a frame's
  arrival raises the card's interrupt (message-signalled through `intr.fd`),
  which wakes whoever waits: the stack itself is not run from the interrupt,
  the frame is taken by the next poll. The card's receive ring holds sixteen
  frames, so a long burst loses some: the stack takes a segment only when it
  is the next in sequence and the socket's buffer has room for it, and
  acknowledges what it has, and the other side sends the rest again. The
  window it gives is that room (4 KB less what the buffer holds, several
  segments, until the reader moves it on), said again whenever the buffer
  is empty. Until December 11, 2026 it said 65535 whatever it held, the
  buffer kept one segment and refused a second, so the other side waited
  on its retransmission timer for each: 12 to 15 KB a second in the
  emulator, for a bulk transfer. A segment is put into the buffer with
  interrupts off (a few thousand instructions, the copy eight bytes at
  a time): it happens in the shell's poll, where the timer's switch may
  cut it off, while a program beside the shell moves the buffer under the
  kernel's lock. `net.fd` has `Irq` for that. The other side's end of the
  stream is taken only when it is the next in order: until that day it
  was taken whatever came before it, so a segment refused or lost just
  before it made a short stream that both sides believed whole.
  ARP with a 16-entry cache (`net_resolve` asks for
  two and a half seconds, the request again every tenth of one: the
  emulator's card holds back what it receives for a second after it is
  started; who asks is remembered too). IPv4, ICMP echo (`ping <address>`,
  statistics in `pstats`), UDP send with its checksum, and TCP: active
  open (`tcp_connect` sends its first segment again every quarter second
  for two seconds) and listening (`tcp_socket_listen`: the first SYN on
  the port is answered, the connection is open once its ACK comes); a
  segment for a port nobody has is answered with a reset. The address,
  the mask, the gateway and the name server are variables (QEMU's user
  network's until `dhcp` says otherwise); a packet to another network
  goes to the gateway. What comes in over UDP is kept (seven datagrams of
  up to 512 bytes, the oldest dropped when all wait) until `udp_take`
  asks for a port. The card is asked for frames while the shell waits for
  a key (`net_idle_poll`), so what comes unasked is handled — and since
  December 13, 2026 while the browser shows a page (`br_getkey`).
- `netproto.fd`: the conversations. `dhcp` is the whole exchange
  (discover, offer, request, acknowledge; each again every second, four
  seconds at most) and sets the address, mask, gateway, name server and
  lease from the options. `resolve <name>` asks the name server over UDP
  (port 53). `udpecho [port]` waits for one datagram and answers it with
  the same bytes; `serve [port]` takes connections one by one, says the
  first line of what was asked and answers a plain page over HTTP/1.0,
  until Esc.
- `rtl.fd`: the Realtek RTL8168, used when there is no E1000: send and
  receive rings of 16-byte descriptors with owner bits, the PHY through
  the chip's own window. Written for the Lenovo; not verified.
- `tcpstream.fd`: a socket's data as a stream — `ts_read_line`,
  `ts_read_exact`, `ts_send` (which waits for the other side's
  acknowledgement) — on the TCP socket table. A caller that has a
  person waiting may have its waits cut (`ts_watch`, since
  December 12, 2026): from the moment Esc is seen or the deadline
  (`ts_deadline`, in ticks) is past, every wait answers at once,
  and `ts_stop` says which. `ts_line_end` says how the last line
  ended: at its CR and LF, cut (longer than the room given: the
  rest of it is left out, so the next line is a line), or by the
  stream's end.
- `smtp.fd`: `mail to text`, `mailf file to subject`, `mailauth user
  password` (AUTH PLAIN); `smtp ip port` names the relay (10.0.2.2:2525).
- `smpp.fd`: `sms from to text` as UCS-2 (data coding 8), `smpp ip port`
  and `smppbind id password type` (10.0.2.2:2775, `fides`/`fides`).

- `tlsclient.fd`: TLS 1.3 and TLS 1.2 as a client, one stream of
  `tcpstream.fd` under it. The protocol runs in a program in ring 3, one for
  each connection (`services/secure/`; "A reader for a connection", below);
  the kernel keeps the stream, and an HTTP answer is read by a program of its
  own ("A reader for an answer"). TLS 1.3 (RFC 8446): X25519 (`curve.fd`) or
  secp256r1 (`services/secure/ecdsa.fd`; a server that has the second alone asks with a
  HelloRetryRequest, and a second Hello answers it), three suites,
  ChaCha20-Poly1305 (`crypt.fd`), AES-128-GCM and AES-256-GCM
  (`aesgcm.fd`: AES's
  block in four 32-bit words over the S-box, GHASH a nibble at a time
  with one shift of two words, the round keys and the hash table made
  once for a key); HKDF over
  SHA-256 or SHA-384 with the labels of the RFC. TLS 1.2 (RFC 5246; since
  December 17, 2026): ECDHE on either curve with AES-128-GCM (RFC 5289) or
  ChaCha20-Poly1305 (RFC 7905), the extended master secret (RFC 7627), the
  server's key exchange signed with RSA (PKCS #1 v1.5 or PSS) or ECDSA; a
  TLS 1.2 answer whose random carries the mark of a hello cut down on the
  way is refused (RFC 8446, 4.1.3); no renegotiation. In both: the
  server's certificates
  (`x509.fd` reads one, `services/secure/chain.fd` the chain) checked from its own up to one that a root of `ROOTS.PEM` on
  the boot volume signed, or up below one that is a trusted root itself
  (the same name and the same key, in the form another root signed it:
  since December 22, 2026), each within its time, the first holding
  the name or the address asked for, each signed with RSA or ECDSA on
  P-256 or P-384 (both met real signatures in example.com's chain on
  December 22, 2026); its
  signature in the handshake
  (`rsa.fd`: RSA with SHA-256, PKCS #1 v1.5 or PSS) checked over the
  running hash of the messages. Then HTTP/1.1: a page by its length, in
  chunks, or up to the end of the stream; a redirection to another place,
  on the same server or another TLS one, is followed (four times at most).
  `fetch https://host[:port]/path [file]` writes the file on the volume
  mounted, which must be mounted `rw`, its body given to the file writer
  a whole record at a time; `fetchv` prints what the handshake
  derived, to compare with a server's key log. `tls test` runs every part
  against `services/secure/tlsvec.fd` (made by `scripts/tests/tls_vectors.py` and
  `scripts/tests/tls_ske_vectors.py` from the RFCs', NIST's and OpenSSL's
  answers), and the servers of `scripts/netlab.sh`
  (`scripts/mktlspki.py`, `scripts/mkecpki.py`, and
  `scripts/tests/tls_mitm.py` for the cut-down hello) try the whole of it.
  Not: sessions taken up again, 0-RTT, client certificates, secp384r1 or
  x448 for the key exchange, the RSA key exchange, suites of a MAC; the
  length of a PSS signature's salt is not looked at; the point
  multiplication is not constant-time; and the TCP layer
  sends each buffer as one segment, so the client hands it a thousand
  bytes at a time.

### A reader: a program in ring 3 for one piece of input (`service.fd`, `pictures.fd`, `services/pictures/`, December 24, 2026)

A picture is bytes anyone may have written. The kernel starts a program in
ring 3 for it, gives it the file, takes the pixels, and ends it: nothing of
one picture is left for the next to find, and there is nothing to start
again when one goes wrong.

- **The program** (`services/pictures/`: `main.fd`, `jpeg.fd`, `png.fd`,
  `room.fd`) is an ELF program of Fid held to its label: exit, the break,
  dma, register and wait. It has no file, no network and no device. It is
  in the kernel's own image, six bits a letter (`kernel/pictures_program.fd`,
  written by `scripts/gen-service-program.py`), because a machine may have
  no volume; every kernel build checks that it is of its sources
  (`--check`).
- **What is shared** is two blocks: a page for the requests and 256 KB for
  the file going in and the pixels coming out, a piece at a time (at most
  65,536 pixels: three bytes each, and their alpha). The kernel uses both
  where it gave them (`pr_block_of`), never where the program says. The
  decoders make one row at a time, so the program needs the file, a row of
  blocks (JPEG) or a window of 64 KB and two rows (PNG).
- **What the kernel believes** is bounded: a width and a height of 1 to 16
  million pixels in all, a turn of 1 to 8, and as many pixels as that is,
  taken for colours. Each request has a time (5 s, and more for a very wide
  picture); past it the program is ended.
- **Its place** in the table of processes is its own (`PROC_READER`), so
  four services can run beside it. Its start and its end are not said on
  the console, but for a fault. `pictures` says how many were started,
  ended midway and were late.
- **`pic_keep`** keeps one reader for pictures of one source: a video's
  frames.

Measured in QEMU without KVM, the old decoders in the kernel and the reader
side by side: a JPEG of 1600 by 1200 26.0 s and 23.9 s (with the typing of
the command), a PNG of that size 22.4 s and 19.6 s, 200 small damaged
pictures 18.4 s and 15.8 s.

### A reader for a connection (`tlsclient.fd`, `services/secure/`, December 25, 2026)

What a server sends before it is known who it is, its certificates above
all, is read by nobody in the kernel any more. `service.fd` holds five
readers at once, of three programs; the second program is that of a secure
connection.

- **The program** (`main.fd`, `gate.fd`, `tlsproto.fd`, `chain.fd`,
  `ecdsa.fd`, and `crypt`, `sha384`, `aesgcm`, `bignum`, `rsa`, `curve`,
  `x509` as the kernel has them) holds the records, the handshake, the keys
  and the certificates of one connection. It has no file, no network and no
  device. One is started when a connection is opened and ended when it
  closes; the connection kept for the next file of a place keeps its own.
- **The kernel** keeps the TCP stream. The program asks for bytes, gives
  bytes to send, or a line for the console, and is answered (`tl_ask`): 8 KB
  at most at a time, 4,096 questions to a request, and 60 seconds for each
  step, past which it is ended. What it sends goes to its own connection and
  nowhere else. What crosses otherwise is the text in the clear and a few
  numbers.
- **The roots** are read out of `ROOTS.PEM` by a program started for that
  alone, once; each connection's program is given the table. Its randomness
  comes from the kernel's generator at its start.
- **`x509.fd` stays in the kernel** as well, for the certificate of an
  update, which is compared with the one built in before it is read.

`tls programs` says how many were started, ended midway and were late; `tls
time` what one costs; `tls crash` ends one in each way there is. Measured in
QEMU with KVM: under 2 ms to start one and 0.4 ms to end it; a connection
and a small page took 102 ms with the program and 103 ms with the protocol
in the kernel, 900 KB took 306 to 339 ms and 288 to 317 ms.

Three faults of the client were found on the way, the first two by its new
test, whole answers of a server, sound or damaged before they are sealed
(`scripts/tests/tls_flights.py`): two
bytes of a page alone in a TLS 1.2 record were taken for an alert when the
first was 0, 1 or 2, and ended the page there; an answer with no key share
had its length read at address 2; and a TLS 1.3 alert in the clear was
believed after the keys were agreed, so anyone on the way could end a
connection with it.

### A reader for an answer (`answers.fd`, `services/answers/`, December 25, 2026)

What a web server answers is read by nobody in the kernel any more: its head,
its cookies, its chunks and its gzip are the third program's.

- **The program** (`main.fd`, `head.fd`, `body.fd`; the questions as the
  secure connections' program asks them, `services/secure/gate.fd`) is started
  for one answer and ended with it. It has no file, no network and no device.
  It asks for the stream's bytes, 8 KB at most at a time, and gives the body
  back in pieces of 64 KB at most: it keeps 32 KB of it, which is how far
  deflate looks back, so an answer of any size takes the same room. The
  kernel's wire buffer (2 to 16 MB) is gone.
- **The kernel** (`answers.fd`, which holds no memory grant) goes from one
  thing to the next: more bytes are wanted, a cookie, the head, a piece of
  the body, the end, or why there is none. What the program says is bounded:
  numbers to what they can be, texts to their room, a control character in a
  text never passed on (the end of a line, put into the next request, would
  be a second request), a head of 1 MB at most, 1,024 cookies, 20 seconds
  for each step. A second thread is refused while one's answer is read.
- **A cookie** comes taken apart; whose it may be is decided in the kernel
  (`webget.fd`, `wg_cookie_keep`): the domain must be the host's own, no part
  may hold a semicolon or a control character. A page's script writes its
  cookies the same way.
- **A body neither in chunks nor in gzip** does not go through the program:
  the kernel copies it, up to the length the head says, and reads nothing in it.
- **Who has answers read so**: the browser and all it asks for, `rss`,
  `fetch`, names over HTTPS, the clock's Date line, `print` (IPP), the
  torrent's tracker, `mchat`, and the first answer of a web socket (given a
  line at a time: what comes behind its head is the socket's).
- **Still in the kernel**: what is in the body — the page, its scripts, the
  feed, the JSON of `mchat`, the tracker's list, a DNS answer — and the frames
  of a web socket; the requests `serve` answers; `zip.fd`, for archives on a
  volume (`unzip`, `untar`).

`answers` says how many were started, ended midway and were late; `answers
crash` ends one in each way there is. Measured in QEMU with KVM: a small page
over plain HTTP takes 4 to 5 ms with the program as without; a page of 1.5 MB
of spaces in gzip 30 ms and 94 to 103 ms (tables of ten bits where the
kernel's inflater reads a bit at a time); over a secure connection a small
page 98 and 94 ms, 900 KB 317 and 295 ms.

Two things changed for the better on the way: `fetch` took a body cut off
before its said length for a whole file, and says now that it was cut off; a
page too large for memory whose length was said is reported as too large, and
no more as cut off.

Run in QEMU on December 25, 2026: 20,000 rounds of changed bytes and some 900
answers damaged on purpose, none of which ended the program; the suite's 87
cases (1,319 checks) on the same kernel. `mchat`, `print` over IPP, a name over
HTTPS and the Date line were each seen to work once against a small server
written for it: no case of the suite does them. Nothing on hardware.

### The packets: a program that is called (`packets.fd`, `cell.fd`, `services/packets/`, December 25, 2026)

Until this day every frame a card brought was taken apart in ring 0. Now a
program in ring 3 does it: Ethernet, ARP, IPv4, ICMP, UDP, TCP (the kernel's own
sockets and the connections of the Linux programs), IPv6, and the answers of a
DHCP and of a name server. `net.fd` and `ipv6.fd` keep the names of their
functions, which ask it; the card, its interrupt, the waits, the firewall, the
capture and the tunnel stay in the kernel.

- **A call, not a process** (`cell.fd`). The program has an address space, a
  stack and no thread: the kernel goes into it as into a function (other
  tables, `iretq`), and it comes back by `int 0x82`. There and back takes some
  3 microseconds in QEMU with KVM, where a service woken for each frame would
  take many times that. While it runs, a fault, a call of the kernel, an
  instruction that is not its own, the floating point registers, or a second
  without an answer end the call; the exceptions, the timer and the two ways
  into the kernel ask `cell.fd` first.
- **What it has**: its own memory; 364 KB shared with the kernel (`room.fd` says
  what is where); the page a frame ends in, with nothing mapped behind it; the
  rings of connections (192 KB each), which the kernel gives when it asks and
  keeps the addresses of; the ARP table, the kernel's sockets and IPv6's state,
  which had pages of their own already. No card, no file, no call.
- **A frame out** is looked at whole before a card has it (`pk_fit`): ARP from our
  two addresses; IPv4 without options and not in pieces, as long as it says,
  from our address, TCP, UDP or ICMP; IPv6 likewise. Then the firewall
  is asked, and the driver writes the source address of the card. Whatever else
  the program puts in the queue is counted and dropped.
- **Its numbers** are read as those of a stranger: masked before any sum (a
  sum that overflows stops this kernel), bounded before they are a length, and
  none is used as an address.
- **When a call is ended** the program begins again from its first byte:
  connections end with a reset, sockets that wait for connections or
  datagrams go on waiting, addresses are asked for again. The console says it,
  once in five seconds at most.

`packets` says how often it was called and ended; `packets crash`, `forge` and
`lie` are for the tests. What it costs, in QEMU without KVM: a download by a
Linux `curl` 1.35 MB a second where the kernel before had 1.55; 1 MB each way
between two Linux programs 369 and 383 ms; a small page the same. From its first
call on it takes 207 pages (0.8 MB), where the kernel's own tables took 101.

Three faults of before were found on the way:

- ARP packets said the protocol `0x0008` for `0x0800`: the two bytes the wrong
  way round, in every request and answer since the first. QEMU's network does
  not look at them; a router or a Linux machine drops such a packet. On a real
  network nothing would have been reached. The suite's case `wire` puts a
  Linux at the other end of the cable now; the kernel of before reaches
  nothing there.
- One instruction in a program could stop the machine: eleven exceptions of the
  processor (among them the ones for an unaligned access and for floating
  point) had no handler of their own. They end the program now (`isr.fd`).
- A Linux program that listened before anything else had used the network was
  never reached: the card was not started for it. Nor was it for `wg up`. And
  after `macspoof` the neighbors went on sending to the old address.

Run in QEMU on December 25, 2026: 51,000 changed frames and 13,000 changed
segments, none of which ended the program, most of them with a Linux program
listening and IPv6 up; the suite's 88 cases (1,335 checks), and after two last
fixes the network's cases again with two new ones (`wire`, `tunnel`): 90 cases
in all. A Linux server that waited went on taking connections after the program
had been ended under it (by hand). Nothing on hardware; Wi-Fi only against the
simulator of the suite.

### Drawing, and more than one screen (`pixels.fd`, `screens.fd`, `virtiogpu.fd`, December 25, 2026)

**What draws.** Until this day every pixel was moved by a loop of Fid, one at a
time. What moves them now is `kernel/pixels.asm`, 1.5 KB of machine code that
works sixteen bytes at a time: a fill, a copy, a copy of what differs only (it
says which rectangle that was), the same twice as large, a colour through a
mask, a shade, and a picture of three bytes a pixel in its size or another.
`scripts/build-pixels.sh` assembles it into `pixels_code.fd` (its bytes as
text, for the compiler has no such instructions), and the kernel puts it in a
page of its own at the start. It is told where by a block of numbers and has no
other state. A rectangle of 64 KB or more is cut in bands and the other
processors that have nothing to do take some (`smp.fd`'s jobs); the first
processor takes bands too and never waits for one that did not begin. `fb test`
draws 180 rectangles of random sizes, each also with plain loops of Fid in
another place, and counts the pixels that differ.

**The screens.** The desktop draws one picture, the canvas, as wide as all the
screens together, and `screens.fd` shows each its part. The first screen is the
kernel's display; the others stand to its right with their tops in line. The
bar, the dock, a question and the lock's line are on the first; a window is on
the screen its middle is on, and is made large, snapped or laid side by side
there. The pointer does not go under a screen lower than its neighbor. The lock
covers all of them. When the desktop is left the others are made black, for
nothing else draws on them, and the canvas is given back.

**The driver.** The screens beside the first are those of virtio-gpu, the card
QEMU and other hypervisors give a guest, up to four, on one card or several. A
screen is a picture in the machine's memory; the card is told which rectangle
of it changed. Whoever draws marks a rectangle, and the timer sends what is
marked, at most sixty times a second and never before the last is done: nobody
waits for the card. A screen the host opens, makes another size or closes while
the desktop runs is seen within half a second. When this card is the only one,
or is the VGA card the machine started with, the kernel's own display becomes
such a picture as well (`fb_mark` in `framebuffer.fd`), a fault's band and the
last message of a halt included, which are sent without the timer. After a
sleep the card has forgotten everything and is told again.

**What is not there.** On a real computer there is one screen still, the one
the firmware set up: a second needs a driver of its graphics chip's display
part. The chip draws nothing: the processors do. The browser, the notes, the
games and the text console are on the first screen alone. A tablet's or a
touchscreen's places are spread over all the screens.

**Measured in QEMU on December 25, 2026** (microseconds; 1024 by 768; before
and after, on the same machine):

| | emulated: before | after | on the processor (KVM): before | after |
|---|---|---|---|---|
| the desktop's wall | 21,400 to 23,300 | 1,150 | 1,700 | 95 |
| the whole scene | 67,100 to 72,400 | 13,500 to 14,900 | 6,300 | 3,000 to 3,700 |
| shown with nothing changed | 56,900 | 2,100 to 2,300 | 4,800 | 260 to 320 |
| shown with everything changed | 77,900 | 3,800 | 20,600 | 360 to 380 |

What sharing adds, on 1920 by 1080 pixels in memory with four processors under
KVM: a fill 740 to 310, a copy 1,315 to 1,035 (the memory is the limit there), a
comparison 806 to 690, a colour through a mask 11,321 to 3,276. `fb test` found
no wrong pixel in 1,080 rectangles, 500 of them shared, emulated and under KVM.
The suite's cases `screens` and `vcard` are the screens'.

**What the suite said of the kernel of December 25.** It had 92 cases, and each of them has
passed on that kernel, on an emulator: on QEMU 8.2 in an Ubuntu 24.04 beside
Windows, on the night of December 25, 2026. Not in one run: the whole suite,
asked once, gave 80 passed, 11 failed and one (`cutwrite`) without a result, on
a PC whose processors were all taken by other work, and its Linux was restarted
in the middle. The twelve were run again until the reason of each was known:

- `install`, `installed`: the test did not wait for the 12 MB of the kernel to be
  read back. The test was changed.
- `screens`, `desktop`: the emulator stands still while it writes a picture of the
  screen, for up to 4.5 seconds to that Windows disk, and the picture after a key
  was taken before the kernel had the key. The pictures now go to a folder beside
  the emulator first (`scripts/qemu-typer.sh`).
- `linuxweb`, `room`: too little time. With four times the limits they pass; `room`
  loads its photographs at the same speed on the kernel of before the graphics.
- `secure`, `bkeys`: passed with the host's processor lent to the guest (KVM), and
  failed with the emulated one on that busy PC.
- `linuxnet`, `gzip`, `vcard`, `cutwrite`: passed when run again, nothing changed.

So on a busy machine a run may show failures that are of time and not of the
kernel. On QEMU for Windows 38 of the 92 passed: the other side of several tests
does not work there. Nothing was run on hardware, where the display's own memory
is slower than any of this.

**An array that belongs to a module is not to be used** (`var name: [i64; 5]`
outside a function): the compiler builds it on the stack of the kernel's start,
and others write over it afterwards. The first form of `screens.fd` had some,
and passed its tests by luck. `scripts/capability-audit.py --check`, which every
build runs, now refuses them.

### Web pages and scripts, read by a program (`pages.fd`, `services/pages/`, December 26, 2026)

The browser's own small engine is out of the kernel: the page, its style
sheets and its scripts are read, laid out and run by a program in ring 3
(`services/pages/`: `webdoc.fd`, `js.fd`, `pagefont.fd`), one for each page,
ended with it. The shell's `js` is run the same way.

- **What it has**: its own memory, and the kernel's answers to what it asks
  (`ask.fd`): a file or an address the page names, a cookie, a line for the
  console. The kernel decides each by the rules it had before (whose cookie,
  which origin). It has no file, no network and no device of its own.
- **What it gives back** is a list of boxes and words to draw. The kernel
  (`webdoc.fd`, now only the reader of that list) checks every number of it
  against the memory it lies in before it is used.
- **When it goes wrong**: a fault, a script without end or a page too large
  ends the program, and the browser says so. `pages crash write|div|loop|exit`
  does each on purpose; `pages` counts them. The suite's case is `pages`.
- **Still in the kernel**: `jq`, `rss`, the frames of a web socket, MP3 and AVI.

### Modern sites: the engine of the web (`webengine.fd`, `pack.fd`, `engine/fidesweb.c`, December 26, 2026)

With a file `WEBKIT.PAK` at the top of the mounted volume and 896 MB free,
the browser shows pages with WebKit, unchanged, as programs built for Linux
(`linux.fd`). Without it, or in secure mode (Ctrl+E), the small engine above
shows them, and runs no script in secure mode.

- **The pack** (`scripts/webpack.py` makes it, `pack.fd` reads it) is a tree of
  files in one: the engine, its libraries, fonts and certificates. It is the
  whole of the disk the engine sees. The person's volume is out of its sight
  (the case `linuxeng` asks for its files and finds none). It is **not signed
  nor checked**: who can write on the volume can change it.
- **The two sides** share one piece of memory (`/dev/fides-view`, for the
  program the browser starts and no other): events one way (addresses, keys,
  the pointer), pictures, titles and the state of the tabs the other. The host
  (`engine/fidesweb.c`) is the only part written here. What it says is bounded
  before it is used: a picture no larger than the window, a slot of three, an
  address of 2,047 letters without control characters.
- **Its walls.** The part that reads pages and the part with the network and
  the cookies are programs apart. But WebKit's own sandbox is off: it is made
  of Linux's namespaces and filters, which are not here. A page that takes its
  reader over has what a Linux program has here: the network, `/tmp` (shared by
  the engine's programs) and the kernel's calls. That is less than a browser
  on Linux gives and more than we want: docs/product-plan.md.
- **What stays**: nothing. Cookies and the sites' storage are in memory and
  end with the browser; Fire (Ctrl+Shift+Delete) ends them sooner.
- **Not there on such pages yet**: saving and printing a page, downloads,
  filling in a login, sound and video (the pack has no codecs), drawing by the
  graphics chip, and the compiler of scripts (they are interpreted: pages with
  much script are slower than elsewhere). An IPv6-only site is not reached.

Seen in QEMU with KVM, four processors and 6 GB: react.dev, Wikipedia, GitHub,
YouTube (its first page), the BBC, OpenStreetMap and MDN, six of them open at
once. A page of the test is drawn 0.4 to 0.5 s after the browser asks (3 s the
first time, from the disk), a letter typed is on the screen after 13 ms. With
4 GB three heavy sites were open; with 3 GB the third ended for want of memory
and the browser said so; with 2 GB the small engine is used. Of the memory
between 128 MB and 2 GB the kernel uses nothing yet. Nothing on hardware.

What it took: the tables of threads for 1,024 (62 in the version before, and
some 200 were still too few: a heavy site has sixty to ninety, and the seventh
could not start); large pieces of memory
taken above 4 GB when there is any, so that devices and services keep the 32 MB
below; waiting by events; files read ahead, 64 KB at a time.

### Updates by themselves, and the way back (`update.fd`, `boot/efi/loader.c`, December 26, 2026)

- `update auto <https address>` (a line of STARTUP.TXT, or the command) looks
  there for a newer kernel (`scripts/release.py` makes what the server gives),
  fetches it in pieces while nobody uses the machine, and checks it as a file:
  the signature with the key of the running kernel, and a later version.
- It is put beside the kernel as KERNEL.NEW. The next start tries it **once**.
  It takes KERNEL.BIN's place after it has come up and waited for keys with
  its disks, screen and keyboard; the one before is kept as KERNEL.OLD. If it
  faults or says nothing for five minutes the machine starts again, on the
  kernel of before, which nothing has touched; if it stands still, the power
  button does the same. A version that failed is not fetched again.
- `update back` goes to the kernel of before by the same road.
- The test is `scripts/update-test.py`: a good one, ones that fault, hang or
  are not signed, and the power cut at each step.
- **Not done**: the loader itself is not replaced; who holds the disk in their
  hands can put an older signed kernel on it (that takes a counter in the TPM);
  WEBKIT.PAK is not updated. There is no server of releases yet.

### The browser (`browser.fd`, `webdoc.fd`, `webget.fd`, `js.fd`, `websocket.fd`)

`browse [address]` brings a page into memory (`webget.fd`: `http://` on a
stream of `tcpstream.fd`, `https://` through `tlsclient.fd`, or a file of
the volume mounted), lays it out (`webdoc.fd`: HTML, a part of CSS —
lists, tables, forms, boxes, flex and grid, colours and sizes; JPEG and
PNG images) and draws it on the framebuffer: in the kernel's bitmap font
(ASCII, Latin-1 and the Euro), or in the volume's own font when it has
`FONT.TTF` (below). Six tabs at most, thirty-two pages remembered in
each, forms sent as GET or POST, and the console of a page's scripts.
The keys of every day (December 16, 2026; run in QEMU by the case
`bkeys`): `/` looks for a word on the page — N the next place, Shift+N
the one before, Esc done; `=` and `-` the size of the text (0: the usual
size); Ctrl+U the page as it came, its source; M the page's address kept
as a bookmark, once, in `BOOKMARKS.TXT` on the volume mounted (the
browser's own page, H, lists them as links). A place found is brought 40
pixels below the top of the page and coloured as a link chosen is, the
other places paler; the bar's message is yellow, and none of it is left
once a page is there. `browse -l <address>`
lists the layout on the console instead of the screen, as laid out for a
screen of 1920 by 1200 (each run of text with its
place), which is how the suite sees it; before the address its options
`-f <word>`, `-z <percent>`, `-b` and `view-source:` do what the keys do,
and say it on the console.

A page is laid out more than once (`br_lay_out`): plain, to learn what it
names; then with its style sheets; and with its pictures when one was
loaded. The arena of addresses (`wd_u` in `webdoc.fd`: every address and
name of the page, decoded) is made anew at each layout, and nothing that
outlives one layout may point into it: the page's scripts are named again at
every one (`wd_nscripts` begins empty at `wd_begin`). Until December 22,
2026 they were named at the first layout only and read after the last, so a
script that came after a picture was asked for at the place of whatever the
last layout had there — the picture's own address, then the tail of an older
copy of the script's — and never ran. (Found by the case `brpriv`, which
asks for a page whose script comes after its picture and looks for what the
script prints.)

The toolbar and the start page (December 22, 2026): under the tabs a bar of
32 pixels holds four buttons (back, forward, the page again, the start page),
the lock (shut when the page shown came over a secure connection, open when
it came in plain http, none for a page of the disk), the address field, and
Fire at the right end. The address is typed in the field: `br_edit_key` is
the field's keys (the cursor, a choice of all, `Control+V`), `br_ed_suggest`
looks for the rest of it among the addresses typed in the session
(`br_typed_add`), `BOOKMARKS.TXT` and `HISTORY.TXT` (each read into a page
when the typing begins), and `br_fit_from` and `br_fit_end` cut the text to
the field with the widths the font really has. A key of the field draws the
toolbar alone (`br_present_tool`): the page is not drawn again, nor the whole
screen put on the display, for each one — until December 22, 2026 it was,
which took a tenth of a second and more under the emulator, keys arrived
faster than they were taken, the kernel's ring of sixteen scancodes lost
one, and when the one lost was the release of Shift it stayed pressed.
Words that are not an address
(`wg_is_words`: no colon, and a space, or neither a dot nor a slash) are
made the query of the engine's address (`wg_search_url`, a setting:
`search`). The browser has addresses of its own — `fides:home`, the start
page (a form whose action is `fides:search`, the bookmarks as favourites, the
last places been to, the keys behind `fides:keys`); `br_load` makes them
(`br_own_page`) without asking anything, and turns `fides:search?q=` into
the engine's address before it goes. A form with one field to write in is
sent by Enter in that field (`wd_field_sender`), as on the Web.

What could follow what is typed in the address field is said after it
(`br_ed_suggest`; `Tab` takes it): first the addresses typed since the
browser was started (`br_typed`, the last first), then `BOOKMARKS.TXT`, then
`HISTORY.TXT`, its last places first (the file is kept oldest first, so it
is walked from its end). Enter in the field goes to the address even when
it is the page shown (`br_force`: the page is asked for again, as in every
browser; until December 22, 2026 nothing happened then, and an address
completed to the page shown was not gone to); an address with a `#` of the
page shown only moves to its place. Two faults of that day in this, both
seen in the emulator: the list of those typed was measured to its first
empty byte, the end of its first line, so that each address typed wrote
over the third and two were all it kept; and the history was walked from
its oldest place.

For a person's privacy, without being asked (December 22, 2026; `webget.fd`
and `weblock.fd`): a cookie is kept, and sent, for the page's own site only
(`wg_cookies_ok`: the site is the last two names of the host, three under
`co.uk` and its like); what a page asks of a host on the list of trackers
and of another site is not asked for at all (`wg_blocked_here`: no name is
looked up and no connection made; `D` lets a site's be asked for — for
the session, and since the afternoon of December 22, 2026 from one session
to the next, in `ADBLOCK.CFG`, when the volume can be written to); every request says `Sec-GPC: 1`; no referrer is ever sent; and an
address in plain http on port 80 is tried first the secure way
(`wg_https_first`: `tls_starttls` on a socket already connected; the plain
way is gone only where no connection on 443 is accepted, and that host is
not tried again in the session; a certificate not trusted is an error and
never a reason to go plain). Fire (`br_fire`: the key X, or the flame)
forgets the session: every tab but one, the cookies and the fetcher's
buffers (`wg_forget`), what the pages laid out hold (`wd_forget`), the
script engine's (`js_reset`), `HISTORY.TXT` (written empty), the addresses
typed, and the page shown; the start page comes; the bookmarks stay. The
list of trackers is written by hand (`weblock.fd`: 362 names since the
afternoon of December 22, 2026, 199 before — the best-known of those that
follow people from site to site) — nothing like the lists of the common
blockers, and no download; `adblock add HOST` adds a name.

The browser's work of the afternoon of December 22, 2026 (run in QEMU, and by
the suite's cases `bnew` and `bkeep`): a load says what it is doing. The
fetcher (`webget.fd`) keeps a phase — looking a name up, connecting,
securing, waiting for the answer, the body coming — and the bytes had and
looked for, and tells of them through a hook the browser gives
(`wg_prog_hook`; `ts_idle_hook` in `tcpstream.fd` does the same while a
socket waits): the bar at the bottom shows the line, drawn again only when
it changes (`br_prog_tell`). What a fetch brings is kept for going back
(`wg_memo_*` in `webget.fd`: 40 answers at most, pages and the parts of
pages, within a bound of two pages' room — 4 MB on the emulator's class
of machine; the parts are given up before the pages, the oldest first), so
`br_back`, `br_tab_show` and the load of a page laid out from what was kept
ask the servers for nothing, and the place on the page is kept with the
history (`br_hist_place`). A page gone to anew and the answer of a form are
never taken from there; Fire forgets all of it (`wg_memo_clear`).

Since December 23, 2026 two things in `webget.fd` make a page's load shorter;
the command `kept` says how they went, and the suite's case `kept` measures
them against servers of the test. **The connection kept** ("The connection
kept"): HTTP/1.1 lets a connection carry more than one answer, and until that
day each file of a page was asked for on a connection of its own — a TCP
connection made, and on a secure page a TLS handshake made, for each. The
connection of an answer that came whole (its length known, or its chunks
read to the empty line that ends them) is kept for the next file of the same
scheme, port and host asked for within fifteen seconds: one is kept, the
last. The kernel has four sockets and the client of TLS one session, so the
kept connection is closed before any other connection is made (`wg_ka_drop`
at the top of `wg_http_core` and of `wg_https_first`, by `kept off`, by
Fire), and its state in the client of TLS is kept aside in a page and made
the client's again when a file is asked for on it (`tls_state_save`,
`tls_state_restore` in `tlsclient.fd`). A POST is never asked on one (on one
the server closed meanwhile the request would go twice); a GET whose request
fails on one is made again on a new connection, once (`wg_ka_again`). **The
cache of a page's parts**: a part (what the browser asks for through
`wg_get_into`: a sheet, a script, a picture, an icon) whose answer says it is
fresh — `Cache-Control: max-age`, else `Expires` a time after the answer's
`Date` — is not asked for again while it is: its record among what is kept
carries the tick until when (`wg_memo_fresh`). A page itself never is (a page
gone to anew is asked for); nor what says `no-store` or `no-cache`; nor an
answer that varies by a field of the request other than `Accept-Encoding`
(this kernel asks the same way each time, and keeps the body made plain); nor
one that is not a success. The rule of privacy is: all that is taken of a
place is what it says of how long its answer stands; nothing is written to a
disk; it lives for as long as the browser is open and Fire forgets it; a
script's asking of another origin is never answered from it. Under the
emulator a short file over a new secure connection took 2.2 to 4.5 seconds,
and 13 to 47 ms over the connection kept; the five files of the test's page
went over one connection in each load. The words
of a page are entries of the layout, one a word (`webdoc.fd`), so choosing
is from one word to another (`br_tx_*`): what is chosen is drawn on the
theme's own ground, and `Ctrl+C` makes a text of it in `br_q`; `Ctrl+A`
chooses every word. `L` fills a form for logging in from the password store
(`pm_accounts` and `pm_fill` in `passmgr.fd`: the site's accounts are listed
without their words of passage, and the word of passage is given for one
account; the browser puts them in the fields with `wd_field_set`). `Ctrl+S`
saves a file on the volume (`br_save`): the file a link goes to, a picture,
or the page as it came — had from what is kept in memory, else fetched —
under a name that is asked for (`fs_write_file`). A page's icon is the first
`link` of its head whose `rel` names an icon (`wd_icon_url`), fetched after
the layout and made a picture of 16 by 16 (`br_icon_make`: `jpeg_decode`, or
`png_decode` with `png_want_alpha`, the nearest pixel; the first PNG inside
an `.ico` is taken for one), kept with the tab and drawn over the ground of
the tab and of the address field. The sites allowed and the names added
are in `ADBLOCK.CFG` (`wl_load`, `wl_save` in `weblock.fd`: read when first
needed, written after each change while the volume can be written to;
otherwise they last the session, and the listing says which).

The colours of the interface come from one table (`theme.fd`: light, dark,
high contrast; the console's amber, green and blue are its own three), for
the browser's bars, the desktop and the console, light by default. The
console's text screen takes the table's two colours of a cell: when the
theme changes, every cell's attribute is written again, on the screen and
in the copy the kernel keeps of it, and what is written from then on has
them (`vga_attr`, until December 22, 2026 a constant of the kernel's first
colours). The desktop, when the volume has a font, draws its writing in it
(`dt_text_font`): the places of the desktop are counted in the kernel's
font, 8 pixels to a letter, so a text is made smaller until it fits the
room that font gives it, but not under 11 pixels to the em — under that it
is cut at the edge of a letter — and the edges of the letters are blended
with the ground. A page of
the Web that gives no ground is drawn as the theme has it; one that gives
its ground keeps the colours made for a light one (`th_page`).

What a page may not do (December 11 and 12, 2026; run in QEMU by the case
`browser`): a page of the Web reads nothing of this machine's disk and
asks nothing of the shell — the object `sys`, which runs a command and
reads and writes files, is given to scripts typed at the prompt only; a
page of the disk asks nothing of a network. A page's script asks of the
network its own origin only (`wg_same_origin`: the scheme, the host and
the port): what it asks of another origin is a GET without a body and
without any of the person's cookies, and is not read unless that server
says any page may (`Access-Control-Allow-
Origin`); a POST to another origin is not sent; a socket (`WebSocket`) is
opened to the page's own origin only, and not at all when `grant network`
is off. Until December 12, 2026 a page's script read another origin with
`fetch()` and sent what it read on, and opened a socket to it.

What a person can rely on: Esc stops a page that is being loaded, and a
script of the page's that does not end; a load that takes five minutes
ends by itself (`wg_wait_begin`; `ts_watch` in `tcpstream.fd`); the page
then says which of the two cut it, and its server is told at once —
the kernel's FIN, then a reset for what the server sends after — while
the page stays shown: since December 13, 2026 the card is asked for
what it brought in whenever the browser waits for a key (`br_getkey`
in `browser.fd`), as it is while the shell waits for one. Before, a
server whose page was cut went on sending into the card and was
answered nothing until the browser was left (the bytes waited in the
card, and the resets went out together at the moment it was left: seen
on the emulator's wire). Not while a film or a sound of a page plays:
`mediaplay.fd` waits for its next frame without asking the card (the
media is fetched whole before it plays). A server's answer that is cut
off — a
head without its empty last line, a body shorter than its length, chunks
without the last one — is an error and not half a page; an interim answer
(`100 Continue`) is stepped over; a header line longer than 8 KB is left
out whole; five redirects are enough, and each is resolved against the
address of the page that sent it. The jar of cookies keeps 128 cookies
(a name of 255 bytes, a value of 1,600), knows `Path`, `Secure` (not sent
over `http://`), `Max-Age` and `Expires` (until December 12, 2026 no
`Expires` date was read, and a cookie that had ended was kept), and lives
in the memory: nothing of it is kept when the machine is started again. A
place that is not reached — a server that is down, a name no one answers —
is asked for once in a load: the other sheets, scripts and pictures a page
names there are not asked for again (`wg_nx_note`; until December 12, 2026
each was asked for in turn, seconds apiece, and a page that named twenty
did not come for minutes). The names that mean this machine (`localhost`)
are 127.0.0.1 and are not asked of a name server (`np_resolve`, RFC 6761).

What a page's scripts are told (since December 12, 2026; until then each
of these passed in silence): when the page's room for strings is full, the
script stops and the console says so (it went on with empty strings); a
script that does not fit the page's room for scripts is not run, and the
console says so (its first part ran); when the console's 4 KB is full, its
last line says so. A page may hold 128 script elements (16 until then: a
page of twenty ran sixteen). A script written with what the engine does
not have — an arrow function, a template string, the three dots of a rest
or of a spread, a class — is not run, and the console says which
(`js_unreadable`). Until December 12, 2026 it was run all the same and
read as something else (the body of an arrow function as a list of
values), and one such misreading kept a page from coming back for ever,
with Esc powerless: a function with a default value among its parameters
(`i = 10`), which every page of today's Web has. A script or a sheet
whose answer is not a success is not run, not applied (a page of error
was read as a script). In a listing (`browse
-l`) a sheet, a script or a picture that was not fetched is named, with
why and how long the asking took.

A number that does not fit (December 17, 2026). The language's own `+`,
`-` and `*` are checked: what overflows is a panic, and the machine
halts. Until that day the engine counted with them, and one line of a
page's script stopped the machine — `3037000500 * 3037000500`, a literal
of nineteen digits, `Math.pow(5, 30)`, a number read out of a string —
as did a `Content-Length` of twenty figures from a server, a chunk line
of such length, and a page with such a number in its style (each seen in
QEMU on the kernel of that morning: `panic: Integer overflow on
multiplication`). Now every sum, difference, product, quotient and
negation of a script's numbers goes through `js_nadd` and its kind
(`js.fd`), and so does every number read out of text: a script's numbers
are whole from −9223372036854775807 to 9223372036854775807, and what
would not fit stops the script, with a line in its console. The numbers a
page or a server gives are not read past a thousand billions where they
are read — a length, a chunk size, a port, an address, a figure of a
style sheet or of a colour, an entity (`webget.fd`, `webdoc.fd`,
`websocket.fd`, `tcpstream.fd`, `tlsclient.fd`): what is longer is
dealt with as too large, as not one, as cut off. The cases `browser` and
`tls` hold pages and answers so made.

The same day every other place in `kernel/` where a number is built into
itself from its figures was read and sorted by where the figures come
from: 80 places in 59 modules. Eighteen are safe by their form — a fixed
count of figures, a bound before the multiplication, or a table of the
kernel's own. Two readers took what the network or a file of someone
else's gives, and stopped the machine the same way (each seen in QEMU on
the kernel of that morning, before the cure): the torrent client's reading
of bencoded numbers (`torrent.fd`: a `.torrent` file, a tracker's answer),
whose reader of the file's structure also called itself as deep as the
file is long (200,000 dictionaries one inside the other: caught by the
stack's guard — the command was dropped, its pages not given back); and
the drop's reading of the eight bytes of a head's size (`drop.fd`), made
before anything of the head is verified, so anyone on the network could
stop a machine that waited. Now the torrent's numbers are refused past
fifteen figures and its nesting past sixteen levels; the drop's numbers
are read by shifts, which the language does not check, so that a number
past what 64 bits keep comes out less than nothing and is refused as no
size is. The cases `torrent` and `drop` hold these inputs (neither
feature was in the suite before). Not done: fifty-four places read what a
person types — a number of twenty figures typed at a prompt still stops
the machine — and three read the machine's own files (`FIDES.CFG`,
`BUDGET.TXT`, the startup file); `devtab.fd` reads the ids of driver
files so. Their cure is not in the readers but in what a fault costs: a
command's fault should cost the command and not the machine, which is
what a ring-3 command is for.

What keeps it from the Web as it is:

- Its JavaScript is a subset for small scripts: whole numbers only (no
  fractions, no `NaN`; a number that would not fit stops the script, and is
  said), no exceptions, no timers, no closures that outlive
  the call they were made in, no regular expressions, no promises; for a
  page 80,000 steps and 20 calls deep, 256 variables, 64 functions, 32
  arrays of 32, 32 objects of 16 members, strings of 2,048 bytes in an
  arena of 16 KB that is never given back, 16 KB of source, and 6,000
  bytes for what `fetch` brings back. The scripts of a page of today's
  Web end at these bounds at once; those written with an arrow function,
  a class, a template string or `...` are not run at all, and are said
  not to be; the rest of today's syntax (a list gone through with `of`, a
  value taken apart, a getter, `async`) is still read as something else.
- Without `FONT.TTF`, one font and no characters beyond Latin-1: a page in
  Greek, Cyrillic, Arabic or Chinese cannot be read. (Every stick made
  since December 22, 2026 has the file: Roboto, of `assets/fonts`, with
  Latin, Greek and Cyrillic.) With it (since
  December 16, 2026: `pagefont.fd` reads the file once, 2 MB at most, and
  keeps up to 4,096 masks of glyphs in a megabyte, each made by
  `truetype.fd` once — quadratic outlines, every curve a chord at a time,
  filled as FreeType's smooth rasterizer is), every character the font
  has is laid out by its own widths and drawn; and no more than that: no
  kerning, no shaping (Arabic and the Indic scripts come out letter by
  letter, not joined), no hinting, no bold face (bold is the glyph drawn
  twice, a pixel apart), no right-to-left order (Hebrew and Arabic are
  drawn from the left); a file of CFF outlines or a collection is
  refused, and the kernel's font is used; and 2 MB is the most a font may
  be, which no font of Chinese or Korean of a machine of Windows is under.
  In QEMU the suite shows a font made for the test (Latin, Greek, Cyrillic,
  Chinese and an emoji), and on December 17, 2026 Arial — read from the
  machine's own fonts as test input, never put into the repository — was
  put on a volume and seen on the screen: Latin, Greek and Cyrillic in
  Arial's own shapes, bold, a link, a form, the source, at 100 and 150
  percent. That day the rasterizer was held against FreeType with its
  hinting off, on the host, over every glyph of Arial at 16 and 24
  pixels: no pixel of any mask differs by more than 24 of 255. Two faults
  were found so and repaired: a cell's area, when negative, borrowed from
  the winding kept with it (every upward edge left a row one unit short,
  and the shortfall went on to the glyph's right edge as a faint haze);
  and an edge that was slanted but did not cross a whole unit of width
  within a band was not written at all (the legs of a π came out joined).
  No frames; no SVG, GIF, WebP or AVIF; video as MJPEG only.
- A page of 2 MB at most on a machine of little memory, 16 MB on one with
  more (`room.fd`: one, two or four times the least, by the pages of the
  pool — the least is what a machine under 2 GB of memory has, for the
  pool's second extent is the RAM above 2 GB); 65,536 entries of layout
  (262,144), 1 MB of text (4 MB), 2,048 links, 12 images loaded (48, of
  1 MB each on a small machine and 4 MB on a large one), 1,024 rules from
  16 sheets, 64 fields whose values are 1,020 bytes (in UTF-8), an address
  typed of 2,000 bytes.
- HTTP/1.1, asking for what is in gzip (`Accept-Encoding: gzip`, since
  December 16, 2026): an answer so sent is made plain as it comes, by the
  program that reads answers ("A reader for an answer") — stopped where it
  makes more than fits; what it makes must be as long as its trailer says and
  pass its CRC-32; anything
  compressed another way is refused unread — and a body is what its
  `Content-Length` says, never more. TLS 1.3 and TLS 1.2 on X25519 or
  secp256r1 (neither secp384r1 nor x448), eight certificates in
  24 KB, the roots RSA or ECDSA on P-256 and P-384 and 256 of them at
  most. The stick ships with the stores of Mozilla's program (146 roots,
  `assets/roots/ROOTS.PEM`, on every stick `scripts/mkusb.sh` makes since
  December 22, 2026; until then none was shipped, at most 36 fit, and the
  file was put on the volume by hand). Not checked of a root: its own end
  day, and the day from which Mozilla distrusts one (a PEM file carries
  neither), nor a certificate's key usage or `basicConstraints`; names
  are resolved by UDP with no way back to TCP, and an address of IPv6 is
  not read.
- It is kernel code: a fault made by a page is a kernel fault (the
  shell's guards end the command; the fuzzer's `html` and `css` targets
  look for a write outside what was given), not a tab that closes.

## 11. Devices

`pci.fd` scans buses 0-255 with config cycles at `0xCF8`/`0xCFC` (256
entries). `apic.fd` maps the LAPIC and can enable its timer (`apic`).
`acpi.fd` finds the root pointer (from the loader's note, or the EBDA and
0xE0000) and the list of tables: `acpi` lists them and the processors of
the MADT. Power management comes from the tables: the FADT names PM1a_CNT
and PM1b_CNT (where a sleep is asked for) and the reset register; the
DSDT's code holds the package `_S5_` with the two values of soft off,
found by its name (no reader of ACPI's language). `poweroff` writes S5
there (bit 13 says "go"); `reboot` uses the reset register when the FADT
has one, else the keyboard controller. `dma.fd` prints information.

`xhci.fd` (USB 3 controllers): reset and start with one event ring; each
port with a device is reset, the device is addressed, its descriptors
read, and — if it is a boot keyboard or mouse (HID class, boot subclass,
protocol 1 or 2) — configured and given a 64-entry transfer ring for its
interrupt-in endpoint, on which one report is waited for at a time. A
device of the mass-storage class gets a ring for each of its bulk
endpoints and speaks SCSI over USB only (the 31-byte command wrapper and
its 13-byte status): capacity, reads and writes of up to 64 blocks, which
`block.fd` asks for as for any disk. Commands and transfers are one at a
time, each ended by the controller's interrupt; `xhci_poll` runs whenever
a key or a move is looked for.
A device of the hub class (9) is configured like any other and then
asked, port by port, whether something is on it (`x_hub_status`: a class
request to the hub itself); a device behind the hub has its port reset
through the hub (`x_hub_feature`) and is then addressed as any device,
with a *route string* in its slot's context that names the way to it —
four bits per hub port — and is handled as if it were on a root port.
Five hubs deep at most, eight devices at a time. `usb` says what is on
the ports, behind hubs included.

`hda.fd` (HD audio controllers, class 04 subclass 03): a ring of commands
to the codecs and one of answers; on the first codec, the speaker's pin is
found among the widgets (the output pin with no jack, made for a speaker)
and the way back from it to a converter; everything on the way is woken,
unmuted and pointed at the converter; one output stream carries 16-bit
stereo at 48 kHz from a list of page buffers. `sound hz ms` plays a tone;
`hda` says what was found and plays four notes.

**The device table, the driver interface and driver files**
(`docs/drivers.md`). `devtab.fd` states what each driver serves (PCI ids,
or a class) and, after `pci_scan()`, matches every device on the bus once:
`devices` lists them and names the ones without a driver. `kv.fd` is the
fixed set of calls a driver makes on the kernel (its device's PCI space and
BARs, memory below 4 GB for the device to write, text, time) and the calls
a network card's driver gives back; `net.fd` reaches the 8139 through it.
`devload.fd` loads a driver built on its own and signed as a kernel update
is (`scripts/mkdrv.py`), checks it in five steps, and calls its entry once.
The 8139 is the one driver on the interface; the others reach into the
kernel as before, and a loaded driver runs as the kernel does.

`audio.fd` is the PC speaker (`beep`, `audio`, `music`).

## 12. The fractal kernel tables

`capability.fd`, `msg.fd`, `domain.fd` and `driver.fd` are the "fractal
kernel" layers: a table of capabilities, message endpoints, process
domains and drivers, each with self-test commands. They are data structures
and wrappers: the capability checks run in the `cap*` and `msg*` tests and,
for real, at the gate of user programs (section 7, where the program's
grants are asked); the "servers" are functions called synchronously by the
test, and every other real path in the kernel calls the subsystem
directly. What that means for the design, and what would make it real, is
in `fractal-vision.md`.

## 13. Testing

- `make boot-test` (`scripts/qemu-boot-test.sh`): boots `minimal` and
  `shell` under QEMU and checks COM1; `shell-input` types at the shell,
  `shell-user` runs three ring-3 programs there, `shell-spawn` one beside
  it. The compiler repository runs the same script as its own test.
- `scripts/qemu-regress.sh`: the regression, ninety-four cases, each one boot
  in QEMU with its own devices (a FAT32 disk or an ext4 one; a network
  card, with the local test servers or with ports forwarded to the host;
  a USB controller with and without a hub; `-cpu max` for SMEP and SMAP;
  `-no-shutdown` and the monitor's answer for `poweroff` and `reboot`;
  OVMF for the stick image). The commands are typed at the shell and its
  serial log must hold what the case says (`has:`, `line:`, `nore:`,
  `qemu:`); a failing case lists every check it failed. `fuzz` runs the
  fuzzer in both memory layouts, `smap` the file, mail and SMS calls with
  SMAP on, S3 sleep woken from the monitor, a volume filled to its end and
  written into (`fatfull`), the browser on pages of its own and on pages
  made hostile (`browser`), a soak of half an hour. Every case of it passed in one run on December
  26, 2026 (94 cases, 1,406 checks), in 54 minutes with four of them at a
  time under KVM; one after the other it takes some hours. `-l` lists the
  cases, and names run only those.
- Two cases of December 22, 2026, `bnew` and `bkeep`, are two boots on one
  volume (as `cutwrite` and `cutboot` are): the first adds a name to the
  list of trackers, lists two pages with their icons and the line of a
  load's progress, goes back and forward between two pages and saves a
  link's file with Ctrl+S (what the servers were asked for is counted after
  the boot); the second boots the volume as the first left it and finds the
  name in `ADBLOCK.CFG`, takes it off, and finds the file saved. A case of
  one boot cannot show what is kept from one session to the next — the
  first run of the two found a fault no single boot could: the count of
  names was printed before the file was read.
- `scripts/update-test.py`: a kernel's update, start after start, in
  thirteen cases (section 10, "Updates by themselves"). It is not part of the
  regression: it signs kernels with a key of its own and needs OVMF.
- `scripts/stable-check.sh`: what *stable* means, as a script. A tree is
  stable when the whole regression has passed twice in a row on one and
  the same copy of it, with nothing changed in that copy between the two
  runs or since. One clean run says the tree passed once; a fault fixed
  after a run leaves a tree that has not run yet. And it means no more
  than the cases look at: on December 11, 2026, after two clean runs, a
  line of `jobs` that no case looked at told of a fault (the pool's
  count, above). `freeze DIR` copies
  the tree outside the repository and says its digest; `run DIR 1` and
  `run DIR 2` run every case in that copy, keeping each run's logs;
  `verdict DIR` says `stable` only for two clean runs on an unchanged
  copy; `same DIR` says whether the working tree still is that content,
  which is what may be committed as a checkpoint.
- `make check`: the sources in `extras/` type-check against the kernel.
- The build itself: `fid emit kernel/shell.fd --boot --load 0x1000000`.
- By hand, repeatable: `scripts/qemu-try.sh` boots the kernel, types the
  commands given and prints COM1 (`ARGS` for QEMU's arguments, `WORK` for
  another directory than `build`, `NETLAB=1` for the test servers of
  `scripts/netlab.sh`, `UEFI=1` to boot a stick image through OVMF; a line
  `@run PROGRAM` runs a program next to QEMU, with `QEMU_LOG` naming the
  serial log, and waits for it: `scripts/tests/guest_clients.py` is one,
  a client of `udpecho` and `serve` through the ports QEMU forwards).
- `python scripts/layout-check.py`: the memory map's regions do not
  overlap.
- `python -B scripts/tests/aestwin.py` and `python -B
  scripts/tests/fattwin.py`: the Python twins of `kernel/aesgcm.fd` and of
  the FAT32 writer, written before the kernel was tried in QEMU (December
  12, 2026). The first checks the cipher as it was against the answers of
  FIPS 197 and of the GCM specification, then the cipher as it is against
  the cipher as it was on random blocks and keys; the second runs the
  writer as it is and as it was over a simulated disk and reads what each
  left by a reader of its own (64 scenarios, a write ended half-way, a
  volume too small, a disk that refuses a write, a volume filled to its
  end).

What was run on November 28 and 29, 2026, all in QEMU 8.2.2: the commands
of the tables on both boot paths (the direct one and the USB stick under
OVMF); the ring-3 programs — the first twelve in the foreground and beside
the shell, `fuzz` in both layouts, `forktest` and `exectest` beside the
shell — and two taking turns; an ELF program linked at 0x5000000; the
files on ATA, SATA, NVMe and a USB stick, on whole disks and partitions
of both tables, written and found again after a reboot (and by a reader of
the image outside the kernel); DHCP, a name resolved, a datagram and a
page answered to clients on the host side; `ping`, mail and SMS against
the test servers; 2 and 4 processors; the USB keyboard and mouse on
`qemu-xhci`, with a hub in front of them and a stick behind one; an ext4
volume mounted read-only (a folder of 600 entries, a file with a hole, a
long name, a name in the other case, a volume with a feature the reader
refuses); SMEP and SMAP under `-cpu max`; a kernel fault in a thread and
in a shell command; tones recorded from `hda-duplex` and measured;
`poweroff` and `reboot` on the `pc` and the `q35` machine. Since the
afternoon of the 29th most of this is typed by `scripts/qemu-regress.sh`
rather than by hand: all thirteen cases passed on November 29, 2026 (129
  checks, about 17 minutes on a host that was half busy). In the evening six
  cases were added for the tools, NTFS, exFAT, the rescue copy, the start-up
  file and the vault (their images made by `scripts/mkntfs.py`,
  `scripts/mkexfat.py`, `scripts/mkdisk.py`, the digests compared against
  what those makers computed): all twenty-nine ran together once on the final tree that night: 28 pass, 290 checks in them, and the one other than clean is `socks` — another session's case in progress, 18 of its 19 checks. On December 1, 2026, two cases were added (`users`, `tls`) and one more for S3 sleep (`sleep`), the exFAT writer was run for the first time and repaired (seven faults, each seen in the emulator), an ext4 writer was written, and `core`, `ext4`, `exfat`, `ntfs`, `tools`, `power`, `reset`, `sleep`, `users` and `tls` pass on the rebuilt tree. Not run: anything on hardware
  other than QEMU, and the Realtek chip (the emulator has no model of it).

Two habits came out of that day and are worth keeping:

- The emulator can say why a device refuses: `-trace enable=<event>* -D
  file` (QEMU in WSL) names every command and answer (`pci_nvme_*`,
  `usb_xhci_*`, `hda_audio_*`), and QEMU's own source of the device model
  says what it checks.
- A device's model and the firmware's drivers touch the same device before
  the kernel does (SeaBIOS has NVMe and xHCI drivers; OVMF does too): the
  kernel's drivers must reset a device, never assume it is untouched.

## 14. Limits

- A fault in the kernel ends a thread or a shell command, not the
  machine — but nothing is undone of what the faulting code had done,
  and a fault before the shell's loop starts, or in the handler itself,
  is still the end. The disks (ATA by its line, NVMe, SATA, USB), the sound
  controller and the E1000 end each of their waits by interrupt (routed by
  `intr.fd`), the processor halting meanwhile, and every wait is bounded in
  time (`wait.fd`: a deadline in milliseconds and a pause between two reads
  of a register); a driver not named here may still count reads.
  A wait of the ATA disk that ends is said on the console, and so is an
  error the disk reports (`ata.fd`: how long it kept busy, or its error
  register, after which command); a flush of its cache is given thirty
  seconds where a command's data has three — the one wait that a slow
  medium, or under an emulator a busy host's disk, stretches into seconds.
  The shell's stack, the threads' and the programs' kernel stacks have
  guards (section 4); the other processors' stacks (16 KB each) have
  none, and a double fault on one of them is still a reset.
- Four programs of Fides beside the shell (Linux programs have 24 places of
  their own: section 7), a forked copy included, no keyboard for
  any of them. A process's heap is as long as the memory allows (from
  64 MB to the `mmap` area, mapped as `brk` needs it: 16 MB in pages of
  4 KB, then pages of 2 MB), and so takes what the pool has for programs:
  all of it but the kernel's reserve of 8 MB (`VM_RESERVE_PAGES`), which
  only the kernel's own allocations use.
  `fork` copies every page (nothing is
  shared, nothing is copied on write); `exec` reads the first 64 KB of the
  file into the one buffer every program is loaded from: an ELF's headers,
  its segments then read from the file a page at a time, so a program may
  be of any size (until December 22, 2026 the whole file had to fit in the
  64 KB); a flat binary, 64 KB at most, whole. No demand
  paging (a process's heap and `mmap` pages are mapped as `brk` and
  `mmap` ask, by the call); the kernel's side of a system call is not
  pre-empted. The random source is cryptographic only with a processor's
  RDRAND (without one it is seeded by the clock's jitter: unique, not
  secret against a replay), and only the
  stack, the heap and the mapped pages of a program move between runs:
  its code and data stay where they were linked.
- FAT32 with long names, ext4 and exFAT, written when mounted `rw`, NTFS in part (no journal replay on ext4;
  a symlink is not followed; NTFS names are matched and shown as far as
  Latin-1, `$UpCase` not being read; an NTFS volume Windows itself wrote
  was never tried); the memory filesystem keeps nothing
  across boots; what is on a disk can be written only once it is mounted
  `rw`.
- `copy` changes the mount for every stage of 256 KB, and starts each
  file's volume afresh: about 0.2 s for a small file, whichever it is. A
  folder holds about 8000 names at once for it, 16 folders deep.
- The vault keeps 100 entries of 63 letters; its key takes about 10 s per
  20000 rounds in the emulator (60000 by default). A save cut short was
  never tried, only the reading of the later file when it does not open.
- An Esc in the keyboard's ring ends a foreground program from whichever
  context the timer next ticks in — a kernel thread's, for instance — as
  if that were the program: a real key press usually lands while the
  program runs, so the shell's own Esc is safe in practice, but nothing
  may put one there from a thread (the watchdog does not). The timer would
  have to look at the frame it interrupted to make that right.
- The watchdog ends `elf` processes by their time, never by a program's
  silence (there is no heartbeat from a program); a program started with
  `run` cannot be ended by it.
- JPEG: baseline only (a progressive or arithmetic-coded file is refused,
  and said so), the decode takes seconds in the emulator for a 320×240
  image (a bit at a time through the Huffman codes), and the pages taken
  for the largest image seen are never given back; restart intervals are
  read as the specification says and were never run (no test image has
  one). Sound from a file is WAV's plain PCM only (8, 16 or 24 bits,
  one or two channels), at one volume, brought to 48 kHz by hand; the
  stream's ring leaves about 320 ms for a page to be refilled, and no
  controller interrupt is taken (the feeder looks at the position between
  halts); the emulator's model moves the stream at about half its rate in
  wall-clock time, so a file takes twice its length there, and nothing
  was ever listened to.
- The network stack is small: a 4-socket TCP table,
  retransmission for the first segment of a connection and for sends,
  pages of at most 16 MB served; no routing but through one gateway.
- The sound controller plays only; the USB driver knows keyboards, mice,
  sticks and hubs only.
- The browser's small engine has a subset of JavaScript and one bitmap
  font: its bounds are at the end of section 10. Modern sites take the
  engine of WEBKIT.PAK, whose own sandbox is off here (section 10).
- Nothing on hardware other than QEMU.
