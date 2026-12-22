#!/usr/bin/env python3
# install.py - the disk an `install` made, read as a PC's firmware and the
# kernel read it, for a case of scripts/qemu-regress.sh whose disk was
# given back by QEMU (WRITEBACK=1: `_keep`). The protective MBR, the GPT
# (both headers' CRC32s, the table's), the two partitions' type GUIDs and
# LBAs, and the boot sector of the FAT32 volume on each.
#
# Usage: install.py <image> <esp_lba> <esp_sectors>
# One line for each thing looked at, "ok ..." or "FAIL ..."; ends with 0
# when all is well, with 1 otherwise.
import struct
import sys
import zlib


def crc32(b):
    return zlib.crc32(b) & 0xFFFFFFFF


EFI_GUID = struct.pack('<II', 0xC12A7328, 0x11D2F81F) + \
    bytes([0xBA, 0x4B, 0x00, 0xA0, 0xC9, 0x3E, 0xC9, 0x3B])
BASIC_GUID = struct.pack('<II', 0xEBD0A0A2, 0x4433B9E5) + \
    bytes([0x87, 0xC0, 0x68, 0xB6, 0xB7, 0x26, 0x99, 0xC7])


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    image = sys.argv[1]
    esp_lba, esp_sectors = int(sys.argv[2]), int(sys.argv[3])
    disk = open(image, 'rb').read()
    sectors = len(disk) // 512
    bad = []

    def want(name, cond):
        print(('ok   ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)

    # The protective MBR
    want('protective MBR: signature 55 AA', disk[510:512] == b'\x55\xaa')
    want("protective MBR: one entry, of the GPT's own type 0xEE", disk[446 + 4] == 0xEE)

    # The primary GPT header, and its table
    hdr = bytearray(disk[512:1024])
    want('GPT: EFI PART', hdr[:8] == b'EFI PART')
    ent_lba, n_ent, ent_sz = struct.unpack_from('<QII', hdr, 72)
    want('GPT: 128 entries of 128 bytes', n_ent == 128 and ent_sz == 128)
    table = disk[ent_lba * 512:(ent_lba * 512) + n_ent * ent_sz]
    want("GPT: the table's CRC32 as the header says",
         crc32(table) == struct.unpack_from('<I', hdr, 88)[0])
    saved = struct.unpack_from('<I', hdr, 16)[0]
    struct.pack_into('<I', hdr, 16, 0)
    want("GPT: the header's own CRC32 as it says", crc32(hdr[:92]) == saved)
    want('GPT: first usable LBA 34', struct.unpack_from('<Q', hdr, 40)[0] == 34)
    want('GPT: last usable LBA %d (the disk less 34)' % (sectors - 34),
         struct.unpack_from('<Q', hdr, 48)[0] == sectors - 34)
    # The backup header, on the disk's last sector
    backup = disk[(sectors - 1) * 512:sectors * 512]
    want('GPT: the backup header EFI PART', backup[:8] == b'EFI PART')

    # The two partitions: the EFI system one first, the data one after
    e1 = table[0:128]
    e2 = table[128:256]
    want('slot 1: the EFI system partition type GUID', e1[0:16] == EFI_GUID)
    want('slot 1: LBA %d..%d' % (esp_lba, esp_lba + esp_sectors - 1),
         struct.unpack_from('<QQ', e1, 32) == (esp_lba, esp_lba + esp_sectors - 1))
    data_lba = esp_lba + esp_sectors
    want('slot 2: the basic data partition type GUID', e2[0:16] == BASIC_GUID)
    want('slot 2: LBA %d..%d (to the last usable)' % (data_lba, sectors - 34),
         struct.unpack_from('<QQ', e2, 32) == (data_lba, sectors - 34))
    want('slots 3 to 128: empty', table[256:] == bytes(len(table) - 256))

    # A FAT32 boot sector on each volume
    esp = disk[esp_lba * 512:(esp_lba + 1) * 512]
    want('the EFI system partition: a FAT32 boot sector',
         esp[510:512] == b'\x55\xaa' and esp[82:87] == b'FAT32')
    data = disk[data_lba * 512:(data_lba + 1) * 512]
    want('the data partition: a FAT32 boot sector',
         data[510:512] == b'\x55\xaa' and data[82:87] == b'FAT32')

    if bad:
        print('%d of the checks failed' % len(bad))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
