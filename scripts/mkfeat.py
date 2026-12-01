#!/usr/bin/env python3
# mkfeat.py — the disk of the regression's `apps` case: a FAT32 volume with
# no partition table (as kernel/vfs.fd wants it) holding a small file of each
# kind the newer commands read, every one made here:
#
#   SAMPLE.TXT, SAMPLE2.TXT   three lines, the second line different
#   SAMPLE.CSV, SAMPLE.JSN    a table and a JSON document
#   FEED.XML                  an RSS feed with three titles
#   SAMPLE.ELF                an ELF64 program header and one PT_LOAD
#   SAMPLE.TAR                a POSIX tar archive of one file
#   SAMPLE.ISO                an ISO-9660 primary volume descriptor
#   SAMPLE.BMP, SAMPLE.GIF, SAMPLE.FLC   the headers of a BMP, a GIF and a FLAC stream
#   EXIF.JPG                  a JPEG with an APP1 segment before its scan
#
# Usage: mkfeat.py <image>
import io
import os
import struct
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

TOTAL = 135000          # sectors: 66 MB; clusters of two sectors, so the root holds 32 entries


def files():
    out = []
    out.append((b'line 1 hello world\nline 2 fides os\nline 3 end\n', 'SAMPLE.TXT'))
    out.append((b'line 1 hello world\nline 2 DIFFERENT\nline 3 end\n', 'SAMPLE2.TXT'))
    out.append((b'Name,Score,City\nAlice,95,Paris\nBob,88,Lyon\n', 'SAMPLE.CSV'))
    out.append((b'{"os":"Fides","ver":1,"ok":true,"tags":["bare","fid"]}', 'SAMPLE.JSN'))
    out.append((b'<rss><channel><title>Fides News</title>'
                b'<item><title>Release 1.0</title></item>'
                b'<item><title>TLS Works</title></item></channel></rss>', 'FEED.XML'))

    # ELF64: a 64-bit little-endian executable for x86-64, one program header
    elf = bytearray(128)
    elf[0:4] = b'\x7fELF'
    elf[4] = 2                                   # ELFCLASS64
    elf[5] = 1                                   # little endian
    elf[6] = 1                                   # the current version
    struct.pack_into('<HHIQQQIHHHHHH', elf, 16,
                     2, 0x3E, 1,                 # a program header table, one entry
                     0x400000, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into('<IIQQQQQQ', elf, 64,
                     1, 5, 0, 0x400000, 0x400000, 128, 4096, 4096)   # PT_LOAD, r+x
    out.append((bytes(elf), 'SAMPLE.ELF'))

    # A POSIX tar archive, as Python's tarfile writes it
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as tf:
        payload = b'extracted from tar archive\n'
        info = tarfile.TarInfo('FROMTAR.TXT')
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))
    out.append((buf.getvalue(), 'SAMPLE.TAR'))

    # ISO-9660: the primary volume descriptor, the sixteenth sector in
    iso = bytearray(34816)
    iso[32768] = 1
    iso[32769:32774] = b'CD001'
    iso[32774] = 1
    iso[32768 + 40:32768 + 72] = b'FIDES_TEST_ISO'.ljust(32, b' ')
    struct.pack_into('<I', iso, 32768 + 80, 17)  # the volume's blocks
    out.append((bytes(iso), 'SAMPLE.ISO'))

    # A BMP of 4 by 4 pixels in 24 bits
    bmp = bytearray(54 + 48)
    bmp[0:2] = b'BM'
    struct.pack_into('<IHHI', bmp, 2, len(bmp), 0, 0, 54)
    struct.pack_into('<IIIHH', bmp, 14, 40, 4, 4, 1, 24)
    out.append((bytes(bmp), 'SAMPLE.BMP'))

    # A GIF89a of 16 by 12, with no image in it
    out.append((b'GIF89a' + struct.pack('<HHBBB', 16, 12, 0, 0, 0) + b'\x3b', 'SAMPLE.GIF'))

    # A FLAC stream: its header and a STREAMINFO block (44100 Hz, 2 channels, 16 bits)
    flac = bytearray(b'fLaC' + bytes([0x80, 0, 0, 34]) + bytearray(34))
    val = (44100 << 12) | (1 << 9) | (15 << 4)
    flac[18:22] = struct.pack('>I', val)
    out.append((bytes(flac), 'SAMPLE.FLC'))

    # A JPEG: SOI, an APP1 segment, a scan with nothing in it, EOI
    exif = b'Exif\x00\x00FAKE_GPS_COORDS_12345'
    out.append((b'\xff\xd8\xff\xe1' + struct.pack('>H', len(exif) + 2) + exif +
                b'\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9', 'EXIF.JPG'))
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    image = sys.argv[1]
    volume = Fat32Volume(TOTAL, sectors_per_cluster=2)
    made = files()
    for content, name in made:
        volume.add_file(volume.root, name, content)
    with open(image, 'wb') as f:
        f.write(volume.finish())
    print('%s: %d MB, FAT32, %d clusters; %s' % (
        image, TOTAL * 512 // (1 << 20), volume.clusters,
        ', '.join('%s (%d bytes)' % (n, len(c)) for c, n in made)))


if __name__ == '__main__':
    main()
