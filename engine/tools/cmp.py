# cmp.py — compare the output of a Fid program with the output of the same
# checks written for Node, line by line (the engine's host tests, Phase 0).
#
#   python -I -B cmp.py <fid output> <node output> [--skip WORD]...
#
# Lines holding one of the --skip words are left out of both (timings).
# Exit 0 when every remaining line is equal.
import sys


def main():
    args = sys.argv[1:]
    skips = []
    files = []
    i = 0
    while i < len(args):
        if args[i] == '--skip':
            skips.append(args[i + 1])
            i += 2
        else:
            files.append(args[i])
            i += 1
    if len(files) != 2:
        print(__doc__)
        return 2
    a = open(files[0], encoding='utf-8', errors='replace').read().replace('\r\n', '\n').split('\n')
    b = open(files[1], encoding='utf-8', errors='replace').read().replace('\r\n', '\n').split('\n')
    while a and a[-1] == '':
        a.pop()
    while b and b[-1] == '':
        b.pop()
    a = [x for x in a if not any(w in x for w in skips)]
    b = [x for x in b if not any(w in x for w in skips)]
    bad = 0
    n = max(len(a), len(b))
    for k in range(n):
        x = a[k] if k < len(a) else '(no line)'
        y = b[k] if k < len(b) else '(no line)'
        if x != y:
            bad += 1
            print('line %d differs\n   fid : %s\n   node: %s' % (k + 1, x[:300], y[:300]))
    print('%d lines compared, %d differ' % (n, bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
