#!/usr/bin/env python3
# kernel-map.py — the kernel's own memory, read from its one table of it.
#
#   python3 scripts/kernel-map.py header <file.h>    the table as C, for the loader
#   python3 scripts/kernel-map.py check              the table is whole
#
# kernel/boot.fd says where the kernel's own tables, image and buffers are
# (boot_region_start, boot_region_end and boot_region_name: the regions from
# the lowest up, each [start, end)). The loader has to know the same before
# the kernel runs: whether the firmware still holds memory inside any of it,
# and where the kernel's image must end. So that the two cannot differ, this
# reads that table and writes it for the loader (boot/efi/loader.c).
# scripts/build-efi.sh runs it before the loader is compiled, and the loader
# is not compiled without what it wrote.
#
# A number in the table is written there, or is a constant of
# kernel/layout.fd (LM_*) that is a plain number there.
import re
import sys

ROOT = __file__.rsplit('scripts', 1)[0] if 'scripts' in __file__ else './'
if not ROOT:
    ROOT = './'


def fail(why):
    sys.stderr.write('kernel-map: %s\n' % why)
    sys.exit(1)


def layout_consts(path):
    """Every `pub const LM_NAME: i64 = <a plain number>;` of kernel/layout.fd"""
    consts = {}
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = re.match(r'\s*pub\s+const\s+(LM_\w+)\s*:\s*i64\s*=\s*(0[xX][0-9A-Fa-f]+|\d+)\s*;', line)
            if m:
                consts[m.group(1)] = int(m.group(2), 0)
    return consts


def number(token, consts, where):
    token = token.strip()
    if re.fullmatch(r'0[xX][0-9A-Fa-f]+|\d+', token):
        return int(token, 0)
    m = re.fullmatch(r'(LM_\w+)', token)
    if m and m.group(1) in consts:
        return consts[m.group(1)]
    fail('%s is not a plain number nor a constant of kernel/layout.fd that is one (in %s)'
         % (token, where))


def function_body(source, name):
    m = re.search(r'fn %s\(n: i64\) -> i64 \{\n(.*?)\n\}' % name, source, re.S)
    if not m:
        fail('%s(n) not found in kernel/boot.fd' % name)
    return m.group(1)


def read_table(boot_fd, layout_fd):
    consts = layout_consts(layout_fd)
    with open(boot_fd, encoding='utf-8', errors='replace') as f:
        source = f.read()
    m = re.search(r'const BOOT_REGIONS: i64 = (\d+);', source)
    if not m:
        fail('BOOT_REGIONS not found in kernel/boot.fd')
    count = int(m.group(1))
    starts = function_body(source, 'boot_region_start')
    ends = function_body(source, 'boot_region_end')
    names = function_body(source, 'boot_region_name')
    m = re.search(r'^\s*return ([^;]+);\s*(//.*)?$', starts, re.M)
    last_start = m.group(1) if m else None
    m = re.search(r'^\s*return ([^;]+);\s*(//.*)?$', ends, re.M)
    last_end = m.group(1) if m else None
    m = re.search(r'^\s*return "([^"]*)" as i64;', names, re.M)
    last_name = m.group(1) if m else None
    if last_start is None or last_end is None or last_name is None:
        fail('a last region (a plain return) is missing in kernel/boot.fd')
    by_number = {n: {} for n in range(count)}
    for what, body in (('start', starts), ('end', ends)):
        found = re.findall(r'if n == (\d+) \{ return ([^;]+); \}', body)
        for k, value in found:
            k = int(k)
            if k not in by_number:
                fail('region %d in boot_region_%s is not below BOOT_REGIONS (%d)' % (k, what, count))
            if k == count - 1:
                fail('region %d is written twice in boot_region_%s: the last one is the plain return'
                     % (k, what))
            by_number[k][what] = number(value, consts, 'boot_region_%s' % what)
    for k, value in re.findall(r'if n == (\d+) \{ return "([^"]*)" as i64; \}', names):
        by_number[int(k)]['name'] = value
    by_number[count - 1] = {'start': number(last_start, consts, 'boot_region_start'),
                            'end': number(last_end, consts, 'boot_region_end'),
                            'name': last_name}
    regions = []
    for n in range(count):
        r = by_number[n]
        if 'start' not in r or 'end' not in r or 'name' not in r:
            fail('region %d has no %s in kernel/boot.fd'
                 % (n, ' or '.join(w for w in ('start', 'end', 'name') if w not in r)))
        if r['end'] <= r['start']:
            fail('region %d (%s) ends where it begins or before: %#x, %#x' % (n, r['name'], r['start'], r['end']))
        if regions and r['start'] < regions[-1][1]:
            fail('region %d begins at %#x, inside region %d, which ends at %#x'
                 % (n, r['start'], n - 1, regions[-1][1]))
        regions.append((r['start'], r['end'], r['name'], n))
    return regions


def find(regions, name):
    for r in regions:
        if r[2] == name:
            return r
    fail('no region is named "%s" in kernel/boot.fd' % name)


def write_header(path, regions):
    image = find(regions, 'kernel image')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('/* Made by scripts/kernel-map.py from kernel/boot.fd and kernel/layout.fd:\n'
                ' * do not edit. The kernel\'s own memory, the lowest region first: each one\n'
                ' * [start, end) and its name, as kernel/boot.fd says, and the place of the\n'
                ' * kernel\'s image: where it is loaded and where it must have ended. */\n')
        f.write('#define KERNEL_REGIONS %d\n' % len(regions))
        f.write('#define KERNEL_IMAGE_LOAD %#xULL\n' % image[0])
        f.write('#define KERNEL_IMAGE_END %#xULL\n' % image[1])
        f.write('#define KERNEL_FIXED_END %#xULL\n' % regions[-1][1])
        f.write('static const struct {\n'
                '    uint64_t start, end;\n'
                '    const char *name;\n'
                '} kernel_regions[KERNEL_REGIONS] = {\n')
        for start, end, name, n in regions:
            f.write('    { %#xULL, %#xULL, "%s" },\n' % (start, end, name))
        f.write('};\n')


def main(argv):
    if len(argv) == 3 and argv[1] == 'header':
        write_header(argv[2], read_table(ROOT + 'kernel/boot.fd', ROOT + 'kernel/layout.fd'))
        return 0
    if len(argv) == 2 and argv[1] == 'check':
        regions = read_table(ROOT + 'kernel/boot.fd', ROOT + 'kernel/layout.fd')
        for start, end, name, n in regions:
            print('  %2d  %#010x - %#010x  %s' % (n, start, end, name))
        print('kernel-map: %d regions, whole' % len(regions))
        return 0
    sys.stderr.write('usage: kernel-map.py header <file.h> | check\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
