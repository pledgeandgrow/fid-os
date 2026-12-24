# Two ELF files that say they are linked over the kernel's own memory, made
# from HIGH.ELF (user/elfhigh.asm) by moving its addresses: one over the
# kernel's image, one over the buddy allocator (where HIGH.ELF was linked
# until December 23, 2026). The bytes are HIGH.ELF's and none of them may
# run: the loader must refuse each file for what its headers say
# (kernel/user.fd, pr_load_elf; the case `elfover` of the suite).
#
# Usage: elfover.py <elfhigh.bin> <out: over the image> <out: over the buddy allocator>
import struct
import sys

src, out_image, out_buddy = sys.argv[1:4]
with open(src, 'rb') as f:
    body = f.read()
if body[:4] != b'\x7fELF':
    sys.exit('%s is not an ELF file' % src)


def moved(base):
    """HIGH.ELF with its code at `base` (its data follows as it does there)"""
    b = bytearray(body)
    old = struct.unpack_from('<Q', b, 64 + 16)[0]      # the code segment's address
    struct.pack_into('<Q', b, 24, base)                # e_entry
    for at in (64, 64 + 56):                           # the two program headers
        for off in (16, 24):                           # p_vaddr, p_paddr
            was = struct.unpack_from('<Q', b, at + off)[0]
            struct.pack_into('<Q', b, at + off, was - old + base)
    return b


with open(out_image, 'wb') as f:
    f.write(moved(0x1000000))                          # LM_KERNEL_LOAD
with open(out_buddy, 'wb') as f:
    f.write(moved(0x400000))                           # LM_BUDDY_BASE
