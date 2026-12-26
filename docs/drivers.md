# Drivers

How a device is bound to a driver, how a driver talks to the kernel, and how
a driver can be built, signed and loaded as a file.

Nothing here changed with the work of December 21 to 26, 2026, but that the
packets a card brings are read outside the kernel, and that memory a device is
given comes from below 4 GB (`kv_dma_alloc`).

**State on December 8, 2026** for parts 1 to 3; parts 4 and 5 are of
December 20, 2026 (the hardware of 2015 on; eight drivers more). The three parts below are built into the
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

## 4. The hardware of 2015 on (December 20, 2026)

What was added to reach the PCs and laptops made from 2015 to now, and how
far each part was run. **Everything below ran in QEMU only**, on the models
the emulator has; the rows that say "not run" were written from the
chips' documentation and Linux's drivers and have run nowhere.

### The platform

| Part | Where | What it does | Run |
|------|-------|--------------|-----|
| x2APIC | `kernel/apic.fd`, `smp.fd` | The local APIC through its MSRs when the processor has x2APIC (most of 2015 on; the firmware may have switched it on already), xAPIC's registers otherwise; the MADT's x2APIC entries for the other processors; several I/O APICs, and the ISA overrides' polarity and trigger | Under KVM (`-cpu host`): x2APIC taken, two processors, the network up. The emulator's own processor has no x2APIC |
| The tick without the PIT | `kernel/tick.fd` | Recent chipsets gate the PIT off. The local APIC's timer is measured against the ACPI PM timer, else the HPET, else CPUID leaf 0x15, else the RTC, and takes the 1 ms tick when the PIT gives nothing; again after S3 | `-machine q35,pit=off` (case `platform`) |
| EFER written in one piece | `kernel/vm.fd` | A fault of the compiler's inline assembly (two outputs) wrote EFER wrong: a #GP under KVM | Under KVM |
| PCI Express | `kernel/pcie.fd` | MCFG's ranges mapped uncached, the extended configuration space (offsets 0x100 to 0xFFF) read and written, the extended capabilities listed; `pcie` | q35 (case `platform`); `pc` has no MCFG and says so |
| Intel VMD | `devtab.fd`, `ahci.fd`, `pcie.fd` | A laptop in "RST" mode hides its NVMe disk behind VMD: the start says so and what to change (the firmware's storage mode to AHCI); an Intel RAID controller (class 01:04) that is not VMD is taken by `ahci.fd` | Not run (the emulator has no VMD) |
| Quirks | `kernel/quirks.fd` | SMBIOS's strings (the loader passes SMBIOS's entry from UEFI's table; else the BIOS area) and quirks by maker and model, by PCI ids, or by hand: `no-msi` (`intr.fd`), `no-hpet` (`tick.fd`), `no-s3` (`power.fd`), `vm`; `quirks`, `quirks add|del <q> [vvvv:dddd]`. The rows are only the virtual machines: a model's quirk goes in when that model was seen to need it | Under SeaBIOS and OVMF; no-msi and no-s3 in case `platform` |
| Every device on every bus | `kernel/bus.fd`, `xhci.fd` | PCI (the table's matches), USB (each device brought up: ids, classes, the role a driver took) and ACPI (each `_HID` of the namespace, its `_CID`, `_STA`'s absent ones left out; the I2C, GPIO, HID-over-I2C, WMI, EC... ids named); `buses`, and `hcl`: only what has no driver, the lines to send back from a machine. `sysreport` holds both | q35 and `pc` (cases `platform`, `usbnet`) |
| The screen of a fault | `kernel/panicscr.fd`, `isr.fd` | A fault the kernel lives through draws a red band at the bottom of the screen (what, where, the call chain); a double fault draws the top of the screen and halts. Straight into the framebuffer, nothing of the console between | Screendumps in QEMU (`fault shell`; `fault screen` draws a halt's screen without halting: the emulator never raised the double fault) |

### The network cards

All of them through the driver interface (`kv.fd`), which now keeps up to
eight network drivers: each registers at the start (`kv_nic_begin`, its
calls, `kv_nic_end`), and the first that finds its card and starts carries
the network (a driver file first, then the one `nic use <name>` asked for,
then the order of registration). `nic` lists them.

| Driver | Chips | Run |
|--------|-------|-----|
| `e1000e.fd` | Intel 82571 to 82583 and the PCH's own: I217, I218, I219 (2013 on, most business laptops); legacy descriptors, the PCH's wake from ULP (H2ME, LANPHYPC), MSI | The 82574L (`e1000e`), TCG and KVM: DHCP, ping, TCP, MSI, and with `no-msi` the line (case `platform`). The I219 not run |
| `igc.fd` | igb: 82575, 82576, 82580, I350, I210, I211; igc: I225, I226 (2.5 Gb/s, 2019 on); advanced descriptors, the PHY's autonegotiation restarted | The 82576 (`igb`): DHCP, ping, TCP, MSI (case `igb`). The igc half not run (the emulator has no I225) |
| `rtl.fd` (rewritten) | RTL8111/8168 from B to H, RTL8125 (2.5 Gb/s): the PHY through PHYAR (it was read at the wrong register before) or OCP, the RTL8125's 32-bit interrupt registers and its own TxPoll | Not run: the emulator has no Realtek gigabit chip. The 8139 and e1000 cases pass beside it |
| `usbnet.fd` (rewritten) | USB adapters and phones: CDC-ECM, CDC-NCM, RNDIS (Android's tethering), chosen by what the device offers (`usbnet ecm|ncm|rndis`); `xhci.fd` gained the bulk endpoints of a second interface, SET_CONFIGURATION and SET_INTERFACE, and three cures (the setup stage's transfer type, the status stage's direction, the short-packet code) | QEMU's `usb-net`: ECM and RNDIS each carrying DHCP, ping, DNS, TCP (case `usbnet`). NCM written, not run (no model). The RTL8152/8153's vendor mode: not written (the adapters that offer ECM too work through it) |

### Wi-Fi

| Part | Where | What it does | Run |
|------|-------|--------------|-----|
| WPA2's cryptography | `kernel/wpa.fd` | PBKDF2 (the PMK), the PRF and the PTK, the EAPOL-Key MIC, AES key wrap, CCMP; `wpa test` checks each against IEEE's, RFC 2202's and RFC 3394's vectors and the host's | 10 of 10 vectors (case `wifi`); a PMK in about 1.7 s |
| The 802.11 station | `kernel/wlan.fd` | Scan (probe, beacons), open authentication, association with the RSN element, the 4-way handshake as supplicant (the GTK unwrapped from message 3), data frames as Ethernet ↔ 802.11 with LLC/SNAP, CCMP with replay checks; a kv network driver ("wlan"); `wifi scan`, `wifi connect <network> [passphrase]`, `wifi disconnect` | Against `scripts/tests/wifisim.py`, two access points on a simulated radio (COM2): a wrong passphrase refused, the right one joined, DHCP, ARP, ping and DNS over CCMP (case `wifi`) |
| Firmware | `kernel/fwload.fd`, `scripts/mkfw.py` | A device's firmware from the volume's `FIRMWARE` folder, given only when its SHA-256 is in `FIRMWARE.LST`, a list signed with the kernel's key (unsigned accepted, with a warning, by a kernel that holds no key); `fw`, `fw check`; a driver file asks through the interface's slot 26 (`kv_fw_load`) | On a signed stick: two files given, one changed after the list was made refused (case `devload`). Slot 26 from a driver file: not run (no driver file asks for firmware yet) |
| The chips | — | **None written.** Intel (iwlwifi, 7260 to BE200), MediaTek (MT7921/7922/7925), Realtek (rtw88/rtw89, the 8852BE among them), Qualcomm (ath10k/ath11k), Broadcom: each needs its own driver below `wlan.fd` (its registers, its firmware's loading through `fwload.fd`, its way of handing frames over). The device table names them, `hcl` lists them | — |

### Machines to test on (a recommendation, nothing bought)

Every row above that says "not run" waits for one of these. Chosen so that
few machines cover the chips most PCs of 2015 on have; used or refurbished
business models, because they are cheap, alike from one unit to the next,
and documented. Prices are rough, of used units.

| Machine | Why | What it covers |
|---------|-----|----------------|
| Lenovo ThinkPad T460 or T470 (Intel, 2016–2017), about 100–150 € | the most common business laptop of its years | I219-LM (`e1000e.fd`), Intel 8260/8265 Wi-Fi, PS/2 keyboard and touchpad on the i8042, SATA or NVMe, HDA with a Realtek codec |
| Dell Latitude 5420 or XPS 13 9310 (Intel, 2020–2021), about 250–350 € | VMD on by default, no PIT, x2APIC | Intel VMD's notice and the switch to AHCI, the tick without the PIT, Intel AX201 Wi-Fi, HID over I2C touchpad |
| Lenovo ThinkPad T14 Gen 1 or 2 AMD (2020–2021), about 250 € | AMD's platform | RTL8111 Ethernet (`rtl.fd`), MediaTek or Intel Wi-Fi, AMD's xHCI and HDA |
| The Lenovo 83JG already here (AMD Ryzen 7 250) | the reference machine | RTL8168 (`rtl.fd`), RTL8852BE (rtw89), its I2C touchpad, its quirks rows |
| A desktop of an office (Dell OptiPlex 7050 or HP EliteDesk 800 G3), about 80 € | PCIe slots | I219-V, and the cards below |
| Cards and adapters: an RTL8125B 2.5 Gb/s card (about 15 €), an Intel I225-V or I226-V card (about 30 €), an RTL8153 USB adapter (about 12 €), an Android phone for RNDIS | the network drivers no model in QEMU has | `rtl.fd`'s RTL8125, `igc.fd`'s igc half, `usbnet.fd` and the RTL8153's mode |

On each: `sysreport FILE.TXT` (with `hcl`, `buses` and `quirks` in it) on
the stick, then the case's commands by hand; `hcl`'s lines say what to
write next, and a quirk seen needed goes into `quirks.fd`'s rows.

## 5. Eight drivers more (December 20, 2026)

Eight kinds of device that had no code at all. **All of them ran in QEMU
only**, on the models the emulator has; where a row says "not run" the code
was written from the specification and Linux's driver and has run nowhere.
Each has a case of its own in `scripts/qemu-regress.sh`.

| Driver | Where | What it does | Run (the case) | Not run, not here |
|--------|-------|--------------|----------------|-------------------|
| virtio-gpu | `kernel/virtiogpu.fd`, `screens.fd` | The screens of a virtual machine (December 25, 2026): up to four, as pictures in memory of which the changed rectangle is sent; beside another display or as the only one; screens that come, go and change size | `screens`, `vcard` (`virtio-gpu-pci`); `virtio-vga` by hand | The card's 3D and its own pointer; a card of a real computer |
| virtio | `kernel/virtio.fd` | A virtual machine's devices over PCI (the virtio 1.0 interface, found through the PCI capabilities; QEMU's `pc` machine gives the transitional ids 1af4:1000–1005, which carry it too): **net** as a network card of the interface (`kv.fd`, slot 14), **blk** as disks `vd0`, `vd1` of the block layer, **input** (keyboards, mice, tablets: Linux's event codes turned into set-1 codes and moves, through `hidq.fd`), **rng** into the generator. Polled; `virtio` | `virtio`: the disk mounted, written, read back; DHCP and ping over the card; the commands typed through the virtio keyboard; the tablet given a place through VNC (the pointer at 159,119); 64 random bytes | A device of the old interface only (before 2016, or `disable-modern=on`): named, not driven. virtio-gpu, -scsi, -console, -balloon, -fs: none. No interrupts |
| USB HID | `kernel/usbhid.fd`, `hidq.fd` | Every HID device `xhci.fd` does not take as a boot keyboard or mouse: its report descriptor read into a table of fields (usage pages, sizes, counts, ranges, absolute or relative, arrays, report numbers, collections), each report taken apart by it: keys to `keyboard.fd`, moves and places to `mouse.fd`, consumer keys and a gamepad's axes kept; `hid`, `hid test` | `hid`: QEMU's usb-tablet (no boot layout) given places and a click through VNC, the pointer where it should be; a second tablet plugged in after the start; `hid test`: 17 of 17 | A real gamepad, a non-boot keyboard, the consumer keys: only against made-up descriptors. Output reports (a keyboard's lights), feature reports: not sent |
| UAS | `kernel/xhci.fd` | USB Attached SCSI (the protocol of most fast USB 3 disks and enclosures): four pipes, IUs for command, status and data; on SuperSpeed the three data pipes by stream 1, at high speed without streams (READ READY and WRITE READY waited for). A UAS device that will not come up falls back to bulk-only. `usb` says how many and how | `uas` (SuperSpeed, streams) and `uashs` (`qemu-xhci,p3=0`: high speed): mounted, written, read back | More than one command at a time (one tag); task management (an abort, a reset) |
| SDHCI | `kernel/sdhci.fd` | SD cards in a reader of the SD Host Controller interface (PCI class 08/05): brought up (CMD0, 8, ACMD41, 2, 3, 9, 7, 16, ACMD6), four data lines at 25 MHz, the processor moving the data, runs of blocks with auto CMD12; `sd0` of the block layer; `sdhci` | `sdhci`: a 64 MB card (SDSC to QEMU) mounted, written, read back; by hand, a 4 GB card (SDHC) the same | DMA (SDMA, ADMA2), UHS-I, eMMC, the second slot, a card changed while the system runs. A reader on USB is a USB disk and needs none of this |
| USB audio | `kernel/uaudio.fd`, `sndout.fd` | A USB Audio Class device (1 or 2) whose streaming interface takes 16-bit stereo at 48 kHz: its setting chosen, its rate set, the ring of the sound fed to its isochronous endpoint (192 bytes a millisecond, 24 packets ahead). `sndout.fd` gives `play`, `jukebox` and the media player whichever device there is: HD Audio first, else USB; `uaudio` | `uaudio`: a 300 Hz WAV played on QEMU's usb-audio (UAC1) with no HD Audio controller, recorded by QEMU and its pitch and length checked | UAC2: not run (QEMU has no model). An asynchronous endpoint's feedback (the device's clock taken as exact), recording, other rates. Under WSL QEMU took about 5 s of wall clock for 1 s of sound (its pace of isochronous transfers there); the sound itself is right |
| EHCI | `kernel/ehci.fd` | USB 2.0 controllers (class 0C/03/20), up to two: taken from the firmware, ports reset, a high-speed bulk-only disk (stick, reader, enclosure) given to the block layer as `ehci0`, `ehci1`; a full- or low-speed device left to the companion controller, which nothing drives; `ehci` | `ehci`: QEMU's usb-ehci with a usb-storage: mounted, written, read back, no transfer failed | Hubs; the periodic schedule (keyboards, mice, sound); split transactions; interrupts; UHCI and OHCI, the companions |
| SMBus | `kernel/smbus.fd` | The chipset's SMBus: Intel i801 and its heirs (ICH, PCH), PIIX4, AMD's FCH (through 0xCD6). Addresses scanned, a byte read; the memory modules' SPD decoded (DDR3, DDR4, DDR5); a byte written **only on a virtual machine** (`quirks.fd`'s `vm`): a write to a real module's SPD can leave the machine unable to start; `smbus`, `spd` | `smbus` (q35: ICH9) and in `virtio` (pc: PIIX4): eight EEPROMs at 0x50–0x57, empty in QEMU (`spd` says so), a byte written and read back | AMD's FCH: not run. The SPD decoding never had a real module. The sensors on the bus: not read |
| USB serial | `kernel/userial.fd` | Serial adapters on USB: FTDI, CDC-ACM (Arduino, Pico, the boards' own USB), Silicon Labs CP210x, WCH CH340/341; one adapter, 8N1, 115200 baud unless set, DTR and RTS up, a 4 KB ring of what came in; `userial`, `userial send`, `userial read`, `userial baud` | `userial`: QEMU's usb-serial (an FTDI) whose other end is a TCP socket (`scripts/tests/serpeer.py`): "hello there" sent and seen on the host, "abc" sent from the host and read | CDC-ACM, CP210x, CH340: not run (no model in QEMU). Flow control; a second adapter. What comes in before the adapter is taken is lost (it is reset) |

Found on the way, and cured:

- **The device table read the revision as the programming interface**
  (`devtab.fd`: the byte at configuration offset 8 instead of 9). Every row
  that matched by interface (xHCI 0x30, NVMe 0x02, AHCI 0x01) matched by
  chance or not at all; EHCI (0x20) never would have.
- **A USB boot mouse moved the wrong way up** (`mouse.fd`: its Y byte's sign).
- **A device plugged in after the start** was seen only by the USB sticks'
  path (`xhci_hotplug`). `hid`, `uaudio` and `userial` now look at the ports
  again (`xhci_hotplug_all`) and take what they find. QEMU's usb-serial is
  plugged in only when its other end connects, which is how this was found.
- **The regression harness**: the typer (`scripts/qemu-typer.sh`) could wait
  for ever for a log that kept growing; it now gives up after the case's
  time. A command that never returns is written with `~` before it.

## 6. A driver as a program: the service (December 16 and 23, 2026)

A driver file (section 3) runs in the kernel's ring: its fault is the
machine's. A driver that is a **service** runs in ring 3, in an address space
of its own, and its fault ends it alone. What there is of it is
`kernel/service.fd` (the manager), `kernel/user.fd` ("A service that is a
program"), `services/svc.fd` (what a service may call) and
`docs/architecture.md`, "Services": the manager keeps a service's image from
a file of the volume, starts it again 200 ms after it dies, leaves it
stopped after three deaths in a row, and asks it through a shared page with
a deadline of 500 ms.

What a service with a device has, and what it has not:

- **Ports**: given when it is loaded (`service load NAME FILE FIRST COUNT`),
  opened by the service within that range, by a map of its own in the task
  segment (`drv_tss_init`: the segment is at `LM_DRV_TSS`, with four maps).
  A port outside them is a fault of the service's. Run in QEMU on December
  16, 2026: the toy read port 0x80, which it was given, and its reading of
  0x81 ended it.
- **Not yet**: the device's memory (its BARs) is not mapped into a service's
  space, and no interrupt is recorded and masked for one. Both were designed
  on December 16, 2026 and run there with the RTL8139 as a program, in a
  copy that is gone; they are to be rebuilt on `service.fd`. Until then
  every driver that has a device is the kernel's, or a driver file.

## What is not done

- **Below this section's work** (December 20, 2026): the Wi-Fi chips'
  drivers (none, above); RTL8125/8168, I219 and I225/I226 on a real card;
  CDC-NCM and the RTL8153's vendor mode; WPA3 (SAE), the group key
  handshake when the access point changes its key, 802.11r/w, roaming,
  power save; I2C and GPIO controllers' drivers (named by `buses`, driven by
  nothing but the touchpad's DesignWare path of `i2chid.fd`); quirk rows
  for real models (they come from machines seen); a device's firmware asked
  for by a driver file.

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
- Drivers other than the network cards through the interface: the E1000
  (which lives inside `net.fd`), the RTL8168, and the storage, USB and sound
  drivers, for which the interface has no calls yet.
- A way for a driver to say what its interrupt does beyond "taken" (MSI and
  MSI-X are given since December 20, 2026: `kv_intr_enable`).
- A device that appears after the start: the PCI bus is walked once. On
  USB, sticks are seen when they come, and `hid`, `uaudio` and `userial`
  look again when typed (December 20, 2026); nothing is told when one goes.
- **Below part 5** (December 20, 2026): UAC2, CDC-ACM, CP210x, CH340 and
  AMD's FCH SMBus have not run; EHCI has no hubs, no split transactions and
  no periodic schedule; UHCI and OHCI are not driven; SDHCI has no DMA, no
  UHS-I and no eMMC; Intel's xHCI port routing (`xhci.fd`) has not run on an
  Intel chipset.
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
