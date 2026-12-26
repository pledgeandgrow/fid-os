#!/usr/bin/env python3
# update-test.py — a kernel's update tried in the emulator, start after start
# (kernel/update.fd, boot/efi/loader.c): one that comes up, ones that do not
# in every way there is, ones that must be refused, ones fetched from a
# server, and the power cut after every write of all of it.
#
#   python3 scripts/update-test.py <kernel.bin> <loader folder> <work folder> [case ...]
#
# On Linux (or in WSL), with QEMU, OVMF and openssl; <loader folder> is what
# scripts/build-efi.sh made. Each case has a signed stick of its own (a key
# made for the run) and an emulator of its own; they run side by side.
import http.server
import os
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KERNEL, EFI, WORK = [os.path.abspath(a) for a in sys.argv[1:4]]
V1, V2, V3 = '20260101000000', '20260201000000', '20260301000000'
OLD = '20250101000000'
SLOW = float(os.environ.get('SLOW', '1'))

KEYS = {' ': 'spc', '.': 'dot', '/': 'slash', '-': 'minus', ':': 'shift-semicolon', '|': 'shift-backslash',
        '\\': 'backslash', ',': 'comma', '=': 'equal', '_': 'shift-minus', '\n': 'ret'}


def key_of(c):
    if c in KEYS:
        return KEYS[c]
    return 'shift-' + c.lower() if c.isupper() else c


class Fail(Exception):
    pass


class Vm:
    """One machine with its stick; its COM1 in a file"""

    def __init__(self, name, image, args=(), drive='', mem=512):
        self.dir = os.path.join(WORK, name)
        os.makedirs(self.dir, exist_ok=True)
        self.name, self.image, self.args, self.drive, self.mem = name, image, list(args), drive, mem
        self.log = os.path.join(self.dir, 'serial.log')
        open(self.log, 'w').close()
        self.at = 0
        self.p = None

    def start(self):
        vars_ = os.path.join(self.dir, 'vars.fd')
        shutil.copy('/usr/share/OVMF/OVMF_VARS_4M.fd', vars_)
        sock = os.path.join(self.dir, 'mon')
        if os.path.exists(sock):
            os.remove(sock)
        drive = self.drive or 'file=%s,format=raw,if=none,id=stick,cache=unsafe' % self.image
        cmd = ['qemu-system-x86_64', '-machine', 'q35', '-accel', 'kvm', '-cpu', 'max', '-m', str(self.mem),
               '-display', 'none', '-device', 'qemu-xhci',
               '-drive', 'if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd',
               '-drive', 'if=pflash,format=raw,file=' + vars_,
               '-drive', drive, '-device', 'usb-storage,drive=stick,bootindex=1',
               '-fw_cfg', 'name=opt/org.fides/start,string=text',
               '-chardev', 'file,id=com1,path=%s,append=on' % self.log, '-serial', 'chardev:com1',
               '-monitor', 'unix:%s,server,nowait' % sock] + (self.args or ['-nic', 'none'])
        self.p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=open(os.path.join(self.dir, 'qemu.log'), 'a'),
                                  stderr=subprocess.STDOUT)
        for _ in range(100):
            if os.path.exists(sock):
                break
            time.sleep(0.05)
        self.mon = socket.socket(socket.AF_UNIX)
        self.mon.connect(sock)
        self.mon.setblocking(False)
        return self

    def monitor(self, line):
        self.mon.sendall(line.encode() + b'\n')
        time.sleep(0.01)
        try:
            self.mon.recv(65536)
        except BlockingIOError:
            pass

    def text(self):
        return open(self.log, 'rb').read().decode('latin-1').replace('\r', '')

    def wait(self, pattern, seconds=60, back=0):
        """Until the pattern comes, from where the last one ended"""
        end = time.time() + seconds * SLOW
        while time.time() < end:
            t = self.text()
            m = re.compile(pattern).search(t, self.at - back)
            if m:
                self.at = m.end()
                return m
            if self.p.poll() is not None:
                raise Fail('the emulator ended while /%s/ was waited for' % pattern)
            time.sleep(0.1)
        raise Fail('/%s/ did not come in %d s; the last of it:\n%s' % (pattern, seconds, self.text()[-1500:]))

    def type(self, line):
        for c in line + '\n':
            self.monitor('sendkey %s 20' % key_of(c))
            time.sleep(0.045)

    def boot(self, seconds=90):
        """Through the loader's menu (Enter, sent until it is taken) to the prompt"""
        self.wait(r'Starting in 4 s|The kernel\'s signature', seconds)
        self.wait(r'Type `help` for the commands', seconds)
        self.wait(r'\n> ', 30)
        time.sleep(0.5)

    def say(self, line, pattern, seconds=40):
        self.type(line)
        return self.wait(pattern, seconds)

    def version(self):
        m = self.say('update', r"This kernel's version: ([0-9: -]+)\.")
        self.wait(r'update now: looked', 10)
        time.sleep(0.3)
        return re.sub(r'\D', '', m.group(1))

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.kill()
            self.p.wait()


def run(*a, **env):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, env=dict(os.environ, **env))
    if r.returncode != 0:
        raise Fail('%s: %s' % (a[1:3], r.stdout[-600:] + r.stderr[-600:]))
    return r.stdout


def sign(source, target, version, key='a'):
    run(sys.executable, os.path.join(HERE, 'sign-efi.py'), 'sign-kernel', WORK + '/%s.key' % key, WORK + '/%s.pem' % key,
        source, target, FIDES_VERSION=version)


def stick(name, *files, version=V1):
    """A signed stick with the kernel of that version, and more files"""
    image = os.path.join(WORK, name + '.img')
    run(sys.executable, os.path.join(HERE, 'mkusb.py'), image, EFI + '/BOOTX64.EFI', KERNEL, *files,
        EFISIGN='%s/a.key %s/a.pem' % (WORK, WORK), FIDES_VERSION=version)
    return image


def prepare():
    os.makedirs(WORK, exist_ok=True)
    for k in 'ab':
        if not os.path.exists(WORK + '/%s.key' % k):
            run(sys.executable, os.path.join(HERE, 'sign-efi.py'), 'keygen', WORK + '/%s.key' % k, WORK + '/%s.pem' % k)
    kernel = open(KERNEL, 'rb').read()
    entry = struct.unpack_from('<I', kernel, 36)[0] - 0x1000000

    def patched(name, at, new):
        d = bytearray(kernel)
        d[at:at + len(new)] = new
        open(WORK + '/' + name, 'wb').write(d)
    patched('stop.bin', entry, b'\xEB\xFE')           # stands still at its first instruction
    patched('crash.bin', entry, b'\x0F\x0B')          # refused at its first instruction: the machine resets
    with ThreadPoolExecutor(8) as ex:
        for f in [ex.submit(sign, KERNEL, WORK + '/v2.k', V2), ex.submit(sign, KERNEL, WORK + '/old.k', OLD),
                  ex.submit(sign, KERNEL, WORK + '/same.k', V1), ex.submit(sign, KERNEL, WORK + '/wrong.k', V2, 'b'),
                  ex.submit(sign, WORK + '/stop.bin', WORK + '/stop.k', V2),
                  ex.submit(sign, WORK + '/crash.bin', WORK + '/crash.k', V2)]:
            f.result()
    v2 = bytearray(open(WORK + '/v2.k', 'rb').read())
    v2[3000000] ^= 1
    open(WORK + '/changed.k', 'wb').write(v2)
    open(WORK + '/cut.k', 'wb').write(open(WORK + '/v2.k', 'rb').read()[:-3000])
    open(WORK + '/other.bin', 'wb').write(os.urandom(20000))
    sign(WORK + '/other.bin', WORK + '/other.k', V2)


STAGED = r'The next start tries it'
KEPT = r'\[?The update came up, and is kept'
WENT_BACK = r'The update did not come up: this is the version of before'


def expect(got, want, what):
    if got != want:
        raise Fail('%s: %s, not %s' % (what, got, want))


def staged(name, kernel):
    vm = Vm(name, stick(name, WORK + '/' + kernel + '=NEXT.K')).start()
    vm.boot()
    vm.say('update apply NEXT.K', STAGED)
    vm.wait(r'\n> ')
    return vm


def case_good():
    """An update that comes up is kept; `update back` returns, and stays"""
    vm = staged('good', 'v2.k')
    try:
        vm.type('reboot')
        vm.wait(r'An update: it is started now for the first time', 90)
        vm.boot()
        vm.wait(KEPT, 40)
        expect(vm.version(), V2, 'after the update')
        vm.type('reboot')
        vm.boot()
        expect(vm.version(), V2, 'at the start after')
        vm.say('ls', r'KERNEL\.OLD', 20)
        vm.say('update back', r'is started at the next start')
        vm.type('reboot')
        vm.boot()
        vm.wait(KEPT, 40)
        expect(vm.version(), V1, 'after going back')
        vm.type('reboot')
        vm.boot()
        expect(vm.version(), V1, 'at the start after going back')
        if 'came up, but' in vm.text() or 'did not come up:' in vm.text():
            raise Fail('it says an update failed')
    finally:
        vm.stop()


def comes_back(vm):
    vm.wait(r'The update did not come up the last time', 120)
    vm.boot()
    vm.wait(WENT_BACK, 30, back=4000)
    expect(vm.version(), V1, 'after the update that failed')
    vm.type('reboot')
    vm.boot()
    expect(vm.version(), V1, 'at the start after')


def case_crash():
    """A kernel that crashes at its first instruction"""
    vm = staged('crash', 'crash.k')
    try:
        vm.type('reboot')
        vm.wait(r'An update: it is started now for the first time', 90)
        comes_back(vm)
    finally:
        vm.stop()


def case_stop():
    """A kernel that stands still: the machine switched off and on"""
    vm = staged('stop', 'stop.k')
    try:
        vm.type('reboot')
        vm.wait(r'An update: it is started now for the first time', 90)
        time.sleep(10)
        vm.monitor('system_reset')
        comes_back(vm)
    finally:
        vm.stop()


def case_fault():
    """A kernel with a fault in it before it was kept: it restarts by itself"""
    vm = staged('fault', 'v2.k')
    try:
        vm.type('reboot')
        vm.boot()
        vm.type('fault ud')
        vm.wait(r'this new kernel did not come up: the machine starts again', 20)
        comes_back(vm)
    finally:
        vm.stop()


def case_silent():
    """A kernel that says nothing more, its clock still going: five minutes"""
    vm = staged('silent', 'v2.k')
    try:
        vm.type('reboot')
        vm.boot()
        vm.type('fault hang')
        vm.wait(r'this new kernel did not come up: the machine starts again', 330)
        comes_back(vm)
    finally:
        vm.stop()


def case_refused():
    """What must not be taken: older, the same, another key, changed, cut, no kernel"""
    f = [(n, WORK + '/%s.k=%s.K' % (n, n.upper())) for n in ('old', 'wrong', 'cut')]
    g = [(n, WORK + '/%s.k=%s.K' % (n, n.upper())) for n in ('same', 'changed', 'other')]
    says = {'old': r'not later than this kernel.*not taken', 'same': r'not later than this kernel.*not taken',
            'wrong': r'signed with another key', 'changed': r'bytes were changed after signing',
            'cut': r'no mark of a signature', 'other': r'but it is no kernel'}

    def half(name, files):
        image = stick(name, *[a for _n, a in files])
        vm = Vm(name, image).start()
        try:
            vm.boot()
            for n, _a in files:
                vm.say('update apply %s.K' % n.upper(), says[n])
                vm.wait(r'\n> ')
            vm.type('reboot')
            vm.boot()
            expect(vm.version(), V1, 'after what was refused')
            if 'for the first time' in vm.text():
                raise Fail('something was tried')
        finally:
            vm.stop()
    with ThreadPoolExecutor(2) as ex:
        a, b = ex.submit(half, 'refused1', f), ex.submit(half, 'refused2', g)
        a.result(), b.result()


def case_menu():
    """The loader's O: the version of before started once, by hand"""
    vm = staged('menu', 'v2.k')
    try:
        vm.type('reboot')
        vm.boot()
        vm.wait(KEPT, 40)
        vm.wait(r'\n> ')
        vm.type('reboot')
        vm.wait(r'O  start the version of before the last update, this once  no', 90)
        for _ in range(4):
            vm.monitor('sendkey o 60')
            time.sleep(0.3)
            if 'this once  yes' in vm.text()[vm.at:]:
                break
        vm.boot()
        expect(vm.version(), V1, "after the loader's O")
        vm.type('reboot')
        vm.boot()
        expect(vm.version(), V2, 'at the start after')
    finally:
        vm.stop()


def case_locked():
    """A stick locked against writing after the update was put on it"""
    vm = staged('locked', 'v2.k')
    vm.stop()
    vm = Vm('locked', vm.image, drive='file=%s,format=raw,if=none,id=stick,readonly=on' % vm.image).start()
    try:
        vm.wait(r'this disk cannot be written to: it is not tried', 90)
        vm.boot()
        expect(vm.version(), V1, 'from a locked stick')
    finally:
        vm.stop()


def case_second():
    """Another disk with a volume of its own, mounted before the stick is"""
    from fat32 import Fat32Volume
    v = Fat32Volume(131072, label='OTHER')
    v.add_file(v.root, 'HELLO.TXT', b'another disk\n')
    v.add_file(v.root, 'KERNEL.BIN', b'not the one\n' * 100)
    other = os.path.join(WORK, 'other.img')
    open(other, 'wb').write(v.finish())
    vm = staged('second', 'v2.k')
    vm.stop()
    # (On the second controller's port, and the first one listed)
    vm = Vm('second', vm.image, args=['-nic', 'none', '-drive', 'file=%s,format=raw,if=none,id=o,cache=unsafe' % other,
                                      '-device', 'nvme,drive=o,serial=x']).start()
    try:
        vm.boot()
        vm.wait(KEPT, 40)
        expect(vm.version(), V2, 'with another disk')
        vm.type('reboot')
        vm.boot()
        expect(vm.version(), V2, 'at the start after')
    finally:
        vm.stop()


def leave_behind(ram):
    """What a kernel before leaves in memory, at its worst: threads ready to go
    on whose stacks are gone, and a stack to give back that is another's by now"""
    with open(ram, 'r+b') as f:
        f.seek(0x320000)                              # LM_SCHED_STATE: the slice used up, the shell running
        f.write(struct.pack('<BxxxIQB', 200, 0xFFFFFFFF, 0x2197800, 0))
        for i in range(16):                           # LM_KTHREAD_TABLE: ready, going on at 0x2197800
            f.seek(0x330000 + i * 128)
            f.write(struct.pack('<I', 1))
            f.seek(0x330000 + i * 128 + 36)
            f.write(struct.pack('<Q', 0x2197800))
        for i in range(17):                           # LM_KSTACK_TABLE: sixteen pages from the pool's first on
            f.seek(0x2A4000 + i * 16)
            f.write(struct.pack('<QQ', 0x2000000 + i * 0x4000, 16))


def case_dirty():
    """Starts on a memory full of other bytes than zero, and resets on what a kernel left"""
    image = stick('dirty', version=V1)

    def one(i):
        ram = '/dev/shm/fides-ram-%d-%d' % (os.getpid(), i)
        fill = os.urandom(1 << 20) if i % 2 == 0 else bytes([0xFF, 0x01, 0x55][i // 2 % 3:][:1]) * (1 << 20)
        with open(ram, 'wb') as f:
            for _ in range(512):
                f.write(fill)
        leave_behind(ram)
        mine = os.path.join(WORK, 'dirty%d.img' % i)
        shutil.copy(image, mine)
        vm = Vm('dirty%d' % i, mine, args=NET + ['-object', 'memory-backend-file,id=ram0,size=512M,mem-path=%s,share=on' % ram,
                                               '-machine', 'memory-backend=ram0']).start()
        try:
            vm.boot()
            time.sleep(10)
            expect(vm.version(), V1, 'on memory filled before')
            for _ in range(3):                         # and on what the start before left
                vm.monitor('system_reset')
                vm.boot()
                time.sleep(1)
                expect(vm.version(), V1, 'after a reset')
            if 'kernel fault' in vm.text():
                raise Fail('a fault')
        finally:
            vm.stop()
            os.remove(ram)
            os.remove(mine)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, range(6)))


# ─── From a server ────────────────────────────────────────────────────────

def release(folder, kernel, version, key='a'):
    run(sys.executable, os.path.join(HERE, 'release.py'), WORK + '/%s.key' % key, WORK + '/%s.pem' % key,
        kernel, folder, FIDES_VERSION=version)


def serve(folder):
    """An https server on 127.0.0.1 with the test chain (scripts/mktlspki.py): its port, and what it was asked"""
    asked = []

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=folder, **k)

        def log_message(self, form, *a):
            asked.append(form % a)

    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(HERE + '/tests/tlspki/a.chain.crt', HERE + '/tests/tlspki/a.key')
    s.socket = c.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1], asked


NET = ['-netdev', 'user,id=n0', '-device', 'e1000,netdev=n0']


def roots():
    return HERE + '/tests/tlspki/a-root.crt=ROOTS.PEM'


def case_auto():
    """By itself: STARTUP.TXT names the address, nobody touches the machine"""
    web = os.path.join(WORK, 'web-auto')
    shutil.rmtree(web, ignore_errors=True)
    release(web, KERNEL, V2)
    port, asked = serve(web)
    open(WORK + '/auto.txt', 'w').write('update https://10.0.2.2:%d/ 1\n' % port)
    vm = Vm('auto', stick('auto', WORK + '/auto.txt=STARTUP.TXT', roots()), args=NET).start()
    try:
        vm.boot()
        vm.wait(r'An update is ready: the next start uses it', 300)
        vm.say('update', r'is tried at the next start')
        vm.type('reboot')
        vm.boot()
        vm.wait(KEPT, 40)
        expect(vm.version(), V2, 'after the update that came by itself')
        n = len(asked)
        time.sleep(100)
        m = vm.say('update', r'the last look: ([^\n]*)\.')
        expect(m.group(1), 'nothing newer is out', 'the look after')
        # One that fails: tried once, and not fetched again
        release(web, WORK + '/crash.bin', V3)
        vm.wait(r'An update is ready: the next start uses it', 300)
        vm.type('reboot')
        vm.wait(r'The update did not come up the last time', 120)
        vm.boot()
        expect(vm.version(), V2, 'after one that failed')
        time.sleep(45)
        vm.say('update', r'it is not taken again by itself')
    finally:
        vm.stop()


def case_server():
    """`update now`, from servers that give what must not be taken"""
    web = os.path.join(WORK, 'web-server')
    shutil.rmtree(web, ignore_errors=True)
    release(web + '/wrong', KERNEL, V2, 'b')
    release(web + '/older', KERNEL, OLD)
    release(web + '/lie', KERNEL, OLD)
    release(web + '/gap', KERNEL, V2)
    release(web + '/good', KERNEL, V2)
    t = open(web + '/lie/LATEST.TXT').read().replace('version ' + OLD, 'version ' + V3)
    open(web + '/lie/LATEST.TXT', 'w').write(t)
    os.remove(web + '/gap/kernel-%s.007' % V2)
    os.makedirs(web + '/junk')
    open(web + '/junk/LATEST.TXT', 'wb').write(b'version 99999999999999\nsize 99999999999999\npart 0\nname ../../x\n' + os.urandom(3000))
    os.makedirs(web + '/none')
    port, asked = serve(web)
    vm = Vm('server', stick('server', roots()), args=NET).start()
    try:
        vm.boot()
        vm.say('update auto http://10.0.2.2:%d/good' % port, r'update auto <https')
        for name, says in (('wrong', r"not signed with this kernel's key"), ('older', r'nothing newer is out'),
                           ('lie', r'not the version it says'), ('gap', r'a part of the newer kernel did not come'),
                           ('junk', r'is not one of ours'), ('none', r'did not answer, or has no LATEST'),
                           ('good', r'and ready: the next start tries it')):
            vm.say('update auto https://10.0.2.2:%d/%s' % (port, name), r'looked for there from now on')
            vm.wait(r'\n> ')
            vm.say('update now', says, 120)
            vm.wait(r'\n> ')
        vm.type('reboot')
        vm.boot()
        vm.wait(KEPT, 40)
        expect(vm.version(), V2, 'after update now')
    finally:
        vm.stop()


# ─── The power cut, everywhere ────────────────────────────────────────────

def writes_of(log):
    """The writes QEMU's blklogwrites kept, in their order: (sector, bytes)"""
    d = open(log, 'rb').read()
    magic, _version, count, size = struct.unpack_from('<QQQI', d, 0)
    if magic != 0x6a736677736872:
        raise Fail('not a log of writes')
    at, out = size, []
    for _ in range(count):
        sector, n, flags, _len = struct.unpack_from('<QQQQ', d, at)
        at += size
        if flags & 4 or n == 0:                      # a discard, or a flush alone
            continue
        out.append((sector, d[at:at + n * size]))
        at += n * size
    return out


class Volume:
    """The root of the stick's FAT32 volume, read as the loader's firmware reads it"""

    def __init__(self, disk):
        self.d, self.base = disk, 2048 * 512
        b = disk[self.base:self.base + 512]
        self.spc, self.reserved, self.fats = b[13], struct.unpack_from('<H', b, 14)[0], b[16]
        self.spf, self.root = struct.unpack_from('<I', b, 36)[0], struct.unpack_from('<I', b, 44)[0]

    def chain(self, c):
        seen = []
        while 2 <= c < 0x0FFFFFF8 and len(seen) < 200000:
            seen.append(c)
            c = struct.unpack_from('<I', self.d, self.base + self.reserved * 512 + c * 4)[0] & 0x0FFFFFFF
        return seen

    def read(self, first, size):
        n = self.spc * 512
        start = self.base + (self.reserved + self.fats * self.spf) * 512
        out = b''.join(bytes(self.d[start + (c - 2) * n:start + (c - 1) * n]) for c in self.chain(first))
        return out[:size] if size is not None else out

    def names(self):
        r = self.read(self.root, None)
        out = {}
        for i in range(0, len(r), 32):
            e = r[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] & 0x0F == 0x0F or e[11] & 0x18:
                continue
            name = (e[:8].decode('latin-1').strip() + '.' + e[8:11].decode('latin-1').strip()).upper()
            out.setdefault(name, (struct.unpack_from('<H', e, 20)[0] << 16 | struct.unpack_from('<H', e, 26)[0],
                                  struct.unpack_from('<I', e, 28)[0]))
        return out


def case_cuts():
    """The power cut after every write of putting an update there, trying it, and keeping it"""
    good = {}
    for v, k in ((V1, 'same.k'), (V2, 'v2.k')):
        good[open(WORK + '/' + k, 'rb').read()] = v
    image = stick('cuts', WORK + '/v2.k=NEXT.K', WORK + '/crash.k=THIRD.K')
    begin = open(image, 'rb').read()
    log = os.path.join(WORK, 'cuts.writes')
    open(log, 'wb').close()
    # Kept from the first write to the update kept: the kernel's writes, and the loader's
    vm = Vm('cuts', image, drive='driver=blklogwrites,if=none,id=stick,file.driver=raw,file.file.driver=file,'
            'file.file.filename=%s,log.driver=file,log.filename=%s,log-sector-size=512' % (image, log)).start()
    try:
        vm.boot()
        vm.say('update apply NEXT.K', STAGED)
        vm.wait(r'\n> ')
        vm.type('reboot')
        vm.boot()
        vm.wait(KEPT, 40)
        time.sleep(1)
        vm.monitor('quit')
        time.sleep(1)
    finally:
        vm.stop()
    writes = writes_of(log)
    disk = bytearray(begin)
    kinds, order, last = {}, [], None
    at_names = Volume(disk)
    for i in range(len(writes) + 1):
        if i:
            sector, data = writes[i - 1]
            # A write of several sectors may be cut inside: each of them is a place
            pieces = [(sector + j, data[j * 512:(j + 1) * 512]) for j in range(len(data) // 512)]
        else:
            pieces = [(0, bytes(disk[:512]))]
        for sector, piece in pieces:
            disk[sector * 512:sector * 512 + 512] = piece
            # (What the kernel's own bytes are matters where the folder or the
            # state changes: only then are the files read again)
            names = at_names.names()
            t = names.get('UPDATE.TRY')
            state = at_names.read(*t)[:1].decode('latin-1') if t else '-'
            now = (state, tuple(sorted((n, names[n]) for n in names if n.startswith('KERNEL.'))))
            if now == last:
                continue
            last = now
            have = {n: good.get(at_names.read(*names[n]), 'broken') for n in names if n.startswith('KERNEL.')}
            # What the loader does with it
            new, own, before = have.get('KERNEL.NEW'), have.get('KERNEL.BIN'), have.get('KERNEL.OLD')
            starts = new if state in 'NC' and new else own or before
            if state in 'NC' and new == 'broken':
                raise Fail('after write %d of %d an update that is not whole is to be tried' % (i, len(writes)))
            if starts not in (V1, V2):
                raise Fail('after write %d of %d nothing starts: %s %s' % (i, len(writes), state, have))
            what = (state, new, own, before)
            if what not in kinds:
                kinds[what] = (i, bytes(disk))
                order.append(what)

    # Every kind of volume a cut can leave: started for true, and what comes
    # of it, twice over; then another update put on it, one that crashes
    def go(n_what):
        n, what = n_what
        name = 'cut%02d' % n
        image_n = os.path.join(WORK, name + '.img')
        open(image_n, 'wb').write(kinds[what][1])
        m = Vm(name, image_n).start()
        try:
            m.boot()
            time.sleep(12)
            v = m.version()
            m.type('reboot')
            m.boot()
            v2 = m.version()
            if v not in (V1, V2) or v2 not in (V1, V2):
                raise Fail('%s: it runs %s, then %s' % (what, v, v2))
            if what[0] in 'NC' and what[1] and v2 != V2:
                raise Fail('%s: the update that was all there was not kept: %s' % (what, v2))
            r = m.say('update back' if v2 == V2 else 'update apply NEXT.K', r'is started at the next start|The next start tries it|no KERNEL.OLD')
            m.wait(r'\n> ')
            m.type('reboot')
            m.boot()
            time.sleep(12)
            v3 = m.version()
            want = v2 if 'no KERNEL.OLD' in r.group(0) else (V1 if v2 == V2 else V2)
            expect(v3, want, '%s: after one more change' % (what,))
        finally:
            m.stop()
            m.monitor = None
            os.remove(image_n)
        return '%s->%s' % (what, v2)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(go, enumerate(order)))
    print('         cuts: %d writes, %d kinds of volume a cut can leave, each started and changed again' % (len(writes), len(order)))


CASES = {n[5:]: f for n, f in list(globals().items()) if n.startswith('case_')}


def main():
    names = sys.argv[4:] or list(CASES)
    prepare()

    def one(n):
        t0 = time.time()
        try:
            CASES[n]()
            print('ok       %-8s %s (%d s)' % (n, CASES[n].__doc__, time.time() - t0), flush=True)
            return 0
        except Exception as e:                       # noqa: BLE001 (each case says its own)
            print('FAIL     %-8s %s\n         %s: %s' % (n, CASES[n].__doc__, type(e).__name__, e), flush=True)
            return 1
    with ThreadPoolExecutor(int(os.environ.get('LANES', '6'))) as ex:
        bad = sum(ex.map(one, names))
    print('update-test: %d/%d cases ok' % (len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
