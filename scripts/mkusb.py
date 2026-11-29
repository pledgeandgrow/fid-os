#!/usr/bin/env python3
# mkusb.py — a USB stick image of Fides OS that boots through UEFI.
#
# The image is a disk: a master boot record with one partition of the EFI
# system type, holding a FAT32 file system. On it:
#
#   EFI/BOOT/BOOTX64.EFI   the boot loader (boot/efi/loader.c): the path
#                          every UEFI firmware looks for on removable media
#   kernel.bin             the kernel, as `fid emit --boot` makes it
#   README.TXT             what the stick is
#
# Written to a stick as it is (balenaEtcher, Rufus in DD mode, dd), it
# boots on any UEFI PC that is set to start from USB, with Secure Boot off:
# the loader is not signed.
#
# Usage: mkusb.py <image> <BOOTX64.EFI> <kernel.bin> [<source>=<NAME.EXT> ...]
# scripts/mkusb.sh builds the pieces first.
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

SECTOR = 512
START = 2048               # the partition begins at 1 MiB, where firmware looks
PART_SECTORS = 131072       # 64 MiB: well past what a FAT32 needs to be one


def master_boot_record(sectors):
    """A disk label with one partition, of the EFI system type (0xEF)."""
    mbr = bytearray(SECTOR)
    mbr[440:444] = struct.pack('<I', 0x20261128)      # a disk signature
    mbr[446] = 0x80                                     # may be started from
    mbr[447:450] = b'\xFE\xFF\xFF'                     # where it begins, the old way
    mbr[450] = 0xEF                                    # EFI system partition
    mbr[451:454] = b'\xFE\xFF\xFF'                     # where it ends
    mbr[454:458] = struct.pack('<I', START)            # first sector
    mbr[458:462] = struct.pack('<I', sectors)          # how many
    mbr[510:512] = b'\x55\xAA'
    return mbr


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    image, loader, kernel = sys.argv[1:4]
    volume = Fat32Volume(PART_SECTORS, sectors_per_cluster=1, reserved=32, fats=2,
                         hidden_sectors=START, label='FIDES OS')
    boot = volume.mkdir(volume.mkdir(volume.root, 'EFI'), 'BOOT')
    volume.add_file(boot, 'BOOTX64.EFI', open(loader, 'rb').read())
    volume.add_file(volume.root, 'kernel.bin', open(kernel, 'rb').read())
    volume.add_file(volume.root, 'README.TXT', (
        b"Fides OS on a USB stick\r\n"
        b"\r\n"
        b"This boots as it is on a PC with UEFI firmware: start from the stick,\r\n"
        b"with Secure Boot off (the loader is not signed). Nothing is installed\r\n"
        b"and nothing is written: the system lives in memory and leaves no trace.\r\n"
        b"\r\n"
        b"EFI\\BOOT\\BOOTX64.EFI is the loader, kernel.bin the kernel.\r\n"
        b"Made by scripts/mkusb.sh.\r\n"))
    for arg in sys.argv[4:]:
        source, _, name = arg.partition('=')
        volume.add_file(volume.root, name, open(source, 'rb').read())
    partition = volume.finish()

    out = bytearray(START * SECTOR)
    out[0:SECTOR] = master_boot_record(len(partition) // SECTOR)
    out += partition
    with open(image, 'wb') as f:
        f.write(out)
    print('%s: %d MB, EFI system partition; BOOTX64.EFI %d bytes, kernel.bin %d bytes' % (
        image, len(out) // (1 << 20), os.path.getsize(loader), os.path.getsize(kernel)))


if __name__ == '__main__':
    main()
