"""fattwin.py — the Python twin of the FAT32 file writer as kernel/vfs.fd has
it since December 12, 2026, statement for statement, over a simulated disk;
and the writer as it was, ported the same way, to compare with. What is
checked after each scenario, by a reader of its own that follows the chain
of every file from its entry: the file reads back as it was written; its
chain is as long as the file, ends with the end mark, and no cluster is in
two files; every cluster not in a file is free; the copies of the FAT say
the same; and (when nothing else was asked) the chain is the one the writer
as it was made. Covered: cluster sizes 512 to 4096 bytes, one and two
copies of the FAT, pieces of 1 to 65536 bytes, files of 0 bytes to 1 MB,
a volume with holes in it, a write ended half-way (abort), a volume too
small (full), data from the kernel's own memory and from pages of the
pool, and the case where the pool gave no page for the FAT's sector. Then
a volume filled to its last cluster with a file taken away: the look for a
free cluster over the whole FAT (as it was) refuses a file that fits, the
look bounded to the volume's clusters (fat_cluster_limit) writes it.
Run: python -B scripts/tests/fattwin.py (about three minutes)."""
# Run: python -B scripts/tests/fattwin.py

import random

SECTOR = 512
EOC = 0x0FFFFFFF


class Mem:
    """What is written, as the kernel sees it: bytes at an address (slices by absolute address)."""

    def __init__(self, content, addr):
        self.c = content
        self.addr = addr

    def __getitem__(self, key):
        return self.c[key.start - self.addr:key.stop - self.addr]

    def __len__(self):
        return len(self.c)


class Disk:
    """A FAT32 volume: reserved sectors, nfats copies of the FAT, then the data region."""

    def __init__(self, sectors, spc, nfats=1, reserved=32):
        self.spc = spc
        self.nfats = nfats
        self.reserved = reserved
        self.spf = 128                      # 16384 entries: enough for the tests
        self.first_data = reserved + nfats * self.spf
        self.clusters = (sectors - self.first_data) // spc
        assert self.clusters < self.spf * SECTOR // 4
        # fat_cluster_limit: the first cluster that is not the volume's
        self.limit = 2 + max(0, (sectors - self.first_data) // spc)
        self.sectors = sectors
        self.img = bytearray(sectors * SECTOR)
        for copy in range(nfats):
            self.set(copy, 0, 0x0FFFFFF8)
            self.set(copy, 1, 0x0FFFFFFF)
            # the root directory's first cluster: taken
            self.set(copy, 2, EOC)
        self.reads = 0
        self.writes = 0
        self.commands = 0
        self.fail_next_writes = 0
        self.refused = 0                 # writes past what is mounted

    def set(self, copy, c, v):
        off = (self.reserved + copy * self.spf) * SECTOR + c * 4
        self.img[off:off + 4] = v.to_bytes(4, "little")

    def read(self, lba):
        self.reads += 1
        return bytes(self.img[lba * SECTOR:(lba + 1) * SECTOR])

    def write(self, lba, data):
        if lba < 0 or lba >= self.sectors:          # blk_mounted_write
            self.refused += 1
            return -1
        if self.fail_next_writes > 0:
            self.fail_next_writes -= 1
            return -1
        self.writes += 1
        self.img[lba * SECTOR:(lba + 1) * SECTOR] = data
        return 0

    def write_many(self, lba, data):
        """One command of the disk: count sectors (blk_mounted_write_many)."""
        count = len(data) // SECTOR
        if lba < 0 or lba + count > self.sectors:   # blk_mounted_write_many
            self.refused += 1
            return -1
        if self.fail_next_writes > 0:
            self.fail_next_writes -= 1
            return -1
        self.commands += 1
        self.img[lba * SECTOR:(lba + count) * SECTOR] = data
        return 0


class Writer:
    """The writer's state and functions, as in the file. `new` picks the code as it is or as it was."""

    def __init__(self, disk, new=True, page=True, direct_below=0x80000000, bound=None):
        self.d = disk
        self.new = new
        self.bound = new if bound is None else bound
        self.page = bytearray(SECTOR) if (new and page) else None
        self.direct_below = direct_below
        self.fat_buf = bytearray(SECTOR)
        self.cluster_buf = bytearray(4096)
        self.hint = 2
        self.entries = []                    # the directory: (first, length)
        self.begin()
        self.fat_sec = -1
        self.fat_from = 128
        self.fat_to = -1
        self.aborts = 0

    # ── the FAT as every code path sees it ──────────────────────────────────
    def read_fat(self, c):
        sec = self.d.reserved + c * 4 // SECTOR
        self.fat_buf[:] = self.d.read(sec)
        return int.from_bytes(self.fat_buf[c * 4 % SECTOR:c * 4 % SECTOR + 4], "little") & 0x0FFFFFFF

    def write_fat(self, c, value):
        if self.new:
            self.fat_forget()
        for copy in range(self.d.nfats):
            sec = self.d.reserved + c * 4 // SECTOR + copy * self.d.spf
            self.fat_buf[:] = self.d.read(sec)
            off = c * 4 % SECTOR
            self.fat_buf[off:off + 4] = (value & 0x0FFFFFFF).to_bytes(4, "little")
            if self.d.write(sec, self.fat_buf) != 0:
                return -1
        return 0

    def find_free(self):
        d = self.d
        tries = 0
        while tries < 2:
            sec = d.reserved
            i = 0
            if tries == 0:
                sec = d.reserved + self.hint * 4 // SECTOR
                i = self.hint * 4 % SECTOR
            while sec < d.reserved + d.spf:
                self.fat_buf[:] = d.read(sec)
                while i < SECTOR:
                    if int.from_bytes(self.fat_buf[i:i + 4], "little") == 0:
                        c = ((sec - d.reserved) * SECTOR + i) // 4
                        if c >= 2 and (not self.bound or c < d.limit):
                            self.hint = c + 1
                            return c
                    i += 4
                i = 0
                sec += 1
            tries += 1
            self.hint = 2
        return -1

    def csize(self):
        return self.d.spc * SECTOR

    def whole_cluster(self, c, buf):
        first = (c - 2) * self.d.spc + self.d.first_data
        for i in range(self.d.spc):
            if self.d.write(first + i, bytes(buf[i * SECTOR:(i + 1) * SECTOR])) != 0:
                return -1
        return 0

    def free_chain(self, first):
        c, guard = first, 0
        while 2 <= c < 0x0FFFFFF8 and guard < 65536:
            nxt = self.read_fat(c)
            self.write_fat(c, 0)
            c = nxt
            guard += 1

    # ── the writer as it was ────────────────────────────────────────────────
    def old_write(self, data, at0, length):
        csize = self.csize()
        at = 0
        while at < length:
            if self.hold == 0:
                c = self.find_free()
                if c < 2:
                    return -1
                if self.write_fat(c, EOC) != 0:
                    return -1
                if self.last >= 2:
                    if self.write_fat(self.last, c) != 0:
                        return -1
                if self.first == 0:
                    self.first = c
                self.last = c
            take = min(csize - self.hold, length - at)
            self.cluster_buf[self.hold:self.hold + take] = data[at0 + at:at0 + at + take]
            self.hold += take
            self.length += take
            at += take
            if self.hold == csize:
                if self.whole_cluster(self.last, self.cluster_buf) != 0:
                    return -1
                self.hold = 0
        return 0

    # ── the writer as it is ─────────────────────────────────────────────────
    def fat_flush(self):
        if self.page is None or self.fat_sec < 0:
            return 0
        if self.fat_from <= self.fat_to:
            for copy in range(self.d.nfats):
                sec = self.fat_sec + copy * self.d.spf
                if copy == 0:
                    if self.d.write(sec, self.page) != 0:
                        return -1
                else:
                    self.fat_buf[:] = self.d.read(sec)
                    for i in range(self.fat_from, self.fat_to + 1):
                        self.fat_buf[i * 4:i * 4 + 4] = self.page[i * 4:i * 4 + 4]
                    if self.d.write(sec, self.fat_buf) != 0:
                        return -1
        self.fat_from, self.fat_to = 128, -1
        return 0

    def fat_forget(self):
        self.fat_sec, self.fat_from, self.fat_to = -1, 128, -1

    def fat_set(self, c, value):
        if self.page is None:
            return self.write_fat(c, value)
        sec = self.d.reserved + c // 128
        if sec != self.fat_sec:
            if self.fat_flush() != 0:
                return -1
            self.fat_sec = -1
            self.page[:] = self.d.read(sec)
            self.fat_sec = sec
        at = c % 128
        self.page[at * 4:at * 4 + 4] = (value & 0x0FFFFFFF).to_bytes(4, "little")
        if at < self.fat_from:
            self.fat_from = at
        if at > self.fat_to:
            self.fat_to = at
        return 0

    def alloc_run(self, want):
        if self.fat_flush() != 0:
            return -1
        c = self.find_free()
        if c < 2:
            return -1
        if self.page is not None:
            self.fat_sec = self.d.reserved + c // 128
            self.page[:] = self.fat_buf
        most = min(128 - c % 128, want)
        if self.bound:
            most = min(most, self.d.limit - c)
        n = 0
        while n < most:
            if self.page is not None:
                entry = int.from_bytes(self.page[(c + n) % 128 * 4:(c + n) % 128 * 4 + 4], "little")
            else:
                entry = self.read_fat(c + n)
            if entry != 0:
                break
            n += 1
        i = 0
        while i + 1 < n:
            if self.fat_set(c + i, c + i + 1) != 0:
                return -1
            i += 1
        if self.fat_set(c + n - 1, EOC) != 0:
            return -1
        if self.first == 0:
            self.first = c
        else:
            if self.fat_set(self.last, c) != 0:
                return -1
        self.last = c + n - 1
        self.hint = c + n
        self.run, self.run_left = c, n
        return 0

    def write_run(self, cluster, count, buf, at0):
        left = count * self.d.spc
        lba = (cluster - 2) * self.d.spc + self.d.first_data
        at = 0
        while left > 0:
            n = min(left, 64)
            if self.d.write_many(lba, bytes(buf[at0 + at * SECTOR:at0 + at * SECTOR + n * SECTOR])) != 0:
                return -1
            lba += n
            at += n
            left -= n
        return 0

    def new_write(self, data, at0, length):
        csize = self.csize()
        at = 0
        while at < length:
            if self.hold > 0:
                take = min(csize - self.hold, length - at)
                self.cluster_buf[self.hold:self.hold + take] = data[at0 + at:at0 + at + take]
                self.hold += take
                self.length += take
                at += take
                if self.hold == csize:
                    if self.whole_cluster(self.last, self.cluster_buf) != 0:
                        return -1
                    self.hold = 0
            unit = 4096 // csize
            if at0 < self.direct_below:
                unit = (length - at) // csize
            while self.hold == 0 and (length - at) >= csize:
                if self.run_left == 0:
                    if self.alloc_run((length - at) // csize) != 0:
                        return -1
                n = min(self.run_left, (length - at) // csize, unit)
                if at0 >= self.direct_below:
                    self.cluster_buf[0:n * csize] = data[at0 + at:at0 + at + n * csize]
                    if self.write_run(self.run, n, self.cluster_buf, 0) != 0:
                        return -1
                else:
                    if self.write_run(self.run, n, data, at0 + at) != 0:
                        return -1
                self.length += n * csize
                at += n * csize
                self.run += n
                self.run_left -= n
            if self.hold == 0 and at < length:
                if self.alloc_run(1) != 0:
                    return -1
                self.run_left = 0
                self.cluster_buf[0:length - at] = data[at0 + at:at0 + length]
                self.hold = length - at
                self.length += length - at
                at = length
        return self.fat_flush() if self.new else 0

    # ── what the callers call ───────────────────────────────────────────────
    def begin(self):
        self.first, self.last, self.length, self.hold = 0, 0, 0, 0
        self.run, self.run_left = 0, 0

    def write(self, data, at0, length):
        assert at0 == data.addr or at0 > data.addr
        return self.new_write(data, at0, length) if self.new else self.old_write(data, at0, length)

    def data_end(self):
        if self.fat_flush() != 0:
            return -1
        if self.hold > 0:
            for i in range(self.hold, self.csize()):
                self.cluster_buf[i] = 0
            if self.whole_cluster(self.last, self.cluster_buf) != 0:
                return -1
            self.hold = 0
        return 0

    def end(self):
        """The entry made: 0, or -1 (as fat_dir_add's answer would be)."""
        if self.new:
            if self.data_end() != 0:
                return -1
        else:
            if self.hold > 0:
                for i in range(self.hold, self.csize()):
                    self.cluster_buf[i] = 0
                if self.whole_cluster(self.last, self.cluster_buf) != 0:
                    return -1
                self.hold = 0
        self.entries.append((self.first, self.length))
        return 0

    def abort(self):
        if self.new:
            self.fat_flush()
        if self.first >= 2:
            self.free_chain(self.first)
        self.begin()
        self.aborts += 1

    def create_file(self, data, at0, length):
        self.begin()
        if self.write(data, at0, length) != 0:
            self.abort()
            return -1
        if self.end() != 0:
            self.abort()
            return -1
        return 0


def check(w, files):
    """The reader of its own: every file by its chain; the FAT's other clusters free; the copies equal."""
    d = w.d
    used = [2]
    for (first, length), content in zip(w.entries, files):
        want = (length + w.csize() - 1) // w.csize()
        if want == 0:
            assert first == 0, "an empty file was given clusters"
            continue
        c, n, at = first, 0, 0
        got = bytearray()
        while True:
            entry = int.from_bytes(d.img[d.reserved * SECTOR + c * 4:d.reserved * SECTOR + c * 4 + 4], "little") & 0x0FFFFFFF
            first_lba = (c - 2) * d.spc + d.first_data
            got += d.img[first_lba * SECTOR:(first_lba + d.spc) * SECTOR]
            used.append(c)
            n += 1
            if entry >= 0x0FFFFFF8:
                break
            assert 2 <= entry < 2 + d.clusters, "a link out of the volume"
            c = entry
        assert n == want, "the chain has %d clusters, the file %d" % (n, want)
        assert bytes(got[:length]) == content, "the file reads back different"
        assert not any(got[length:]), "the last cluster's rest is not blank"
    assert len(set(used)) == len(used), "a cluster in two files"
    for c in range(2, 2 + d.clusters):
        entry = int.from_bytes(d.img[d.reserved * SECTOR + c * 4:d.reserved * SECTOR + c * 4 + 4], "little")
        assert (entry == 0) == (c not in used), "cluster %d is %s on the disk" % (c, "free" if entry else "taken")
    for copy in range(1, d.nfats):
        a = d.img[d.reserved * SECTOR:(d.reserved + 1) * SECTOR]
        b = d.img[(d.reserved + copy * d.spf) * SECTOR:(d.reserved + copy * d.spf + d.spf) * SECTOR]
        assert a == b[:SECTOR], "the copies of the FAT differ (first sector)"
        fat = d.img[d.reserved * SECTOR:(d.reserved + d.spf) * SECTOR]
        assert fat == b, "the copies of the FAT differ"
    return len(used) - 1


def scenario(seed, spc, nfats, new, page, base, pieces, sizes, holes):
    rng = random.Random(seed)
    d = Disk(2048 + 32 * 4096 // spc * spc // 512 * 512 // 512 if False else 9000, spc, nfats)
    w = Writer(d, new=new, page=page, direct_below=0x80000000)
    files = []
    # holes: files made and taken away again, of sizes the free clusters then lack
    for _ in range(holes):
        n = rng.randrange(1, 40)
        w.begin()
        content = bytes(rng.randrange(256) for _ in range(n * w.csize() - rng.randrange(w.csize())))
        mem = Mem(content, base + 0x100)
        assert w.write(mem, base + 0x100, len(mem)) == 0
        assert w.end() == 0
    taken = len(w.entries)
    for _ in range(holes):
        first, _ = w.entries.pop(0)
        w.free_chain(first)
    w.hint = 2
    for size in sizes:
        content = bytes(rng.randrange(256) for _ in range(size))
        mem = Mem(content, base + 0x100)
        at0 = base + 0x100
        w.begin()
        at = 0
        while at < size:
            piece = min(rng.choice(pieces), size - at)
            if w.write(mem, at0 + at, piece) != 0:
                w.abort()
                break
            at += piece
        if at == size and w.end() == 0:
            files.append(content)
    check(w, files)
    return w, [f for f in w.entries], files


def main():
    total = 0
    tot = [0, 0]
    for spc in (1, 2, 4, 8):
        for nfats in (1, 2):
            for holes in (0, 6):
                for base in (0x1000, 0x100000000):
                    for page in (True, False):
                        w_new, entries_new, files = scenario(1212 + spc + nfats, spc, nfats, True, page, base,
                                                             [1, 3, 511, 512, 513, 1024, 4095, 4096, 4097, 16000, 65536],
                                                             [0, 1, 4095, 4096, 4097, 65536, 100003, 1048576], holes)
                        io_new, io_old = (w_new.d.reads, w_new.d.commands), None
                        w_old, entries_old, _ = scenario(1212 + spc + nfats, spc, nfats, False, False, base,
                                                         [1, 3, 511, 512, 513, 1024, 4095, 4096, 4097, 16000, 65536],
                                                         [0, 1, 4095, 4096, 4097, 65536, 100003, 1048576], holes)
                        assert entries_new == entries_old, (spc, nfats, holes, base, page, entries_new[:4], entries_old[:4])
                        assert w_new.hint == w_old.hint
                        assert bytes(w_new.d.img) == bytes(w_old.d.img), "the disk differs from the one the writer as it was makes"
                        tot[0] += io_new[0] + io_new[1]
                        tot[1] += w_old.d.reads + w_old.d.writes
                        total += 1
    print("the writer as it is and as it was: the same disk after %d scenarios; the disk was asked %d times by the new one, %d times by the old" % (total, tot[0], tot[1]))

    # A write ended half-way: everything given back
    for spc in (1, 4, 8):
        d = Disk(9000, spc, 2)
        w = Writer(d)
        for _ in range(5):
            w.begin()
            mem = Mem(bytes(range(256)) * 60, 0x1000)
            assert w.write(mem, 0x1000, len(mem)) == 0 and w.end() == 0
        before = bytes(d.img)
        w.begin()
        mem = Mem(bytearray(70000), 0x1000)
        assert w.write(mem, 0x1000, 33000) == 0
        w.abort()
        assert bytes(d.img) == before, "what an ended write took was not all given back"
    print("a write ended half-way (three cluster sizes): the disk as it was")

    # A full volume: refused, and nothing kept
    d = Disk(2000, 1, 1)          # 1840 clusters of 512 bytes: 3,000,000 bytes do not fit
    w = Writer(d)
    before = bytes(d.img)
    w.begin()
    mem = Mem(bytearray(5000000), 0x1000)
    assert w.write(mem, 0x1000, 3000000) == -1
    w.abort()
    assert bytes(d.img) == before, "a volume too small: the disk was changed"
    before = bytes(d.img)
    assert w.create_file(Mem(bytearray(3000000), 0x1000), 0x1000, 3000000) == -1
    assert bytes(d.img) == before
    print("a volume too small: refused, the disk as it was (the writer and a file made whole)")

    # A write that fails on the disk
    d = Disk(9000, 1, 2)
    w = Writer(d)
    d.fail_next_writes = 3
    w.begin()
    mem = Mem(bytearray(90000), 0x1000)
    assert w.write(mem, 0x1000, 60000) == -1
    d.fail_next_writes = 0
    w.abort()
    w.begin()
    mem = Mem(bytes(range(256)) * 300, 0x1000)
    assert w.write(mem, 0x1000, len(mem.c)) == 0 and w.end() == 0
    w.entries = w.entries[-1:]
    check(w, [mem.c])
    print("a write the disk refused: said so, then the next file is whole")

    # A volume filled to its last cluster, a file taken away, another written
    # into the room it left. The FAT has entries past the last cluster (its
    # size is in whole sectors): the look for a free cluster, which starts
    # after the last one given, meets them first. What a refused file wrote
    # into the clusters it gave back stays there, so what is compared is
    # the FAT and the root directory.
    def meta(d):
        return bytes(d.img[:(d.first_data + d.spc) * SECTOR])

    def fill(w):
        d = w.d
        files = []
        for k in range(19):
            size = 38 * 512 if k == 18 else 100 * 512      # with the root's cluster: one of the 1840 left
            content = bytes((i * 5 + k) & 0xFF for i in range(size))
            mem = Mem(content, 0x1000)
            w.begin()
            assert w.write(mem, 0x1000, size) == 0 and w.end() == 0
            files.append(content)
        content = bytes(512)                       # the volume's last cluster
        mem = Mem(content, 0x1000)
        w.begin()
        assert w.write(mem, 0x1000, 512) == 0 and w.end() == 0
        files.append(content)
        check(w, files)
        return files

    results = []
    for new, bound in ((False, False), (True, False), (False, True), (True, True)):
        d = Disk(2000, 1, 1)
        w = Writer(d, new=new, bound=bound)
        assert d.limit - 2 < d.spf * SECTOR // 4 - 2, "this FAT has no entries past the volume"
        files = fill(w)
        full = meta(d)
        w.begin()                                  # nothing more fits
        assert w.write(Mem(bytes(512), 0x1000), 0x1000, 512) == -1
        w.abort()
        assert meta(d) == full, "a refused write left something"
        first, _ = w.entries.pop(2)                # the third file: 100 clusters given back
        w.free_chain(first)
        del files[2]
        room = meta(d)
        nfiles = check(w, files)                   # 1739 clusters in the files that are left
        content = bytes((i * 3 + 7) & 0xFF for i in range(101 * 512))
        mem = Mem(content, 0x1000)
        w.begin()                                  # 101 clusters: more than was given back
        assert w.write(mem, 0x1000, len(mem)) == -1
        w.abort()
        assert meta(d) == room and check(w, files) == nfiles, "the refused file's clusters were not all given back"
        content = bytes((i * 3 + 7) & 0xFF for i in range(80 * 512))
        mem = Mem(content, 0x1000)
        w.begin()                                  # 80 clusters: they fit
        got = w.write(mem, 0x1000, len(mem))
        if got == 0:
            assert w.end() == 0
            files.append(content)
            check(w, files)
        else:
            assert got == -1
            w.abort()
            assert meta(d) == room and check(w, files) == nfiles
        results.append(got)
    assert results == [-1, -1, 0, 0], results
    print("a volume filled to its end, a file taken away, another written into its room (%d clusters): "
          "with the look over the whole FAT the file is refused, writer as it was and as it is; bounded to the volume's clusters it is written" % (80,))
    for new in (False, True):
        d = Disk(2000, 1, 1)
        w = Writer(d, new=new, bound=True)         # the look as the kernel has it now, under both writers
        files = fill(w)
        w.begin()
        assert w.write(Mem(bytes(512), 0x1000), 0x1000, 512) == -1
        w.abort()
        first, _ = w.entries.pop(2)
        w.free_chain(first)
        del files[2]
        # what does not fit (101 clusters, with or without a byte more) is given back whole; what fits is written
        nfiles = check(w, files)
        for size in (101 * 512, 100 * 512 + 1, 100 * 512, 99 * 512 + 1, 99 * 512, 80 * 512, 512, 0):
            room = meta(d)
            content = bytes((i * 3 + 7) & 0xFF for i in range(size))
            mem = Mem(content, 0x1000)
            w.begin()
            got = w.write(mem, 0x1000, size)
            if size <= 100 * 512:
                assert got == 0 and w.end() == 0, ("size %d" % size)
                if size:
                    files.append(content)
                check(w, files)
                first, _ = w.entries.pop()           # the file is taken away again (an empty one has no clusters)
                if size:
                    w.free_chain(first)
                    del files[-1]
            else:
                assert got == -1, ("size %d" % size)
                w.abort()
            assert meta(d) == room and check(w, files) == nfiles, ("size %d: the FAT is not as it was" % size)
        # from the start again (as after a mount): the same
        w.hint = 2
        content = bytes((i * 3 + 7) & 0xFF for i in range(100 * 512))
        mem = Mem(content, 0x1000)
        w.begin()
        assert w.write(mem, 0x1000, len(mem)) == 0 and w.end() == 0
        files.append(content)
        check(w, files)
    print("the same with the look among the volume's clusters, the writer as it was and as it is: the room is used, what does not fit is given back whole")

    # Files made from memory whole (cp), both kinds of memory
    for base in (0x1000, 0x100000000):
        d = Disk(4000, 1, 2)          # 3712 clusters for 1515
        w = Writer(d)
        files = []
        for size in (0, 1, 511, 512, 513, 4096, 70000, 700000):
            mem = Mem(bytes((i * 7 + size) & 0xFF for i in range(size)), base + 0x100)
            assert w.create_file(mem, base + 0x100, size) == 0
            files.append(mem.c)
        check(w, files)
    print("files made from memory whole, from both kinds of memory: as they were given")


main()
