#!/usr/bin/env python3
# mkfw.py — a folder of device firmware, as the kernel takes it (kernel/fwload.fd)
#
#   python scripts/mkfw.py build <from> <to> [--key <key.pem> --cert <cert.pem>]
#       Every file under <from> (Linux's linux-firmware tree, or the part of
#       it a machine needs: iwlwifi-*.ucode, mediatek/WIFI_RAM_CODE_MT7922_1.bin,
#       rtw89/rtw8852b_fw.bin, rtl_nic/rtl8125b-2.fw...) copied into <to> under
#       an 8.3 name, and the list FIRMWARE.LST that says, a line a file, its
#       SHA-256, its size and its name:
#           <64 hex digits> <size> <8.3 name>
#       followed by a remark that ties each 8.3 name to the long one. The list
#       is padded with remarks to 4 KB (a signed file holds at least that) and,
#       when a key is given, signed as a kernel update is (sign-efi.py
#       sign-kernel): a kernel started from a stick signed with that key takes
#       no firmware but what the list names. <to> goes on the stick or the
#       disk as FIRMWARE (mkusb.sh "<to>/X=FIRMWARE/X" for each file).
#
#   python scripts/mkfw.py names <from>
#       Only the 8.3 name each file would get.
#
# A driver asks for a file by its 8.3 name: the name is made from the long
# one deterministically (its first letters, a number when two would clash,
# the extension's first three letters), so a driver can carry the short
# name of the file it wants. `names` prints them.
#
# The firmware is its makers' (most of it may be copied, not changed: see
# the WHENCE file of linux-firmware). Nothing of it is in this tree.

import hashlib
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def die(s):
    sys.exit('mkfw: ' + s)


def short_names(files):
    """The 8.3 name of each long name (a path under the folder), stable."""
    taken = {}
    out = {}
    for path in sorted(files):
        base = os.path.basename(path).upper()
        stem, dot, ext = base.rpartition('.')
        if not dot:
            stem, ext = base, ''
        stem = re.sub('[^A-Z0-9]', '', stem) or 'FW'
        ext = re.sub('[^A-Z0-9]', '', ext)[:3]
        name = stem[:8]
        n = 1
        while (name, ext) in taken:
            tail = str(n)
            name = stem[:8 - len(tail) - 1] + '~' + tail
            n += 1
        taken[(name, ext)] = path
        out[path] = name + ('.' + ext if ext else '')
    return out


def walk(top):
    files = []
    for root, _, names in os.walk(top):
        for n in names:
            full = os.path.join(root, n)
            files.append(os.path.relpath(full, top).replace(os.sep, '/'))
    if not files:
        die('no file under ' + top)
    return files


def build(src, dst, key, cert):
    files = walk(src)
    names = short_names(files)
    os.makedirs(dst, exist_ok=True)
    lines = []
    for path in sorted(files, key=lambda p: names[p]):
        data = open(os.path.join(src, path), 'rb').read()
        short = names[path]
        if short.upper() == 'FIRMWARE.LST':
            die('a file may not be called FIRMWARE.LST')
        open(os.path.join(dst, short), 'wb').write(data)
        lines.append('%s %d %s' % (hashlib.sha256(data).hexdigest(), len(data), short))
        lines.append('# %s is %s' % (short, path))
    text = '# FIRMWARE.LST, made by scripts/mkfw.py: the SHA-256, the size and the name of each file\n'
    text += '\n'.join(lines) + '\n'
    while len(text) < 4096:
        text += '#' + ' ' * min(78, 4096 - len(text) - 2) + '\n'
    lst = os.path.join(dst, 'FIRMWARE.LST')
    if key and cert:
        plain = lst + '.plain'
        open(plain, 'wb').write(text.encode('ascii'))
        r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'sign-efi.py'), 'sign-kernel', key, cert, plain, lst],
                           capture_output=True, text=True)
        os.remove(plain)
        if r.returncode != 0:
            die('not signed: ' + (r.stderr.strip() or r.stdout.strip())[-300:])
    else:
        open(lst, 'wb').write(text.encode('ascii'))
    print('%s: %d file(s), FIRMWARE.LST %s' % (dst, len(files), 'signed' if key and cert else 'NOT signed'))
    for path in sorted(files):
        print('  %-12s %s' % (names[path], path))


def main():
    a = sys.argv[1:]
    key = cert = None
    if '--key' in a:
        i = a.index('--key'); key = a[i + 1]; del a[i:i + 2]
    if '--cert' in a:
        i = a.index('--cert'); cert = a[i + 1]; del a[i:i + 2]
    if len(a) == 3 and a[0] == 'build':
        build(a[1], a[2], key, cert)
    elif len(a) == 2 and a[0] == 'names':
        for p, n in sorted(short_names(walk(a[1])).items()):
            print('%-12s %s' % (n, p))
    else:
        sys.exit(__doc__ if __doc__ else 'mkfw.py build <from> <to> [--key k --cert c]')


if __name__ == '__main__':
    main()
