# mkprog.py — the services that are programs, built for ring 3, each as a
# file: build/service/<name>.FSP.
#
#   python scripts/mkprog.py [OUT]       (FID=<compiler>, else ../p-lang/release/fid.exe)
#
# A service that is a program (kernel/user.fd, "A service that is a program";
# kernel/service.fd keeps it running) is built on its own, as a driver file
# is (scripts/mkdrv.py): the compiler's bare image, for one address — 128 MB,
# where the kernel keeps nothing (below the end of kernel/layout.fd, the
# kernel's own memory is at the address where it is in every process's
# tables) — and its entry found from the start-up code's last call. The
# start-up code itself is never run (page tables, the GDT, the IDT: the
# kernel's are in place). The run time's records are moved from 0x300000,
# the kernel's memory, to where the kernel puts a service's (kernel/user.fd:
# SVC_HEAP), by the one place the compiler wrote that address.
#
# The file is the image behind a header of 64 bytes, so that the kernel
# needs nothing else to start it (little ends, as the machine has them):
#
#   0   4  "FSP" then 1: a service's program, version 1 of the file
#   4   4  the header's length: 64
#   8   8  the entry: bytes into the bare image where its main is
#   16  8  the heap the image was built for (kernel/user.fd: SVC_HEAP)
#   24  8  the length of the bare image
#   32  8  its code: how many bytes at the image's start are instructions and
#           what is only read — whole pages; the kernel maps them read-only
#           and executable into every start of the service, and copies the
#           rest (its data) into pages of that start's own. 0 when the line
#           between code and data was not found: then all of it is writable.
#   40  8  the version of the calls it was built with (services/svc.fd:
#           SVC_VERSION): a service built for other calls is not started
#   48  4  the sum of the image's bytes in words of 32 bits, least first, as
#           32 bits (a file that is not whole is not started)
#   52 12  0
#
# What is checked, because nothing else would say so:
#   - the numbers of the service's calls (services/svc.fd) are those of
#     kernel/user.fd (SVC_SC_...);
#   - the image is built for the address the kernel puts it at, fits the room
#     it has there, and does not reach the run time's records;
#   - the entry and the heap base are found in the image, each once.
#
# The image is signed by nobody: a service is started from the volume that is
# mounted, as a program is (user.fd: abilities.fd reads what a program's file
# says it may call). A service has no program's call at all (the gate), and
# what it may do it does through the calls of services/svc.fd.

import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# name, its entry file (module main), the other modules it is built with
SERVICES = [
    ('toy', 'services/toy/main.fd', ['services/svc.fd']),
]
INTERFACE = 'services/svc.fd'

HEADER = 64
MAGIC = b'FSP\x01'
PAGE = 4096
# The compiler's heap base, as its allocator has it: movabs rax, 0x300000
HEAP_OLD = bytes.fromhex('48B80000300000000000')
# The start-up code's last bytes: mov edx,0xF4; out 0xF4,al; hlt; jmp -3.
CRT_END = bytes.fromhex('BAF4000000EEF4EBFD')
XOR_RAX = bytes.fromhex('4831C0')


def text(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def die(saying):
    print('mkprog: ' + saying)
    sys.exit(1)


def consts(source, pattern):
    found = {}
    for m in re.finditer(pattern, source):
        found[m.group(1)] = int(m.group(2), 0)
    return found


def check_with_kernel(tree):
    """That the service's calls are numbered alike on its two sides, and where
    the kernel puts a service. Returns (the room the image has, where the run
    time's records are to)."""
    upath = os.path.join(tree, 'kernel', 'user.fd')
    kpath = os.path.join(tree, INTERFACE)
    if not os.path.exists(upath):
        die('kernel/user.fd is not there: where a service is put')
    if not os.path.exists(kpath):
        die('%s is not there: the service\'s side of the calls' % INTERFACE)
    k = text(kpath)
    u = text(upath)
    a = consts(u, r'const SVC_SC_(\w+):\s*i64\s*=\s*(\d+)\s*;')
    b = consts(k, r'pub const SVC_(\w+):\s*i64\s*=\s*(\d+)\s*;')
    version = b.pop('VERSION', None)
    if a != b:
        die('the service\'s calls are numbered differently in kernel/user.fd and %s:\n  kernel: %s\n  service: %s'
            % (INTERFACE, sorted(a.items()), sorted(b.items())))
    if version is None:
        die('%s does not say SVC_VERSION' % INTERFACE)
    kcalls = consts(u, r'pub const SVC_(CALLS_VERSION):\s*i64\s*=\s*(\d+)\s*;')
    if kcalls.get('CALLS_VERSION') != version:
        die('the version of the calls differs: kernel/user.fd says %s, %s says %s'
            % (kcalls.get('CALLS_VERSION'), INTERFACE, version))
    place = consts(u, r'const SVC_(IMAGE|HEAP|IMAGE_MAX):\s*i64\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*;')
    for need in ('IMAGE', 'HEAP', 'IMAGE_MAX'):
        if need not in place:
            die('kernel/user.fd does not say SVC_%s: where a service is put' % need)
    return place['IMAGE_MAX'], place['HEAP'], place['IMAGE'], version


def code_bytes(img):
    """How many bytes at the image's start are code and what is only read:
    whole pages, to the first padding of the compiler's (int3 to a page's
    edge) after the code; 0 when that is not as it is looked for"""
    at = img.find(b'\xcc' * 64, 0x1010)
    if at < 0:
        return 0
    end = (at + PAGE - 1) // PAGE * PAGE
    if end > len(img) or end == len(img):
        return 0
    if any(b != 0xCC for b in img[at:end]):
        return 0
    return end


def sum32(img):
    """The image's bytes as words of 32 bits, least first, summed as 32 bits"""
    padded = img + b'\0' * (-len(img) % 4)
    return sum(struct.unpack('<%dI' % (len(padded) // 4), padded)) & 0xFFFFFFFF


def build(tree, name, main, with_files, most, heap, load):
    work = tempfile.mkdtemp(prefix='mkprog-')
    try:
        modules = []
        for path in [os.path.join(tree, main)] + [os.path.join(tree, w) for w in with_files]:
            if not os.path.exists(path):
                die('no such file: ' + path)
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
            die('no file is the module main (the entry)')
        fid = os.environ.get('FID') or os.path.join(ROOT, '..', 'p-lang', 'release', 'fid.exe')
        if not os.path.exists(fid):
            fid = os.environ.get('FID') or 'fid'
        image = os.path.join(work, 'service.bin')
        r = subprocess.run([fid, 'emit', 'main.fd', '--boot', '--load', hex(load), '-o', 'service.bin'],
                           cwd=work, capture_output=True, text=True, errors='replace')
        if r.returncode != 0:
            said = [ln for ln in (r.stdout + r.stderr).splitlines() if 'rror' in ln]
            die('%s does not build:\n  ' % name + '\n  '.join(said[:15]))
        with open(image, 'rb') as f:
            img = bytearray(f.read())

        # The entry: the jump at 0x1000 leads to the start-up code, whose
        # last call is main's (scripts/mkdrv.py)
        if len(img) < 0x1100 or img[0x1000] != 0xE9:
            die('the image does not begin as the compiler\'s bare images do (a jump at 0x1000)')
        rel = struct.unpack_from('<i', img, 0x1001)[0]
        crt = 0x1000 + 5 + rel
        at = img.find(CRT_END)
        if at < 0 or at < crt or img.find(CRT_END, at + 1) >= 0:
            die('the start-up code\'s end is not found once in the image (the compiler changed)')
        call = at - 5
        if img[call] != 0xE8:
            call = at - 8
            if img[call + 5:at] != XOR_RAX or img[call] != 0xE8:
                die('no call right before the start-up code\'s end (the compiler changed)')
        entry = call + 5 + struct.unpack_from('<i', img, call + 1)[0]
        if not 0x1010 <= entry < len(img):
            die('the entry the start-up code calls is outside the image (0x%x)' % entry)
        heaps = [m.start() for m in re.finditer(re.escape(HEAP_OLD), img)]
        if len(heaps) != 1:
            die('the heap base of the compiler\'s run time is found %d times, not once' % len(heaps))
        if len(img) > most:
            die('the image (%d bytes) has more than the room the kernel leaves it (%d)' % (len(img), most))
        if heap < load + len(img):
            die('the image (to 0x%x) would reach the run time\'s records (0x%x)' % (load + len(img), heap))
        code = code_bytes(img)
        if code == 0:
            print('mkprog: %s: the line between code and data is not found in its image: all of it will be writable' % name)
        elif heaps[0] >= code:
            die('the heap base the image is patched at lies beyond its code (0x%x): the padding looked for is not where the code ends' % heaps[0])
        elif not 0x1010 <= entry < code:
            die('the entry lies beyond the code as the padding says it ends (0x%x, code to 0x%x)' % (entry, code))
        # The records: moved from the kernel's memory to the service's place
        img[heaps[0] + 2:heaps[0] + 10] = struct.pack('<Q', heap)
        return bytes(img), entry, code
    finally:
        subprocess.run([sys.executable, '-I', '-c',
                        'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)', work])


def main():
    a = sys.argv[1:]
    tree = ROOT
    out = os.path.join(ROOT, 'build', 'service')
    for arg in a:
        if arg.startswith('--tree='):
            tree = os.path.abspath(arg[len('--tree='):])
        else:
            out = os.path.abspath(arg)
    most, heap, load, version = check_with_kernel(tree)
    os.makedirs(out, exist_ok=True)
    for name, main, with_files in SERVICES:
        img, entry, code = build(tree, name, main, with_files, most, heap, load)
        header = struct.pack('<4sIQQQQQI', MAGIC, HEADER, entry, heap, len(img), code, version, sum32(img))
        header += b'\0' * (HEADER - len(header))
        path = os.path.join(out, name.upper() + '.FSP')
        with open(path, 'wb') as f:
            f.write(header + img)
        with open(os.path.join(out, name + '.bin'), 'wb') as f:
            f.write(img)
        print('%s: %s: image %d bytes (code %d, data %d), built for 0x%x, entry 0x%x into the image, file %d bytes'
              % (name, os.path.relpath(path, ROOT).replace(os.sep, '/'), len(img), code, len(img) - code, load, entry, HEADER + len(img)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
