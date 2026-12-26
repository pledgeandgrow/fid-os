#!/usr/bin/env python3
"""scripts/tests/http_answers.py - answers of web servers, for the program that
reads them in ring 3 (services/answers/; `fuzzread http F.BIN 0 1 v`).

    http_answers.py make <out.bin> <how many> <seed>      sound answers, and
        beside it <out.bin>.txt: the lines Fides OS must print of each
    http_answers.py damage <out.bin> <how many> <seed>    the same, damaged:
        in their bytes, in their gzip before it is put in chunks, cut short
    http_answers.py check <out.bin.txt> <what was said>   the two compared

What each answer must come to is worked out here from how it was made, not
read back out of its bytes. The container: records of a four-byte length
(big-endian) and that many bytes.
"""
import calendar
import random
import re
import struct
import sys
import time
import zlib

CLEAN_MOST = 60000


def fold(x, data):
    for b in data:
        x = (x * 31 + b) & 0xFFFFFFFF
    return x


def case(r, name):
    k = r.randrange(4)
    if k == 0:
        return name.lower()
    if k == 1:
        return name.upper()
    if k == 2:
        return ''.join(c.upper() if r.random() < 0.5 else c.lower() for c in name)
    return name


DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def date(r, t):
    g = time.gmtime(t)
    hms = '%02d:%02d:%02d' % (g.tm_hour, g.tm_min, g.tm_sec)
    m = MONTHS[g.tm_mon - 1]
    k = r.randrange(4)
    if k == 0 and 1970 <= g.tm_year <= 2069:
        return '%s, %02d-%s-%02d %s GMT' % (LONG[g.tm_wday], g.tm_mday, m, g.tm_year % 100, hms)
    if k == 1:
        return '%s %s %2d %s %d' % (DAYS[g.tm_wday], m, g.tm_mday, hms, g.tm_year)
    if k == 2:
        return '%s, %02d-%s-%d %s GMT' % (DAYS[g.tm_wday], g.tm_mday, m, g.tm_year, hms)
    return '%s, %02d %s %d %s GMT' % (DAYS[g.tm_wday], g.tm_mday, m, g.tm_year, hms)


def word(r, lo, hi, letters='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.~'):
    return ''.join(r.choice(letters) for _ in range(r.randint(lo, hi)))


def cookie(r):
    """A Set-Cookie value, and the record it must come to (None: it is none)"""
    k = r.randrange(12)
    if k == 0:
        return r.choice(['', ';', 'novalue', '=x', ' = y; Path=/', word(r, 256, 300) + '=1']), None
    name = word(r, 1, 255 if k == 1 else 20)
    value = word(r, 0, 1700 if k == 2 else 40, 'abcXYZ0189=/+-_. "')
    rec = bytearray(2304)
    v = value.strip(' ')[:1600].encode()
    struct.pack_into('<q', rec, 400, len(name))
    rec[408:408 + len(name)] = name.encode()
    struct.pack_into('<q', rec, 664, len(v))
    rec[672:672 + len(v)] = v
    out = '%s%s%s=%s%s' % (' ' * r.randrange(2), name, ' ' * r.randrange(2), ' ' * r.randrange(2), value)
    flags, ends, none = 0, 0, False
    for _ in range(r.randrange(6)):
        a = r.randrange(9)
        sep = ';' + ' ' * r.randrange(3)
        if a == 0:
            out += sep + case(r, 'Secure')
            flags |= 2
        elif a == 1:
            out += sep + case(r, 'HttpOnly')
            flags |= 4
        elif a == 2:
            d = word(r, 1, 30, 'abcdefXYZ.-') if r.random() < 0.9 else word(r, 129, 140, 'abc')
            dot = r.choice(['', '.'])
            if d.startswith('.'):
                d = 'a' + d
            out += sep + case(r, 'Domain') + '=' + dot + d
            if len(d) > 127:
                none = True
            rec[8:136] = bytes(128)
            rec[8:8 + min(len(d), 127)] = d.lower().encode()[:127]
            struct.pack_into('<q', rec, 0, len(d))
        elif a == 3:
            p = '/' + word(r, 0, 30, 'abcXYZ/019') if r.random() < 0.8 else r.choice(['x/y', '/' + word(r, 255, 260)])
            out += sep + case(r, 'Path') + '=' + p
            if p[0] == '/' and len(p) <= 255:
                rec[144:144 + len(p)] = p.encode()
                rec[144 + len(p):400] = bytes(256 - len(p))
                struct.pack_into('<q', rec, 136, len(p))
        elif a == 4:
            s = r.choice(['0', '-1', '-99999', '60', '86400', '31536000', '99999999999', 'soon'])
            out += sep + case(r, 'Max-Age') + '=' + s
            if ends == 0 and s != 'soon':
                ends = 1
                struct.pack_into('<q', rec, 2288, max(0, int(s)))
        elif a == 5:
            t = r.randrange(0, 4000000000)
            if t > calendar.timegm((2069, 12, 31, 0, 0, 0)):
                t = 5
            s = date(r, t) if r.random() < 0.85 else 'never at all'
            out += sep + case(r, 'Expires') + '=' + s
            if ends == 0 and s != 'never at all':
                ends = 2
                struct.pack_into('<q', rec, 2288, t)
        elif a == 6:
            out += sep + r.choice(['SameSite=Lax', 'Partitioned', 'Priority=High', '', '=', 'x=y=z'])
        elif a == 7:
            out += sep + case(r, 'Path') + '='
        else:
            out += sep + case(r, 'Domain')
    struct.pack_into('<q', rec, 2272, flags)
    struct.pack_into('<q', rec, 2280, ends)
    return out, (None if none else bytes(rec))


def body(r):
    k = r.randrange(8)
    n = r.choice([0, 1, 2, 7, 300, 5000, r.randrange(CLEAN_MOST), r.randrange(CLEAN_MOST)])
    if k == 0:
        return r.randbytes(n)
    if k == 1:
        return bytes([r.randrange(256)]) * (n * 4)
    if k == 2:
        far = r.randbytes(r.choice([32768, 32767, 32760, 20000]))
        return (far + far)[:n * 3 + 40000]
    if k == 3:
        return bytes(r.choice(b'ab') for _ in range(n))
    text = [word(r, 2, 9).encode() for _ in range(200)]
    out = b''
    while len(out) < n:
        out += b' '.join(r.choices(text, k=50)) + b'\n'
    return out[:n]


def gzip(r, data, hurt=None):
    c = zlib.compressobj(r.choice([0, 1, 6, 9]), zlib.DEFLATED, -r.choice([9, 12, 15, 15]), r.choice([1, 8, 9]),
                         r.choice([zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE, zlib.Z_FIXED]))
    d = b''
    at = 0
    while at < len(data):
        n = r.randint(1, max(1, len(data)))
        d += c.compress(data[at:at + n])
        at += n
        if r.random() < 0.3:
            d += c.flush(r.choice([zlib.Z_SYNC_FLUSH, zlib.Z_FULL_FLUSH]))
    d += c.flush()
    if hurt:
        d = hurt(d)
    flags, extra = 0, b''
    if r.random() < 0.3:
        flags |= 4
        x = r.randbytes(r.randrange(300))
        extra += struct.pack('<H', len(x)) + x
    if r.random() < 0.3:
        flags |= 8
        extra += word(r, 0, 40).encode() + b'\0'
    if r.random() < 0.3:
        flags |= 16
        extra += word(r, 0, 40).encode() + b'\0'
    head = bytes([31, 139, 8, flags]) + r.randbytes(4) + bytes([r.choice([0, 2, 4]), r.randrange(256)]) + extra
    if r.random() < 0.3:
        head = head[:3] + bytes([flags | 2]) + head[4:]
        head += struct.pack('<H', zlib.crc32(head) & 0xFFFF)
    return head + d + struct.pack('<II', zlib.crc32(data), len(data) & 0xFFFFFFFF)


def chunks(r, data):
    out = b''
    at = 0
    top = r.choice([1 if len(data) < 2000 else 5000, 17 if len(data) < 9000 else 9000, 1000, 8192, 70000])
    while at < len(data):
        n = min(r.randint(1, top), len(data) - at)
        s = '%x' % n
        if r.random() < 0.3:
            s = s.upper()
        if r.random() < 0.2:
            s = '000' + s
        if r.random() < 0.2:
            s += r.choice([';a=b', ' ', ' ;name="x y"'])
        out += s.encode() + b'\r\n' + data[at:at + n] + b'\r\n'
        at += n
    out += b'0' * r.randint(1, 3) + b'\r\n'
    for _ in range(r.randrange(3)):
        out += b'X-Trailer: ' + word(r, 0, 30).encode() + b'\r\n'
    return out + b'\r\n'


def answer(r, hurt=None):
    """The bytes of one answer, and the three lines it must come to"""
    out = b''
    for _ in range(r.choice([0, 0, 0, 1, 4])):
        out += b'HTTP/1.1 %d Early\r\n' % r.choice([100, 102, 103])
        for _ in range(r.randrange(4)):
            out += b'Link: </' + word(r, 1, 300).encode() + b'>\r\n'
        out += b'\r\n'
    status = r.choice([200, 200, 200, 201, 204, 206, 301, 302, 304, 404, 500, 503])
    v11 = r.random() < 0.8
    out += b'HTTP/1.%d %d %s\r\n' % (v11, status, r.choice([b'OK', b'Not Found', b'', b'It Is So']))
    data = body(r)
    enc = r.choice([0, 0, 1, 1, 1])
    how = r.choice([0, 1, 1, 2])
    wire = gzip(r, data, hurt) if enc else data
    fields = []                              # (name, value)
    cookies = []
    if enc:
        fields.append(('Content-Encoding', r.choice(['gzip', 'GZIP', 'x-gzip'])))
    elif r.random() < 0.2:
        fields.append(('Content-Encoding', r.choice(['identity', ''])))
    if how == 0:
        fields.append(('Content-Length', str(len(wire))))
    if how == 1:
        fields.append(('Transfer-Encoding', r.choice(['chunked', 'Chunked', 'gzip, chunked'])))
        if r.random() < 0.2:
            fields.append(('Content-Length', '12'))
    closes = 0 if v11 else 1
    k = r.randrange(5)
    if k == 0:
        fields.append(('Connection', r.choice(['close', 'Close', 'x, close', 'close , y'])))
        closes = 1
    if k == 1:
        fields.append(('Connection', r.choice(['keep-alive', 'closed', 'not-close'])))
    # What it says of being fresh
    fresh, when = 0, -1
    cc, exp, vary = None, None, False
    if r.random() < 0.6:
        when = r.randrange(0, 3000000000)
        fields.append(('Date', date(r, when)))
    k = r.randrange(6)
    if k == 0:
        cc = -1
        fields.append(('Cache-Control', r.choice(['no-store', 'max-age=60, no-cache', 'private,NO-STORE'])))
    if k in (1, 2):
        cc = r.choice([0, 1, 60, 3600, 86400, 31536000, 99999999999999999999999])
        fields.append(('Cache-Control', r.choice(['max-age=%d', 'public, max-age=%d', 'MAX-AGE=%d , private', 'x=1,max-age=%d']) % cc))
    if k == 3:
        cc = 0
        fields.append(('Cache-Control', 'public'))
    if r.random() < 0.4:
        exp = max(0, (when if when >= 0 else 1000000000) + r.choice([-50, 0, 90, 5000, 10000000]))
        fields.append(('Expires', date(r, exp)))
    if r.random() < 0.3:
        vary = r.random() < 0.5
        fields.append(('Vary', r.choice(['Cookie', '*', 'Accept-Encoding, Origin']) if vary else r.choice(['Accept-Encoding', 'accept-encoding ,', ''])))
    if cc is None:
        cc = exp - when if exp is not None and when >= 0 else 0
    if not vary and cc > 0:
        fresh = min(cc, 86400)
    loc = acao = b''
    if r.random() < 0.4:
        loc = ('https://%s/%s' % (word(r, 3, 20), word(r, 0, r.choice([20, 2100])))).encode()
        fields.append(('Location', loc.decode()))
        loc = loc[:2047]
    if r.random() < 0.3:
        acao = r.choice([b'*', b'https://' + word(r, 3, 250).encode()])
        fields.append(('Access-Control-Allow-Origin', acao.decode()))
        acao = acao[:200]
    val = None
    if r.random() < 0.3:
        val = word(r, 0, r.choice([20, 600])).encode()
        fields.append(('X-Wanted', val.decode()))
        val = val[:500]
    for _ in range(r.randrange(5)):
        fields.append((r.choice(['Server', 'X-Wanted-Not', 'Content-Lengths', 'Locations', 'Content-Type', 'X-A']), word(r, 0, 90)))
    if r.random() < 0.1:
        # Longer than a line may be: left out whole
        fields.append((r.choice(['Location', 'Content-Length', 'Set-Cookie', 'X-Long']), word(r, 8192, 9500)))
    for _ in range(r.choice([0, 0, 1, 2, 6])):
        fields.append(('Set-Cookie', None))
    r.shuffle(fields)
    for name, value in fields:
        if value is None:
            value, rec = cookie(r)
            if rec is not None:
                cookies.append(rec)
        lead = r.choice(['', ' ', ' ', '  ', '\t'])
        tail = r.choice(['', '', '', ' ', '\t ']) if len(value) < 8000 else ''
        out += case(r, name).encode() + b':' + lead.encode() + value.encode() + tail.encode()
        out += b'\n' if r.random() < 0.05 else b'\r\n'
    out += b'\r\n'
    if how == 1:
        out += chunks(r, wire)
    else:
        out += wire
    if how != 2 and r.random() < 0.2:
        out += b'HTTP/1.1 200 OK\r\n\r\n'       # another answer behind it: not this one's
    cs = 0
    for c in cookies:
        cs = fold(cs, c)
    said = ['status %d how %d length %d enc %d closes %d fresh %d date %d texts %d %d %d cookies %d %d' % (
        status, how, len(wire) + 1 if how == 0 else 0, enc + 1, closes, fresh, when + 1,
        fold(1, loc), fold(1, acao), 0 if val is None else fold(1, val), len(cookies), cs),
        'body %d %d' % (len(data), fold(0, data))]
    return out, said, enc


def damaged(r):
    """An answer damaged, and whether it may still be read: 'bad' it may not"""
    k = r.randrange(6)
    if k == 0:
        # The deflate alone: whatever it makes, its check is another's
        def hurt(d):
            d = bytearray(d)
            for _ in range(r.choice([1, 1, 2, 9])):
                d[r.randrange(len(d))] ^= 1 << r.randrange(8)
            return bytes(d)
        while True:
            out, said, enc = answer(r, hurt)
            if enc:
                return out, 'gz ' + said[1]
    out, said, enc = answer(r)
    if k == 1:
        return out[:r.randrange(1, len(out))], 'any'
    out = bytearray(out)
    if k == 2:
        # In the head, where most is decided
        for _ in range(r.choice([1, 2, 5])):
            out[r.randrange(min(len(out), 1500))] = r.choice([0, 9, 10, 13, 32, 58, 59, 61, 48, 57, 255, r.randrange(256)])
    elif k == 3:
        a = r.randrange(len(out))
        del out[a:a + r.choice([1, 2, 100])]
    elif k == 4:
        a = r.randrange(len(out))
        out[a:a] = r.choice([b'9' * 40, b'\r\n', b'\r\n\r\n', b'f' * 30 + b'\r\n', bytes(50), b'0\r\n', r.randbytes(20)])
    else:
        for _ in range(r.choice([1, 3, 20])):
            out[r.randrange(len(out))] = r.randrange(256)
    return bytes(out) or b'x', 'any'


def main():
    a = sys.argv
    if len(a) == 5 and a[1] in ('make', 'damage'):
        r = random.Random(int(a[4]) * 2 + (a[1] == 'damage'))
        blob, want, total = b'', [], 0
        for i in range(int(a[3])):
            while True:
                if a[1] == 'make':
                    out, said, _ = answer(r)
                    said = ' | '.join(said)
                else:
                    out, said = damaged(r)
                if len(out) <= 262144:
                    break
            if total + len(out) + 4 > 4100000:
                break
            total += len(out) + 4
            blob += struct.pack('>I', len(out)) + out
            want.append(said)
        open(a[2], 'wb').write(blob)
        open(a[2] + '.txt', 'w').write('\n'.join(want) + '\n')
        print('%s: %d answers, %d bytes' % (a[2], len(want), len(blob)))
        return 0
    if len(a) == 4 and a[1] == 'check':
        want = open(a[2]).read().splitlines()
        got, lines = {}, []
        for line in open(a[3], encoding='latin-1'):
            line = line.strip()
            m = re.match(r'seed (\d+) \(\d+ bytes\): (-?\d+)', line)
            if m:
                got.setdefault(int(m.group(1)), (int(m.group(2)), lines))
                lines = []
            elif re.match(r'(status|body) \d', line):
                lines.append(line)
        wrong = 0
        for i, w in enumerate(want):
            if i + 1 not in got:
                print('answer %d: nothing was said of it' % (i + 1))
                wrong += 1
                continue
            res, said = got[i + 1]
            if w == 'any':
                bad = res <= -19
            elif w.startswith('gz '):
                # Read only if it came to the very same bytes
                bad = res <= -19 or (res == 0 and said[-1] != w[3:])
            else:
                bad = res != 0 or ' | '.join(said) != w
            if bad:
                wrong += 1
                print('answer %d: %d\n  want %s\n  said %s' % (i + 1, res, w, ' | '.join(said)))
        print('%d answers, %d not as they must be, %d read' % (len(want), wrong, sum(1 for g in got.values() if g[0] == 0)))
        return 1 if wrong else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
