# Fides OS — Architecture

> A bare-metal x86-64 kernel in Fid, built by `fid emit --boot` into a
> Multiboot 1 and 2 image that QEMU's `-kernel` or GRUB loads as it is.
> Verified by building and by reading the generated code; see "Testing".

## 1. Boot

```
  QEMU -kernel or GRUB
       │  loads the image at 0x1000000 (--load 0x1000000)
       ▼
  the compiler's boot code (p-lang compiler/pe_ir_stubs.fd)
       │  saves the loader's magic at 0x520 and its info pointer at 0x528
       │  page tables: PML4 0x70000, PDPT 0x71000, PDs 0x76000-0x79FFF
       │  (the first 4 GB identity-mapped, 2 MB pages, flags 0x83)
       │  user tables 0x72000-0x75FFF (they map only 0x10000 and 0xB8000)
       │  TSS at 0x4000 (rsp0 0x90000), stack top 0x90000
       │  IDT at 0x1000, every @interrupt(N) function on its vector,
       │  PIC remapped to vectors 0x20 and 0x28, IRQ0 and IRQ1 unmasked
       ▼
  kernel/shell.fd :: main()
       │  serial, VGA; scancode ring, shift and caps, tick counter
       │  heap, history, ping statistics, FD table, thread table
       │  disk cache, scheduler, FAT32 and initrd (each reads the disk,
       │  which may be absent), PCI scan, mouse controller, process table
       │  network tables, capability, message, domain and driver tables
       ▼
  banner, `help`, then the shell loop at the prompt "> "
```

Nothing is read from a disk before the prompt: with no disk the file
commands report it, and everything else works.

## 2. Memory

One file names every region: `kernel/layout.fd`. The table below is its
content, lowest address first (that file is the source of truth).

| Address | Name | Size and use |
|---------|------|--------------|
| `0x600` | `LM_SCANCODE_RING` | 16 × 8 bytes: scancodes from IRQ1 to the shell |
| `0x680` | `LM_SCANCODE_HEAD` | 1 byte: next slot to write |
| `0x688` | `LM_SCANCODE_TAIL` | 1 byte: next slot to read |
| `0x689` | `LM_KBD_SHIFT` | 1 byte |
| `0x68A` | `LM_KBD_CAPS` | 1 byte |
| `0x68B` | `LM_KBD_EXTENDED` | 1 byte: next scancode is 0xE0-prefixed |
| `0x690` | `LM_TIMER_TICKS` | 1 byte: IRQ0 count, wraps at 256 |
| `0x695` | `LM_INITRD_LOADED` | 1 byte |
| `0x696` | `LM_INITRD_NUM_ENTRIES` | 4 bytes |
| `0x6A0` | `LM_MOUSE_STATE` | 6 bytes |
| `0x6B0` | `LM_MOUSE_CURSOR_X` | 4 bytes |
| `0x6B4` | `LM_MOUSE_CURSOR_Y` | 4 bytes |
| `0x6B8` | `LM_USER_BRK` | 8 bytes: user program break |
| `0x6C0` | `LM_SHM_NEXT` | 8 bytes: shared-memory bump pointer |
| `0x6F0` | `LM_AUDIO_FREQ` | 4 bytes |
| `0x6F4` | `LM_AUDIO_ON` | 4 bytes |
| `0x6F8` | `LM_NOTE_TABLE` | 48 × 4 bytes: note frequencies |
| `0x780` | `LM_MELODY_BUF` | melody being played |
| `0x10000` | `LM_USER_PROGRAM` | 4 KB page: flat user program |
| `0x12000` | `LM_USER_STACK` | user stack top (grows down) |
| `0x13000` | `LM_USER_HEAP` | to 0x1F000: sys_brk |
| `0x20000` | `LM_ELF_BUF` | 1 sector: ELF image from disk |
| `0x40000` | `LM_FAT32_BUF` | 4 KB: one cluster, up to 8 sectors |
| `0x41000` | `LM_FAT_STATE` | 32 bytes: values from the BPB |
| `0x41020` | `LM_FAT_SIZE_SCRATCH` | 4 bytes |
| `0x41040` | `LM_FAT_NAME_SCRATCH` | 11 bytes: 8.3 name being matched |
| `0x41060` | `LM_FAT_DUMMY_NAME` | 16 bytes |
| `0x42000` | `LM_FILE_BUF` | 8 KB: a file being printed |
| `0x50000` | `LM_NET_ARP_BUF` | 64 bytes: an ARP request or reply, sent at once |
| `0x50100` | `LM_NET_DST_MAC` | 6 bytes: destination MAC of the frame being sent |
| `0x50200` | `LM_PRINT_BUF` | 16 bytes: digits of print_dec / print_hex |
| `0x50400` | `LM_NET_IP_BUF` | 4 KB: IPv4 header + payload of the frame being sent |
| `0x51000` | `LM_NET_PKT_BUF` | 4 KB: an ICMP, UDP, TCP or DHCP packet being built |
| `0x53000` | `LM_HTTP_BUF` | 256 bytes: HTTP request (tcp command) |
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
| `0x1AE000` | `LM_NET_MAC` | 6 bytes |
| `0x1AE100` | `LM_ARP_CACHE` | 16 × 16 bytes: [ip:4][mac:6][pad:6] |
| `0x1AE200` | `LM_PING_STATE` | 24 bytes: echo id, seq, send tick, BOOTP reply flag, reply flag, reply ip |
| `0x1AE300` | `LM_PING_STATS` | 12 bytes: sent, received, sum of round trips |
| `0x1AE400` | `LM_DHCP_BUF` | 300 bytes |
| `0x1AE500` | `LM_UDP_SOCKET_TABLE` | 8 × 32 bytes |
| `0x1AE600` | `LM_TCP_SOCKET_TABLE` | 4 × 40 bytes |
| `0x1AF700` | `LM_TCP_FLAGS` | 16 bytes: connect flag, recv flag, recv length |
| `0x1B0000` | `LM_FB_INFO` | 64 bytes: address, size, cursor |
| `0x1B1000` | `LM_FB_FONT` | 96 × 16 bytes |
| `0x1C0000` | `LM_SLAB_META` | 4 × 16 bytes |
| `0x1C0100` | `LM_SLAB_ARENA` | to `LM_SLAB_ARENA_END` (0x1C4000, exclusive) |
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
| `0x1E0000` | `LM_CAP_TABLE` | 128 × 32 bytes |
| `0x1E1000` | `LM_MSG_ENDPOINTS` | 8 × 1 KB: [head:8][tail:8][count:8][max:8][15 × 64] |
| `0x1E3000` | `LM_MSG_FS_BUF` | 4 KB: file data crossing a message |
| `0x1E4000` | `LM_MSG_SCRATCH` | 4 KB: the test commands' buffers |
| `0x1F0000` | `LM_BUDDY_BITMAP` | 128 bytes: 1024 pages |
| `0x1F2000` | `LM_BUDDY_FREE_LISTS` | 11 × 8 bytes |
| `0x1F2100` | `LM_BUDDY_NEXT` | 1024 × 4 bytes |
| `0x200000` | `LM_SHM_BASE` | shared memory grows up from here, to 0x2FFFFF |
| `0x210000` | `LM_DOMAIN_TABLE` | 16 × 64 bytes |
| `0x220000` | `LM_DRIVER_TABLE` | 8 × 48 bytes |
| `0x230000` | `LM_PROC_PML4_DIR` | 64 × 16 bytes |
| `0x300000` | `LM_P_MALLOC_HEAP` | 64 KB, reserved for the compiler's bump allocator |
| `0x310000` | `LM_PAGE_BITMAP` | 8 bytes, one per page_alloc page |
| `0x311000` | `LM_KHEAP_START` | heap_alloc: 28 KB, bump + free list, to 0x317FFF |
| `0x318000` | `LM_PAGE_FIRST` | page_alloc: 8 pages of 4 KB, to 0x31FFFF |
| `0x320000` | `LM_SCHED_STATE` | 24 bytes: quantum, current context, the shell context's saved rbp, in-irq0 flag, 32-bit uptime |
| `0x330000` | `LM_KTHREAD_TABLE` | 16 × 128 bytes: thread control blocks |
| `0x340000` | `LM_KTHREAD_STACKS` | 16 × 4 KB; each thread's return address sits at the top of its stack |
| `0x352000` | `LM_DISK_CACHE` | 8 × 520 bytes |
| `0x400000` | `LM_BUDDY_BASE` | the buddy allocator's 1024 pages of 4 KB, to 0x7FFFFF |
| `0x810000` | `LM_PT_POOL_BASE` | 1 MB of pages for per-process page tables, to `LM_PT_POOL_END` (0x900000, exclusive) |
| `0x1000000` | `LM_KERNEL_LOAD` | the kernel image |

Below `0x600` is the boot code's (`0x500` the IDT descriptor, `0x510` the
exception error code, `0x520/0x528` the loader's magic and info pointer),
`0x1000` the IDT, `0x4000` the TSS, `0x70000-0x79FFF` the kernel's page
tables and the user tables, and the kernel stack grows down from `0x90000`.
Everything the shell keeps between `0x10000` and `0x84000` is at least 44 KB
below the stack top.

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
- **String literals** live in the image; `con_puts` (console.fd) prints
  one by walking its bytes.

## 4. Interrupts, time, threads

- **Exceptions** (`isr.fd`): vectors 0, 6, 8, 13 and 14 print what happened
  (`CR2`, the error code, `RBP`, `RSP`), walk the frame chain and halt.
  Other exceptions are handled by the boot code's default stubs.
- **IRQ0, the PIT timer** (`isr.fd: irq0_handler`), 18.2 Hz: counts ticks,
  wakes sleeping threads, and switches context when the running context's
  slice of 3 ticks is over, or when it has exited or gone to sleep. It
  saves the interrupted context by storing its `rbp` and loads the next
  context's `rbp` into `rcx` just before returning; the epilogue then
  restores the next context from wherever its own frame left off. A flag
  keeps a nested irq0 from switching.
- **Kernel threads** (`sched.fd`): 16 threads of 4 KB stacks, created with
  an entry function and one argument, scheduled round-robin with the shell
  (`kthread_create`, `kthread_yield`, `kthread_sleep`, `kthread_join`,
  `kthread_exit`). `kt` runs two threads that print and sleep.
- **IRQ1, the keyboard** (`keyboard.fd`): each scancode goes into a
  16-entry ring; `kbd_read_scancode` halts the CPU while the ring is empty.
  Shift, Caps Lock and `0xE0` extended scancodes are tracked; the US layout
  is mapped by `scancode_to_ascii`.
- **IRQ12, the mouse** (`mouse.fd`): the controller is programmed at boot;
  the interrupt is masked until the first `mouse` command lets it through.

Nothing is shared between threads except memory: the print helpers' digit
buffer, the input line and the FAT buffer are single-context scratch, so
kernel threads should only print (as `kt`'s do) until those are guarded.

## 5. Console and shell

- `vga.fd`: 80×25 text at `0xB8000` with scrolling. `serial.fd`: COM1.
  `console.fd` writes to both, holds the input line, the capture buffer
  (8 KB, for `|` and `>`), `print_dec`, `print_hex`, `print_hex8`,
  `con_puts`.
- `shell.fd`: the loop, the command tables, `shell_dispatch`. The tables
  of names and descriptions are one source for `help` and for Tab
  completion. `shell_script.fd`: variables, `$name` expansion, the pipe
  input buffer, command chaining.

## 6. Memory management (`kalloc.fd`)

| Allocator | Range | Use |
|-----------|-------|-----|
| the compiler's `p_malloc` | 0x300000-0x30FFFF | a bump allocator that never frees; only the compiler allocates from it (function records for `fn as i64`) |
| `heap_alloc` / `heap_free` | 0x311000-0x317FFF | first-fit free list, then bump; 8-byte size headers |
| `page_alloc` / `page_free` | 0x318000-0x31FFFF | 8 whole pages, one bitmap byte each |
| buddy allocator | pages 0x400000-0x7FFFFF | orders 0-10 over 1024 pages; `buddy` tests it; nothing else uses it |
| slab allocator | 0x1C0000-0x1C3FFF | four classes of 16, 32, 64 and 128 bytes; `slab` tests it |

## 7. Virtual memory (`vm.fd`)

All mappings are 2 MB pages in the boot code's tables. `vm_map` and
`vm_unmap` change one PD entry of the kernel's tables and fail if the
address is outside the 4 GB they cover; `vm` remaps an unused page and
back. `apic.fd` and `net.fd` use `vm_map` to turn caching off for their
MMIO pages.

A per-process address space is a PML4 copied from the kernel's lower half,
allocated from a 1 MB pool of pages that `vm_destroy_address_space` returns.
`vm_map_user` maps a user page into one, giving that address space private
copies of the PDPT and PD it would otherwise share with the kernel, so the
page exists there only. `vmproc` creates two, writes through a user page
under one set of tables, and destroys both.

## 8. Disk and files

- `ata.fd`: one sector at a time over the primary ATA channel in PIO mode
  (LBA28), with polling timeouts; an unused 8-sector cache.
- `vfs.fd`: FAT32, root directory only. The volume's boot sector must be
  sector 0 (no partition table), with 512-byte sectors and 1 to 8 sectors
  per cluster; `fat32_init` refuses anything else. Files are found,
  created and deleted by their 8.3 names (`ls`, `cat`, `touch`, `rm`, and
  `cmd > file`). A new file holds up to 512 bytes; `cat` prints up to 8 KB.
- `initrd.fd`: the RAM disk of `initrd/mkinitrd.c`, read from sector 10
  (one sector), listed by `ils` and `itree`, printed by `icat`.
- `elf.fd`: parses an ELF image from sector 2 and reports its entry point.
- `syscall.fd: run` loads a flat program from sector 1 and reports it.
  Neither is started: this build has no user mode (section 9).

## 9. Processes and syscalls (`syscall.fd`, `sched.fd`)

- Process descriptors: 64 of 64 bytes, `[pid][state][entry][pml4][parent
  pid][nice]`. `fork` gives a child descriptor its own address space;
  `kill` marks it a zombie and destroys that; `wait` reaps it. `ps` and
  `procs` list the table; `nice` sets a level, which `proc_next_by_priority`
  reads. No process is ever run: the kernel has one address space in use,
  and these are bookkeeping.
- The `int 0x80` dispatcher (`syscall_dispatch`) is in the source, but the
  boot code installs no gate for it, and ring 3 has no system-call path, no
  kernel mapping and no stack page. `enter_user_mode` explains this instead
  of switching.

## 10. Network (`net.fd`)

Polled E1000 (QEMU's default NIC): PCI discovery, BAR0 for the registers,
MAC from the EEPROM, 16 TX and 16 RX descriptors. Everything is polled; the
NIC raises no interrupt. ARP with a 16-entry cache, IPv4, ICMP echo
(`ping <address>`, statistics in `pstats`), UDP send, and TCP active open
(`tcp`, which sends an HTTP request to the QEMU gateway). `dhcp` sends one
DISCOVER as a broadcast and only reports whether a reply came. The address
is fixed at 10.0.2.15.

## 11. Devices

`pci.fd` scans buses 0-255 with config cycles at `0xCF8`/`0xCFC` (256
entries). `apic.fd` maps the LAPIC and can enable its timer (`apic`);
the kernel's clock is the PIT. `acpi.fd` and `dma.fd` only print
information. `framebuffer.fd` has a bitmap font and a renderer, but no boot
path in this repository provides a framebuffer, so `fb` reports none.
`audio.fd` (PC speaker) has no shell command.

## 12. The fractal kernel tables

`capability.fd`, `msg.fd`, `domain.fd` and `driver.fd` are the "fractal
kernel" layers: a table of capabilities, message endpoints, process
domains and drivers, each with self-test commands. They are data structures
and wrappers: the capability checks run only in the `cap*` and `msg*`
tests, the "servers" are functions called synchronously by the test, and
every real path in the kernel calls the subsystem directly. What that
means for the design, and what would make it real, is in
`fractal-vision.md`.

## 13. Testing

- `make boot-test` (`scripts/qemu-boot-test.sh`): boots `minimal` and
  `shell` under QEMU and checks COM1; `shell-input` also types at the
  shell. The compiler repository runs the same script as its own test.
- `make check`: the sources in `extras/` type-check against the kernel.
- The build itself: `fid emit kernel/shell.fd --boot --load 0x1000000`.
- By hand in QEMU: each command of the tables.

## 14. Limits

- No user mode (section 9), no SMP, no page-fault handling, no disk
  interrupt, no NIC interrupt: each poll has a bounded count of tries.
- One CPU, one address space in use. The spinlocks in `sched.fd` are
  unused.
- FAT32 only, root directory only, 8.3 names, files of 512 bytes.
- The network stack fits QEMU's user networking: a fixed address, no
  routing, no retransmission, a 4-socket TCP table.
- No testing on hardware other than QEMU, and the current sources have not
  yet been run in QEMU (README, "Status").
