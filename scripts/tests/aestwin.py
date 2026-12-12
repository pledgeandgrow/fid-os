"""aestwin.py — the Python twin of what kernel/aesgcm.fd does after the change
of December 12, 2026: AES's block with the state in four words and MixColumns
on four bytes at once, and GHASH's multiply with the running sum's bytes kept
nibble for nibble exchanged so that its step is one 64-bit shift. Statement
for statement against the code as it was (ported here as it was), which is
itself checked against the known answers of FIPS 197 and of the GCM spec."""
# Run: python -B scripts/tests/aestwin.py

import random
import struct

SBOX = [0] * 256
ISBOX = [0] * 256
_inv = [0] * 256
# the multiplicative inverses by brute force
for a in range(1, 256):
    for b in range(1, 256):
        x, y, p = a, b, 0
        while y:
            if y & 1:
                p ^= x
            x = (x << 1) ^ (0x11B if x & 0x80 else 0)
            x &= 0xFF
            y >>= 1
        if p == 1:
            _inv[a] = b
            break
for a in range(256):
    i = _inv[a] if a else 0
    SBOX[a] = i ^ ((i << 1) | (i >> 7)) ^ ((i << 2) | (i >> 6)) ^ ((i << 3) | (i >> 5)) ^ ((i << 4) | (i >> 4)) ^ 0x63
    SBOX[a] &= 0xFF
for a in range(256):
    ISBOX[SBOX[a]] = a


def xtime(b):
    return ((b << 1) ^ 0x1B) & 0xFF if b & 0x80 else (b << 1)


def expand(key, nr):
    nk = len(key) // 4
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [SBOX[b] for b in t]
        w.append([w[i - nk][k] ^ t[k] for k in range(4)])
    rk = []
    for r in range(nr + 1):
        rk += w[4 * r + 0] + w[4 * r + 1] + w[4 * r + 2] + w[4 * r + 3]
    return rk


# ── the code as it was: statement for statement ─────────────────────────────

def old_encrypt_nr(rk, nr, src):
    out = bytearray(src)
    for i in range(16):
        out[i] ^= rk[i]
    s = bytearray(16)
    rnd = 1
    while rnd <= nr:
        for i in range(16):
            r, c = i % 4, i // 4
            s[i] = SBOX[out[r + 4 * ((c + r) % 4)]]
        if rnd < nr:
            for col in range(4):
                a0, a1, a2, a3 = s[4 * col:4 * col + 4]
                out[4 * col + 0] = xtime(a0) ^ (xtime(a1) ^ a1) ^ a2 ^ a3
                out[4 * col + 1] = a0 ^ xtime(a1) ^ (xtime(a2) ^ a2) ^ a3
                out[4 * col + 2] = a0 ^ a1 ^ xtime(a2) ^ (xtime(a3) ^ a3)
                out[4 * col + 3] = (xtime(a0) ^ a0) ^ a1 ^ a2 ^ xtime(a3)
        else:
            out[:] = s
        for i in range(16):
            out[i] ^= rk[rnd * 16 + i]
        rnd += 1
    return bytes(out)


def step(v):
    last = v[15] & 1
    out = bytearray(16)
    for i in range(15, 0, -1):
        out[i] = (v[i] >> 1) | ((v[i - 1] & 1) << 7)
    out[0] = v[0] >> 1
    if last:
        out[0] ^= 0xE1
    return out


def rev4(v):
    r = 0
    if v & 1:
        r |= 8
    if v & 2:
        r |= 4
    if v & 4:
        r |= 2
    if v & 8:
        r |= 1
    return r


def xor(a, b):
    return bytearray(x ^ y for x, y in zip(a, b))


def ghash_table(h):
    tt = [bytearray(16) for _ in range(16)]
    for d in range(1, 16):
        tt[d] = step(tt[d // 2])
        if d & 1:
            tt[d] = xor(tt[d], h)
    rc = [bytearray(16) for _ in range(4)]
    rc[3][0] = 0xE1
    rc[2] = step(rc[3])
    rc[1] = step(rc[2])
    rc[0] = step(rc[1])
    tab = [bytearray(16) for _ in range(256)]
    for n in range(16):
        cc = bytearray(16)
        for k in range(4):
            if (n >> k) & 1:
                cc = xor(cc, rc[k])
        for d in range(16):
            tab[n * 16 + d] = xor(cc, tt[d])
    return tab


def old_digit(tab, z, nib):
    n = z[15] & 0x0F
    out = bytearray(16)
    for i in range(15, 0, -1):
        out[i] = (z[i] >> 4) | ((z[i - 1] & 0x0F) << 4)
    out[0] = z[0] >> 4
    return xor(out, tab[n * 16 + nib])


def old_ghash(tab, z, blocks):
    z = bytearray(z)
    for at in range(0, len(blocks), 16):
        v = xor(z, blocks[at:at + 16])
        z = bytearray(16)
        for b in range(15, -1, -1):
            z = old_digit(tab, z, rev4(v[b] & 0x0F))
            z = old_digit(tab, z, rev4(v[b] >> 4))
    return z


# ── the code as it is now: statement for statement ──────────────────────────

M32 = 0xFFFFFFFF
M63 = 0x0FFFFFFFFFFFFFFF


def xt32(w):
    return ((w << 1) & 0xFEFEFEFE) ^ (((w >> 7) & 0x01010101) * 0x1B)


def mix(c):
    t = c ^ (c >> 16)
    t = ((t ^ (t >> 8)) & 0xFF) * 0x01010101
    return t ^ xt32(c ^ (c >> 8) ^ ((c << 24) & 0xFF000000)) ^ c


def new_encrypt_nr(rk, nr, src):
    s0 = struct.unpack_from("<I", src, 0)[0] ^ struct.unpack_from("<I", rk, 0)[0]
    s1 = struct.unpack_from("<I", src, 4)[0] ^ struct.unpack_from("<I", rk, 4)[0]
    s2 = struct.unpack_from("<I", src, 8)[0] ^ struct.unpack_from("<I", rk, 8)[0]
    s3 = struct.unpack_from("<I", src, 12)[0] ^ struct.unpack_from("<I", rk, 12)[0]
    rnd = 1
    while rnd <= nr:
        t0 = SBOX[s0 & 0xFF] | (SBOX[(s1 >> 8) & 0xFF] << 8) | (SBOX[(s2 >> 16) & 0xFF] << 16) | (SBOX[(s3 >> 24) & 0xFF] << 24)
        t1 = SBOX[s1 & 0xFF] | (SBOX[(s2 >> 8) & 0xFF] << 8) | (SBOX[(s3 >> 16) & 0xFF] << 16) | (SBOX[(s0 >> 24) & 0xFF] << 24)
        t2 = SBOX[s2 & 0xFF] | (SBOX[(s3 >> 8) & 0xFF] << 8) | (SBOX[(s0 >> 16) & 0xFF] << 16) | (SBOX[(s1 >> 24) & 0xFF] << 24)
        t3 = SBOX[s3 & 0xFF] | (SBOX[(s0 >> 8) & 0xFF] << 8) | (SBOX[(s1 >> 16) & 0xFF] << 16) | (SBOX[(s2 >> 24) & 0xFF] << 24)
        if rnd < nr:
            t0, t1, t2, t3 = mix(t0), mix(t1), mix(t2), mix(t3)
        s0 = t0 ^ struct.unpack_from("<I", rk, rnd * 16)[0]
        s1 = t1 ^ struct.unpack_from("<I", rk, rnd * 16 + 4)[0]
        s2 = t2 ^ struct.unpack_from("<I", rk, rnd * 16 + 8)[0]
        s3 = t3 ^ struct.unpack_from("<I", rk, rnd * 16 + 12)[0]
        rnd += 1
    return struct.pack("<IIII", s0 & M32, s1 & M32, s2 & M32, s3 & M32)


NIB = 0x0F0F0F0F0F0F0F0F
M64 = (1 << 64) - 1


def swap64(w):
    # the kernel shifts with masks; here Python's integers are unbounded, so
    # the same is cut to 64 bits where the kernel's i64 would keep 64
    return (((w & NIB) << 4) | ((w >> 4) & NIB)) & M64


def rev64(w):
    # as the kernel writes it (the words masked as they are shifted, for a
    # negative i64's arithmetic shift)
    a = (((w & 0x1111111111111111) << 3) | ((w & 0x2222222222222222) << 1)) & M64
    b = ((w >> 1) & 0x2222222222222222) | ((w >> 3) & 0x1111111111111111)
    return a | b


def new_ghash(tab, z, blocks):
    zh = struct.unpack_from("<Q", z, 0)[0]
    zl = struct.unpack_from("<Q", z, 8)[0]
    for at in range(0, len(blocks), 16):
        dh = swap64(struct.unpack_from("<Q", blocks, at)[0])
        dl = swap64(struct.unpack_from("<Q", blocks, at + 8)[0])
        zh ^= dh
        zl ^= dl
        # what is multiplied is the sum with the block added in; the sum
        # starts again from zero, and each step brings in one nibble of it
        vh = rev64(zh)
        vl = rev64(zl)
        zh = 0
        zl = 0
        for i in range(32):
            if i < 16:
                nib = (vl >> (60 - 4 * i)) & 0xF
            else:
                nib = (vh >> (60 - 4 * (i - 16))) & 0xF
            n = (zl >> 60) & 0xF
            u = tab[(n * 16 + nib) * 16:(n * 16 + nib) * 16 + 16]
            zl = ((((zl & M63) << 4) | ((zh >> 60) & 0xF)) ^ struct.unpack_from("<Q", u, 8)[0]) & M64
            zh = (((zh & M63) << 4) ^ struct.unpack_from("<Q", u, 0)[0]) & M64
    out = bytearray(16)
    struct.pack_into("<Q", out, 0, zh)
    struct.pack_into("<Q", out, 8, zl)
    return out


def swap_bytes(b):
    return bytearray(((x >> 4) | ((x << 4) & 0xF0)) & 0xFF for x in b)


def main():
    rng = random.Random(1212)
    # The code as it was against the known answers
    rk = expand(bytes(range(16)), 10)
    got = old_encrypt_nr(rk, 10, bytes.fromhex("00112233445566778899aabbccddeeff"))
    assert got.hex() == "69c4e0d86a7b0430d8cdb78070b4c55a", got.hex()
    rk = expand(bytes(range(32)), 14)
    got = old_encrypt_nr(rk, 14, bytes.fromhex("00112233445566778899aabbccddeeff"))
    assert got.hex() == "8ea2b7ca516745bfeafc49904b496089", got.hex()
    print("AES as it was: the two answers of FIPS 197")
    for nr, n in ((10, 16), (14, 32)):
        for _ in range(300):
            key = bytes(rng.randrange(256) for _ in range(n))
            rk = expand(key, nr)
            src = bytes(rng.randrange(256) for _ in range(16))
            want = old_encrypt_nr(rk, nr, src)
            have = new_encrypt_nr(bytes(rk), nr, src)
            assert have == want, (nr, key.hex(), src.hex(), want.hex(), have.hex())
    print("AES as it is: the same as it was on 300 blocks under each key size")

    # GHASH as it was against the GCM spec's second case
    h = bytes.fromhex("66e94bd4ef8a2c3b884cfa59ca342b2e")
    tab = ghash_table(h)
    # The GCM spec's second case: its one cipher block, then the block of the lengths
    got = old_ghash(tab, bytes(16), bytes.fromhex("0388dace60b6a392f328c2b971b2fe78") + bytes(15) + bytes([0x80]))
    assert got.hex() == "f38cbb1ad69223dcc3457ae5b6b0f885", got.hex()
    print("GHASH as it was: the spec's answer for its second case")
    for _ in range(200):
        h = bytes(rng.randrange(256) for _ in range(16))
        tab = ghash_table(h)
        nblocks = rng.randrange(0, 12)
        data = bytes(rng.randrange(256) for _ in range(16 * nblocks))
        want = old_ghash(tab, bytes(16), data)
        if nblocks:
            # the tag's running sum over a non-zero start as well
            want2 = old_ghash(tab, bytes(rng.randrange(256) for _ in range(16)), data)
        tabsw = [swap_bytes(e) for e in tab]
        have = swap_bytes(new_ghash(b"".join(tabsw), bytes(16), data))
        assert have == want, (h.hex(), data.hex(), want.hex(), have.hex())
        if nblocks:
            z0 = bytes(rng.randrange(256) for _ in range(16))
            have2 = swap_bytes(new_ghash(b"".join(tabsw), swap_bytes(z0), data))
            assert have2 == old_ghash(tab, z0, data)
    print("GHASH as it is: the same as it was on 200 inputs, of 0 to 11 blocks, each under its own key")


main()
