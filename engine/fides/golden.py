# golden.py — what the host's reader makes of a page, in the form the program
# epage says it in Fides OS (engine/fides/epage.fd): for the suite's case
# `epage` to hold.
#
#   python -I -B engine/fides/golden.py <page.html> [--shown N]
#
# The page is read as the volume would hold it (its lines ending in LF: the
# suite's case writes it so), given to tools/htmldump.exe (the engine's
# reader on the host: engine/pagedump.fd writes the lines), and of what that
# writes there are said: how many lines, how many bytes, and two prints of
# the bytes, made as epage makes them. The reader is one code, built two
# ways: the numbers must be the same there.
#
# What is printed is the text of the case's checks:
#   has:epage: EPAGE.HTM: <bytes> bytes
#   has:epage: <lines> lines, <bytes> bytes of them; their print <16 hex digits> <16 hex digits>
#   has:<the first lines, each after "epage: ">   (--shown, 0 for none)

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)
NAME = 'EPAGE.HTM'
SHOWN = 14
WORD = (1 << 64) - 1


def turn(h, k, keep):
    """The word turned k bits to the left, as epage does it (no bit pushed
    out: the top k are kept off before the shift and come back below)."""
    return (((h & keep) << k) | (h >> (64 - k))) & WORD


def print_of(data, a):
    """As epage's print_of: shifts and exclusive ors only (the program's
    arithmetic stops it on an unsigned product from 2^63 up)."""
    h = a
    for u in data:
        h = turn(h, 5, 0x07FFFFFFFFFFFFFF)
        h ^= u
        h ^= h >> 13
        h = turn(h, 3, 0x1FFFFFFFFFFFFFFF)
        h ^= h >> 7
    return h


def main():
    args = sys.argv[1:]
    shown = SHOWN
    if '--shown' in args:
        i = args.index('--shown')
        shown = int(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        return 2
    page = args[0]
    with open(page, 'rb') as f:
        data = f.read().replace(b'\r\n', b'\n')
    tool = os.path.join(ENGINE, 'build', 'htmldump.exe')
    if not os.path.exists(tool):
        print('golden.py: no %s: build it first (engine/README.md: tools/buildtool.py %s htmldump)'
              % (tool, 'the compiler'))
        return 1
    work = tempfile.mkdtemp(prefix='epage-golden-')
    try:
        copy = os.path.join(work, NAME)
        with open(copy, 'wb') as f:
            f.write(data)
        r = subprocess.run([tool, copy], capture_output=True)
    finally:
        subprocess.run([sys.executable, '-I', '-c',
                        'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)', work])
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode('utf-8', 'replace'))
        print('golden.py: the host\'s reader ended with %d' % r.returncode)
        return 1
    dump = r.stdout.replace(b'\r\n', b'\n')
    if dump.endswith(b'\r'):
        dump = dump[:-1]
    lines = dump.count(b'\n')
    print('has:epage: %s: %d bytes' % (NAME, len(data)))
    print('has:epage: %d lines, %d bytes of them; their print %016x %016x'
          % (lines, len(dump),
             print_of(dump, 0x9E3779B97F4A7C15),
             print_of(dump, 0x2545F4914F6CDD1D)))
    for text in dump.decode('ascii', 'replace').split('\n')[:shown]:
        if text != '':
            print('has:epage: ' + text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
