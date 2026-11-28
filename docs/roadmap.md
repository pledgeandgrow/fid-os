# Fides OS — Roadmap

> What is in the kernel, what is only modelled, what is missing, and what
> to do next. State on November 28, 2026.

## How verified these are

- **Built**: `fid emit kernel/shell.fd --boot --load 0x1000000` builds the
  image from the current sources.
- **Run**: the compiler repository's test (`p-lang/scripts/fides-os-boot.sh`)
  ran a kernel of this line under QEMU until November 22, 2026. Everything
  changed since then is built and has been read in the generated code, but
  not run: there was no QEMU on the machine that made the changes.

## In the kernel

| Area | Where | Notes |
|------|-------|-------|
| Boot to a shell prompt | `shell.fd` | compiler's boot code, then `main()`; no disk needed |
| VGA text and serial console | `vga.fd`, `serial.fd`, `console.fd` | 80×25, COM1, `con_puts` for string literals |
| Keyboard on IRQ1 | `keyboard.fd` | 16-entry scancode ring, shift, Caps Lock, extended keys |
| Timer on IRQ0 | `isr.fd` | PIT at 18.2 Hz, tick counters |
| Preemptive kernel threads | `sched.fd`, `isr.fd` | 16 threads, round-robin, sleep and wake; new since the last QEMU run |
| Exception handlers | `isr.fd` | #DE, #UD, #DF, #GP, #PF with a register dump and a stack walk |
| Shell | `shell.fd`, `shell_script.fd` | 67 commands, Tab completion from the help tables, history, variables, `;`, `\|`, `>` |
| Memory map | `layout.fd` | every region named once |
| Allocators | `kalloc.fd` | compiler `p_malloc`, `heap_alloc`, `page_alloc`, buddy, slab, each in its own range |
| 2 MB mappings, per-process tables | `vm.fd` | `vm_map`, `vm_unmap`, address spaces with private tables |
| ATA disk sectors | `ata.fd` | PIO, polling |
| FAT32 | `vfs.fd` | root directory, 8.3 names: list, read, create (512 bytes), delete |
| RAM disk | `initrd.fd` | one sector from sector 10 |
| PCI scan | `pci.fd` | all buses, 256 entries |
| LAPIC | `apic.fd` | mapped; timer can be enabled |
| E1000 network | `net.fd` | polled; ARP, IPv4, ICMP, UDP send, TCP active open, one DHCP DISCOVER |
| Capability, message, domain, driver tables | `capability.fd`, `msg.fd`, `domain.fd`, `driver.fd` | see "Modelled only" |

Three of the memory regions, the E1000 rings among them, were overlapping
other data until November 28; they are now separate (`layout.fd`).

## Modelled only

These exist as tables and functions with self-test commands, and do not
affect how the kernel runs:

| What | What it is today |
|------|------------------|
| Capabilities | a global table indexed by plain integers; checked only inside the `cap*` test wrappers, never on a real path |
| Message passing | 8 endpoints of 15 messages; "servers" are functions the test calls in the same thread |
| Domains | 16 rows of fields; no scheduler, heap or capability set belongs to one |
| Drivers | 8 rows; no execution context, `driver_send` queues into the driver's own ring |
| Processes | `fork`, `kill`, `wait`, `nice` keep the descriptor table; no process is ever run |
| Spinlocks | `sched.fd`; unused |
| `mmap`, `brk`, `shmget`, pipes, signals | syscalls behind `int 0x80`, which the boot code does not install |

`fractal-vision.md` describes the design these point at.

## Not in the kernel

Earlier documentation listed these as done. None of them has source here:

tmpfs, procfs, a VFS layer, `mkdir`, `rmdir`, `pwd`, `cd`, a DNS resolver,
DHCP beyond DISCOVER, a socket API, TCP listen and accept, UDP receive,
`mmap` and guard pages, `dup2`, pipe read and write, signal delivery, SMP
(`smp` prints "not available"), user mode (`run` and `elf` load and report
a program, and do not start it), framebuffer drawing (no loader in this
repository provides one), audio commands.

## Next

1. **Run it.** `make boot-test` and `bash scripts/qemu-boot-test.sh
   shell-input` on a machine with QEMU, then the commands by hand: `kt`,
   `threads`, `vm`, `vmproc`, `msg`, `msgfs`, `drvtest`, `ping`, `arp`,
   `pstats`. Fix what they show.
2. **A disk.** Boot with the FAT32 image of the README and exercise `ls`,
   `cat`, `touch`, `rm` and `cmd > file`. The file code was written against
   the FAT32 specification and not run.
3. **Decide user mode.** It needs three things from the compiler's boot
   code: a system-call gate, the kernel mapped in the user tables, and a
   stack page for ring 3. Until then `run` and `elf` only load.
4. **Make the capability tables real.** Step one is in the compiler: the
   bare-metal intrinsics get hardware capabilities, granted per module
   (`compiler-patch/`). Step two is in the kernel: the real paths go through
   the tables instead of around them.
5. **Interrupts instead of polling** for the E1000 and the disk.
6. **A memory filesystem and a VFS layer**, if user programs need them.

## Later

Copy-on-write fork, demand paging, a partition table, a page-fault handler,
retransmission in TCP, UDP receive, a framebuffer console, USB, and
anything else in the old wishlist: each of these waits on one of the steps
above.
