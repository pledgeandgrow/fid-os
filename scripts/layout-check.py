#!/usr/bin/env python3
# layout-check.py — overlap check for the fixed memory map in kernel/layout.fd.
# Every `pub const LM_NAME: i64 = 0xADDR;` line is a region start; the size is
# parsed from the trailing comment ("8 KB", "256 bytes", "48 x 4 bytes", "1 byte").
# A region overlaps when start + size passes the next region's start.
# Usage: python3 scripts/layout-check.py  (exit 1 on overlaps)
import re, sys

SIZE_RE = re.compile(
    r'pub\s+const\s+(LM_\w+)\s*:\s*i64\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*;[^\n/]*(?:\/\/\s*(.*))?')

def parse_size(comment):
    if not comment:
        return None
    m = re.match(r'\s*(\d+)\s*[×x]\s*(\d+)\s*bytes', comment)
    if m:
        return int(m.group(1)) * int(m.group(2))
    m = re.match(r'\s*(\d+)\s*KB', comment)
    if m:
        return int(m.group(1)) * 1024
    m = re.match(r'\s*(\d+)\s*bytes?\b', comment)
    if m:
        return int(m.group(1))
    m = re.match(r'\s*(\d+)\s*byte\b', comment)
    if m:
        return int(m.group(1))
    return None

regions = []
for line in open('kernel/layout.fd', encoding='utf-8', errors='replace'):
    m = SIZE_RE.search(line)
    if not m:
        continue
    name, addr, comment = m.group(1), m.group(2), m.group(3)
    regions.append((name, int(addr, 0), parse_size(comment), line.strip()))

regions.sort(key=lambda r: r[1])
bad = 0
unknown = 0
for i, (name, start, size, src) in enumerate(regions):
    if size is None:
        unknown += 1
        continue
    end = start + size
    # the next region anywhere after this one, not only the neighbour
    for nname, nstart, _n, _s in regions[i + 1:]:
        if nname.endswith(('_END', '_TOP')):
            continue
        if nstart >= start and nstart < end:
            print(f'overlap: {name} (0x{start:x}..0x{end - 1:x}) covers {nname} (0x{nstart:x})')
            bad += 1
            break
# duplicate addresses
seen = {}
for name, start, size, src in regions:
    marker = name.endswith(('_END', '_TOP'))
    if start in seen and not marker and not seen[start].endswith(('_END', '_TOP')):
        print(f'same address: {name} and {seen[start]} both at 0x{start:x}')
        bad += 1
    if not marker:
        seen[start] = name
print(f'layout-check: {len(regions)} regions, {unknown} without a documented size, '
      f'{bad} overlaps')
sys.exit(1 if bad else 0)
