#!/usr/bin/env python3
# mkusers.py — a test disk with users on it, as the kernel's `user add` writes
# them (kernel/perm.fd): the users' file USERS.A in the root, and the
# folders USERS, USERS\SHARED and each user's own.
#
# Usage: mkusers.py <image> [name:passphrase:A|U[:rounds] ...]
#   A name is one to eight letters and digits; A an administrator, U a user;
#   rounds (300 unless said) is the count of rounds of the key's derivation.
# With no users the image has only a README (and no login at boot).
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fat32 import Fat32Volume  # noqa: E402

TOTAL = 131072          # sectors: 64 MB


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    image = sys.argv[1]
    volume = Fat32Volume(TOTAL, sectors_per_cluster=1)
    volume.add_file(volume.root, 'README.TXT',
                    b"Fides OS test disk with users (FAT32, no partition table)\n\nMade by scripts/mkusers.py.\n")
    lines = []
    for spec in sys.argv[2:]:
        parts = spec.split(':')
        if len(parts) < 3:
            sys.exit('a user is name:passphrase:A|U[:rounds]: %r' % spec)
        name, password, flag = parts[0], parts[1], parts[2]
        rounds = int(parts[3]) if len(parts) > 3 else 300
        if not (1 <= len(name) <= 8 and name.isalnum()) or flag not in 'AU':
            sys.exit('a user is name:passphrase:A|U[:rounds]: %r' % spec)
        name = name.upper()
        salt = hashlib.sha256(b'fides-test-salt-' + name.encode()).digest()[:16]
        key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, rounds)
        lines.append('%s %d %s %s %s' % (name, rounds, salt.hex(), key.hex(), flag))
    if lines:
        volume.add_file(volume.root, 'USERS.A', ('FIDESUSERS 1\n' + '\n'.join(lines) + '\n#end\n').encode())
        users = volume.mkdir(volume.root, 'USERS')
        volume.mkdir(users, 'SHARED')
        for spec in sys.argv[2:]:
            volume.mkdir(users, spec.split(':')[0].upper())
    with open(image, 'wb') as f:
        f.write(volume.finish())
    print('%s: %d MB, FAT32, %d clusters; README.TXT, USERS.A (%d users)' % (
        image, TOTAL * 512 // (1 << 20), volume.clusters, len(lines)))


if __name__ == '__main__':
    main()
