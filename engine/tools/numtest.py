# numtest.py — does engine/number.fd read a numeric literal to the same
# double Node does? Literal after literal, the bits compared.
#
#   python -I -B engine/tools/numtest.py <fid.exe> <engine root> [how many random, 20000] [seed, 1]
#
# Writes build/num_literals.txt (the edge cases, then random literals),
# reads it with build/numdump.exe and with tools/numref.js, and compares.
# The random literals come from Python's generator with the seed said, so a
# fault can be made again.
import os
import random
import subprocess
import sys

EDGE = [
    '0', '0.0', '.0', '0.', '00', '0_0', '1', '.5', '5.', '5.0', '5.e2', '5.0e2', '1e3', '1E3', '1e+3', '1e-3',
    '1_000', '1_000.000_1', '1_0e1_0', '1e308', '1e309', '1e400', '1.7976931348623157e308', '1.7976931348623158e308',
    '1.7976931348623159e308', '1.7976931348623157e309', '2.2250738585072014e-308', '2.2250738585072011e-308',
    '2.225073858507201e-308', '5e-324', '4.9e-324', '2.5e-324', '2.4703282292062327e-324', '2.47032822920623288e-324',
    '2.4703282292062329e-324', '1e-324', '7.4e-324', '7.5e-324', '1e-400', '1e-323', '1e-325', '3e-326',
    '9007199254740992', '9007199254740993', '9007199254740994', '9007199254740995', '9007199254740996',
    '18014398509481984', '18014398509481985', '18014398509481986', '18014398509481987', '18014398509481988',
    '1.0000000000000002', '0.1', '0.2', '0.3', '1e23', '1e22', '1e-22', '1e-23', '1e25', '1e-7', '123456789012345678',
    '1234567890123456789', '12345678901234567890', '123456789012345678901', '0.000001', '0.0000001',
    '1.00000000000000011102230246251565404236316680908203125', '1.0000000000000001110223024625156540423631668090820312501',
    '1.0000000000000001110223024625156540423631668090820312499', '2.000000000000000444089209850062616169452667236328125',
    '2.0000000000000004440892098500626161694526672363281251', '0.500000000000000055511151231257827021181583404541015625',
    '0.50000000000000005551115123125782702118158340454101562501', '4503599627370497', '4503599627370497.0',
    '22517998136852485e0', '9007199254740993e0', '90071992547409930e-1', '4.9406564584124654e-324', '4.94065645841246544e-324',
    '2.4703282292062327e-3240', '1.00000000000000011102230246251565404236316680908203125e-1070', '1e-1074', '2e-1074', '3e-1074',
    '7e-1075', '1e-1075', '3e-1075', '5e-1075', '9007199254740993e-1100', '18014398509481985e-1100',
    '0x0', '0x1f', '0X1F', '0xdeadBEEF', '0x20000000000001', '0x20000000000001', '0x1FFFFFFFFFFFFF8', '0x1FFFFFFFFFFFFF9',
    '0x20000000000002', '0x20000000000003', '0xFFFFFFFFFFFFFFFF', '0x1FFFFFFFFFFFFF7', '0x1FFFFFFFFFFFFFFF',
    '0x1_0', '0x' + 'f' * 260, '0x1' + '0' * 300, '0b0', '0b1010', '0B11', '0b1' + '0' * 60, '0b1' + '0' * 53, '0b1' + '0' * 54,
    '0b1' + '1' * 53, '0o17', '0O7', '0o7' + '0' * 55, '017', '0777', '018', '089', '08', '00', '0001', '0777777777777777777777',
    '08.5', '08e2', '09.5e-1', '007', '0_1', '1__0', '1_', '_1', '1_.0', '1._0', '1e_1', '1e1_', '0x_1', '0x1_', '0b_', '0o1_', 'e308',
    '3.141592653589793', '2.718281828459045', '1e21', '1e20', '123456789012345678901234567890.1234567890123456789e-20',
    '0.1e1', '0.01e2', '100e-2', '1' + '0' * 17 + '1', '1' + '0' * 19 + '1', '1' + '0' * 25 + '1e-25', '99999999999999999999',
    '999999999999999999999', '0.99999999999999999999', '1.0000000000000000000', '1.5e-323', '1.5e-324', '2.5e-323',
]
BAD = {'0_0', '1__0', '1_', '_1', '1_.0', 'e308', '1._0', '1e_1', '1e1_', '0x_1', '0x1_', '0b_', '0o1_'}


def rand_decimal(r):
    parts = []
    intd = r.choice([0, 1, 1, 1, 2, 3, 4, 6, 9, 14, 18, 19, 20, 25, 40])
    intpart = ''.join(r.choice('0123456789') for _ in range(intd)) if intd else ''
    if intpart == '' or r.random() < 0.15:
        intpart = '0' * r.randint(0, 3) + (intpart if intd else '')
    # a leading zero before other digits is a legacy form, which takes no
    # point and no exponent unless a digit is 8 or 9: zeros alone stay one
    while len(intpart) > 1 and intpart[0] == '0':
        intpart = intpart[1:]
    parts.append(intpart)
    if r.random() < 0.6:
        frac = ''.join(r.choice('0123456789') for _ in range(r.choice([1, 1, 2, 3, 5, 9, 15, 17, 18, 20, 30])))
        parts.append('.' + frac)
    if r.random() < 0.5:
        sign = r.choice(['', '', '+', '-'])
        ed = r.choice([0, 1, 1, 2, 2, 3, 3, 3, 4])
        e = ''.join(r.choice('0123456789') for _ in range(ed))
        if e == '' or e.strip('0') == '' and r.random() < 0.5:
            e = str(r.choice([0, 1, 5, 10, 22, 100, 200, 300, 308, 310, 323, 324, 330, 400]))
            if sign == '-':
                e = str(r.choice([1, 5, 10, 22, 100, 200, 300, 308, 320, 323, 324, 326, 330, 342, 350, 400]))
        parts.append('e' + sign + e)
    text = ''.join(parts)
    if text == '' or text[0] == 'e':
        text = '0' + text
    if r.random() < 0.12 and len(text) > 3:
        # one separator between two digits, where the grammar has them (not
        # right after a leading zero: 0_1 is refused)
        spots = [i for i in range(2, len(text) - 1) if text[i - 1] in '0123456789' and text[i] in '0123456789'
                 and not (text[0] == '0' and i == 2)]
        if spots:
            i = r.choice(spots)
            text = text[:i] + '_' + text[i:]
    return text


def rand_radix(r):
    kind = r.choice(['x', 'x', 'x', 'b', 'o'])
    if kind == 'x':
        return '0' + r.choice(['x', 'X']) + ''.join(r.choice('0123456789abcdefABCDEF') for _ in range(r.choice([1, 2, 3, 8, 13, 14, 15, 16, 17, 30, 60, 200])))
    if kind == 'b':
        return '0' + r.choice(['b', 'B']) + ''.join(r.choice('01') for _ in range(r.choice([1, 10, 52, 53, 54, 55, 60, 100, 1023, 1024, 1025, 1100])))
    return '0' + r.choice(['o', 'O']) + ''.join(r.choice('01234567') for _ in range(r.choice([1, 5, 17, 18, 19, 40, 340, 342, 343])))


def rand_legacy(r):
    n = r.choice([1, 2, 3, 9, 18, 19, 20, 30])
    body = ''.join(r.choice('01234567') for _ in range(n))
    if r.random() < 0.3:
        body = body[:-1] + r.choice('89')
    return '0' + body


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return 2
    fid, where = a[0], a[1]
    count = int(a[2]) if len(a) > 2 else 20000
    seed = int(a[3]) if len(a) > 3 else 1
    r = random.Random(seed)
    build = os.path.join(where, 'build')
    os.makedirs(build, exist_ok=True)
    lits = list(EDGE)
    for _ in range(count):
        k = r.random()
        if k < 0.6:
            lits.append(rand_decimal(r))
        elif k < 0.9:
            lits.append(rand_radix(r))
        else:
            lits.append(rand_legacy(r))
    path = os.path.join(build, 'num_literals.txt')
    with open(path, 'w', encoding='ascii', newline='\n') as h:
        h.write('\n'.join(lits) + '\n')
    exe = os.path.join(build, 'numdump.exe')
    if not os.path.exists(exe):
        print('build numdump first: python -I -B engine/tools/buildtool.py <fid.exe> engine numdump')
        return 2
    mine = subprocess.run([exe, path], capture_output=True, text=True, errors='replace').stdout.split('\n')
    ref = subprocess.run(['node', os.path.join(where, 'tools', 'numref.js'), path], capture_output=True, text=True,
                         errors='replace').stdout.split('\n')
    if len(mine) < len(lits) or len(ref) < len(lits):
        print('too little output: mine %d lines, Node %d, literals %d' % (len(mine), len(ref), len(lits)))
        print(mine[-3:])
        print(ref[-3:])
        return 1
    bad = 0
    shown = 0
    seen_bad = 0
    for i, lit in enumerate(lits):
        m, f = mine[i].strip(), ref[i].strip()
        if ' ERR ' in f:
            if lit not in BAD:
                print('line %d: Node refuses %s, and it is not in the list of the malformed' % (i + 1, lit))
                bad += 1
            else:
                seen_bad += 1
            continue
        if m != f:
            bad += 1
            if shown < 25:
                print('line %d: %s: mine %s, Node %s' % (i + 1, lit[:60], m.split(' ', 1)[1], f.split(' ', 1)[1]))
                shown += 1
    print('%d literals compared with Node, %d differ (%d malformed ones refused by Node, which the lexer must refuse too)'
          % (len(lits) - seen_bad, bad, seen_bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
