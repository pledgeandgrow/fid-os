#!/usr/bin/env python3
# saidless.py <in.ELF> <out.ELF> <call> — a program of Fid whose file says
# less of it than it does: the bit of `call` is taken out of what the file
# says (the eight bytes that the program header of the type 0x60000001 names;
# scripts/mkfidprog.py). The kernel keeps what the file says where its
# reading of the code agrees, so the program's `call` is refused when it
# makes it, and the kernel says so. (For the suite's case svcelf: LIAR.ELF is
# TOYELF.ELF without its wait, the call 32.)
import struct
import sys


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    src, dst, call = sys.argv[1], sys.argv[2], int(sys.argv[3])
    with open(src, 'rb') as f:
        img = bytearray(f.read())
    if img[:4] != b'\x7fELF' or len(img) < 64:
        sys.exit('not an ELF file')
    phoff = struct.unpack_from('<Q', img, 32)[0]
    phentsize, phnum = struct.unpack_from('<HH', img, 54)
    if phentsize != 56 or phoff + phnum * 56 > len(img):
        sys.exit('its program headers are not where this reads them')
    found = False
    for k in range(phnum):
        ph = phoff + k * phentsize
        if struct.unpack_from('<I', img, ph)[0] == 0x60000001:
            off = struct.unpack_from('<I', img, ph + 8)[0]
            if off + 8 > len(img):
                sys.exit('what the file says lies outside the file')
            said = struct.unpack_from('<Q', img, off)[0]
            said &= ~(1 << call) & 0xFFFFFFFFFFFFFFFF
            struct.pack_into('<Q', img, off, said)
            found = True
    if not found:
        sys.exit('the file says nothing of its program')
    with open(dst, 'wb') as f:
        f.write(img)


main()
