# Drivers

How a device is bound to a driver, how a driver talks to the kernel, and how
a driver can be built, signed and loaded as a file.

**State on December 8, 2026.** The three parts below are built into the
kernel. They ran in QEMU only: nothing here has run on any other machine.
The one driver that goes through the interface is the Realtek 8139C+ (QEMU
has a model of it); the other drivers are named in the table but still reach
into the kernel as before.

## What there is

| Part | Where | What it does |
|------|-------|--------------|
| The device table | `kernel/devtab.fd` | Says what each driver serves (PCI ids, or a class). At the start every device on the bus is matched against it, once. `devices` shows the result. |
| The driver interface | `kernel/kv.fd` (the kernel's side), `drivers/kv.fd` (a driver file's side) | The fixed set of calls a driver makes on the kernel, and the calls a network card's driver gives back. |
| Driver files | `drivers/<name>/main.fd`, `scripts/mkdrv.py`, `kernel/devload.fd` | A driver built on its own, signed as a kernel update is, loaded by `devload`. |

Who uses what, today:

| Driver | Device | Through the interface? | Ever run? |
|--------|--------|------------------------|-----------|
| `rtl8139` (`kernel/rtl8139.fd`) | Realtek RTL8139C+, `10EC:8139` | Yes: built in, and as a driver file (`drivers/rtl8139`) | In QEMU: the whole network stack over it, both ways |
| e1000 (inside `net.fd`) | Intel 82540EM and its family, `8086:100E` | No: `net.fd` finds the card itself and writes its registers | In QEMU (the 82540EM only) |
| `rtl` (RTL8168, `kernel/rtl.fd`) | Realtek RTL8111/8168 | No | Never: the emulator has no model of it |
| `ahci`, `nvme`, `ata` (IDE), `xhci`, `hda` | storage, USB, sound | No: the table only names what they serve | In QEMU |
| `i2chid` | the touchpad's I2C controller | No | Finds the device only |

## 1. The device table

Every driver that is built in states here what it serves, in rows. A row is
one of:

- a vendor and a device (`8086:100E`: Intel's 82540EM);
- a vendor, a class and a subclass (`10EC`, class `02/00`: any other Realtek
  Ethernet controller);
- a class and a subclass (`01/06`: a SATA AHCI controller);
- a class, a subclass and a programming interface (`0C/03/30`: a USB xHCI
  controller);
- a class alone (`06`: bridges).

After `pci_scan()` has listed the bus, `dvt_scan()` takes each device and
gives it the first row that fits. The rows that say more come before the
rows that say less, so `8086:100E` takes the 82540EM's row and not the
E1000 family's. A device with no row, or with a row that names no driver, is
counted as "without a driver"; the start says how many there are, and
`devices` names them.

Each row also says how sure its match is:

- *run*: the driver was run in the emulator on exactly this id. Two rows
  have it: the 82540EM and the 8139C+.
- nothing: the driver was written for a card of this family and never met
  one (the 36 other ids of the e1000 driver, the RTL8168 family).
- *found only*: the driver finds the device and does no more (`i2chid`).

**The ids are Linux's.** The E1000 rows are the ids of Linux's `e1000`
driver (`e1000_pci_tbl`), and the Realtek rows those of its `r8169` driver
(`rtl8169_pci_tbl`), both read on December 8, 2026. The rows that name no
driver are there so that a Realtek 8125, say, is told apart from a device
nobody has heard of. Widening a driver's list is adding ids to its row; it
does not make the driver work on them, and the listing keeps saying
"never run on this id" until it has.

A driver does not look for its card itself any more: it asks the kernel
(`kv_dev_find`) for the device the table bound to it.

Not here: a device that appears after the start (the bus is walked once),
and a device that is not on the PCI bus.

## 2. The driver interface

A driver does not read the kernel's tables or write where it pleases. It
makes these calls, and is given what it asks for.

### What a driver asks of the kernel

| Call | Given |
|------|-------|
| `kv_puts(s)`, `kv_putc(c)`, `kv_hex(v)`, `kv_hex8(v)`, `kv_dec(v)` | Text on the console |
| `kv_wait_ms(ms)` | A delay |
| `kv_wait_begin(ms)`, `kv_wait_step(deadline)` | A deadline, and whether it has passed |
| `kv_dev_find(drv)` | The device bound to this driver: `bus << 16 \| slot << 8 \| function`, or -1 |
| `kv_cfg_read(bdf, off)`, `kv_cfg_write(bdf, off, v)` | A long word of its PCI space |
| `kv_bar_addr(bdf, n)` | Where BAR *n* is: a port, or an address in memory |
| `kv_bar_is_io(bdf, n)` | 1 if BAR *n* is a window of ports |
| `kv_bar_size(bdf, n)` | How many bytes BAR *n* is (it writes all ones into the register and puts back what was there: the device must be still) |
| `kv_bar_map(bdf, n)` | A BAR in memory, mapped with its cache off |
| `kv_cmd_set(bdf, bits)`, `kv_cmd_clr(bdf, bits)` | The command register, changed and read back |
| `kv_irq(bdf)` | The interrupt line the firmware gave it, or -1 |
| `kv_intr_enable(bdf, vector)` | Its interrupt routed (`intr.fd`): how it comes, or -1 |
| `kv_dma_alloc(bytes)`, `kv_dma_free(at, bytes)` | Memory a device may write: zeroed, next to each other, below 4 GB |

A device is named packed, `bus << 16 | slot << 8 | function`, as the device
table hands it out.

### What a network card's driver gives

The driver gives its calls by number, each as the address of one of its
functions:

| Number | Call | Returns |
|--------|------|---------|
| `KV_OP_START` | start the card for the stack | 0, or -1 |
| `KV_OP_SEND` | send a frame (to, the type, the data, its length) | its length, or -1 |
| `KV_OP_POLL` | is a frame waiting | 0, or -1 |
| `KV_OP_RX_BUF`, `KV_OP_RX_LEN` | where it is, how long it is | |
| `KV_OP_IRQ` | let the card's interrupt through | how it comes, or -1 |
| `KV_OP_ACK` | the interrupt taken | 0 |
| `KV_OP_SET_MAC` | the card's address changed | 0, or -1 |
| `KV_OP_STOP`, `KV_OP_RESUME` | the kill-switch, at the card | 0 |
| `KV_OP_STATUS` | the card's state, in text (`rtl8139`) | 0 |

The stack (`net.fd`) reaches the card through the kernel's side of these
only: `kv_nic_start`, `kv_nic_send`, `kv_nic_poll_rx`, `kv_nic_ack`, and so
on. The first five calls are needed; the rest may be left out and are
answered -1.

A driver gives its calls in three steps: `kv_nic_begin` (its number in the
device table and its name), `kv_nic_op` for each call, `kv_nic_end`. A
driver registered but not yet used is replaced by the next one. A driver the
stack already sends through is not: the new one is refused (-2), because a
driver cannot be taken from under a card that is running. So a driver file
is loaded before the network is first used.

Only a network card has a side of calls so far. A storage, USB or sound
driver has nothing to give through the interface yet.

### How a call passes through an address

For whoever changes the interface. The same function is reached two ways:
called by name when the driver is built into the kernel, and called through
its address when the driver is a file. Three facts about the compiler
(0.8.7-unstable, read from its code on December 8, 2026) shape the
interface:

- A plain call passes its first three arguments in `rdx`, `r8` and `r9`. A
  call through an address passes its first in `rcx`. So every function
  value of the interface has one parameter more than the call it stands for,
  and gives 0 for it.
- Five arguments were tried through an address (four and the empty one;
  the fifth travels on the stack, as in a plain call) and worked, in the
  emulator, on December 8, 2026. More were never tried: so no call has more
  than three arguments, and no call of a card more than four.
- A function value made from an address takes 16 bytes from the compiler's
  own heap (`0x300000`, of which 64 KB are reserved for the compiler), each
  time it is made. None is made per call: each is made once, when a driver
  gives its calls or takes the table. A value kept in a variable of a module
  cannot be called where it stands; it is handed out by a function.

The two sides of the interface hold the same numbers (the slots, the
version, the drivers' and the calls' numbers) because a driver file cannot
read the kernel's module. `scripts/mkdrv.py` refuses to build a driver whose
two sides disagree.

### Memory for a device

`kv_dma_alloc` gives pages of the page pool, below 4 GB: the kernel's tables
map the first 4 GB at their own addresses, and a card addresses 32 bits. The
8139's rings and buffers (64 KB) come from there. Before December 8 they
were at a fixed address of the kernel's (`LM_RTL8139`, now unused).

## 3. Driver files

### The file

A driver file (`.FDV`) is, in this order:

1. **The driver's image**, built by `fid emit --boot --load 0x4000000` from
   the driver's entry file and its modules. It is built for that one
   address (`LM_DRV0`, 16 MB above the page pool's first extent, where
   nothing else is put). Its start-up code (page tables, GDT, IDT) is never
   run.
2. **A trailer of 64 bytes**: `FDRV`; the format (1); the version of the
   interface it was built against; the driver's number in the device table;
   the address it was built for; the size of its image; its entry's address;
   where it keeps its records (the last page of the 16 MB, `0x4FFF000`) and
   how many; its name (16 bytes).
3. **A signature** of both, as a kernel update's is made
   (`scripts/sign-efi.py sign-kernel`), then eight bytes: `FSG1` and the
   signature's length.

The signature covers the trailer as well as the image: the entry the kernel
calls cannot be changed without the signature failing.

One thing is changed in the image after it is built. The compiler's runtime
keeps the memory of its records at `0x300000`, by a counter that each image
keeps to itself; two images counting the same place would write over each
other. The driver's place is moved to the last page of the slot.

### Making one

```
python scripts/mkdrv.py build RTL8139.FDV --name rtl8139 --drv 3 \
    --main drivers/rtl8139/main.fd --with drivers/kv.fd --with kernel/rtl8139.fd \
    --key <key.pem> --cert <cert.pem>
python scripts/mkdrv.py info RTL8139.FDV
```

The key and the certificate are those the kernel was signed with: the same
that sign a kernel update. Without them the file is made unsigned, which the
kernel refuses.

The driver is one source, built two ways. `kernel/rtl8139.fd` is compiled
into the kernel, and compiled again, unchanged, into the driver file: it
uses no module of the kernel's but the interface. The entry file
(`drivers/rtl8139/main.fd`) takes the kernel's table, gives the driver's
calls, and returns 0 when they were taken.

To add a driver file: a directory under `drivers/` with a `main.fd`; a
number in the device table (`DT_...`) and rows for what it serves; a driver
that asks the kernel for everything through the interface. The interface
grows by adding a call to both `kv.fd` files, with its slot, and raising
`KV_VERSION`: a file built for an older version is refused by its number.

### Loading one

`devload <file>` (the administrator alone), or a line `devload <file>` in
STARTUP.TXT. In order, and nothing of the driver runs before all of it has
held:

1. This kernel holds a key (it was started from a signed stick), and no
   driver file is loaded already.
2. The file is on a volume, not made when read, and at most 16 MB.
3. Its bytes are signed with this kernel's key. This is `update.fd`'s own
   check (`up_signed_part`): the certificate in the signature has the digest
   the kernel keeps, the signed attributes carry the SHA-256 of the bytes,
   and the signature over them is the certificate's.
4. The trailer says: a driver file, in a form this kernel knows; the
   interface's version this kernel has; the address it was built for; an
   image as long as the signed bytes; an entry inside that image; a driver
   this kernel knows.
5. The place it goes to (16 MB at `0x4000000`) is this machine's RAM, and
   neither the kernel nor the firmware keeps anything in it.

Then the driver's page for its records is made empty, and its entry is
called once, with the table of the kernel's calls. A kernel started from a
stick that is not signed holds no key, and loads no driver file.

### What a signature gives, and what it does not

The signature says who made the file: nothing else gets loaded. It does not
make the file safe. A driver runs as the kernel does, with the whole of the
kernel's memory in its reach: the interface is what a driver is *given*,
not a fence around it. A fault in a loaded driver stops the machine, exactly
as a fault in the kernel does.

- The key that signs kernel updates signs driver files. There is no key of
  drivers' own, no list of revoked files, and no check that a file is newer
  than what it replaces.
- One driver file in a start. None is unloaded: a driver's code may be in
  use by the stack under an interrupt.
- The place a driver goes to was checked once, against the kernel's regions
  and the firmware's memory map. A driver of 16 MB fills it.

## What is not done

- **A driver as a program of its own**, with its device alone in its reach.
  This is the form that would make a driver's fault survivable, and a driver
  unable to read the kernel's memory. It needs three things that do not
  exist: a way to hand a program a device's ports and a window of its memory
  (and, to make the "alone" true, an IOMMU, so that the device itself cannot
  write outside what it was given); messages between a program and the
  kernel, in both directions, fast enough for a network stack; and a way for
  the stack to give a frame to a program and take one back. The interface
  above is shaped so that its calls can become messages: each has at most
  three arguments and a number.
- Drivers other than the 8139 through the interface: the E1000 (which lives
  inside `net.fd` and would have to be moved into a module of its own
  first), the RTL8168, and the storage, USB and sound drivers, for which the
  interface has no calls yet.
- Interrupts other than one line per card, routed by `intr.fd`: no MSI or
  MSI-X, and no way for a driver to say what its interrupt does beyond
  "taken".
- A device that appears after the start: the bus is walked once.
- Anything on a machine that is not the emulator.

## Where it was run

QEMU, December 8, 2026, on the emulator's `rtl8139` model.

- The kernel with the device table and the interface: `devices` listed the
  emulator's six devices (four without a driver), and the whole network
  stack went over the 8139 through the interface: DHCP, a name resolved, a
  ping answered. The suite's `rtl8139`, `netclients`, `netservers` and `ipv6`
  cases pass on that kernel.
- The driver file and the loader, on a signed stick (a key of the test's
  own): `devload UNSIGNED.FDV`, `WRONG.FDV` (another key) and
  `CHANGED.FDV` (a byte changed after signing) were each refused by
  name, and `devload` said no driver file was loaded; `devload
  RTL8139.FDV` was read (62,789 bytes), checked against the kernel's
  key, and its entry called once: the driver gave its calls, `devices`
  said "a driver file", and DHCP, a name resolved and a ping answered
  through the file's code. A second load was refused. On a stick whose
  STARTUP.TXT holds `devload RTL8139.FDV`, the boot did the same by
  itself before the first prompt. The suite's `devload` case repeats
  it.
- Two faults of the first hours, both caught by the loader's own checks
  before anything ran: the room of the slot was written with the
  records page's address short by a figure (every file "too large"),
  and `scripts/mkdrv.py` packed the entry into a 32-bit field (the
  kernel refused the entry as outside its image; the tool's own
  reading had the same fault, so it had looked right).
