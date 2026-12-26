#!/usr/bin/env python3
# tls_flights.py <pki folder> <out file> [how many [seed]] -- whole answers of
# a hostile server, for `fuzzread tlsrec FILE 0` (kernel/fuzzer.fd)
#
# The fuzzer's client draws the same keys every time (kernel/tlsclient.fd,
# tls_fuzz_stream), so what it sends is known here beforehand, and a server's
# whole side of a connection can be made without it: with real keys, a real
# chain and right seals. The damage is done to a message *before* it is
# sealed, and what comes after (the signature over the handshake, the
# Finished) is made over the damaged one: it reaches what reads the messages,
# where a byte changed in a sealed record only fails its tag. That is what a
# server that means harm can do, and nobody else.
#
# The first CLEAN flights are undamaged, cut into records in odd ways: the
# client must take each to its end. The rest it may take or refuse; none may
# end it.
#
# The out file is a container of seeds: four bytes (a length), that many
# bytes, and again. With `probe` for the number, the few that show what the
# client sends (HELLO and the others below, when its hello changes:
# `fuzzread tlsrec FILE 0 1 v` prints them). With `certs`: the certificates
# alone, for `fuzzread x509`.
import hashlib
import hmac
import os
import random
import struct
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

# What the client sends (without the record's five bytes)
HELLO = bytes.fromhex('010000950303e8598a91613053f52740c2e518ea2b594f495d108f77bd532a2422c2a168fabd00000e13031301'
                      '1302c02fc02bcca8cca90100005e002b00050403040303000a00060004001d0017003300260024001d002043b7'
                      'ec7f2c7403a1bb6fbafe0b83fbebb8569a0c2b7bf71c6d4c814e533a8109000d000e000c040305030804080504'
                      '010501ff0100010000170000000b00020100')            # its first hello
HELLO2 = bytes.fromhex('010000b6030342a189f3bcb6e6e680fc8e1b1d0887d83224b957dd7a59503762ddbf21a52b9400000e13031301'
                       '1302c02fc02bcca8cca90100007f002b00050403040303000a00060004001d0017003300470045001700410476'
                       '4f7e5125c7619fad670f5702d0a711ae0754c62cb03052f39b2556c0f025b98399ec1fe7ee800d90f69c444435'
                       'a1d8a7fd7ff213429a3753a5bdee4e2ab7a4000d000e000c040305030804080504010501ff0100010000170000'
                       '000b00020100')           # its second, after the retry RETRY
CKE_X = bytes.fromhex('1000002120f737c5fcc20c52e02d695e9c333dbe4faf61a9cac6069c58034dd74cfbd9241e')            # TLS 1.2: its ClientKeyExchange, x25519
CKE_P = bytes.fromhex('100000424104764f7e5125c7619fad670f5702d0a711ae0754c62cb03052f39b2556c0f025b98399ec1fe7ee80'
                      '0d90f69c444435a1d8a7fd7ff213429a3753a5bdee4e2ab7a4')            # and secp256r1

CLEAN = 30
P13 = {0x1301: ('sha256', 16, AESGCM), 0x1302: ('sha384', 32, AESGCM), 0x1303: ('sha256', 32, ChaCha20Poly1305)}
P12 = {0xC02F: (16, AESGCM, 'a'), 0xCCA8: (32, ChaCha20Poly1305, 'a'), 0xC02B: (16, AESGCM, 'e'), 0xCCA9: (32, ChaCha20Poly1305, 'e')}
HRR = bytes.fromhex('CF21AD74E59A6111BE1D8C021E65B891C2A211167ABB8C5E079E09E2C8A8339C')
R = random.Random(1)


def u16(v):
    return struct.pack('>H', v)


def u24(v):
    return struct.pack('>I', v)[1:]


def ext(t, d):
    return u16(t) + u16(len(d)) + d


def msg(kind, body):
    return bytes([kind]) + u24(len(body)) + body


def ders(pki, who):
    """The chain of `who` in DER, and its key"""
    import base64
    out, cur = [], None
    for ln in open(os.path.join(pki, who + '.chain.crt')).read().splitlines():
        if 'BEGIN' in ln:
            cur = ''
        elif 'END' in ln:
            out.append(base64.b64decode(cur))
            cur = None
        elif cur is not None:
            cur += ln
    key = serialization.load_pem_private_key(open(os.path.join(pki, who + '.key'), 'rb').read(), None)
    return out, key


# ─── Damage ────────────────────────────────────────────────────────────────

def damage(b):
    """One to four changes, as the kernel's fuzzer makes them"""
    b = bytearray(b)
    for _ in range(R.choice((1, 1, 1, 2, 4))):
        if not b:
            return bytes(b)
        at = R.randrange(min(len(b), 64)) if R.random() < 0.5 else R.randrange(len(b))
        how = R.randrange(7)
        if how == 0:
            b[at] ^= 1 << R.randrange(8)
        elif how == 1:
            b[at] = R.choice((0, 1, 0x7F, 0x80, 0xFF, 0x30, 0x82))
        elif how == 2:
            b[at:at + 2] = u16(R.choice((0, 1, 0x7F, 0x80, 0xFF, 0x100, 0x7FFF, 0x8000, 0xFFFF, len(b), len(b) + 1)))
        elif how == 3:
            b[at:at + 3] = u24(R.choice((0, 0xFF, 0x7FFF, 0xFFFF, 0x7FFFFF, 0xFFFFFF, len(b))))
        elif how == 4:
            del b[at:at + R.choice((1, 2, 4, 16, 300, 5000))]
        elif how == 5:
            b[at:at] = bytes(R.choice((0, 0xFF, R.randrange(256))) for _ in range(R.choice((1, 2, 4, 16, 300, 5000))))
        else:
            n = R.choice((1, 2, 4, 16, 64))
            to = R.randrange(len(b))
            b[to:to + n] = b[at:at + n]
    return bytes(b)


def hurt(m):
    """A handshake message damaged: its own length made right again, or not"""
    if R.random() < 0.7:
        return msg(m[0], damage(m[4:]))
    return damage(m)


# ─── Records ───────────────────────────────────────────────────────────────

def cut(b, rough):
    """The bytes in pieces"""
    if not rough or R.random() < 0.3:
        return [b[i:i + 16000] for i in range(0, len(b), 16000)] or [b'']
    out = []
    most = R.choice((1, 7, 100, 1000, 16000)) if len(b) < 700 else R.choice((100, 1000, 16000))
    while b:
        n = R.randint(1, most)
        out.append(b[:n])
        b = b[n:]
    return out


def rec(kind, d, ver=0x0303):
    return bytes([kind]) + u16(ver) + u16(len(d)) + d


class Sealer:
    def __init__(self, aead, iv, tls12=False):
        self.a, self.iv, self.n, self.tls12 = aead, iv, 0, tls12

    def seal(self, kind, d, pad=0):
        seq = self.n
        self.n += 1
        nonce = bytes(x ^ y for x, y in zip(self.iv, struct.pack('>IQ', 0, seq))) if len(self.iv) == 12 else None
        if not self.tls12:
            inner = d + bytes([kind]) + bytes(pad)
            head = bytes([23, 3, 3]) + u16(len(inner) + 16)
            return head + self.a.encrypt(nonce, inner, head)
        aad = struct.pack('>QB', seq, kind) + b'\x03\x03' + u16(len(d))
        if nonce is None:       # AES-GCM: four bytes of the keys, eight sent
            ex = struct.pack('>Q', seq)
            return rec(kind, ex + self.a.encrypt(self.iv + ex, d, aad))
        return rec(kind, self.a.encrypt(nonce, d, aad))


# ─── TLS 1.3 ───────────────────────────────────────────────────────────────

def label(h, secret, name, ctx, n):
    info = u16(n) + bytes([6 + len(name)]) + b'tls13 ' + name + bytes([len(ctx)]) + ctx
    out, t, i = b'', b'', 1
    while len(out) < n:
        t = hmac.new(secret, t + info + bytes([i]), h).digest()
        out += t
        i += 1
    return out[:n]


def client_share(hello, group):
    at = 4 + 34
    at += 1 + hello[at]
    at += 2 + struct.unpack('>H', hello[at:at + 2])[0]
    at += 1 + hello[at]
    at += 2
    while at < len(hello):
        t, n = struct.unpack('>HH', hello[at:at + 4])
        d = hello[at + 4:at + 4 + n]
        at += 4 + n
        if t == 51:
            q = 2
            while q < len(d):
                g, m = struct.unpack('>HH', d[q:q + 4])
                if g == group:
                    return d[q + 4:q + 4 + m]
                q += 4 + m
    raise SystemExit('the hello has no share of group %d' % group)


def retry():
    return msg(2, b'\x03\x03' + HRR + b'\0' + u16(0x1301) + b'\0' +
               (lambda e: u16(len(e)) + e)(ext(43, b'\x03\x04') + ext(51, u16(23))))


def sign13(key, th):
    what = b' ' * 64 + b'TLS 1.3, server CertificateVerify\0' + th
    if isinstance(key, ec.EllipticCurvePrivateKey):
        return 0x0403, key.sign(what, ec.ECDSA(hashes.SHA256()))
    return 0x0804, key.sign(what, padding.PSS(padding.MGF1(hashes.SHA256()), 32), hashes.SHA256())


def pages(s, hurt_it, rough):
    """What follows a handshake: pages, tickets, alerts, and an end"""
    out = b''
    for _ in range(R.randrange(1, 5)):
        k = R.randrange(4)
        if k == 0 and not s.tls12:
            t = msg(4, bytes(8) + b'\x08' + bytes(8) + u16(32) + bytes(32) + u16(0))
            out += s.seal(22, hurt(t) if hurt_it else t)
        elif k == 1 and hurt_it:
            out += s.seal(R.choice((20, 21, 22, 23, 24, 0, 255)), os_bytes(R.choice((0, 1, 2, 3, 200))))
        else:
            for p in cut(b'HTTP/1.1 200 OK\r\n\r\n' + b'x' * R.randrange(3000), rough):
                out += s.seal(23, p, 0) if s.tls12 else s.seal(23, p, R.choice((0, 0, 1, 200)))
    out += s.seal(21, b'\x01\0')
    if hurt_it and R.random() < 0.5:
        out = damage(out)
    return out


def os_bytes(n):
    return bytes(R.randrange(256) for _ in range(n))


def flight13(chains, clean):
    suite = R.choice(list(P13))
    hn, klen, aead = P13[suite]
    who = R.choice('ae')
    certs, key = chains[who]
    h = getattr(hashlib, hn)
    hl = h().digest_size
    where = None if clean else R.choice(('sh', 'ee', 'cr', 'cert', 'cert', 'cert', 'der', 'cv', 'fin', 'app', 'app', 'more', 'order'))
    second = R.random() < 0.3
    wire = b''
    if second:
        suite = 0x1301
        hn, klen, aead = P13[suite]
        h, hl = hashlib.sha256, 32
        r = retry()
        wire += rec(22, r) + rec(20, b'\x01')
        seen = msg(254, h(HELLO).digest()) + r + HELLO2
        mine = ec.derive_private_key(R.randrange(1, 1 << 200), ec.SECP256R1())
        share = mine.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), client_share(HELLO2, 23))
        shared = mine.exchange(ec.ECDH(), peer)
        group = 23
    else:
        seen = HELLO
        mine = x25519.X25519PrivateKey.from_private_bytes(os_bytes(32))
        share = mine.public_key().public_bytes_raw() if hasattr(mine.public_key(), 'public_bytes_raw') else \
            mine.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        shared = mine.exchange(x25519.X25519PublicKey.from_public_bytes(client_share(HELLO, 29)))
        group = 29
    exts = [ext(43, b'\x03\x04'), ext(51, u16(group) + u16(len(share)) + share)]
    R.shuffle(exts)
    e = b''.join(exts)
    sh = msg(2, b'\x03\x03' + os_bytes(32) + b'\0' + u16(suite) + b'\0' + u16(len(e)) + e)
    if where == 'sh':
        sh = hurt(sh)
    rough = clean or R.random() < 0.5
    for p in cut(sh, rough):
        wire += rec(22, p)
    if R.random() < 0.5:
        wire += rec(20, b'\x01')
    seen += sh
    nul = h(b'').digest()
    early = hmac.new(bytes(hl), bytes(hl), h).digest()
    hs = hmac.new(label(h, early, b'derived', nul, hl), shared, h).digest()
    st = label(h, hs, b's hs traffic', h(seen).digest(), hl)
    s = Sealer(aead(label(h, st, b'key', b'', klen)), label(h, st, b'iv', b'', 12))
    out = []

    def add(m, name):
        nonlocal seen
        if where == name:
            m = hurt(m)
        seen += m
        out.append(m)

    ee = b''.join(R.sample([ext(0, b''), ext(10, b'\0\x02\0\x1d'), ext(16, b'\0\x09\x08http/1.1')], R.randrange(4)))
    add(msg(8, u16(len(ee)) + ee), 'ee')
    if where == 'cr':
        add(msg(13, b'\0' + u16(8) + ext(13, b'\0\x02\x08\x04')), 'cr')
    cs = list(certs)
    if where == 'der':
        i = R.randrange(len(cs))
        cs[i] = damage(cs[i])
    if where == 'more':
        cs = cs * R.choice((2, 5, 9, 17))
    lst = b''.join(u24(len(c)) + c + u16(0) for c in cs)
    add(msg(11, b'\0' + u24(len(lst)) + lst), 'cert')
    alg, sig = sign13(key, h(seen).digest())
    add(msg(15, u16(alg) + u16(len(sig)) + sig), 'cv')
    fk = label(h, st, b'finished', b'', hl)
    add(msg(20, hmac.new(fk, h(seen).digest(), h).digest()), 'fin')
    if where == 'order':
        R.shuffle(out)
    for p in cut(b''.join(out), rough):
        wire += s.seal(22, p, R.choice((0, 0, 3)))
    ms = hmac.new(label(h, hs, b'derived', nul, hl), bytes(hl), h).digest()
    at = label(h, ms, b's ap traffic', h(seen).digest(), hl)
    s = Sealer(aead(label(h, at, b'key', b'', klen)), label(h, at, b'iv', b'', 12))
    return wire + pages(s, where == 'app', rough)


# ─── TLS 1.2 ───────────────────────────────────────────────────────────────

def prf(secret, lab, seed, n):
    seed = lab + seed
    a, out = seed, b''
    while len(out) < n:
        a = hmac.new(secret, a, hashlib.sha256).digest()
        out += hmac.new(secret, a + seed, hashlib.sha256).digest()
    return out[:n]


def flight12(chains, clean, stop=False, group=None):
    suite = R.choice(list(P12))
    klen, aead, who = P12[suite]
    certs, key = chains[who]
    where = None if clean else R.choice(('sh', 'cert', 'cert', 'cert', 'der', 'ske', 'ske', 'cr', 'shd', 'fin', 'app', 'app', 'more', 'order'))
    ems = R.random() < 0.6
    rough = clean or R.random() < 0.5
    cr = HELLO[6:38]
    sr = os_bytes(32)
    group = group or R.choice((23, 29))
    e = (ext(23, b'') if ems else b'') + ext(65281, b'\0') + ext(11, b'\x01\0')
    if group == 23:
        mine = ec.derive_private_key(R.randrange(1, 1 << 200), ec.SECP256R1())
        share = mine.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        cke = CKE_P
    else:
        mine = x25519.X25519PrivateKey.from_private_bytes(os_bytes(32))
        share = mine.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        cke = CKE_X
    par = b'\x03' + u16(group) + bytes([len(share)]) + share
    if isinstance(key, ec.EllipticCurvePrivateKey):
        alg, sig = 0x0403, key.sign(cr + sr + par, ec.ECDSA(hashes.SHA256()))
    elif R.random() < 0.5:
        alg, sig = 0x0401, key.sign(cr + sr + par, padding.PKCS1v15(), hashes.SHA256())
    else:
        alg, sig = 0x0804, key.sign(cr + sr + par, padding.PSS(padding.MGF1(hashes.SHA256()), 32), hashes.SHA256())
    cs = list(certs)
    if where == 'der':
        i = R.randrange(len(cs))
        cs[i] = damage(cs[i])
    if where == 'more':
        cs = cs * R.choice((2, 5, 9, 17))
    lst = b''.join(u24(len(c)) + c for c in cs)
    ms = [('sh', msg(2, b'\x03\x03' + sr + b'\0' + u16(suite) + b'\0' + u16(len(e)) + e)),
          ('cert', msg(11, u24(len(lst)) + lst)),
          ('ske', msg(12, par + u16(alg) + u16(len(sig)) + sig))]
    if where == 'cr':
        ms.append(('cr', msg(13, b'\x01\x01' + u16(2) + b'\x04\x01' + u16(0))))
    ms.append(('shd', msg(14, b'')))
    ms = [hurt(m) if n == where else m for n, m in ms]
    if where == 'order':
        R.shuffle(ms)
    wire = b''.join(rec(22, p) for p in cut(b''.join(ms), rough))
    if stop:
        return wire
    seen = HELLO + b''.join(ms)
    if where == 'cr':
        seen += msg(11, bytes(3))
    seen += cke
    pub = cke[5:]
    if group == 23:
        pms = mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pub))
    else:
        pms = mine.exchange(x25519.X25519PublicKey.from_public_bytes(pub))
    if ems:
        m = prf(pms, b'extended master secret', hashlib.sha256(seen).digest(), 48)
    else:
        m = prf(pms, b'master secret', cr + sr, 48)
    ivn = 4 if aead is AESGCM else 12
    kb = prf(m, b'key expansion', sr + cr, 2 * klen + 2 * ivn)
    s = Sealer(aead(kb[klen:2 * klen]), kb[2 * klen + ivn:], True)
    seen += msg(20, prf(m, b'client finished', hashlib.sha256(seen).digest(), 12))
    fin = msg(20, prf(m, b'server finished', hashlib.sha256(seen).digest(), 12))
    if where == 'fin':
        fin = hurt(fin)
    wire += rec(20, b'\x01')
    for p in cut(fin, rough):
        wire += s.seal(22, p)
    return wire + pages(s, where == 'app', rough)


def main():
    if len(sys.argv) < 3:
        print('tls_flights.py <pki folder> <out file> [how many|probe [seed]]')
        return 2
    chains = {w: ders(sys.argv[1], w) for w in 'ae'}
    n = sys.argv[3] if len(sys.argv) > 3 else '1000'
    R.seed(int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    if n == 'certs':        # the chains' certificates, for `fuzzread x509`
        out = [c for w in 'ae' for c in chains[w][0]]
    elif n == 'probe':
        out = [b'\0', rec(22, retry())]
        if len(HELLO) > 40:
            out += [flight12(chains, True, True, 29), flight12(chains, True, True, 23)]
    else:
        out = [R.choice((flight12, flight13))(chains, i < CLEAN) for i in range(int(n))]
    with open(sys.argv[2], 'wb') as f:
        for b in out:
            f.write(struct.pack('>I', len(b)) + b)
    print('%s: %d answers, %d bytes' % (sys.argv[2], len(out), os.path.getsize(sys.argv[2])))
    return 0


sys.exit(main())
