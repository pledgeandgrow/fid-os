/* boot/efi/verify.c — the loader's check of the kernel's signature.
 *
 * With Secure Boot on, a PC's firmware starts this loader only if it is
 * signed with a key the firmware knows. What the loader starts next, the
 * kernel, lies on the stick too, and nobody checks that one but the loader:
 * without this, a stick whose kernel was changed by hand starts the changed
 * kernel as well as the genuine one. So a loader that is itself signed
 * starts only a kernel signed with the same key.
 *
 * The kernel's signature (scripts/sign-efi.py sign-kernel) is a PKCS#7
 * SignedData with its content beside it (the kernel's bytes), as signatures
 * of UEFI variables go, made with the loader's own certificate. Three things
 * are checked here, and nothing is taken from any library:
 *   - the certificate in the signature has the digest this loader holds of
 *     its own key (verify.h says where that comes from);
 *   - among the signed attributes is the SHA-256 digest of the kernel's bytes;
 *   - the signature over those attributes is right for the certificate's key
 *     (RSA of 2048 bits, the exponent 65537, PKCS#1 v1.5, SHA-256: ours is
 *     the only key it must work for).
 * The file on the stick is read as untrusted: nothing in it is followed
 * without its length being checked against what there is.
 */
#include "verify.h"

uint8_t verify_own_key[33] = {
    'F', 'I', 'D', 'E', 'S', 'O', 'S', '-', 'K', 'E', 'Y', '-', 'S', 'H', 'A', '2',
    '5', '6', '-', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
    'F',
};

int verify_has_key(void)
{
    return verify_own_key[32] == 'K';
}

static int same(const void *a, const void *b, size_t n)
{
    const uint8_t *x = a, *y = b;
    while (n--) {
        if (*x++ != *y++) {
            return 0;
        }
    }
    return 1;
}


/* A step of the check: unless it holds, the signature is refused. (With
 * VERIFY_TRACE, for the test on the host, it says at which step.) */
#ifdef VERIFY_TRACE
#include <stdio.h>
#define UNLESS(condition, where) \
    do { \
        if (!(condition)) { \
            fprintf(stderr, "refused: %s\n", where); \
            return 0; \
        } \
    } while (0)
#else
#define UNLESS(condition, where) \
    do { \
        if (!(condition)) { \
            return 0; \
        } \
    } while (0)
#endif

/* ─── SHA-256 ─────────────────────────────────────────────────────────── */

typedef struct {
    uint32_t h[8];
    uint64_t length;      /* of all the bytes given */
    uint8_t block[64];
    size_t held;          /* of the block, filled so far */
} sha256_t;

static uint32_t rotr(uint32_t x, int n)
{
    return x >> n | x << (32 - n);
}

static void compress(uint32_t *h, const uint8_t *p)
{
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    };
    uint32_t w[64], a, b, c, d, e, f, g, hh;
    int i;

    for (i = 0; i < 16; i++) {
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    }
    for (; i < 64; i++) {
        uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = h[0];
    b = h[1];
    c = h[2];
    d = h[3];
    e = h[4];
    f = h[5];
    g = h[6];
    hh = h[7];
    for (i = 0; i < 64; i++) {
        uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        uint32_t ch = (e & f) ^ (~e & g);
        uint32_t t1 = hh + s1 + ch + k[i] + w[i];
        uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = s0 + maj;
        hh = g;
        g = f;
        f = e;
        e = d + t1;
        d = c;
        c = b;
        b = a;
        a = t1 + t2;
    }
    h[0] += a;
    h[1] += b;
    h[2] += c;
    h[3] += d;
    h[4] += e;
    h[5] += f;
    h[6] += g;
    h[7] += hh;
}

static void sha256_init(sha256_t *s)
{
    static const uint32_t first[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                       0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
    int i;
    for (i = 0; i < 8; i++) {
        s->h[i] = first[i];
    }
    s->length = 0;
    s->held = 0;
}

static void sha256_update(sha256_t *s, const uint8_t *data, size_t n)
{
    s->length += n;
    while (n) {
        size_t take = 64 - s->held;
        size_t i;
        if (take > n) {
            take = n;
        }
        for (i = 0; i < take; i++) {
            s->block[s->held + i] = data[i];
        }
        s->held += take;
        data += take;
        n -= take;
        if (s->held == 64) {
            compress(s->h, s->block);
            s->held = 0;
        }
    }
}

static void sha256_final(sha256_t *s, uint8_t out[32])
{
    /* The padding: a byte with the one bit, zeros to the 56th byte of the
     * block, then the count of all the bits, eight bytes, the greatest first */
    uint64_t bits = s->length * 8;
    uint8_t one = 0x80, zero = 0, count[8];
    int i;
    sha256_update(s, &one, 1);
    while (s->held != 56) {
        sha256_update(s, &zero, 1);
    }
    for (i = 0; i < 8; i++) {
        count[i] = (uint8_t)(bits >> (56 - 8 * i));
    }
    sha256_update(s, count, 8);
    for (i = 0; i < 8; i++) {
        out[4 * i] = (uint8_t)(s->h[i] >> 24);
        out[4 * i + 1] = (uint8_t)(s->h[i] >> 16);
        out[4 * i + 2] = (uint8_t)(s->h[i] >> 8);
        out[4 * i + 3] = (uint8_t)s->h[i];
    }
}

static void sha256(const uint8_t *data, size_t n, uint8_t out[32])
{
    sha256_t s;
    sha256_init(&s);
    sha256_update(&s, data, n);
    sha256_final(&s, out);
}

/* ─── The message's syntax ────────────────────────────────────────────── */

static const uint8_t OID_SIGNED_DATA[9] = { 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x07, 0x02 };
static const uint8_t OID_DATA[9] = { 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x07, 0x01 };
static const uint8_t OID_CONTENT_TYPE[9] = { 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x09, 0x03 };
static const uint8_t OID_MESSAGE_DIGEST[9] = { 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x09, 0x04 };
static const uint8_t OID_RSA[9] = { 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01 };
/* What stands before a SHA-256 digest inside an RSA signature of PKCS#1 */
static const uint8_t DIGEST_INFO[19] = { 0x30, 0x31, 0x30, 0x0d, 0x06, 0x09, 0x60, 0x86, 0x48, 0x01,
                                         0x65, 0x03, 0x04, 0x02, 0x01, 0x05, 0x00, 0x04, 0x20 };

/* One element of DER read at `*at`, not past `end`: its tag, and what it
 * holds. 0 when what is there is not an element whole. (The tag is one byte:
 * all the elements here have such. The cursor and what is held are not the
 * same variable: the cursor ends past the element, what is held begins at
 * it.) */
static int der_read(const uint8_t **at, const uint8_t *end, uint8_t *tag, const uint8_t **held, size_t *length)
{
    const uint8_t *p = *at;
    size_t n;
    if ((size_t)(end - p) < 2) {
        return 0;
    }
    *tag = *p++;
    n = *p++;
    if (n & 0x80) {
        int digits = n & 0x7f, i;
        if (digits == 0 || digits > 4 || (size_t)(end - p) < (size_t)digits) {
            return 0;
        }
        n = 0;
        for (i = 0; i < digits; i++) {
            n = n << 8 | *p++;
        }
    }
    if ((size_t)(end - p) < n) {
        return 0;
    }
    *held = p;
    *length = n;
    *at = p + n;
    return 1;
}

/* ─── RSA ─────────────────────────────────────────────────────────────── */

#define LIMBS 64               /* 32-bit words: 2048 bits */

typedef struct {
    uint32_t n[LIMBS];         /* the modulus */
    uint32_t r2[LIMBS];        /* 2^4096 modulo it */
    uint32_t n0inv;            /* the negative of its inverse, modulo 2^32 */
} rsa_t;

/* A number of at most 256 bytes written the greatest first, as words the
 * least first */
static void from_bytes(uint32_t *r, const uint8_t *p, size_t n)
{
    size_t i;
    for (i = 0; i < LIMBS; i++) {
        r[i] = 0;
    }
    for (i = 0; i < n; i++) {
        r[i >> 2] |= (uint32_t)p[n - 1 - i] << (8 * (i & 3));
    }
}

static int not_less(const uint32_t *a, const uint32_t *n)
{
    int i;
    for (i = LIMBS - 1; i >= 0; i--) {
        if (a[i] != n[i]) {
            return a[i] > n[i];
        }
    }
    return 1;
}

static void take_away(uint32_t *a, const uint32_t *n)
{
    uint32_t borrow = 0;
    int i;
    for (i = 0; i < LIMBS; i++) {
        uint64_t x = (uint64_t)a[i] - n[i] - borrow;
        a[i] = (uint32_t)x;
        borrow = (uint32_t)(x >> 32) & 1;
    }
}

/* a·b·2^-2048 modulo n (Montgomery's product), for a and b below n */
static void mont_mul(const rsa_t *k, const uint32_t *a, const uint32_t *b, uint32_t *r)
{
    uint32_t t[LIMBS + 2];
    int i, j;

    for (i = 0; i < LIMBS + 2; i++) {
        t[i] = 0;
    }
    for (i = 0; i < LIMBS; i++) {
        uint64_t carry = 0, x;
        uint32_t m;
        for (j = 0; j < LIMBS; j++) {
            x = (uint64_t)t[j] + (uint64_t)a[j] * b[i] + carry;
            t[j] = (uint32_t)x;
            carry = x >> 32;
        }
        x = (uint64_t)t[LIMBS] + carry;
        t[LIMBS] = (uint32_t)x;
        t[LIMBS + 1] = (uint32_t)(x >> 32);
        m = t[0] * k->n0inv;
        x = (uint64_t)t[0] + (uint64_t)m * k->n[0];
        carry = x >> 32;
        for (j = 1; j < LIMBS; j++) {
            x = (uint64_t)t[j] + (uint64_t)m * k->n[j] + carry;
            t[j - 1] = (uint32_t)x;
            carry = x >> 32;
        }
        x = (uint64_t)t[LIMBS] + carry;
        t[LIMBS - 1] = (uint32_t)x;
        t[LIMBS] = t[LIMBS + 1] + (uint32_t)(x >> 32);
    }
    if (t[LIMBS] != 0 || not_less(t, k->n)) {
        take_away(t, k->n);
    }
    for (i = 0; i < LIMBS; i++) {
        r[i] = t[i];
    }
}

static void rsa_setup(rsa_t *k)
{
    /* The inverse of the least word of n modulo 2^32, by Newton's way: each
     * step doubles the digits that are right, and one is right to begin with */
    uint32_t inv = 1;
    int i, bit;

    for (i = 0; i < 5; i++) {
        inv *= 2 - k->n[0] * inv;
    }
    k->n0inv = 0 - inv;
    /* 2^2048 modulo n, which is 2^2048 - n as the first bit of n is set;
     * then doubled 2048 times modulo n: 2^4096 modulo n */
    for (i = 0; i < LIMBS; i++) {
        k->r2[i] = ~k->n[i];
    }
    for (i = 0; i < LIMBS && ++k->r2[i] == 0; i++) {
        /* until a word takes the one without overflowing */
    }
    for (bit = 0; bit < 2048; bit++) {
        uint32_t over = k->r2[LIMBS - 1] >> 31;
        for (i = LIMBS - 1; i > 0; i--) {
            k->r2[i] = k->r2[i] << 1 | k->r2[i - 1] >> 31;
        }
        k->r2[0] <<= 1;
        /* Since r2 < n before doubling, 2*r2 < 2*n; subtracting n once
         * whenever it reached n or overflowed 2^2048 keeps r2 < n */
        if (over || not_less(k->r2, k->n)) {
            take_away(k->r2, k->n);
        }
    }
}

/* The key of an X.509 certificate of ours: RSA of 2048 bits, the exponent 65537 */
static int certificate_key(const uint8_t *cert, size_t size, rsa_t *k)
{
    const uint8_t *at = cert, *end = cert + size, *held, *held2;
    uint8_t tag;
    size_t len, len2;
    int i;

    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30 && at == end, "the certificate is not one element whole");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the certificate's signed part");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len), "nothing in the certificate's signed part");
    if (tag == 0xa0) {
        /* Its version in [0] stands before the rest */
        UNLESS(der_read(&at, end, &tag, &held, &len), "nothing after the certificate's version");
    }
    UNLESS(tag == 0x02, "the certificate's number");
    for (i = 0; i < 4; i++) {
        /* Its algorithm, who gave it, for how long, to whom */
        UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the certificate's algorithm, giver, time or taker");
    }
    /* (Version-3 extensions may follow the key, so the signed part need not
     * end here) */
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the certificate's key");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the key's algorithm");
    held2 = held;
    UNLESS(der_read(&held2, held + len, &tag, &held, &len2) && tag == 0x06 && len2 == sizeof(OID_RSA)
           && same(held, OID_RSA, len2), "the key is not RSA's");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x03 && at == end && len >= 1 && held[0] == 0,
           "the key's bits");
    at = held + 1;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30 && at == end, "the RSA key");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x02, "the modulus");
    /* The modulus, without the byte that keeps its first bit a sign's */
    if (len > 1 && held[0] == 0) {
        held++;
        len--;
    }
    UNLESS(len == 256 && (held[0] & 0x80), "the modulus is not of 2048 bits");
    UNLESS(der_read(&at, end, &tag, &held2, &len2) && at == end && tag == 0x02 && len2 == 3
           && held2[0] == 1 && held2[1] == 0 && held2[2] == 1, "the exponent is not 65537");
    from_bytes(k->n, held, 256);
    rsa_setup(k);
    return 1;
}

/* The signature's number to the 65537th power modulo n, as 256 bytes, the
 * greatest first */
static void rsa_open(const rsa_t *k, const uint8_t *signature, uint8_t em[256])
{
    uint32_t s[LIMBS], a[LIMBS], r[LIMBS], one[LIMBS];
    int i;

    from_bytes(s, signature, 256);
    mont_mul(k, s, k->r2, a);          /* the signature, times 2^2048 */
    for (i = 0; i < 16; i++) {
        mont_mul(k, a, a, a);          /* to the 65536th power */
    }
    mont_mul(k, s, k->r2, r);          /* the signature again, times 2^2048 */
    mont_mul(k, a, r, a);              /* times the signature: the 65537th power */
    for (i = 0; i < LIMBS; i++) {
        one[i] = 0;
    }
    one[0] = 1;
    mont_mul(k, a, one, r);            /* without the 2^2048 */
    for (i = 0; i < 256; i++) {
        em[255 - i] = (uint8_t)(r[i >> 2] >> (8 * (i & 3)));
    }
}

/* Whether the signature is the digest's, by PKCS#1 v1.5 with SHA-256 */
static int rsa_right(const rsa_t *k, const uint8_t *signature, size_t size, const uint8_t hash[32])
{
    uint8_t em[256];
    int at;

    UNLESS(size == 256, "the signature is not 256 bytes");
    {
        uint32_t s[LIMBS];
        from_bytes(s, signature, 256);
        UNLESS(!not_less(s, k->n), "the signature's number is not below the modulus");
    }
    rsa_open(k, signature, em);
    /* 0x00, 0x01, bytes of 0xFF (eight at the least), 0x00, then the digest
     * with what names its kind, to the last byte */
    UNLESS(em[0] == 0x00 && em[1] == 0x01, "the padding of the signature");
    for (at = 2; at < 256 && em[at] == 0xff; at++) {
        /* over the padding */
    }
    UNLESS(at >= 10 && at < 256 && em[at] == 0x00, "the padding of the signature");
    at++;
    UNLESS(256 - at == sizeof(DIGEST_INFO) + 32 && same(em + at, DIGEST_INFO, sizeof(DIGEST_INFO))
           && same(em + at + sizeof(DIGEST_INFO), hash, 32), "the digest in the signature is not the one signed");
    return 1;
}

/* ─── The signature ───────────────────────────────────────────────────── */

/* Whether `sig` (a PKCS#7 SignedData, of `size` bytes) is a signature of
 * `data` (of `data_size` bytes) made with this loader's key */
static int signature_right(const uint8_t *sig, size_t size, const uint8_t *data, size_t data_size)
{
    const uint8_t *end = sig + size, *at = sig, *held, *held2;
    const uint8_t *certs, *cert, *signers, *attributes, *signature;
    size_t len, len2, certs_size, signers_size, cert_size, attributes_size, signature_size;
    uint8_t tag;
    uint8_t digest[32], hash[32];
    int has_kind = 0, has_digest = 0;

    /* ContentInfo: the kind, then [0] the SignedData */
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30 && at == end, "no ContentInfo whole");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x06 && len == sizeof(OID_SIGNED_DATA)
           && same(held, OID_SIGNED_DATA, len), "the content is not signed data");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0xa0 && at == end, "no [0] with the signed data");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30 && at == end, "the signed data is not one element whole in [0]");
    at = held;
    end = held + len;
    /* SignedData: the version, the digests' kinds, the content's kind (and
     * no content: it is beside), the certificates, the signers */
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x02, "the version of the signed data");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x31, "the digests' kinds");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the content's kind");
    {
        const uint8_t *kind = held;
        UNLESS(der_read(&kind, held + len, &tag, &held2, &len2) && tag == 0x06 && len2 == sizeof(OID_DATA)
               && same(held2, OID_DATA, len2) && kind == held + len, "the content is not beside the signature");
    }
    UNLESS(der_read(&at, end, &tag, &certs, &certs_size) && tag == 0xa0, "the certificates");
    UNLESS(der_read(&at, end, &tag, &signers, &signers_size) && tag == 0x31 && at == end, "the signers");
    /* The one certificate: it must be this loader's own (from where the
     * element begins to where it ends, its tag and length with it) */
    at = certs;
    UNLESS(der_read(&at, certs + certs_size, &tag, &held, &len) && tag == 0x30, "the one certificate");
    cert = certs;
    cert_size = (size_t)(at - certs);
    sha256(cert, cert_size, digest);
    UNLESS(same(digest, verify_own_key, 32), "the certificate is not this loader's key");
    /* The one signer: the version, who, the digest's kind, what is signed,
     * the signature's kind, the signature */
    at = signers;
    end = signers + signers_size;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30 && at == end, "the one signer");
    at = held;
    end = held + len;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x02, "the signer's version");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "who the signer is");
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the digest's kind of the signer");
    attributes = at;
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0xa0, "what is signed");
    attributes_size = (size_t)(at - attributes);
    UNLESS(der_read(&at, end, &tag, &held, &len) && tag == 0x30, "the signature's kind");
    UNLESS(der_read(&at, end, &tag, &signature, &signature_size) && tag == 0x04 && at == end, "the signature");
    /* What is signed, one attribute after another: the kind of the content
     * and the digest of it, which must be the kernel's */
    sha256(data, data_size, digest);
    {
        const uint8_t *one_at = attributes, *one_end;
        /* (The element's tag and length are at its first bytes: the content
         * follows them) */
        UNLESS(der_read(&one_at, attributes + attributes_size, &tag, &held, &len) && tag == 0xa0, "what is signed, read again");
        at = held;
        one_end = held + len;
        while (at != one_end) {
            const uint8_t *attribute_end, *kind, *values, *values_end, *value;
            size_t kind_size, value_size;
            UNLESS(der_read(&at, one_end, &tag, &held, &len) && tag == 0x30, "an attribute");
            attribute_end = held + len;
            UNLESS(der_read(&held, attribute_end, &tag, &kind, &kind_size) && tag == 0x06, "an attribute's kind");
            UNLESS(der_read(&held, attribute_end, &tag, &values, &len2) && tag == 0x31 && held == attribute_end,
                   "an attribute's values");
            values_end = values + len2;
            UNLESS(der_read(&values, values_end, &tag, &value, &value_size) && values == values_end, "an attribute's one value");
            if (kind_size == sizeof(OID_CONTENT_TYPE) && same(kind, OID_CONTENT_TYPE, kind_size)
                && tag == 0x06 && value_size == sizeof(OID_DATA) && same(value, OID_DATA, value_size)) {
                has_kind = 1;
            }
            if (kind_size == sizeof(OID_MESSAGE_DIGEST) && same(kind, OID_MESSAGE_DIGEST, kind_size)
                && tag == 0x04 && value_size == 32 && same(value, digest, 32)) {
                has_digest = 1;
            }
        }
    }
    UNLESS(has_kind, "what is signed does not say the content is data");
    UNLESS(has_digest, "what is signed does not carry the kernel's digest");
    /* The signature is over the attributes as a SET: the element's first
     * byte stands for that here, and all the rest is as it is */
    {
        rsa_t key;
        uint8_t set = 0x31;
        sha256_t s;
        UNLESS(certificate_key(cert, cert_size, &key), "the certificate's key");
        sha256_init(&s);
        sha256_update(&s, &set, 1);
        sha256_update(&s, attributes + 1, attributes_size - 1);
        sha256_final(&s, hash);
        return rsa_right(&key, signature, signature_size, hash);
    }
}

int verify_kernel(const uint8_t *file, size_t size, size_t *kernel_size)
{
    const uint8_t *tail;
    uint32_t said;

    UNLESS(verify_has_key(), "this loader holds no key");
    UNLESS(size >= 8 + 40, "the kernel is too short to carry a signature");
    tail = file + size - 8;
    UNLESS(tail[0] == 'F' && tail[1] == 'S' && tail[2] == 'G' && tail[3] == '1', "no mark of a signature at the kernel's end");
    said = (uint32_t)tail[4] | (uint32_t)tail[5] << 8 | (uint32_t)tail[6] << 16 | (uint32_t)tail[7] << 24;
    UNLESS(said != 0 && said <= size - 8, "the length said for the signature");
    *kernel_size = size - 8 - said;
    return signature_right(file + *kernel_size, said, file, *kernel_size);
}
