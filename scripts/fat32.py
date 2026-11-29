"""fat32.py — build a FAT32 volume in memory, for the disk images the scripts
make (scripts/mkdisk.py, scripts/mkusb.py). Nothing here needs mkfs.vfat
or any other tool.

The volume has 512-byte sectors and its root directory at cluster 2. Files
may sit in directories below the root, with 8.3 names; long names are not
written.

    vol = Fat32Volume(total_sectors=131072, hidden_sectors=2048)
    efi = vol.mkdir(vol.root, "EFI")
    boot = vol.mkdir(efi, "BOOT")
    vol.add_file(boot, "BOOTX64.EFI", data)
    image = vol.finish()
"""
import struct

SECTOR = 512
END = 0x0FFFFFFF            # the last cluster of a chain
DATE = ((2026 - 1980) << 9) | (1 << 5) | 1     # 2026-01-01, as directories keep it


def fat_name(name):
    """An 8.3 name as it is on the disk: upper case, padded with spaces."""
    base, _, ext = name.upper().partition('.')
    if not base or len(base) > 8 or len(ext) > 3 or '.' in ext:
        raise ValueError('not an 8.3 name: %r' % name)
    return (base.ljust(8) + ext.ljust(3)).encode('ascii')


class Directory:
    """A directory: its chain of clusters, and the entries to write into it."""

    def __init__(self, first, count, parent):
        self.first = first
        self.count = count
        self.entries = [
            ('.', first, 0, 'dot'),         # itself
            ('..', parent, 0, 'dot'),      # where it is (0 for the root's children)
        ]

    def add(self, name, first, size, is_dir=False):
        self.entries.append((fat_name(name), first, 0 if is_dir else size, is_dir))


class Fat32Volume:
    def __init__(self, total_sectors, sectors_per_cluster=1, reserved=32, fats=1,
                 hidden_sectors=0, label='FIDES OS'):
        self.total_sectors = total_sectors
        self.spc = sectors_per_cluster
        self.reserved = reserved
        self.fats = fats
        self.hidden = hidden_sectors
        self.label = label.ljust(11)[:11]
        self.cluster = SECTOR * sectors_per_cluster

        # The FAT holds an entry per cluster, itself included
        spf = 1
        while True:
            count = total_sectors - reserved - fats * spf
            need = (count + 2 + 127) // 128
            if need <= spf:
                break
            spf = need
        self.spf = spf
        self.data_sector = reserved + fats * spf
        self.clusters = (total_sectors - self.data_sector) // self.spc
        if self.clusters < 65525:
            raise ValueError('fewer than 65525 clusters: not a FAT32 by the specification')
        self.data = bytearray(total_sectors * SECTOR)
        self.fat = [0] * (self.clusters + 2)
        self.fat[0] = 0x0FFFFFF8            # the media descriptor, and the end mark
        self.fat[1] = END
        self.next_cluster = 3               # cluster 2 is the root directory's
        self.fat[2] = END
        self.root = Directory(2, 1, 0)
        self.directories = [self.root]

    # ─── clusters ────────────────────────────────────────────────────────

    def _alloc(self, nbytes):
        """A chain of clusters for `nbytes`: the first cluster, and how many."""
        count = max(1, -(-nbytes // self.cluster))
        first = self.next_cluster
        for i in range(count):
            self.fat[first + i] = first + i + 1 if i + 1 < count else END
        self.next_cluster += count
        if self.next_cluster > self.clusters:
            raise ValueError('the files do not fit')
        return first, count

    def _write(self, first, count, content):
        """Write into a chain, cluster by cluster, zero-padded."""
        for i in range(count):
            at = (self.data_sector + (first + i - 2) * self.spc) * SECTOR
            part = content[i * self.cluster:(i + 1) * self.cluster]
            self.data[at:at + len(part)] = part

    # ─── the tree ─────────────────────────────────────────────────────────

    def mkdir(self, parent, name):
        """A directory `name` in `parent` (one mkdir returned, or the root)."""
        first, count = self._alloc(self.cluster)
        directory = Directory(first, count, parent.first)
        self.directories.append(directory)
        parent.add(name, first, 0, is_dir=True)
        return directory

    def add_file(self, parent, name, content):
        """A file `name` holding `content`, in `parent`. Returns its first cluster."""
        first, count = self._alloc(len(content))
        self._write(first, count, content)
        parent.add(name, first, len(content))
        return first

    def set_label(self, label):
        self.label = label.ljust(11)[:11]

    # ─── the volume ───────────────────────────────────────────────────────

    def _flush_directories(self):
        self.root.entries.append((self.label.encode('ascii'), 0, 0, 'label'))
        for directory in self.directories:
            raw = bytearray()
            # A directory entry, 32 bytes: the name, attributes, and what
            # the file is (7 fields of 2 bytes between the 3 single bytes
            # and the size of 4)
            for name, first, size, kind in directory.entries:
                if kind == 'dot':
                    raw += struct.pack('<11sBBBHHHHHHHI', name.ljust(11).encode('ascii'),
                                       0x10, 0, 0, 0, 0, 0, first >> 16, 0, DATE,
                                       first & 0xFFFF, 0)
                elif kind == 'label':
                    raw += struct.pack('<11sB', name, 0x08)
                else:
                    raw += struct.pack('<11sBBBHHHHHHHI', name, 0x10 if kind else 0x20,
                                       0, 0, 0, 0, 0, first >> 16, 0, DATE,
                                       first & 0xFFFF, size)
            if len(raw) > directory.count * self.cluster:
                raise ValueError('a directory has more entries than its clusters hold')
            self._write(directory.first, directory.count, raw)

    def finish(self):
        """The whole volume: boot sectors, FATs, directories, files."""
        self._flush_directories()
        boot = bytearray(SECTOR)
        boot[0:3] = b'\xEB\x3C\x90'
        boot[3:11] = b'MSDOS5.0'
        struct.pack_into('<HBHBHB', boot, 11, SECTOR, self.spc, self.reserved, self.fats, 0, 0)
        # Media descriptor (1), the FAT12/16 size (2), sectors a track (2),
        # heads (2), hidden sectors (4), the total of sectors (4)
        struct.pack_into('<BHHHII', boot, 21, 0xF8, 0, 63, 255, self.hidden, self.total_sectors)
        struct.pack_into('<IHHIHH', boot, 36, self.spf, 0, 0, 2, 1, 6)
        boot[64] = 0x80
        boot[66] = 0x29
        struct.pack_into('<I', boot, 67, 0x46494445)           # "FIDE"
        boot[71:82] = self.label.encode('ascii')
        boot[82:90] = b'FAT32   '
        boot[510:512] = b'\x55\xAA'

        fsinfo = bytearray(SECTOR)
        fsinfo[0:4] = b'RRaA'
        struct.pack_into('<I', fsinfo, 492, self.clusters - (self.next_cluster - 2))
        fsinfo[506:510] = b'rrAa'

        out = bytearray(self.total_sectors * SECTOR)
        out[0:SECTOR] = boot
        out[SECTOR:2 * SECTOR] = fsinfo
        out[6 * SECTOR:7 * SECTOR] = boot                # the backup boot sector
        out[7 * SECTOR:8 * SECTOR] = fsinfo
        fat_bytes = struct.pack('<%dI' % len(self.fat), *self.fat)
        for copy in range(self.fats):
            at = (self.reserved + copy * self.spf) * SECTOR
            out[at:at + len(fat_bytes)] = fat_bytes
        out[self.data_sector * SECTOR:] = self.data[self.data_sector * SECTOR:]
        return out
