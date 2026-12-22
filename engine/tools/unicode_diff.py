# unicode_diff.py — hold what unidump.fd says of every code point against
# two references.
#
#   python -I -B engine/tools/unicode_diff.py engine/build/unidump.txt engine/build/unidump_node.txt
#
# The identifier characters are held against the sets gen_unicode.py made the
# tables from: the same data, so this finds a fault of the tables' reading
# (the halves of the lookup, the six hex digits a code point, the twenty a
# line of the mapping: on December 17, 2026 the lookup stepped by eighteen
# and found no character), not of the data.
# The case mapping is held against Node's (unidump.js): a data base of its own.
#
# Exit 0 when every code point is as both references say.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_unicode  # noqa: E402  (isolated mode leaves the script's directory out of the path)


def main():
    a = sys.argv[1:]
    if len(a) != 2:
        print(__doc__)
        return 2
    start, cont = gen_unicode.properties()
    # What ECMAScript adds to the Unicode sets (IdentifierStartChar,
    # IdentifierPartChar): $ and _ begin and continue; U+200C and U+200D
    # continue. (The first run of this comparison, December 17, 2026, took
    # these four for faults of the engine: the reference was the one short.)
    start = start | {0x24, 0x5F}
    cont = cont | {0x24, 0x5F, 0x200C, 0x200D}
    node = {}
    for line in open(a[1], encoding='ascii', errors='replace'):
        p = line.split()
        if len(p) == 5:
            node[int(p[0])] = (int(p[3]), int(p[4]))
    mine = open(a[0], encoding='ascii', errors='replace').read().split()
    n = len(mine) // 5
    bad_id = bad_case = 0
    shown_id = shown_case = 0
    for i in range(min(n, 0x110000)):
        cp, s, c, u, l = (int(x) for x in mine[i * 5:i * 5 + 5])
        if (s == 1) != (cp in start) or (c == 1) != (cp in cont):
            bad_id += 1
            if shown_id < 12:
                print('identifier characters differ at U+%05X: engine says start %d, continue %d; the tables say %s, %s'
                      % (cp, s, c, int(cp in start), int(cp in cont)))
                shown_id += 1
        nu, nl = node.get(cp, (u, l))
        if u != nu or l != nl:
            bad_case += 1
            if shown_case < 12:
                print('case mapping differs at U+%05X: engine upper U+%05X lower U+%05X; Node U+%05X U+%05X'
                      % (cp, u, l, nu, nl))
                shown_case += 1
    print('%d code points (%s); identifier characters differing from the tables: %d; case mapping differing from Node: %d'
          % (n, 'all' if n == 0x110000 else 'NOT ALL', bad_id, bad_case))
    return 0 if bad_id == 0 and bad_case == 0 and n == 0x110000 else 1


if __name__ == '__main__':
    sys.exit(main())
