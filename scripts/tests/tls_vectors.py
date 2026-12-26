#!/usr/bin/env python3
# tls_vectors.py — the test vectors of the kernel's TLS 1.3 client, made by
# plain Python with big integers: every kind of arithmetic the client does is
# computed here another way (RFC 7748's curve, the GCM construction of SP
# 800-38D, the labels of RFC 8446, RSA's two signature forms), and written as
# a Fid source of hexadecimal text for the self-test (`tls test`). The answers
# the RFCs and NIST print are checked here first, so that the oracle itself is
# known to be right. Nothing here is used by the kernel at run time.
#
# Usage: python3 tls_vectors.py <out.fd> [seed]
#   The seed makes the RSA key: the same seed gives the same key (so that a
#   test can be repeated), and any seed a key the like of which a server has.
import hashlib
import hmac
import random
import sys

# ─── X25519 (RFC 7748) ─────────────────────────────────────────────────────
P = 2 ** 255 - 19
A24 = 121665
BASE = bytes([9]) + bytes(31)


def x25519(k_bytes, u_bytes):
    k = bytearray(k_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, 'little')
    x1 = int.from_bytes(u_bytes, 'little') & ((1 << 255) - 1)
    x2, z2, x3, z3 = 1, 0, x1, 1
    swap = 0
    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        swap ^= kt
        if swap:
            x2, x3 = x3, x2
            z2, z3 = z3, z2
        swap = kt
        a = (x2 + z2) % P
        aa = a * a % P
        b = (x2 - z2) % P
        bb = b * b % P
        e = (aa - bb) % P
        c = (x3 + z3) % P
        d = (x3 - z3) % P
        da = d * a % P
        cb = c * b % P
        x3 = (da + cb) ** 2 % P
        z3 = x1 * (da - cb) ** 2 % P
        x2 = aa * bb % P
        z2 = e * (aa + A24 * e) % P
    if swap:
        x2, x3 = x3, x2
        z2, z3 = z3, z2
    return ((x2 * pow(z2, P - 2, P)) % P).to_bytes(32, 'little')


assert x25519(bytes.fromhex('a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4'),
              bytes.fromhex('e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c')
              ).hex() == 'c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552', 'RFC 7748 6.1 vector 1'
assert x25519(bytes.fromhex('4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d'),
              bytes.fromhex('e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493')
              ).hex() == '95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957', 'RFC 7748 6.1 vector 2'

# ─── AES-128 and GCM, as integers ──────────────────────────────────────────
SBOX = [0] * 256


def gmul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return r


def _init_sbox():
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if gmul(i, j) == 1:
                inv[i] = j
                break
    for i in range(256):
        b = inv[i]
        s = b
        for _ in range(4):
            b = ((b << 1) | (b >> 7)) & 0xFF
            s ^= b
        SBOX[i] = s ^ 0x63


_init_sbox()


def aes_expand(key):
    nk = len(key) // 4
    rounds = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (rounds + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = gmul(rcon, 2)
        elif nk > 6 and i % nk == 4:
            t = [SBOX[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - nk], t)])
    return w, rounds


def aes_encrypt_block(key, block):
    w, rounds = aes_expand(key)
    s = [[block[r + 4 * c] for c in range(4)] for r in range(4)]

    def addrk(rnd):
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]

    addrk(0)
    for rnd in range(1, rounds):
        for r in range(4):
            s[r] = [SBOX[b] for b in s[r]]
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]
        for c in range(4):
            a = [s[r][c] for r in range(4)]
            for r in range(4):
                s[r][c] = gmul(a[r], 2) ^ gmul(a[(r + 1) % 4], 3) ^ a[(r + 2) % 4] ^ a[(r + 3) % 4]
        addrk(rnd)
    for r in range(4):
        s[r] = [SBOX[b] for b in s[r]]
    for r in range(1, 4):
        s[r] = s[r][r:] + s[r][:r]
    addrk(rounds)
    return bytes(s[r][c] for c in range(4) for r in range(4))


assert aes_encrypt_block(bytes(range(16)), bytes.fromhex('00112233445566778899aabbccddeeff')
                          ).hex() == '69c4e0d86a7b0430d8cdb78070b4c55a', 'FIPS 197 C.1 AES-128'


def ghash(h_bytes, data):
    # H as a polynomial over GF(2^128) in the bit order of the specification:
    # integers, one bit at a time
    h = int.from_bytes(h_bytes, 'big')
    y = 0
    R = 0xE1 << 120
    for i in range(0, len(data), 16):
        y ^= int.from_bytes(data[i:i + 16], 'big')
        z = 0
        v = h
        for b in range(127, -1, -1):
            if (y >> b) & 1:
                z ^= v
            v = (v >> 1) ^ (R if v & 1 else 0)
        y = z
    return y.to_bytes(16, 'big')


def gcm(key, iv, aad, pt):
    assert len(iv) == 12
    h = aes_encrypt_block(key, bytes(16))
    j0 = int.from_bytes(iv, 'big') << 32 | 1
    ct = b''
    counter = 2                 # the first block of the text is sealed under J0 + 1
    for i in range(0, len(pt), 16):
        keystream = aes_encrypt_block(key, ((j0 >> 32) << 32 | counter).to_bytes(16, 'big'))
        block = pt[i:i + 16]
        ct += bytes(a ^ b for a, b in zip(block, keystream))
        counter += 1

    def pad(b):
        return b + bytes((16 - len(b) % 16) % 16)
    s = ghash(h, pad(aad) + pad(ct) + (len(aad) * 8).to_bytes(8, 'big') + (len(ct) * 8).to_bytes(8, 'big'))
    tag = bytes(a ^ b for a, b in zip(aes_encrypt_block(key, j0.to_bytes(16, 'big')), s))
    return ct, tag


K0 = bytes(16)
IV0 = bytes(12)
assert gcm(K0, IV0, b'', b'') == (b'', bytes.fromhex('58e2fccefa7e3061367f1d57a4e7455a')), 'GCM test case 1'
assert gcm(K0, IV0, b'', bytes(16)) == (bytes.fromhex('0388dace60b6a392f328c2b971b2fe78'),
                                        bytes.fromhex('ab6e47d42cec13bdf53a67b21257bddf')), 'GCM test case 2'
K1 = bytes.fromhex('feffe9928665731c6d6a8f9467308308')
IV1 = bytes.fromhex('cafebabefacedbaddecaf888')
P1 = bytes.fromhex('d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72'
                   '1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255')
A1 = bytes.fromhex('feedfacedeadbeeffeedfacedeadbeefabaddad2')
c3, t3 = gcm(K1, IV1, b'', P1)
assert t3.hex() == '4d5c2af327cd64a62cf35abd2ba6fab4', 'GCM test case 3'
c4, t4 = gcm(K1, IV1, A1, P1[:60])
assert c4.hex() == ('42831ec2217774244b7221b784d0d49ce3aa212f2c02a4e035c17e2329aca12e'
                    '21d514b25466931c7d8f6a5aac84aa051ba30b396a0aac973d58e091') and \
    t4.hex() == '5bc94fbc3221a5db94fae95ae7121a47', 'GCM test case 4'

# ─── The labels of TLS 1.3 (RFC 8446, 7.1) ─────────────────────────────────


def hkdf_extract(salt, ikm):
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def hkdf_label(secret, label, context, length):
    info = (bytes([length >> 8, length & 0xFF]) + bytes([len(label) + 6]) + b'tls13 ' + label
            + bytes([len(context)]) + context)
    return hmac.new(secret, info + b'\x01', hashlib.sha256).digest()[:length]   # one block is enough for 32


assert hkdf_extract(bytes(32), bytes(32)).hex() == '33ad0a1c607ec03b09e6cd9893680ce210adf300aa1f2660e1b22e10f170f92a', \
    'RFC 8448 early secret'
assert hkdf_label(hkdf_extract(bytes(32), bytes(32)), b'derived', hashlib.sha256(b'').digest(), 32).hex() == \
    '6f2615a108c702c5678f54fc9dbab69716c076189c48250cebeac3576c3611ba', 'RFC 8448 derived secret'

# ─── RSA ───────────────────────────────────────────────────────────────────


def is_probable_prime(n, rounds=16, rnd=random.Random(1)):
    if n < 2:
        return False
    for sp in [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]:
        if n % sp == 0:
            return n == sp
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = rnd.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def gen_prime(bits, rnd):
    while True:
        p = rnd.getrandbits(bits) | (1 << (bits - 1)) | 1
        if is_probable_prime(p, rnd=rnd):
            return p


SHA256_DIGESTINFO = bytes.fromhex('3031300d060960864801650304020105000420')


def mgf1(seed, n):
    out = b''
    for i in range((n + 31) // 32):
        out += hashlib.sha256(seed + i.to_bytes(4, 'big')).digest()
    return out[:n]


def em_pkcs1(msg32, k):
    return b'\x00\x01' + b'\xff' * (k - 3 - len(SHA256_DIGESTINFO) - 32) + b'\x00' + SHA256_DIGESTINFO + msg32


def em_pss(msg32, n, k, salt):
    emlen = k                       # emBits = n.bit_length() - 1; 8 * emLen - emBits bits of the first byte are 0
    h = hashlib.sha256(b'\x00' * 8 + msg32 + salt).digest()
    db = b'\x00' * (emlen - 32 - len(salt) - 2) + b'\x01' + salt
    mask = mgf1(h, emlen - 32 - 1)
    db = bytes(a ^ b for a, b in zip(db, mask))
    db = bytes([db[0] & (0xFF >> (8 * emlen - (n.bit_length() - 1)))]) + db[1:]
    return db + h + b'\xbc'


def verify_pkcs1(msg32, s, n, e):
    k = (n.bit_length() + 7) // 8
    return pow(int.from_bytes(s, 'big'), e, n).to_bytes(k, 'big') == em_pkcs1(msg32, k)


def verify_pss(msg32, s, n, e):
    k = (n.bit_length() + 7) // 8
    em = pow(int.from_bytes(s, 'big'), e, n).to_bytes(k, 'big')
    if em[0] >> (8 - (8 * k - (n.bit_length() - 1))) or em[-1] != 0xBC:      # the first bit must be 0
        return False
    h = em[-33:-1]
    mask = mgf1(h, k - 32 - 1)
    db = bytes(a ^ b for a, b in zip(em[:-33], mask))
    db = bytes([db[0] & (0xFF >> (8 * k - (n.bit_length() - 1)))]) + db[1:]
    i = 0
    while i < len(db) and db[i] == 0:
        i += 1
    return i < len(db) and db[i] == 1 and hashlib.sha256(b'\x00' * 8 + msg32 + db[i + 1:]).digest() == h


def sign(em, d, n):
    k = (n.bit_length() + 7) // 8
    return pow(int.from_bytes(em, 'big'), d, n).to_bytes(k, 'big')


# ─── The source ────────────────────────────────────────────────────────────
src = []
count = [0]


def vec(name, data):
    count[0] += 1
    src.append('// %d bytes\npub fn %s() -> i64 { return "%s" as i64; }\n'
               % (len(data), name, data.hex()))


def text(name, s):
    assert all(32 <= ord(c) < 127 and c != '"' and c != '\\' for c in s)
    src.append('pub fn %s() -> i64 { return "%s" as i64; }\n' % (name, s))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 20261201)
    src.append('// services/secure/tlsvec.fd — the vectors of `tls test` (kernel/tlsclient.fd), written by\n'
               '// scripts/tests/tls_vectors.py: do not edit here.\n'
               '//\n'
               '// Each function gives the address of a text of hexadecimal digits (two\n'
               '// per byte); the client\'s test decodes them and does what they name.\n'
               'module tlsvec;\n')
    # Montgomery's product and the power of a number, with a modulus of four
    # limbs (so that the test can be read)
    src.append('// Big numbers: a * b modulo m, and a to the power x modulo m (all read\n'
               '// from their first byte as the most significant)\n')
    for i in range(3):
        m = rnd.getrandbits(64) | (1 << 63) | 1
        a = rnd.randrange(m)
        b = rnd.randrange(m)
        x = rnd.getrandbits(rnd.choice([17, 31, 47, 64])) | 1
        vec('b_m%d' % i, m.to_bytes(8, 'big'))
        vec('b_a%d' % i, a.to_bytes(8, 'big'))
        vec('b_b%d' % i, b.to_bytes(8, 'big'))
        vec('b_r%d' % i, (a * b % m).to_bytes(8, 'big'))
        vec('b_x%d' % i, x.to_bytes(8, 'big'))
        vec('b_p%d' % i, pow(a, x, m).to_bytes(8, 'big'))
    # X25519
    src.append('// X25519: the secret, the other side\'s point, what comes out\n')
    cases = [
        ('a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4',
         'e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c',
         'c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552'),
        ('4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d',
         'e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493',
         '95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957'),
    ]
    alice = bytes([0x77] * 31 + [0x07])
    bob = bytes([0x4d] * 31 + [0x05])
    pub_a = x25519(alice, BASE)
    pub_b = x25519(bob, BASE)
    shared = x25519(alice, pub_b)
    assert shared == x25519(bob, pub_a)
    cases += [(alice.hex(), BASE.hex(), pub_a.hex()), (alice.hex(), pub_b.hex(), shared.hex()),
              (bob.hex(), pub_a.hex(), shared.hex())]
    for i, (s, u, o) in enumerate(cases):
        vec('x_s%d' % i, bytes.fromhex(s))
        vec('x_u%d' % i, bytes.fromhex(u))
        vec('x_o%d' % i, bytes.fromhex(o))
    vec('x_u9', bytes(32))           # the point that is nothing: refused
    # AES-128 and GCM
    src.append('// AES-128: a block; and GCM: key, iv, what is signed, the text, what comes\n'
               '// out and its tag\n')
    vec('a_k', bytes(range(16)))
    vec('a_b', bytes.fromhex('00112233445566778899aabbccddeeff'))
    vec('a_c', bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a'))
    gcm_cases = [(K0, IV0, b'', b''), (K0, IV0, b'', bytes(16)), (K1, IV1, A1, P1[:60])]
    key = bytes(rnd.getrandbits(8) for _ in range(16))
    gcm_cases.append((key, bytes(rnd.getrandbits(8) for _ in range(12)),
                      bytes(rnd.getrandbits(8) for _ in range(5)),
                      bytes(rnd.getrandbits(8) for _ in range(71))))
    for i, (k, v, aad, pt) in enumerate(gcm_cases):
        ct, tag = gcm(k, v, aad, pt)
        vec('g_k%d' % i, k)
        vec('g_v%d' % i, v)
        vec('g_a%d' % i, aad)
        vec('g_p%d' % i, pt)
        vec('g_c%d' % i, ct)
        vec('g_t%d' % i, tag)
    # The labels
    src.append('// The key schedule: HKDF-Extract (salt, what is drawn from it, what comes\n'
               '// out) and HKDF-Expand-Label (secret, label, context, what comes out)\n')
    vec('h_s0', bytes(32))
    vec('h_i0', bytes(32))
    vec('h_o0', hkdf_extract(bytes(32), bytes(32)))
    salt = bytes(rnd.getrandbits(8) for _ in range(32))
    ikm = bytes(rnd.getrandbits(8) for _ in range(48))
    vec('h_s1', salt)
    vec('h_i1', ikm)
    vec('h_o1', hkdf_extract(salt, ikm))
    vec('h_e0', hkdf_extract(bytes(32), bytes(32)))
    text('h_l0', 'derived')
    vec('h_c0', hashlib.sha256(b'').digest())
    vec('h_d0', hkdf_label(hkdf_extract(bytes(32), bytes(32)), b'derived', hashlib.sha256(b'').digest(), 32))
    secret = bytes(rnd.getrandbits(8) for _ in range(32))
    context = bytes(rnd.getrandbits(8) for _ in range(32))
    vec('h_e1', secret)
    text('h_l1', 'c hs traffic')
    vec('h_c1', context)
    vec('h_d1', hkdf_label(secret, b'c hs traffic', context, 32))
    vec('h_e2', secret)
    text('h_l2', 'key')
    vec('h_c2', context)
    vec('h_d2', hkdf_label(secret, b'key', context, 16))
    vec('h_e3', secret)
    text('h_l3', 'iv')
    vec('h_c3', context)
    vec('h_d3', hkdf_label(secret, b'iv', context, 12))
    # RSA
    src.append('// RSA with a key of 2048 bits: the modulus and the public exponent, a\n'
               '// digest, its two signatures (PKCS #1 v1.5 and PSS), and a signature\n'
               '// with one bit changed\n')
    p = gen_prime(1024, rnd)
    q = gen_prime(1024, rnd)
    n = p * q
    assert n.bit_length() == 2048
    e = 65537
    d = pow(e, -1, (p - 1) * (q - 1))
    msg = hashlib.sha256(b'Fides OS').digest()
    s1 = sign(em_pkcs1(msg, 256), d, n)
    sp = sign(em_pss(msg, n, 256, bytes(rnd.getrandbits(8) for _ in range(32))), d, n)
    assert verify_pkcs1(msg, s1, n, e) and verify_pss(msg, sp, n, e)
    assert not verify_pkcs1(msg, s1[:-1] + bytes([s1[-1] ^ 1]), n, e)
    assert not verify_pss(msg, sp[:-1] + bytes([sp[-1] ^ 0x40]), n, e)
    assert not verify_pss(msg, s1, n, e) and not verify_pkcs1(msg, sp, n, e)
    vec('r_n', n.to_bytes(256, 'big'))
    vec('r_e', e.to_bytes(3, 'big'))
    vec('r_m', msg)
    vec('r_p1', s1)
    vec('r_ps', sp)
    vec('r_bad', s1[:-1] + bytes([s1[-1] ^ 1]))
    vec('r_wm', hashlib.sha256(b'another text').digest())
    # The key schedule of RFC 8448 (its simple 1-RTT handshake), every value
    # of it as the RFC prints it: the schedule of the client is run over
    # these by `tls test`, step by step
    src.append('// The key schedule of RFC 8448, 3 (its simple 1-RTT handshake): the shared\n'
               '// secret; the handshake secret it is extracted to; the hash of the two\n'
               '// hellos; the two traffic secrets of the handshake; "derived" from the\n'
               '// handshake secret and the master secret extracted from it; the hash up\n'
               '// to the server\'s Finished; the two traffic secrets of the application;\n'
               '// and for AES-128-GCM the server\'s two keys and ivs and the finished key\n')
    for name, hexval in (
            ('k_ikm', '8bd4054fb55b9d63fdfbacf9f04b9f0d35e6d63f537563efd46272900f89492d'),
            ('k_hs', '1dc826e93606aa6fdc0aadc12f741b01046aa6b99f691ed221a9f0ca043fbeac'),
            ('k_h2', '860c06edc07858ee8e78f0e7428c58edd6b43f2ca3e6e95f02ed063cf0e1cad8'),
            ('k_chs', 'b3eddb126e067f35a780b3abf45e2d8f3b1a950738f52e9600746a0e27a55a21'),
            ('k_shs', 'b67b7d690cc16c4e75e54213cb2d37b4e9c912bcded9105d42befd59d391ad38'),
            ('k_dm', '43de77e0c77713859a944db9db2590b53190a65b3ee2e4f12dd7a0bb7ce254b4'),
            ('k_master', '18df06843d13a08bf2a449844c5f8a478001bc4d4c627984d5a41da8d0402919'),
            ('k_h6', '9608102a0f1ccc6db6250b7b7e417b1a000eaada3daae4777a7686c9ff83df13'),
            ('k_caps', '9e40646ce79a7f9dc05af8889bce6552875afa0b06df0087f792ebb7c17504a5'),
            ('k_saps', 'a11af9f05531f856ad47116b45a950328204b4f44bfb6b3a4b4f1f3fcb631643'),
            ('k_finkey', '008d3b66f816ea559f96b537e885c31fc068bf492c652f01f288a1d8cdc19fc8'),
            ('k_skey', '9f02283b6c9c07efc26bb9f2ac92e356'),
            ('k_siv', 'cf782b88dd83549aadf1e984'),
            ('k_sckey', '3fce516009c21727d0f2e4e86ee403bc'),
            ('k_sciv', '5d313eb2671276ee13000b30')):
        vec(name, bytes.fromhex(hexval))
    with open(sys.argv[1], 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(src))
    print('%s: %d vectors, RSA key of %d bits' % (sys.argv[1], count[0], n.bit_length()))


if __name__ == '__main__':
    main()
