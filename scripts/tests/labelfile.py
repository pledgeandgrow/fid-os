# Two ELF files for the suite's case `labelfile`: one program, twice. Its
# code makes a call — brk(0) — and then ends, and holds two bytes CD 80
# that are no call: the distance of a jump that is never taken.
#
#   SAID.ELF    says of itself, in a program header of the type the kernel
#               reads (kernel/abilities.fd, ABIL_PT_SAID), that it calls
#               nothing but exit. The kernel keeps what the file says where
#               its reading of the code agrees: the call to brk is not on the
#               label and is refused when the program makes it, and the two
#               bytes that are no call leave the label whole.
#   UNSAID.ELF  says nothing. By the kernel's reading alone the label could
#               not be read (those two bytes), and the program is not held
#               to one: brk(0) is answered.
#
# Usage: labelfile.py <out: SAID.ELF> <out: UNSAID.ELF>
import struct
import sys

LOAD = 0x5000000            # where nothing is the kernel's (kernel/boot.fd)
SAID_AT = 0x100             # the label's eight bytes, in the file's first page
PT_SAID = 0x60000001
SAID = 1                    # exit only

code = bytes.fromhex(
    'B805000000'            # mov eax, 5: brk
    '4831FF'                # xor rdi, rdi
    'CD80'                  # int 0x80: brk(0)
    '31C0'                  # xor eax, eax
    'CD80'                  # int 0x80: exit(0)
    '0F80CD800000')         # jo +0x80CD: never run; its distance holds the bytes of a call


def ehdr(phnum):
    return struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF' + bytes([2, 1, 1, 0]) + bytes(8),
                       2, 0x3E, 1, LOAD, 64, 0, 0, 64, 56, phnum, 0, 0, 0)


def ph(kind, flags, off, fsz, msz):
    return struct.pack('<IIQQQQQQ', kind, flags, off, LOAD, LOAD, fsz, msz, 0x1000)


def image(said):
    head = ehdr(3 if said else 2) + ph(1, 5, 0x1000, len(code), len(code))
    if said:
        head += struct.pack('<IIQQQQQQ', PT_SAID, 0, SAID_AT, 0, 0, 8, 0, 8)
    out = bytearray(0x1000) + code
    out[:len(head)] = head
    if said:
        out[SAID_AT:SAID_AT + 8] = struct.pack('<Q', SAID)
    return out


if len(sys.argv) != 3:
    sys.exit(__doc__)
with open(sys.argv[1], 'wb') as f:
    f.write(image(True))
with open(sys.argv[2], 'wb') as f:
    f.write(image(False))
