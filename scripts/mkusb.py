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
# the loader is not signed. For a PC that keeps Secure Boot on:
#
#   env EFISIGN="<key.pem> <cert.pem>"
#
# The loader and ENROLL.EFI are then signed with that key (a key made by
# scripts/sign-efi.py; the key is secret and stays out of the tree), and the
# stick carries, next to the loader, the certificate FIDES.CER, the key of
# the platform ready to go in (FIDES.PK: the loader's menu puts it in once),
# and ENROLL.EFI (the same, as a program the firmware's own menu can start:
# boot/efi/enroll.c).
#
# Usage: mkusb.py <image> <BOOTX64.EFI> <kernel.bin> [<source>=<NAME.EXT> ...]
# scripts/mkusb.sh builds the pieces first.
import os, struct, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

SECTOR = 512
START = 2048               # the partition begins at 1 MiB, where firmware looks
PART_SECTORS = 131072       # 64 MiB: well past what a FAT32 needs to be one


def signed(key, cert, path):
    """The program as scripts/sign-efi.py signs it"""
    here = os.path.dirname(os.path.abspath(__file__))
    out = tempfile.mktemp(suffix='.EFI')
    subprocess.run([sys.executable, '-I', '-B', os.path.join(here, 'sign-efi.py'),
                    'sign', key, cert, path, out], check=True)
    data = open(out, 'rb').read()
    os.remove(out)
    return data


def certificate_der(cert):
    return subprocess.run(['openssl', 'x509', '-in', cert, '-outform', 'DER'],
                          check=True, capture_output=True).stdout


def platform_key(key, cert):
    """The key of the platform as scripts/sign-efi.py makes it ready to go in"""
    here = os.path.dirname(os.path.abspath(__file__))
    out = tempfile.mktemp(suffix='.PK')
    subprocess.run([sys.executable, '-I', '-B', os.path.join(here, 'sign-efi.py'),
                    'platform-key', key, cert, out], check=True)
    data = open(out, 'rb').read()
    os.remove(out)
    return data


def kernel_signed(key, cert, kernel):
    """The kernel with its signature after it, as scripts/sign-efi.py makes
    it: a signed loader starts no other"""
    here = os.path.dirname(os.path.abspath(__file__))
    out = tempfile.mktemp(suffix='.bin')
    subprocess.run([sys.executable, '-I', '-B', os.path.join(here, 'sign-efi.py'),
                    'sign-kernel', key, cert, kernel, out], check=True)
    data = open(out, 'rb').read()
    os.remove(out)
    return data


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
    sign = os.environ.get('EFISIGN', '').split()
    loader_bytes = open(loader, 'rb').read()
    if sign:
        key, cert = sign
        loader_bytes = signed(key, cert, loader)
        # The program that tells the firmware of the key, signed too, the
        # certificate, and the key of the platform ready to go in from the
        # loader's menu
        volume.add_file(boot, 'BOOTX64.EFI', loader_bytes)
        volume.add_file(boot, 'ENROLL.EFI', signed(
            key, cert, os.path.join(os.path.dirname(os.path.abspath(loader)), 'ENROLL.EFI')))
        volume.add_file(boot, 'FIDES.CER', certificate_der(cert))
        volume.add_file(boot, 'FIDES.PK', platform_key(key, cert))
        # The kernel signed with the same key: the signed loader starts no other
        volume.add_file(volume.root, 'kernel.bin', kernel_signed(key, cert, kernel))
    else:
        volume.add_file(boot, 'BOOTX64.EFI', loader_bytes)
        volume.add_file(volume.root, 'kernel.bin', open(kernel, 'rb').read())
    readme = (
        b"Fides OS on a USB stick\r\n"
        b"\r\n"
        b"This boots as it is on a PC with UEFI firmware: start from the stick,\r\n"
        b"with Secure Boot off (the loader is not signed). Nothing is installed\r\n"
        b"and nothing is written: the system lives in memory and leaves no trace.\r\n"
        b"\r\n"
        b"EFI\\BOOT\\BOOTX64.EFI is the loader, kernel.bin the kernel.\r\n")
    if sign:
        readme += (
            b"\r\n"
            b"The loader is signed, with a key of Fides OS, for a PC that keeps Secure\r\n"
            b"Boot on. The firmware has to be told of that key once. Start the stick:\r\n"
            b"where the firmware's lists of keys are open (no key of the platform is\r\n"
            b"set: in the setup of the PC that is its clearing the keys of Secure\r\n"
            b"Boot, its custom mode, or Setup Mode), the loader's menu offers E, to put\r\n"
            b"the key of Fides OS into the firmware. Press E there: from then on that\r\n"
            b"PC starts this stick, and only what Fides OS signed, until the keys of\r\n"
            b"the other systems are put back in its setup. Where the firmware has\r\n"
            b"another's keys and no way to clear them, switch Secure Boot off there.\r\n")
    readme += b"Made by scripts/mkusb.sh.\r\n"
    volume.add_file(volume.root, 'README.TXT', readme)
    if os.environ.get('FIRSTBOOT') == '1':
        # A stick for a machine that is new: at its start the menu of
        # STARTUP.TXT writes the machine's report to the stick itself
        # (boot/startup-firstboot.txt)
        first = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'boot', 'startup-firstboot.txt')
        volume.add_file(volume.root, 'STARTUP.TXT', open(first, 'rb').read())
    for arg in sys.argv[4:]:
        source, _, name = arg.partition('=')
        volume.add_file(volume.root, name, open(source, 'rb').read())
    partition = volume.finish()

    out = bytearray(START * SECTOR)
    out[0:SECTOR] = master_boot_record(len(partition) // SECTOR)
    out += partition
    with open(image, 'wb') as f:
        f.write(out)
    print('%s: %d MB, EFI system partition; BOOTX64.EFI %d bytes%s, kernel.bin %d bytes' % (
        image, len(out) // (1 << 20), len(loader_bytes), ' (signed)' if sign else '',
        os.path.getsize(kernel)))


if __name__ == '__main__':
    main()
