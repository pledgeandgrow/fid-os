#!/usr/bin/env python3
# mkfidprog.py — a program written in Fid, as a file for ring 3: an ELF64
# executable the kernel's loader takes (`elf FILE`, `spawn FILE`;
# kernel/user.fd, pr_load_elf).
#
#   python scripts/mkfidprog.py build <out.ELF> --main <main.fd> \
#          [--with <module.fd> ...] [--load <address>] [--heap <bytes>]
#       --main   the program's entry (module main: `pub fn main() -> i64`)
#       --with   every other module of the program, each a file whose first
#                module line names it
#       --load   where its code is linked (0x10000000 by default: above all
#                the kernel's own memory, below the heap's ceiling and the
#                pages mmap hands out)
#       --at     where it runs, when that is not where it is linked (the
#                compiler links below 4 GB): its code names every place by the
#                distance from the instruction, but the heap's, which is
#                written in (kernel/cell.fd)
#       --heap   the room its records and p_malloc have (2 MB by default:
#                the loader maps every page of it as the program starts)
#
#   python scripts/mkfidprog.py info <file.ELF>
#       What the file says of itself, and whether it is as this script
#       made it.
#
# What is done to the compiler's bare image, and why:
#
#   The entry. The compiler's bare image starts with a jump to its own
#   start-up code (page tables, the GDT, the IDT, a stack), which ends by
#   calling main. None of that may run in ring 3: the entry is found from
#   that last call, as scripts/mkdrv.py finds a driver's.
#
#   Code and data. The image is [code][int3 to the next 4 KB][data]. The
#   kernel's loader refuses a segment that is both writable and executable
#   (pr_load_elf), so the image is two segments: the code, read and
#   executable; the data, read and writable. The first 4 KB of the image
#   (the Multiboot headers, the real-mode entries, the GDT) are not loaded.
#
#   The heap. The compiler's run time takes the memory of its records (a
#   function value made from an address, among them) and of p_malloc from
#   a place of its own, at 0x300000, by a cursor that each image keeps to
#   itself (the first word there; p_free gives nothing back). That is the
#   kernel's own memory in ring 3: the place is moved to after the image,
#   into room the data segment says it has and the file does not (a
#   segment's bytes beyond the file's are zero). The room is small: the
#   loader maps all of it as the program starts, a page of the pool a page.
#   What is large a program takes by brk (engine/fides/mem.fd).
#
#   Where it is linked. In a process's tables the kernel is where it is, so
#   the loader refuses a segment over the kernel's own memory (kernel/
#   user.fd, pr_load_elf, asking kernel/boot.fd's table of it since
#   December 23, 2026). The table's last range ends at 0x8000000 (the
#   tensors' arena): above it nothing is the kernel's until 2 GB. The
#   default is above all of it; `info` says of a file linked under it.
#
#   What the run time says, and how it ends. The run time of a bare image
#   writes its one character to the serial port (in and out, which ring 3
#   may not) and ends the image for the emulator (out 0xF4). So a fault of
#   the run time's own checking — an overflow, an index — said nothing in
#   ring 3: its "panic: ..." went to a port, and the kernel ended the
#   program with a general-protection fault and no word of why. The
#   character goes through the system call `write`, and the end through
#   `exit` with what main returned (1 after a panic). The run time is not
#   rebuilt for it: the two short codes are found in the image by their
#   bytes and replaced in place, each by one as long.
#
#   What the file says of itself. The kernel reads a program's label — the
#   calls it may make — from its code: every pair of bytes CD 80 (int 0x80)
#   with the move that sets rax before it (kernel/abilities.fd). In a
#   program of some size two such bytes that are no call are to be expected
#   (the start of a jump's distance, of a number), and one of them leaves
#   the program without a label: not held to one. So the file says what its
#   program calls: a third program header, of type 0x60000001, naming eight
#   bytes in the file, a bit for each call. They are read here from the
#   code the compiler made (calls_made). The kernel keeps what the file
#   says where its own reading of the code agrees, and holds the program to
#   it at run time, on the number every call really gives.
#
# What a program in ring 3 has: the system calls of int 0x80 (user/lib.inc
# says them), a stack of 16 pages below 2 GB, a heap by brk, pages by mmap,
# and files of the volume by the kernel's leave. It prints by write, and
# here its run time is made to as well.

import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PAGE = 0x1000
LOAD_DEFAULT = 0x10000000
HEAP_DEFAULT = 2 * 1024 * 1024
# Where the kernel's own memory ends: the last range of its table
# (kernel/boot.fd: the tensors' arena, to 0x8000000)
KERNEL_TOP = 0x8000000
# What the file says of itself (kernel/abilities.fd, ABIL_PT_SAID): a
# program header of this type — one of the operating system's own — and the
# eight bytes it names, at SAID_AT: a bit for each call, 0 to MOST_CALL.
# They lie in the first page of the file, among its headers, where the
# kernel reads them
PT_SAID = 0x60000001
SAID_AT = 0x100
MOST_CALL = 60

# The compiler's heap base, as its allocator has it: movabs rax, 0x300000
HEAP_OLD = bytes.fromhex('48B80000300000000000')
# The start-up code's last bytes: mov edx,0xF4; out 0xF4,al; hlt; jmp -3.
# Before them comes `call main`, and before that xor rax,rax when main
# returns nothing
CRT_END = bytes.fromhex('BAF4000000EEF4EBFD')
XOR_RAX = bytes.fromhex('4831C0')

# The run time's one character to the serial port: mov edx,0x3FD; in al,dx;
# test al,0x20; je; mov edx,0x3F8; mov eax,ecx; out dx,al; ret (27 bytes)
SERIAL_PUTCHAR = bytes.fromhex('48C7C2FD030000' 'EC' 'A820' '0F84F7FFFFFF' '48C7C2F8030000' '89C8' 'EE' 'C3')
# What takes its place (as long): push rdi; push rsi; push rcx; mov eax,1;
# mov edi,1; mov rsi,rsp; mov edx,1; int 0x80; pop rcx; pop rsi; pop rdi; ret
# — write(1, the character on the stack, 1). rdi and rsi are the caller's to
# keep (the system call gives every register back but rax).
# The kernel reads the number of every call from the code before it
# (kernel/abilities.fd): the move that sets rax, then nothing up to the call
# but what leaves rax alone (moves, loads, lea, arithmetic and compares on
# other registers, stores — a push or a pop is not known to it). So the
# pushes and pops stand before the move or after the call; a call whose
# number cannot be read leaves the program without a label.
WRITE_PUTCHAR = bytes.fromhex('57' '56' '51' 'B801000000' 'BF01000000' '4889E6' 'BA01000000' 'CD80' '59' '5E' '5F' 'C3')
# The image's end for the emulator, wherever the run time comes to it (after
# main; after a panic, with rax 1): mov edx,0xF4; out 0xF4,al (6 bytes)
DEBUG_EXIT = bytes.fromhex('BAF4000000EE')
# What takes its place (as long): mov edi,eax; xor eax,eax; int 0x80
# — exit(what rax held), and the call's number readable (0: exit)
SYS_EXIT = bytes.fromhex('89C7' '31C0' 'CD80')


def text(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def die(saying):
    print('mkfidprog: ' + saying)
    sys.exit(1)


def once(img, pattern, saying):
    ats = [m.start() for m in re.finditer(re.escape(pattern), img)]
    if len(ats) != 1:
        die('%s is found %d times in the image, not once (the compiler changed: see mkfidprog.py)'
            % (saying, len(ats)))
    return ats[0]


def analyse(img):
    """Where the entry and the data of the image begin (offsets in it)."""
    if len(img) < 0x1100 or img[0x1000] != 0xE9:
        die('the image does not begin as the compiler\'s bare images do (a jump at 0x1000)')
    crt0 = 0x1000 + 5 + struct.unpack_from('<i', img, 0x1001)[0]
    at = img.find(CRT_END)
    if at < 0 or at < crt0 or img.find(CRT_END, at + 1) >= 0:
        die('the start-up code\'s end is not found once in the image (the compiler changed: see mkfidprog.py)')
    call = at - 5
    if img[call] != 0xE8:
        # A main that returns nothing: xor rax,rax stands between
        call = at - 8
        if img[call + 5:at] != XOR_RAX or img[call] != 0xE8:
            die('no call right before the start-up code\'s end (the compiler changed: see mkfidprog.py)')
    entry = call + 5 + struct.unpack_from('<i', img, call + 1)[0]
    # (The entry is among the image's functions, which begin at 0x1010:
    # the start-up code, after them, is never run)
    if not 0x1010 <= entry < len(img):
        die('the entry the start-up code calls is outside the image (0x%x)' % entry)

    # The second start-up code (page tables, the GDT, the IDT, the PIC) is
    # after the first; it ends with sti and a jump back to the first, and
    # int3 fills to the 4 KB where the data begins
    j = at + len(CRT_END)
    end = -1
    while True:
        j = img.find(b'\xFB\xE9', j)
        if j < 0 or j > crt0 + 0x2000:
            die('the second start-up code\'s end (sti; jmp to the first) is not found (the compiler changed: see mkfidprog.py)')
        if j + 6 + struct.unpack_from('<i', img, j + 2)[0] == crt0:
            end = j + 6
            break
        j = j + 2
    data = end
    while data < len(img) and img[data] == 0xCC:
        data = data + 1
    if data % PAGE != 0 or data <= end or data >= len(img):
        die('the data does not begin at a 4 KB after the code, as the compiler\'s bare images have it (0x%x)' % data)
    heaps = [m.start() for m in re.finditer(re.escape(HEAP_OLD), img)]
    if len(heaps) != 1:
        die('the heap base of the compiler\'s run time is found %d times, not once (the compiler changed: see mkfidprog.py)'
            % len(heaps))
    return entry, data, heaps[0]


def build(out, load, heap, main, with_files, at=None):
    if load <= 0 or load % PAGE != 0:
        die('--load is an address the size of a page makes (0x%x)' % load)
    work = tempfile.mkdtemp(prefix='mkfidprog-')
    try:
        modules = []
        for path in [main] + with_files:
            src = text(path)
            m = re.search(r'^module\s+(\w+)\s*;', src, re.M)
            if not m:
                die('%s does not say which module it is (module X;)' % path)
            mod = m.group(1)
            if mod in modules:
                die('two files are the module %s' % mod)
            modules.append(mod)
            with open(os.path.join(work, mod + '.fd'), 'w', encoding='utf-8', newline='\n') as f:
                f.write(src)
        if 'main' not in modules:
            die('no file is the module main (the entry: --main)')
        fid = os.environ.get('FID') or os.path.join(ROOT, '..', 'p-lang', 'release', 'fid.exe')
        if not os.path.exists(fid):
            fid = os.environ.get('FID') or 'fid'
        image = os.path.join(work, 'program.bin')
        r = subprocess.run([fid, 'emit', 'main.fd', '--boot', '--load', hex(load), '-o', 'program.bin'],
                           cwd=work, capture_output=True, text=True, errors='replace')
        if r.returncode != 0:
            said = [ln for ln in (r.stdout + r.stderr).splitlines() if 'rror' in ln]
            die('the program does not build:\n  ' + '\n  '.join(said[:15]))
        with open(image, 'rb') as f:
            img = bytearray(f.read())
        entry, data, heap_at = analyse(img)
        load = load if at is None else at
        ends = patch_runtime(img)

        # The heap: after the image, in the data segment's room beyond the file
        heap_off = (len(img) + PAGE - 1) & -PAGE
        img[heap_at + 2:heap_at + 10] = struct.pack('<Q', load + heap_off)

        code = (load + 0x1000, data - 0x1000)
        dat = (load + data, len(img) - data, heap_off - data + heap)
        # What the file says of itself: the calls its code makes
        said = calls_made(img)
        ehdr = struct.pack('<16sHHIQQQIHHHHHH',
                           b'\x7fELF' + bytes([2, 1, 1, 0]) + bytes(8), 2, 0x3E, 1,
                           load + entry, 64, 0, 0, 64, 56, 3, 0, 0, 0)
        ph1 = struct.pack('<IIQQQQQQ', 1, 5, 0x1000, code[0], code[0], code[1], code[1], PAGE)
        ph2 = struct.pack('<IIQQQQQQ', 1, 6, data, dat[0], dat[0], dat[1], dat[2], PAGE)
        ph3 = struct.pack('<IIQQQQQQ', PT_SAID, 0, SAID_AT, 0, 0, 8, 0, 8)
        head = ehdr + ph1 + ph2 + ph3
        if len(head) != 64 + 3 * 56 or len(head) > SAID_AT:
            die('the headers are %d bytes, not %d, or reach past 0x%x where the label lies'
                % (len(head), 64 + 3 * 56, SAID_AT))
        with open(out, 'wb') as f:
            f.write(head)
            f.write(bytes(SAID_AT - len(head)))
            f.write(struct.pack('<Q', said))
            f.write(bytes(0x1000 - SAID_AT - 8))
            f.write(img[0x1000:])
        print('%s: a program of Fid for ring 3, linked at 0x%x: code %d bytes (entry at 0x%x), '
              'data %d bytes at 0x%x, its heap %d bytes at 0x%x; %d bytes in the file; '
              'the run time writes through the system call, and ends %d way(s) by exit; '
              'the file says of it that it calls: %s'
              % (out, load, code[1], load + entry, dat[1], dat[0], heap, load + heap_off, len(img), ends,
                 calls_in_words(said)))
    finally:
        subprocess.run([sys.executable, '-I', '-c',
                        'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)', work])


def calls_in_words(said):
    """The calls of a label, their numbers in a line"""
    return ' '.join(str(nr) for nr in range(MOST_CALL + 1) if (said >> nr) & 1) or 'none'


def calls_made(img):
    """The calls the image's code makes, a bit for each number: the two bytes
    int 0x80 with what sets rax right before it — mov rax, N (48 C7 C0), mov
    eax, N (B8), xor eax,eax (31 C0, 33 C0) — and the run time's one
    character, which is write. Another pair CD 80 in the code is no call.
    The kernel reads the code its own way (kernel/abilities.fd); where it
    reads a number this does not say, the program has the less of the two."""
    m = 0
    n = len(img)
    i = 0
    while i + 1 < n:
        if img[i] == 0xCD and img[i + 1] == 0x80:
            nr = -1
            if i >= 7 and img[i - 7:i - 4] == bytes.fromhex('48C7C0'):
                nr = struct.unpack_from('<I', img, i - 4)[0]
            elif i >= 6 and img[i - 6] == 0xB8 and (i < 7 or img[i - 7] != 0x48):
                nr = struct.unpack_from('<I', img, i - 5)[0]
            elif i >= 2 and img[i - 2:i] in (bytes.fromhex('31C0'), bytes.fromhex('33C0')):
                nr = 0
            if 0 <= nr <= MOST_CALL:
                m |= 1 << nr
        i += 1
    if img.find(WRITE_PUTCHAR) >= 0:
        m |= 1 << 1
    return m


# The kernel's own reading of a call's number (kernel/abilities.fd:
# ab_neutral, ab_number), here to compare a file with what it says of itself

def kernel_modrm_len(b, a):
    m = b[a]
    mod, rm = m >> 6, m & 7
    if mod == 3:
        return 1
    n = 1
    if rm == 4:
        n = 2
        if mod == 0 and (b[a + 1] & 7) == 5:
            n += 4
    if mod == 0 and rm == 5:
        n += 4
    if mod == 1:
        n += 1
    if mod == 2:
        n += 4
    return n


def kernel_neutral(b, s, e):
    """Whether the bytes from s to e are only instructions that leave rax
    alone, read one after the other as the kernel reads them"""
    at, steps = s, 0
    while at < e and steps < 24:
        steps += 1
        rex = 0
        if 0x40 <= b[at] <= 0x4F:
            rex = b[at]
            at += 1
        if at >= e:
            return False
        op = b[at]
        rexr, rexb, rexw = (rex >> 2) & 1, rex & 1, (rex >> 3) & 1
        if 0xB8 <= op <= 0xBF:
            if op - 0xB8 + 8 * rexb == 0:
                return False
            at += 9 if rexw else 5
            continue
        m = b[at + 1]
        mod = m >> 6
        reg = ((m >> 3) & 7) + 8 * rexr
        rm = (m & 7) + 8 * rexb
        dest, imm, known = -1, 0, False
        if op in (0x8B, 0x8D, 0x33, 0x2B, 0x03, 0x23, 0x0B):
            dest, known = reg, True
        if op in (0x89, 0x31, 0x29, 0x01, 0x21, 0x09):
            if mod == 3:
                dest = rm
            known = True
        if op in (0x39, 0x3B, 0x85, 0x84, 0x38, 0x3A):
            known = True
        if op in (0xC7, 0xC6):
            if ((m >> 3) & 7) != 0:
                return False
            if mod == 3:
                dest = rm
            imm = 4 if op == 0xC7 else 1
            known = True
        if op == 0x83:
            if mod == 3 and ((m >> 3) & 7) != 7:
                dest = rm
            imm = 1
            known = True
        if not known or dest == 0:
            return False
        at += 1 + kernel_modrm_len(b, at + 1) + imm
    return at == e


def kernel_number(b, start, i):
    """The number the kernel reads for the call at i, or -1"""
    j = i - 2
    lowest = max(i - 64, start)
    while j >= lowest:
        b0, b1 = b[j], b[j + 1]
        k, val = -1, 0
        if b0 == 0xB8 and not (j - 1 >= start and b[j - 1] == 0x48):
            k, val = j + 5, struct.unpack_from('<I', b, j + 1)[0]
        elif b0 == 0x48 and b1 == 0xB8:
            k, val = j + 10, struct.unpack_from('<I', b, j + 2)[0]
            if struct.unpack_from('<I', b, j + 6)[0] != 0:
                val = 61
        elif b0 == 0x48 and b1 == 0xC7 and b[j + 2] == 0xC0:
            k, val = j + 7, struct.unpack_from('<I', b, j + 3)[0]
            if val >= 0x80000000:
                val = 61
        elif b0 in (0x31, 0x33) and b1 == 0xC0:
            k, val = j + 2, 0
        if 0 < k <= i and kernel_neutral(b, k, i):
            return val
        j -= 1
    return -1


def patch_runtime(img):
    """The run time's character to the serial port goes through write, and
    every end of the image through exit (the header says why). Returns how
    many ends were found."""
    at = [m.start() for m in re.finditer(re.escape(SERIAL_PUTCHAR), img)]
    if len(at) != 1:
        die('the run time\'s character to the serial port is found %d times, not once '
            '(the compiler changed: see mkfidprog.py)' % len(at))
    if len(WRITE_PUTCHAR) != len(SERIAL_PUTCHAR) or len(SYS_EXIT) != len(DEBUG_EXIT):
        die('a code that takes another\'s place is not as long as it (mkfidprog.py)')
    img[at[0]:at[0] + len(SERIAL_PUTCHAR)] = WRITE_PUTCHAR
    ends = 0
    for m in re.finditer(re.escape(DEBUG_EXIT), img):
        img[m.start():m.start() + len(DEBUG_EXIT)] = SYS_EXIT
        ends += 1
    if ends == 0:
        die('the run time\'s end for the emulator is not found (the compiler changed: see mkfidprog.py)')
    return ends


def info(path):
    if not os.path.exists(path):
        die('no such file: ' + path)
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < 64 or data[:4] != b'\x7fELF' or data[4] != 2:
        die('not an ELF64 file')
    (etype, machine, version, entry, phoff, shoff, flags, ehsize, phentsize, phnum,
     shentsize, shnum, shstrndx) = struct.unpack_from('<HHIQQQIHHHHHH', data, 16)
    print('%s: %d bytes; an executable of the x86-64, entry at 0x%x, %d segment(s)'
          % (path, len(data), entry, phnum))
    faults = []
    if machine != 0x3E or etype != 2:
        faults.append('not an x86-64 executable')
    if HEAP_OLD in data:
        faults.append('the heap base of its run time was not moved (0x300000): it would write into the kernel\'s memory')
    if SERIAL_PUTCHAR in data[0x1000:]:
        faults.append('its run time still writes to the serial port: in ring 3 a fault of its own checking says nothing '
                      '(the file was not made by this script, or was made before December 23, 2026)')
    if DEBUG_EXIT in data[0x1000:]:
        faults.append('its run time still ends for the emulator (out 0xF4): in ring 3 the kernel would end it '
                      'with a general-protection fault')
    said = None
    segments = []
    for i in range(phnum):
        ptype, pflags, off, vaddr, paddr, fsz, msz, align = struct.unpack_from('<IIQQQQQQ', data, phoff + i * phentsize)
        if ptype == PT_SAID:
            if fsz != 8 or off + 8 > len(data):
                faults.append('the label it says of itself is not eight bytes inside the file: the kernel reads the file as one that says none')
                continue
            said = struct.unpack_from('<Q', data, off)[0]
            print('  the label it says of itself: it calls %s' % calls_in_words(said))
            continue
        print('  segment %d: %s%s%s, the file\'s bytes at 0x%x, at 0x%x in memory, %d bytes of the file, %d in memory'
              % (i, 'r' if pflags & 4 else '-', 'w' if pflags & 2 else '-', 'x' if pflags & 1 else '-',
                 off, vaddr, fsz, msz))
        if pflags & 2 and pflags & 1:
            faults.append('segment %d is writable and executable: the kernel refuses it' % i)
        if vaddr < 0x10000:
            faults.append('segment %d is under 0x10000: the kernel refuses it' % i)
        if vaddr < KERNEL_TOP:
            faults.append('segment %d is under 0x%x: the kernel\'s own memory is there '
                          '(kernel/boot.fd), and the kernel refuses a segment that touches it; '
                          'link it higher (--load)' % (i, KERNEL_TOP))
        segments.append((ptype, pflags, off, vaddr, fsz))
    if said is None:
        faults.append('the file says no label of itself: a program of some size is left without one '
                      'when two bytes CD 80 that are no call lie in its code (not made by this script, '
                      'or made before December 23, 2026)')
    else:
        # The kernel's reading of the code, against what the file says
        unread = 0
        for ptype, pflags, off, vaddr, fsz in segments:
            if ptype != 1 or not (pflags & 1):
                continue
            seg = data[off:off + fsz]
            i = 0
            while i + 1 < len(seg):
                if seg[i] == 0xCD and seg[i + 1] == 0x80:
                    nr = kernel_number(seg, 0, i)
                    if nr < 0:
                        unread += 1
                    elif nr <= MOST_CALL and not (said >> nr) & 1:
                        faults.append('the kernel reads a call of number %d at 0x%x that the file does not say '
                                      'of itself: the program would be held to the less' % (nr, vaddr + i))
                i += 1
        if unread:
            print('  the kernel cannot read %d place(s) of the code as a call: with the label the file says, '
                  'nothing is held against it for them' % unread)
    for saying in faults:
        print('  WRONG: ' + saying)
    return 1 if faults else 0


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'info':
        return info(a[1])
    if not a or a[0] != 'build':
        print(__doc__)
        return 2
    out = None
    load = LOAD_DEFAULT
    heap = HEAP_DEFAULT
    at = None
    mainfd = None
    with_files = []
    a = a[1:]
    i = 0
    while i < len(a):
        if a[i].startswith('--'):
            if i + 1 >= len(a):
                die('%s wants a value' % a[i])
            if a[i] == '--load':
                load = int(a[i + 1], 0)
            elif a[i] == '--at':
                at = int(a[i + 1], 0)
            elif a[i] == '--heap':
                heap = int(a[i + 1], 0)
            elif a[i] == '--main':
                mainfd = a[i + 1]
            elif a[i] == '--with':
                with_files.append(a[i + 1])
            else:
                die('no such option: ' + a[i])
            i += 2
        else:
            if out is not None:
                die('two output names: %s and %s' % (out, a[i]))
            out = a[i]
            i += 1
    if out is None or mainfd is None:
        print(__doc__)
        return 2
    for p in [mainfd] + with_files:
        if not os.path.exists(p):
            die('no such file: ' + p)
    build(os.path.abspath(out), load, heap, os.path.abspath(mainfd), [os.path.abspath(p) for p in with_files], at)
    return 0


if __name__ == '__main__':
    sys.exit(main())
