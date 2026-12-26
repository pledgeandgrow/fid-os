"""tls_ske_vectors.py <a.key> <services/secure/tlsvec.fd> -- writes the TLS 1.2
ServerKeyExchange vectors of services/secure/tlsvec.fd again (s12_n, s12_e, s12_msg,
s12_msgbad, s12_msgswap, s12_msgpss, s12_len) for the kernel's `tls test`:
a ServerKeyExchange whose point is a real one of secp256r1 (04 || X || Y,
65 bytes: RFC 8448's server point), signed by the test chain's own key with
the host's openssl over f_cr || f_sr || the parameters, as RFC 5246 4.4.3
has it: PKCS #1 v1.5 (0x0401) for the first three, RSA-PSS (0x0804, the salt
as long as the digest) for the last. Each signature is checked here in pure
Python before it is written. Run it when the vectors must be made again:

    python -I -B scripts/tests/tls_ske_vectors.py scripts/tests/tlspki/a.key services/secure/tlsvec.fd

(a.key is scripts/mktlspki.py's; written on December 17, 2026, when the
vector's point had no 04 and its signature held over nothing)"""
import hashlib
import re
import subprocess
import sys

key, path = sys.argv[1], sys.argv[2]
src = open(path, encoding='utf-8', newline='').read()


def vec(name):
    return bytes.fromhex(re.search(r'pub fn %s\(\) -> i64 \{ return "([0-9a-f]*)"' % name, src).group(1))


cr, sr, xy = vec('f_cr'), vec('f_sr'), vec('p2_qx')
params = b'\x03\x00\x17\x41\x04' + xy
assert len(params) == 69

mod = subprocess.run(['openssl', 'rsa', '-in', key, '-noout', '-modulus'], capture_output=True, check=True).stdout.decode()
n = bytes.fromhex(mod.strip().split('=')[1])
exp = subprocess.run(['openssl', 'rsa', '-in', key, '-noout', '-text', '-noout'], capture_output=True, check=True).stdout.decode()
m = re.search(r'publicExponent:\s*(\d+)', exp)
e = int(m.group(1)).to_bytes((int(m.group(1)).bit_length() + 7) // 8, 'big')
ni, ei = int.from_bytes(n, 'big'), int.from_bytes(e, 'big')


def sign(content):
    return subprocess.run(['openssl', 'dgst', '-sha256', '-sign', key], input=content, capture_output=True, check=True).stdout


def sign_pss(content):
    return subprocess.run(['openssl', 'dgst', '-sha256', '-sign', key,
                           '-sigopt', 'rsa_padding_mode:pss', '-sigopt', 'rsa_pss_saltlen:32'],
                          input=content, capture_output=True, check=True).stdout


def em_of(sig):
    return pow(int.from_bytes(sig, 'big'), ei, ni).to_bytes(len(n), 'big')


def holds(sig, content):
    em = em_of(sig)
    prefix = bytes.fromhex('3031300d060960864801650304020105000420')
    return em == b'\x00\x01' + b'\xff' * (len(n) - 3 - len(prefix) - 32) + b'\x00' + prefix + hashlib.sha256(content).digest()


def mgf1(seed, want):
    out = b''
    c = 0
    while len(out) < want:
        out += hashlib.sha256(seed + c.to_bytes(4, 'big')).digest()
        c += 1
    return out[:want]


def pss_holds(sig, content):
    # EMSA-PSS-Verify (RFC 8017 9.1.2), a salt of 32 bytes
    em = em_of(sig)
    hlen, slen = 32, 32
    # EM = maskedDB (223 bytes) || H || 0xbc (RFC 8017 9.1.2). With a modulus
    # of 2048 bits emBits is 2047: the first bit of maskedDB is made 0 when
    # the signature is made, and the verifier looks no further at that bit
    # (openssl's signatures have the first bit of the unmasked DB either way)
    if em[-1] != 0xBC or (em[0] & 0x80) != 0:
        return False
    masked, h = em[:-hlen - 1], em[-hlen - 1:-1]
    db = bytes(a ^ b for a, b in zip(masked, mgf1(h, len(masked))))
    db = bytes([db[0] & 0x7F]) + db[1:]
    if hashlib.sha256(b'\x00' * 8 + hashlib.sha256(content).digest() + db[-slen:]).digest() != h:
        return False
    top = len(db) - slen - 1          # PS, then 0x01, then the salt
    return db[:top] == b'\x00' * top and db[top] == 1


good, swap, pss = sign(cr + sr + params), sign(sr + cr + params), sign_pss(cr + sr + params)
assert holds(good, cr + sr + params), 'openssl\'s signature does not hold over what was signed'
assert not holds(good, sr + cr + params) and not holds(swap, cr + sr + params)
assert pss_holds(pss, cr + sr + params), 'the PSS signature does not hold'
assert not pss_holds(pss, sr + cr + params) and not pss_holds(good, cr + sr + params)
bad = bytearray(good)
bad[-1] ^= 1
assert not holds(bytes(bad), cr + sr + params)


def message(alg, sig):
    body = params + alg.to_bytes(2, 'big') + len(sig).to_bytes(2, 'big') + sig
    msg = bytes([12]) + len(body).to_bytes(3, 'big') + body
    assert len(msg) == 4 + 69 + 4 + 256 == 333 and len(sig) == 256
    return msg


msg, msgp = message(0x0401, good), message(0x0804, pss)
assert len(n) == 256 and n[0] != 0
print('message %d bytes, modulus %d bytes (first %02x), exponent %s, both signatures hold (checked in Python)' % (len(msg), len(n), n[0], e.hex()))


def put(name, value, comment):
    global src
    pat = re.compile(r'(// [^\n]*\n)?pub fn %s\(\) -> i64 \{ return "[0-9a-f]*"( as i64; \})' % name)
    assert len(pat.findall(src)) == 1, name
    src = pat.sub(lambda mm: comment + 'pub fn %s() -> i64 { return "%s"%s' % (name, value, mm.group(2)), src)


put('s12_n', n.hex(), '// 256 bytes: the modulus of the test chain a\'s own key (scripts/tests/tlspki/a.key)\n')
put('s12_e', e.hex(), '// %d bytes: the public exponent\n' % len(e))
put('s12_msg', msg.hex(), '// 333 bytes: the message, its signature good\n')
put('s12_msgbad', (msg[:77] + bytes(bad)).hex(), '// 333 bytes: the same, one bit of the signature flipped\n')
put('s12_msgswap', (msg[:77] + swap).hex(), '// 333 bytes: signed over the randoms the other way round\n')
pssline = '// 333 bytes: signed with RSA-PSS of SHA-256 (0x0804), the salt as long as the digest\npub fn s12_msgpss() -> i64 { return "%s" as i64; }\n'
if 'pub fn s12_msgpss()' in src:
    put('s12_msgpss', msgp.hex(), pssline.split('\n')[0] + '\n')
else:
    at = src.index('// the message\'s length\npub fn s12_len()')
    src = src[:at] + pssline % msgp.hex() + src[at:]
src = re.sub(r'pub fn s12_len\(\) -> i64 \{ return \d+; \}', 'pub fn s12_len() -> i64 { return %d; }' % len(msg), src)
src = src.replace('// --- TLS 1.2 ServerKeyExchange: an RSA-2048 signature openssl made over\n'
                  '// f_cr || f_sr || the parameters (the point is p2_qx\'s), for tl12_ske.\n'
                  '// Python verified the signature before it was written here.',
                  '// --- TLS 1.2 ServerKeyExchange, for tl12_ske: a named curve (secp256r1),\n'
                  '// the server\'s point (04 and RFC 8448\'s p2_qx), and a signature of 256\n'
                  '// bytes that openssl made with the test chain a\'s key over f_cr || f_sr ||\n'
                  '// the parameters (mkske.py of the harness checked each in pure Python\n'
                  '// before it was written here).')
open(path, 'w', encoding='utf-8', newline='').write(src)
print('mkske: written')
