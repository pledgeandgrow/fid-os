#!/usr/bin/env python3
# release.py — a new version of the kernel, as a web server gives it to the
# machines that look for it (kernel/update.fd: `update auto <address>`).
#
#   python scripts/release.py <key.pem> <cert.pem> <kernel.bin> <folder>
#
# signs the kernel (scripts/sign-efi.py: the version put in it is the day and
# the time, or FIDES_VERSION in the environment), cuts it into parts and
# writes into <folder>:
#
#   kernel-<version>.000, .001, ...   the parts, 256 KB each
#   LATEST.TXT                        version, size, part, name: what is out
#
# The folder is then put on any server that gives files over https. LATEST.TXT
# is to be put there last, once the parts are there. Nothing here has to be
# kept secret but the key, and the server need not be trusted: a machine takes
# only what is signed with the key its own kernel holds, and only a later
# version than its own.
import importlib.util
import os
import sys

PART = 262144

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('sign_efi', os.path.join(here, 'sign-efi.py'))
sign_efi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sign_efi)


def main():
    if len(sys.argv) != 5:
        sys.exit('usage: release.py <key.pem> <cert.pem> <kernel.bin> <folder>')
    key, cert, kernel, folder = sys.argv[1:]
    os.makedirs(folder, exist_ok=True)
    whole = os.path.join(folder, 'kernel.signed')
    sign_efi.sign_kernel(key, cert, kernel, whole)
    data = open(whole, 'rb').read()
    os.remove(whole)
    version = sign_efi.kernel_version(data)
    if version is None:
        sys.exit('%s has no place for a version: it was made before December 26, 2026' % kernel)
    name = 'kernel-' + version
    parts = [data[i:i + PART] for i in range(0, len(data), PART)]
    if len(parts) > 999:
        sys.exit('too many parts')
    for i, p in enumerate(parts):
        with open(os.path.join(folder, '%s.%03d' % (name, i)), 'wb') as f:
            f.write(p)
    with open(os.path.join(folder, 'LATEST.TXT'), 'w', newline='\n') as f:
        f.write('version %s\nsize %d\npart %d\nname %s\n' % (version, len(data), PART, name))
    print('%s: version %s, %d bytes in %d parts' % (folder, version, len(data), len(parts)))


if __name__ == '__main__':
    main()
