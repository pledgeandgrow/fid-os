#!/usr/bin/env python3
# mkdrv.py — a driver built as a file, for the kernel's loader (kernel/devload.fd).
#
#   python scripts/mkdrv.py build <out.FDV> --name <driver> --drv <number> \
#          --main <main.fd> --with <module.fd> [--with ...] \
#          [--key <key.pem> --cert <cert.pem>]
#       The driver built on its own, for the one address the kernel loads a
#       driver file at (kernel/layout.fd: LM_DRV0), with a trailer after its
#       bytes; and, when a key is given, signed as a kernel update is signed
#       (scripts/sign-efi.py sign-kernel): the bytes and the trailer, a
#       signature of them, eight bytes. Without a key the file is left
#       unsigned: the kernel refuses it (that is what it is for: a test).
#
#       --main   the driver's entry (module main: `pub fn main(table: i64) -> i64`)
#       --with   every other module of the driver, each a file whose first
#                module line names it. drivers/kv.fd must be among them (the
#                driver interface as a driver file sees it) and so must the
#                driver itself (kernel/rtl8139.fd, the file the kernel has
#                built in: one source, built two ways).
#       --name   the driver's name, as the device table shows it (16 letters at most)
#       --drv    its number there (kernel/devtab.fd: DT_...)
#
#   python scripts/mkdrv.py info <file.FDV>
#       What a driver file says of itself, and whether its bytes are as its
#       trailer says (not whether it is signed: sign-efi.py check-kernel does).
#
# What is done to the driver's image, and why:
#
#   The entry. The compiler's bare image starts with a jump to its own
#   start-up code (page tables, the GDT, the IDT, a stack), which ends by
#   calling main. None of that may run in a kernel that is up: the entry is
#   found from that last call (the `call` right before the start-up code's
#   last bytes) and the kernel calls it itself.
#
#   The heap. The compiler's runtime takes the memory of its records (a
#   function value made from an address, among them) from a place of its own,
#   at 0x300000, by a counter that each image keeps to itself. Two images
#   counting the same place would write over each other, so the driver's
#   place is moved to the last page of the slot the kernel loads it into
#   (DL_HEAP of kernel/devload.fd), which the kernel clears first.
#
#   The trailer (64 bytes, after the image's bytes, and signed with them):
#     0   "FDRV"
#     4   u32  the format of the trailer (1)
#     8   u32  the version of the driver interface it was built against
#    12   u32  the driver's number
#    16   u64  the address it was built for (LM_DRV0)
#    24   u64  the size of the image, the trailer not counted
#    32   u64  the entry's address
#    40   u32  where its records are kept (the slot's last page); 44: how many bytes
#    48   16 bytes: the driver's name
#
# A driver file is code that runs as the kernel does. Nothing here makes it
# safe: the signature says who made it, and a fault in it is the machine's.

import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

LOAD = 0x4000000          # LM_DRV0
SLOT = 16 * 1024 * 1024   # its size
HEAP = LOAD + SLOT - 0x1000   # the slot's last page (DL_HEAP in devload.fd): the last page
HEAP_BYTES = 0x1000
TRAILER = 64
FORMAT = 1

# The compiler's heap base, as its allocator has it: movabs rax, 0x300000
HEAP_OLD = bytes.fromhex('48B80000300000000000')
# The start-up code's last bytes: mov edx,0xF4; out 0xF4,al; hlt; jmp -3.
# Before them comes `call main`, and before that xor rax,rax when main
# returns nothing
CRT_END = bytes.fromhex('BAF4000000EEF4EBFD')
XOR_RAX = bytes.fromhex('4831C0')


def text(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def die(saying):
    print('mkdrv: ' + saying)
    sys.exit(1)


def consts(source, pattern):
    """`pub const NAME: i64 = N;` lines of a module, as {NAME: N}."""
    found = {}
    for m in re.finditer(pattern, source):
        found[m.group(1)] = int(m.group(2), 0)
    return found


def check_interface(with_files):
    """The two sides of the driver interface, kernel/kv.fd and drivers/kv.fd,
    must agree: the version, the slots, the drivers' and the calls' numbers.
    Nothing else would say so: a driver file cannot read the kernel's module."""
    d = None
    for path in with_files:
        src = text(path)
        if re.search(r'^module kv;', src, re.M):
            d = (path, src)
    kpath = os.path.join(ROOT, 'kernel', 'kv.fd')
    if not os.path.exists(kpath):
        die('kernel/kv.fd is not there: the driver interface')
    k = (kpath, text(kpath))
    if d is None:
        die('no file given with --with is the driver interface (module kv: drivers/kv.fd)')
    a = consts(k[1], r'pub const (KV_VERSION|KV_S_\w+|KV_DRV_\w+|KV_OP_\w+):\s*i64\s*=\s*(\d+)\s*;')
    b = consts(d[1], r'pub const (KV_VERSION|KV_DRV_\w+|KV_OP_\w+):\s*i64\s*=\s*(\d+)\s*;')
    for m in re.finditer(r'^const TK_(\w+):\s*i64\s*=\s*(\d+)\s*;', d[1], re.M):
        b['KV_S_' + m.group(1)] = int(m.group(2))
    # Slot 0 is the version, which the file reads itself; KV_S_LAST is a bound
    for one in ('KV_S_VERSION', 'KV_S_LAST'):
        a.pop(one, None)
    if a != b:
        only_k = sorted(set(a.items()) - set(b.items()))
        only_d = sorted(set(b.items()) - set(a.items()))
        die('the driver interface is written differently in kernel/kv.fd and %s:\n  kernel: %s\n  file:   %s'
            % (d[0], only_k or 'nothing else', only_d or 'nothing else'))
    return a['KV_VERSION']


def build(out, name, drv, main, with_files, key, cert):
    version = check_interface(with_files)
    if not re.fullmatch(r'[a-z0-9_]{1,16}', name):
        die('the name is 1 to 16 letters, digits or _ (%r)' % name)
    if not 0 < drv < 256:
        die('the driver\'s number is 1 to 255 (%r)' % drv)
    work = tempfile.mkdtemp(prefix='mkdrv-')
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
        if 'kv' not in modules:
            die('the driver interface (module kv, drivers/kv.fd) is not among the files')
        fid = os.environ.get('FID') or os.path.join(ROOT, '..', 'p-lang', 'release', 'fid.exe')
        if not os.path.exists(fid):
            fid = os.environ.get('FID') or 'fid'
        image = os.path.join(work, 'driver.bin')
        r = subprocess.run([fid, 'emit', 'main.fd', '--boot', '--load', hex(LOAD), '-o', 'driver.bin'],
                           cwd=work, capture_output=True, text=True, errors='replace')
        if r.returncode != 0:
            said = [ln for ln in (r.stdout + r.stderr).splitlines() if 'rror' in ln]
            die('the driver does not build:\n  ' + '\n  '.join(said[:15]))
        with open(image, 'rb') as f:
            img = bytearray(f.read())

        # The entry: the jump at 0x1000 leads to the start-up code, whose
        # last call is main's
        if len(img) < 0x1100 or img[0x1000] != 0xE9:
            die('the image does not begin as the compiler\'s bare images do (a jump at 0x1000)')
        rel = struct.unpack_from('<i', img, 0x1001)[0]
        crt = 0x1000 + 5 + rel
        at = img.find(CRT_END)
        if at < 0 or at < crt or img.find(CRT_END, at + 1) >= 0:
            die('the start-up code\'s end is not found once in the image (the compiler changed: see mkdrv.py)')
        call = at - 5
        if img[call] != 0xE8:
            # A main that returns nothing: xor rax,rax stands between
            call = at - 8
            if img[call + 5:at] != XOR_RAX or img[call] != 0xE8:
                die('no call right before the start-up code\'s end (the compiler changed: see mkdrv.py)')
        entry = call + 5 + struct.unpack_from('<i', img, call + 1)[0]
        # (The entry is among the image's functions, which begin at 0x1010:
        # the start-up code, at the image's start and after them, is never run)
        if not 0x1010 <= entry < len(img):
            die('the entry the start-up code calls is outside the image (0x%x)' % entry)

        # The heap: moved to the last page of the slot
        heaps = [m.start() for m in re.finditer(re.escape(HEAP_OLD), img)]
        if len(heaps) != 1:
            die('the heap base of the compiler\'s runtime is found %d times, not once (the compiler changed: see mkdrv.py)'
                % len(heaps))
        img[heaps[0] + 2:heaps[0] + 10] = struct.pack('<Q', HEAP)

        # The start-up code (from the jump at 0x1000) is left in the image as
        # it is: the kernel never jumps to it, and calls the entry itself
        if len(img) + TRAILER > HEAP - LOAD:
            die('the image (%d bytes) does not fit under its heap page' % len(img))

        trailer = struct.pack('<4sIIIQQQII16s', b'FDRV', FORMAT, version, drv, LOAD,
                              len(img), LOAD + entry, HEAP, HEAP_BYTES, name.encode())
        if len(trailer) != TRAILER:
            die('the trailer is %d bytes, not %d' % (len(trailer), TRAILER))
        whole = image + '.whole'
        with open(whole, 'wb') as f:
            f.write(img + trailer)
        if key and cert:
            signer = os.path.join(HERE, 'sign-efi.py')
            r = subprocess.run([sys.executable, '-I', signer, 'sign-kernel', key, cert, whole, out],
                               capture_output=True, text=True, errors='replace')
            if r.returncode != 0:
                die('not signed: ' + (r.stderr.strip() or r.stdout.strip())[-300:])
        else:
            with open(out, 'wb') as f:
                f.write(img + trailer)
        with open(out, 'rb') as f:
            size = len(f.read())
        print('%s: the driver %s (number %d) built for 0x%x: %d bytes of image, entry at 0x%x, '
              'interface version %d; %d bytes in the file; %s'
              % (out, name, drv, LOAD, len(img), LOAD + entry, version, size,
                 'signed with the key given' if key and cert else 'NOT SIGNED (the kernel refuses it)'))
    finally:
        subprocess.run([sys.executable, '-I', '-c',
                        'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)', work])


def info(path):
    if not os.path.exists(path):
        die('no such file: ' + path)
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < TRAILER + 8 or data[-8:-4] != b'FSG1':
        print('%s: not a signed file as this system makes them (no FSG1 mark at its end)' % path)
        whole = data
    else:
        said = struct.unpack('<I', data[-4:])[0]
        whole = data[:len(data) - 8 - said]
        print('%s: %d bytes signed, %d of signature, %d in all' % (path, len(whole), said, len(data)))
    if len(whole) < TRAILER:
        die('too short for a driver file')
    mark, form, version, drv, load, size, entry, heap, heap_bytes, name = struct.unpack_from(
        '<4sIIIQQQII16s', whole, len(whole) - TRAILER)
    if mark != b'FDRV':
        die('no trailer of a driver (FDRV) before the signature')
    name = name.split(b'\0', 1)[0].decode('ascii', 'replace')
    print('  the driver %s, number %d; trailer format %d; interface version %d' % (name, drv, form, version))
    print('  built for 0x%x, %d bytes of image, entry at 0x%x (offset 0x%x)' % (load, size, entry, entry - load))
    print('  its records at 0x%x, %d bytes' % (heap, heap_bytes))
    faults = []
    if form != FORMAT:
        faults.append('a format the loader does not know')
    if load != LOAD or size + TRAILER != len(whole):
        faults.append('not the image of this file (built for another address, or of another size)')
    if not load + 0x1000 <= entry < load + size:
        faults.append('its entry is outside its image')
    if heap != HEAP or heap_bytes != HEAP_BYTES:
        faults.append('its records are not where the kernel clears them')
    if whole[:5] != data[:5] or (len(whole) > 0x1005 and whole[0x1000] != 0xE9):
        faults.append('it does not begin as the compiler\'s images do')
    if HEAP_OLD in whole:
        faults.append('the heap base of its runtime was not moved (0x300000): it would write into the kernel\'s')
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
    name = drv = mainfd = key = cert = None
    with_files = []
    a = a[1:]
    i = 0
    while i < len(a):
        if a[i].startswith('--'):
            if i + 1 >= len(a):
                die('%s wants a value' % a[i])
            if a[i] == '--name':
                name = a[i + 1]
            elif a[i] == '--drv':
                drv = int(a[i + 1], 0)
            elif a[i] == '--main':
                mainfd = a[i + 1]
            elif a[i] == '--with':
                with_files.append(a[i + 1])
            elif a[i] == '--key':
                key = a[i + 1]
            elif a[i] == '--cert':
                cert = a[i + 1]
            else:
                die('no such option: ' + a[i])
            i += 2
        else:
            if out is not None:
                die('two output names: %s and %s' % (out, a[i]))
            out = a[i]
            i += 1
    if out is None or name is None or drv is None or mainfd is None:
        print(__doc__)
        return 2
    if bool(key) != bool(cert):
        die('--key and --cert go together')
    for p in [mainfd] + with_files + ([key, cert] if key else []):
        if not os.path.exists(p):
            die('no such file: ' + p)
    build(os.path.abspath(out), name, drv, os.path.abspath(mainfd),
          [os.path.abspath(p) for p in with_files], key, cert)
    return 0


if __name__ == '__main__':
    sys.exit(main())
