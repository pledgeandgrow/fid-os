#!/usr/bin/env python3
# mkstick-test.py — a UEFI stick for trying a loader by hand: the firmware
# finds nothing to start and drops into its shell (where the keyboard
# works), and the loader is then run as a command, with its output and its
# return status shown by the shell.
# Usage: mkstick-test.py <image> <loader.efi> <kernel.bin>
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # scripts/
from fat32 import Fat32Volume
from mkusb import master_boot_record, START, PART_SECTORS

def main():
    image, loader, kernel = sys.argv[1:4]
    volume = Fat32Volume(PART_SECTORS, sectors_per_cluster=1, reserved=32, fats=2,
                         hidden_sectors=START, label='FIDES OS')
    volume.add_file(volume.root, 'LOADER.EFI', open(loader, 'rb').read())
    volume.add_file(volume.root, 'kernel.bin', open(kernel, 'rb').read())
    partition = volume.finish()
    out = bytearray(START * 512)
    out[0:512] = master_boot_record(len(partition) // 512)
    out += partition
    with open(image, 'wb') as f:
        f.write(out)
    print('%s: written' % image)

if __name__ == '__main__':
    main()
