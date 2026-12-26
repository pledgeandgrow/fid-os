#!/usr/bin/env python3
# sign-efi.py — the signatures of UEFI programs and keys for Secure Boot.
#
# With Secure Boot on, a PC's firmware starts only a program that carries a
# signature it can follow to a certificate in its own list (db). This makes
# such a signature for a program of ours, with a key of our own, in the form
# every firmware checks (the same as Windows' Authenticode: a PKCS#7
# signature over the SHA-256 digest of the program, in the certificate
# table of the PE file).
#
#   python scripts/sign-efi.py keygen <key.pem> <cert.pem> ["name"]
#       A new RSA key of 2048 bits and the certificate that says it belongs
#       to `name` (ten years; it signs programs, nothing else is claimed of
#       it). The key is secret: it stays out of the tree and of any stick.
#   python scripts/sign-efi.py sign <key.pem> <cert.pem> <in.EFI> <out.EFI>
#       The program signed (a program signed before is signed anew: its old
#       signature is replaced). Nothing else in the file changes.
#   python scripts/sign-efi.py check <file.EFI> [<cert.pem>]
#       Whether the program is signed, by whom, and whether the signature is
#       right for the file (and made with the certificate, when given).
#   python scripts/sign-efi.py sign-kernel <key.pem> <cert.pem> <in.bin> <out.bin>
#       The kernel with a signature of its bytes after it, for a stick whose
#       loader is signed: that loader starts no kernel but one signed with
#       the certificate it was signed with itself (the digest of which it
#       holds: `sign` puts it in the loader before signing it).
#   python scripts/sign-efi.py check-kernel <kernel.bin> [<cert.pem>]
#       Whether that is right, by the loader's own steps.
#   python scripts/sign-efi.py platform-key <key.pem> <cert.pem> <FIDES.PK>
#       The key of the platform (the firmware's variable PK) ready to go in:
#       a list holding the one certificate, with a time stamp and a signature
#       of the list made by that very key before it (some firmware, the
#       emulator's among them, takes the key of the platform in no other way).
#       The signature can be made here, when the stick is made, since what it
#       covers is all fixed beforehand; only its result goes on the stick.
#   python scripts/sign-efi.py check-pk <FIDES.PK> [<cert.pem>]
#       Whether that is right, by the firmware's steps and by openssl's own.
#
# Needs nothing but Python 3 and the openssl program, for the key, the
# certificate and the signature. (`check` goes through the steps of the
# firmware's own verifier: the digest is of the file's headers and sections
# with its checksum and the place of the signature left out, the signature is
# over the signer's attributes, and they carry the digest of the content.)
import os
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import hashlib

OPENSSL = os.environ.get('OPENSSL', 'openssl')


def guid(text):
    """A GUID as one reads it ({a5c059a1-94e4-...}), turned into the bytes it
    lies in memory as. GUIDs are written here in that form only, and turned
    by this: the first three numbers lie the other way round in memory, and
    a GUID changed by eye works not at all, and nothing says so."""
    return uuid.UUID(text).bytes_le


# gEfiCertPkcs7Guid (MdePkg.dec): the mark of a PKCS#7 signature in the
# certificate table's entry. The firmware compares the entry's GUID with this
# one and passes an entry with another GUID over without a word, so the image
# counts as unsigned.
PKCS7_GUID = guid('4aafd29d-68df-49ee-8aa9-347d375665a7')


def openssl(args, data=None):
    r = subprocess.run([OPENSSL] + args, input=data, capture_output=True)
    if r.returncode != 0:
        sys.exit('openssl %s failed:\n%s' % (args[0], r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def keygen(key, cert, name):
    for p in (key, cert):
        if os.path.exists(p):
            sys.exit('%s exists: not replaced (a new key is a new name for the firmware)' % p)
    openssl(['req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-days', '36500',
             '-keyout', key, '-out', cert, '-subj', '/CN=%s/' % name,
             '-addext', 'keyUsage=digitalSignature,keyCertSign'])
    print('%s and %s: a key and its certificate, "%s"' % (key, cert, name))


class Pe:
    """The little of a PE file the signature is placed in"""

    def __init__(self, data):
        self.data = bytearray(data)
        d = self.data
        if d[:2] != b'MZ':
            sys.exit('not a PE program (no MZ)')
        pe = struct.unpack_from('<I', d, 0x3C)[0]
        if d[pe:pe + 4] != b'PE\0\0':
            sys.exit('not a PE program (no PE signature)')
        nsec = struct.unpack_from('<H', d, pe + 6)[0]
        opt_size = struct.unpack_from('<H', d, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from('<H', d, opt)[0]
        if magic == 0x20B:
            ndirs_at, dirs_at = opt + 108, opt + 112
        elif magic == 0x10B:
            ndirs_at, dirs_at = opt + 92, opt + 96
        else:
            sys.exit('a PE file of a kind not known: optional header magic 0x%x' % magic)
        self.checksum_at = opt + 64
        self.headers_size = struct.unpack_from('<I', d, opt + 60)[0]
        if struct.unpack_from('<I', d, ndirs_at)[0] < 5:
            sys.exit('the optional header has no place for the certificate table')
        self.secdir_at = dirs_at + 4 * 8
        self.sections = []
        for i in range(nsec):
            s = opt + opt_size + 40 * i
            size, at = struct.unpack_from('<II', d, s + 16)
            self.sections.append((at, size))

    def signature(self):
        """Where the certificate table is in the file: (offset, size), or None"""
        off, size = struct.unpack_from('<II', self.data, self.secdir_at)
        return (off, size) if size else None

    def digest(self):
        """The SHA-256 digest the firmware computes of the program (as TianoCore's
        HashPeImage does, and Windows): the file from its beginning to the
        certificate table, with the checksum field and the place of the
        certificate table left out of the stream (not zeroed: left out)"""
        d = self.data
        h = hashlib.sha256()
        ck, sec = self.checksum_at, self.secdir_at
        h.update(d[:ck])
        h.update(d[ck + 4:sec])
        h.update(d[sec + 8:self.headers_size])
        hashed = self.headers_size
        # The sections in the order they lie in the file; ones with no data
        # of their own in it (.bss) are passed over
        for at, size in sorted(self.sections):
            if size:
                h.update(d[at:at + size])
                hashed += size
        # Whatever lies between the last section and the certificate table
        sig = self.signature()
        extra = len(d) - (sig[1] if sig else 0) - hashed
        if extra > 0:
            h.update(d[hashed:hashed + extra])
        return h.digest()


# ─── The signed data ──────────────────────────────────────────────────
# What a firmware finds in the certificate table is a PKCS#7 SignedData
# (Windows' Authenticode) whose content is SpcIndirectDataContent, and whose
# last bytes are the digest of the program. The signer carries two signed
# attributes (what kind of thing the content is, and the digest of the
# content), and the signature is over those. It is the form Windows' own
# signer leaves: read byte for byte in the firmware programs of this machine
# (bootmgfw.efi, SecureBootRecovery.efi) and in TianoCore's verifier,
# CryptAuthenticode.c. Two things there are not as the message syntax would
# have them, and a verifier goes by them:
#   - the content stands in [0] as its own SEQUENCE, with no OCTET STRING
#     around it (the firmware takes the SEQUENCE's length from there and
#     looks for the digest at its end);
#   - the firmware hands the content to the signature check WITHOUT its tag
#     and length, so the digest among the signed attributes is of that too.
# It is built here element by element; openssl makes the signature itself.

OID_SHA256 = bytes.fromhex('608648016503040201')              # 2.16.840.1.101.3.4.2.1
OID_SHA256_RSA = bytes.fromhex('2a864886f70d01010b')          # 1.2.840.113549.1.1.11
OID_SIGNED_DATA = bytes.fromhex('2a864886f70d010702')         # 1.2.840.113549.1.7.2
OID_SPC_INDIRECT_DATA = bytes.fromhex('2b060104018237020104')  # 1.3.6.1.4.1.311.2.1.4
OID_SPC_SIP_INFO = bytes.fromhex('2b06010401823702011e')      # 1.3.6.1.4.1.311.2.1.30
OID_SPC_PE_IMAGE_DATA = bytes.fromhex('2b06010401823702010f')  # 1.3.6.1.4.1.311.2.1.15
OID_CONTENT_TYPE = bytes.fromhex('2a864886f70d010903')          # 1.2.840.113549.1.9.3
OID_MESSAGE_DIGEST = bytes.fromhex('2a864886f70d010904')        # 1.2.840.113549.1.9.4
SHA1_NULL = b'\x05\x00'                   # an algorithm with no parameters: NULL


def der(tag, *parts):
    """One element of DER: its tag, its length, what it holds"""
    body = b''.join(parts)
    n = len(body)
    if n < 0x80:
        size = bytes([n])
    else:
        digits = n.to_bytes((n.bit_length() + 7) // 8, 'big')
        size = bytes([0x80 | len(digits)]) + digits
    return bytes([tag]) + size + body


def inner(data):
    """What one DER element holds, without its tag and length"""
    n, p = data[1], 2
    if n & 0x80:
        p += n & 0x7f
    return data[p:]


def elements(data):
    """The elements a DER sequence holds, each as it is written: tag,
    length, content (a zero byte is no element: it is padding)"""
    out, at = [], 0
    while at + 2 <= len(data) and data[at] != 0:
        n, p = data[at + 1], at + 2
        if n & 0x80:
            k = n & 0x7f
            n = int.from_bytes(data[p:p + k], 'big')
            p += k
        out.append(data[at:p + n])
        at = p + n
    return out


def indirect_data(digest):
    """Authenticode's SpcIndirectDataContent: of what kind of thing the
    digest is (a PE program), then the digest"""
    image = der(0x30, der(0x02, b'\x01'),                       # SpcSipInfo: version 1
                der(0x30, der(0x06, OID_SPC_PE_IMAGE_DATA),
                    der(0x30, der(0x04, b'PE\0\0'))))
    kind = der(0x30, der(0x06, OID_SPC_SIP_INFO), der(0xA0, image))
    digest_info = der(0x30, der(0x30, der(0x06, OID_SHA256), SHA1_NULL), der(0x04, digest))
    return der(0x30, kind, digest_info)


def signer_attributes(content):
    """The signer's signed attributes, each as it is written: the kind of the
    content, and the digest of the content as the firmware reads it (without
    its tag and length)"""
    return [
        der(0x30, der(0x06, OID_CONTENT_TYPE), der(0x31, der(0x06, OID_SPC_INDIRECT_DATA))),
        der(0x30, der(0x06, OID_MESSAGE_DIGEST),
            der(0x31, der(0x04, hashlib.sha256(inner(content)).digest()))),
    ]


def signed_data(cert_der, key, content):
    """A PKCS#7 SignedData whose content is `content`, signed by the one whose
    certificate `cert_der` is (which is in it too): the signature is over the
    signer's attributes"""
    fields = elements(inner(elements(inner(cert_der))[0]))   # the certificate's signed part
    at = 1 if fields[0][0] == 0xA0 else 0                     # its [0] version is optional
    serial, issuer = fields[at], fields[at + 2]
    attributes = signer_attributes(content)
    # (The attributes as one SET: what is signed, in their order here)
    signature = openssl(['dgst', '-sha256', '-sign', key], der(0x31, *attributes))
    signer = der(0x30, der(0x02, b'\x01'),                       # version 1
                 der(0x30, issuer, serial),                      # who, by name and number
                 der(0x30, der(0x06, OID_SHA256), SHA1_NULL),    # the digest's algorithm
                 der(0xA0, *attributes),                         # what is signed
                 der(0x30, der(0x06, OID_SHA256_RSA), SHA1_NULL),  # the signature's
                 der(0x04, signature))
    data = der(0x30, der(0x02, b'\x01'),                         # version 1
                der(0x31, der(0x30, der(0x06, OID_SHA256), SHA1_NULL)),
                der(0x30, der(0x06, OID_SPC_INDIRECT_DATA),      # the content's kind
                    der(0xA0, content)),                          # and the content, as its own SEQUENCE
                der(0xA0, cert_der),                             # the certificates
                der(0x31, signer))                               # the signers
    return der(0x30, der(0x06, OID_SIGNED_DATA), der(0xA0, data))


def read_signed_data(cms):
    """What a SignedData holds, as it was written: the certificate, the
    content, and for the one signer its signed attributes (as they are
    written), the algorithm of its signature, and the signature"""
    top = elements(inner(cms))                                   # the kind, [0] the data
    if len(top) != 2 or top[0] != der(0x06, OID_SIGNED_DATA):
        sys.exit('not a PKCS#7 SignedData')
    try:
        data = elements(inner(elements(inner(top[1]))[0]))         # version, digests, content, certificates, signers
        content_info = elements(inner(data[2]))
        signers = elements(inner(data[4]))
        s = elements(inner(signers[0]))
        # version, issuer and number, digest's algorithm, [attributes], signature's algorithm, signature
        if s[3][0] != 0xA0:
            raise IndexError
        held = elements(inner(content_info[1]))[0]
        if held[0] != 0x30:
            sys.exit('the content does not stand in [0] as its own SEQUENCE, as the firmware reads it')
        return {
            'certificates': [x for x in elements(inner(data[3]))],
            'content': held,
            'content_kind': inner(content_info[0]),
            'attributes': elements(inner(s[3])),
            'signature_algorithm': s[4],
            'signature': inner(s[5]),
        }
    except (IndexError, ValueError):
        sys.exit('a signature of another form than this tool writes (the content or the signed attributes are missing): not checked')


def signer_says(attributes, signature, cert_der):
    """Whether `signature` is over the attributes (as a SET) made by the one
    whose certificate `cert_der` is; and who that one is"""
    with tempfile.TemporaryDirectory() as here:
        def place(name, data):
            p = os.path.join(here, name)
            open(p, 'wb').write(data)
            return p
        signer = place('signer.der', cert_der)
        who = openssl(['x509', '-inform', 'DER', '-in', signer, '-noout', '-subject']).decode('utf-8', 'replace').strip()
        who = who[len('subject='):] if who.startswith('subject=') else who
        pub = place('pub.pem', openssl(['x509', '-inform', 'DER', '-in', signer, '-pubkey', '-noout']))
        made = place('made.bin', signature)
        r = subprocess.run([OPENSSL, 'dgst', '-sha256', '-verify', pub, '-signature', made],
                           input=der(0x31, *attributes), capture_output=True)
    return r.returncode == 0, who.strip().replace(' = ', '=')


# Where the loader keeps the SHA-256 digest of the certificate it is signed
# with (boot/efi/verify.c): 32 bytes of a mark, then one that says whether a
# key is in. It is put in before the loader itself is signed, so that it is
# under the loader's signature, and a signed loader starts only a kernel that
# is signed with that key.
KEY_MARK = b'FIDESOS-KEY-SHA256-0000000000000' + b'F'
assert len(KEY_MARK) == 33
KERNEL_MARK = b'FSG1'


def put_own_key(data, cert_der):
    """The digest of the certificate where a program keeps its own key, if it
    keeps one. Returns True when the mark was replaced."""
    at = data.find(KEY_MARK)
    if at < 0:
        return False
    if data.find(KEY_MARK, at + 1) >= 0:
        sys.exit('the mark of the key is twice in the program')
    data[at:at + len(KEY_MARK)] = hashlib.sha256(cert_der).digest() + b'K'
    return True


# Where the kernel keeps the digest of the certificate it is signed with
# (kernel/update.fd): the 33 bytes of the key, then a mark of where they end.
# The mark is what is looked for, so that a kernel signed before with another
# key is given the new key's digest, not left with the old one's.
KERNEL_KEY_END = b'FIDESOS-KEY-END'


def put_kernel_key(data, cert_der):
    """The digest of the certificate where the kernel keeps its key, if it
    keeps one. Returns True when it was put."""
    at = data.find(KERNEL_KEY_END)
    if at < 0:
        return False
    if data.find(KERNEL_KEY_END, at + 1) >= 0:
        sys.exit("the mark of the kernel's key is twice in the kernel")
    if at < 33:
        sys.exit("the mark of the kernel's key is too near the kernel's start")
    data[at - 33:at] = hashlib.sha256(cert_der).digest() + b'K'
    return True


# The kernel's version (kernel/update.fd), under its signature too: fourteen
# figures, the day and the time it was signed (UTC), or what FIDES_VERSION in
# the environment says. A kernel takes an update only of a later version.
VERSION_BEGIN = b'FIDESOS-VERSION-'
VERSION_END = b'FIDESOS-VERSION-END'


def kernel_version(data):
    """The version in a kernel's bytes, as text; None when it has no place for one"""
    at = data.find(VERSION_END)
    if at < 30 or data[at - 30:at - 14] != VERSION_BEGIN:
        return None
    return data[at - 14:at].decode('ascii', 'replace')


def put_kernel_version(data):
    """The version put where the kernel keeps it: as text, or None"""
    if kernel_version(data) is None:
        return None
    at = data.find(VERSION_END)
    if data.find(VERSION_END, at + 1) >= 0:
        sys.exit("the mark of the kernel's version is twice in the kernel")
    version = os.environ.get('FIDES_VERSION') or time.strftime(
        '%Y%m%d%H%M%S', time.gmtime(int(os.environ.get('SOURCE_DATE_EPOCH', time.time()))))
    if len(version) != 14 or not version.isdigit():
        sys.exit('FIDES_VERSION is fourteen figures (year, month, day, hours, minutes, seconds)')
    data[at - 14:at] = version.encode()
    return version


def sign(key, cert, source, target):
    pe = Pe(open(source, 'rb').read())
    old = pe.signature()
    if old is not None:
        # Signed before: the old table goes, and the file ends where it began
        # (the key put in it the first time stays)
        del pe.data[old[0]:]
        struct.pack_into('<II', pe.data, pe.secdir_at, 0, 0)
    cert_der = openssl(['x509', '-in', cert, '-outform', 'DER'])
    put_own_key(pe.data, cert_der)
    cms = signed_data(cert_der, key, indirect_data(pe.digest()))
    # WIN_CERTIFICATE_UEFI_GUID: length, revision 2.0.0, kind 0x0EF1, the
    # kind's own GUID, then the signature, then zero bytes to a multiple of
    # eight. The length counts all of it (as Windows' signer counts it), so
    # a walker that steps by the length alone lands on the next entry
    one = 24 + len(cms) + (8 - (24 + len(cms)) % 8) % 8
    entry = struct.pack('<IHH', one, 0x0200, 0x0EF1) + PKCS7_GUID + cms
    entry += b'\0' * (-len(entry) % 8)
    if len(pe.data) % 8:
        pe.data += b'\0' * (8 - len(pe.data) % 8)
    at = len(pe.data)
    pe.data += entry
    struct.pack_into('<II', pe.data, pe.secdir_at, at, len(entry))
    open(target, 'wb').write(pe.data)
    print('%s: signed as %s (%d bytes of signature)' % (source, target, len(entry)))


def as_firmware_reads(content):
    """The content as the firmware reads it: the SEQUENCE's tag and length
    taken off, the length being in the short form or the long form of one or
    two bytes (no other is read); None when it is written another way"""
    n = content[1]
    if n & 0x80 == 0:
        return content[2:2 + (n & 0x7f)]
    if n == 0x81:
        return content[3:3 + content[2]]
    if n == 0x82:
        return content[4:4 + (content[2] << 8) + content[3]]
    return None


def check(path, cert=None):
    pe = Pe(open(path, 'rb').read())
    sig = pe.signature()
    if sig is None:
        print('%s: not signed (Secure Boot refuses it)' % path)
        return 1
    off, size = sig
    # The firmware walks the table entry by entry: each entry says how long
    # it is and is rounded up to a multiple of eight, and the walk has to end
    # where the table does
    length, revision, kind = struct.unpack_from('<IHH', pe.data, off)
    walks = length > 24 and off + size <= len(pe.data) and off + length + (-length % 8) == off + size
    if not walks or kind != 0x0EF1 or pe.data[off + 8:off + 24] != PKCS7_GUID:
        print('%s: a certificate table that is not what UEFI expects' % path)
        return 1
    cms = bytes(pe.data[off + 24:off + length])
    sd = read_signed_data(cms)
    # What the firmware does, step by step (TianoCore's verifier)
    faults = []
    if cms[1] & 0x82 != 0x82 or cms[32:41] != OID_SHA256:
        faults.append("the digest's kind is not where the firmware looks for it (SHA-256, from the 32nd byte)")
    if sd['content_kind'] != OID_SPC_INDIRECT_DATA:
        faults.append("the content is not of the kind a program's digest is kept in")
    read = as_firmware_reads(sd['content'])
    if read is None:
        faults.append("the length of the content is written in a form the firmware does not read")
    else:
        if not read.endswith(pe.digest()):
            faults.append("the digest at the content's end is not this file's")
        attributes = {}
        for a in sd['attributes']:
            oid, *values = elements(inner(a))
            attributes[inner(oid)] = [inner(v) for v in elements(inner(values[0]))] if values else []
        if attributes.get(OID_CONTENT_TYPE) != [OID_SPC_INDIRECT_DATA]:
            faults.append("the signed attributes do not say what the content is")
        if attributes.get(OID_MESSAGE_DIGEST) != [hashlib.sha256(read).digest()]:
            faults.append("the signed digest is not the digest of the content as the firmware reads it")
    if sd['signature_algorithm'] != der(0x30, der(0x06, OID_SHA256_RSA), SHA1_NULL):
        faults.append('the signature is not of the kind SHA-256 with RSA')
    # The signer's certificate, its key, and the signature over the
    # attributes checked with that key
    if not sd['certificates']:
        faults.append('no certificate is in the signature')
        who = 'nobody'
    else:
        right, who = signer_says(sd['attributes'], sd['signature'], sd['certificates'][0])
        if not right:
            faults.append("the signature is not the signer's")
    print('%s: signed by "%s"; the signature is %s for this file' % (path, who, 'right' if not faults else 'WRONG'))
    for f in faults:
        print('  ' + f)
    if cert:
        c = openssl(['x509', '-in', cert, '-outform', 'DER'])
        print('  made with the certificate given: %s' % ('yes' if c in sd['certificates'] else 'no'))
    return 0 if not faults else 1


# ─── The key of the platform ──────────────────────────────────────────
# The key of the platform (the firmware's variable PK) goes in as a variable
# written "with a signature": a time stamp and a descriptor of a signature
# stand before the list of certificates. While the lists of keys are open (no
# key of the platform is set), most firmware asks for nothing more; some
# (TianoCore's with PcdRequireSelfSignedPk, the emulator's among them) asks
# that the list be signed by the very key in it. What the signature covers is
# the name, the GUID, the attributes, the time stamp and the list, one after
# the other (TianoCore's VerifyTimeBasedPayload), and it is checked against
# the certificate in the list: so it can be made once, when the stick is
# made. The signature is a PKCS#7 SignedData with the content beside it, as
# signatures of variables go; the firmware looks for the kind of digest at a
# fixed place (the 32nd byte), which is why the outer lengths are long.

OID_DATA = bytes.fromhex('2a864886f70d010701')               # 1.2.840.113549.1.7.1
GUID_GLOBAL_VARIABLE = guid('8be4df61-93ca-11d2-aa0d-00e098032b8c')
GUID_CERT_X509 = guid('a5c059a1-94e4-4aa7-87b5-ab155c2bf072')
GUID_FIDES_OWNER = guid('63b1e0d4-7a55-4c6e-a139-0f5277c42d9b')
PK_ATTRIBUTES = 0x27     # kept, readable by the firmware's services and by the system, written with a signature


def detached_cms(cert_der, key, data):
    """A PKCS#7 SignedData over `data`, which is not in it (it goes beside
    it): the signer's attributes say of what kind the content is (nothing in
    particular) and carry the digest of it, and the signature is over those"""
    fields = elements(inner(elements(inner(cert_der))[0]))   # the certificate's signed part
    at = 1 if fields[0][0] == 0xA0 else 0                     # its [0] version is optional
    serial, issuer = fields[at], fields[at + 2]
    attributes = [
        der(0x30, der(0x06, OID_CONTENT_TYPE), der(0x31, der(0x06, OID_DATA))),
        der(0x30, der(0x06, OID_MESSAGE_DIGEST),
            der(0x31, der(0x04, hashlib.sha256(data).digest()))),
    ]
    signature = openssl(['dgst', '-sha256', '-sign', key], der(0x31, *attributes))
    signer = der(0x30, der(0x02, b'\x01'),                       # version 1
                 der(0x30, issuer, serial),                      # who, by name and number
                 der(0x30, der(0x06, OID_SHA256), SHA1_NULL),    # the digest's algorithm
                 der(0xA0, *attributes),                         # what is signed
                 der(0x30, der(0x06, OID_SHA256_RSA), SHA1_NULL),  # the signature's
                 der(0x04, signature))
    sd = der(0x30, der(0x02, b'\x01'),                           # version 1
             der(0x31, der(0x30, der(0x06, OID_SHA256), SHA1_NULL)),
             der(0x30, der(0x06, OID_DATA)),                     # the content's kind; the content is beside
             der(0xA0, cert_der),                                # the certificates
             der(0x31, signer))                                  # the signers
    return der(0x30, der(0x06, OID_SIGNED_DATA), der(0xA0, sd))


def platform_key(key, cert, out):
    """The value of the variable PK: a time stamp, the descriptor of a
    signature, and the list of the one certificate; the signature is over
    what the firmware checks (see above)"""
    cert_der = openssl(['x509', '-in', cert, '-outform', 'DER'])
    when = time.gmtime(int(os.environ.get('SOURCE_DATE_EPOCH', time.time())))
    # EFI_TIME: the year, the month, the day, the hour, the minute, the second,
    # then what the firmware requires to be zero: a pad, the nanoseconds, the
    # zone, the daylight saving, a pad
    stamp = struct.pack('<H6BIhBB', when.tm_year, when.tm_mon, when.tm_mday,
                        when.tm_hour, when.tm_min, when.tm_sec, 0, 0, 0, 0, 0)
    one = 16 + len(cert_der)
    # EFI_SIGNATURE_LIST: the kind (an X.509 certificate), the size of the
    # list, of the header before the first (none) and of one (who put it in,
    # then the certificate), then the one
    listing = GUID_CERT_X509 + struct.pack('<III', 28 + one, 0, one) + GUID_FIDES_OWNER + cert_der
    signed = ('PK'.encode('utf-16-le') + GUID_GLOBAL_VARIABLE
              + struct.pack('<I', PK_ATTRIBUTES) + stamp + listing)
    cms = detached_cms(cert_der, key, signed)
    # WIN_CERTIFICATE_UEFI_GUID: length, revision 2.0.0, kind 0x0EF1, the
    # kind's own GUID, then the signature
    descriptor = struct.pack('<IHH', 24 + len(cms), 0x0200, 0x0EF1) + PKCS7_GUID + cms
    value = stamp + descriptor + listing
    open(out, 'wb').write(value)
    print('%s: the key of the platform, %d bytes (time stamp %04d-%02d-%02d %02d:%02d:%02d UTC)' % (
        out, len(value), when.tm_year, when.tm_mon, when.tm_mday,
        when.tm_hour, when.tm_min, when.tm_sec))


def read_detached(cms):
    """What a SignedData with its content beside it holds: the certificate,
    and for the one signer its signed attributes (as they are written), the
    algorithm of its signature, and the signature"""
    top = elements(inner(cms))
    if len(top) != 2 or top[0] != der(0x06, OID_SIGNED_DATA):
        sys.exit('not a PKCS#7 SignedData')
    try:
        data = elements(inner(elements(inner(top[1]))[0]))   # version, digests, content's kind, certificates, signers
        if elements(inner(data[2])) != [der(0x06, OID_DATA)]:
            raise IndexError
        s = elements(inner(elements(inner(data[4]))[0]))
        if s[3][0] != 0xA0:
            raise IndexError
        return {'certificates': [x for x in elements(inner(data[3]))],
                'attributes': elements(inner(s[3])),
                'signature_algorithm': s[4],
                'signature': inner(s[5])}
    except (IndexError, ValueError):
        sys.exit('a signature of another form than this tool writes: not checked')


def attributes_of(written):
    """The attributes as a table: what each says, by its OID"""
    table = {}
    for a in written:
        oid, *values = elements(inner(a))
        table[inner(oid)] = [inner(v) for v in elements(inner(values[0]))] if values else []
    return table


def check_platform_key(path, cert=None):
    value = open(path, 'rb').read()
    if len(value) < 40 + 28 + 16 + 64 or value[24:40] != PKCS7_GUID:
        sys.exit('%s: not the value of a key of the platform as this tool writes it' % path)
    stamp = value[:16]
    length, revision, kind = struct.unpack_from('<IHH', value, 16)
    cms = value[40:16 + length]
    listing = value[16 + length:]
    faults = []
    if revision != 0x0200 or kind != 0x0EF1:
        faults.append('the descriptor of the signature is not of revision 2 and kind 0x0EF1')
    list_size, header_size, one_size = struct.unpack_from('<III', listing, 16)
    if listing[:16] != GUID_CERT_X509 or list_size != len(listing) or header_size != 0 \
            or one_size != len(listing) - 28 or listing[28:44] != GUID_FIDES_OWNER:
        faults.append("the list is not one of the one X.509 certificate, whole")
    cert_der = listing[44:]
    # What the firmware does (TianoCore's VerifyTimeBasedPayload): the kind of
    # digest where it looks for it, the attributes, the signature over them
    # checked with the certificate of the list, which it trusts
    if cms[1] & 0x82 != 0x82 or cms[32:41] != OID_SHA256:
        faults.append("the digest's kind is not where the firmware looks for it (SHA-256, from the 32nd byte)")
    sd = read_detached(cms)
    signed = ('PK'.encode('utf-16-le') + GUID_GLOBAL_VARIABLE
              + struct.pack('<I', PK_ATTRIBUTES) + stamp + listing)
    attributes = attributes_of(sd['attributes'])
    if attributes.get(OID_CONTENT_TYPE) != [OID_DATA]:
        faults.append('the signed attributes do not say what the content is')
    if attributes.get(OID_MESSAGE_DIGEST) != [hashlib.sha256(signed).digest()]:
        faults.append('the signed digest is not the digest of what the firmware checks')
    if sd['signature_algorithm'] != der(0x30, der(0x06, OID_SHA256_RSA), SHA1_NULL):
        faults.append('the signature is not of the kind SHA-256 with RSA')
    if sd['certificates'] != [cert_der]:
        faults.append("the certificate in the signature is not the one in the list")
    with tempfile.TemporaryDirectory() as here:
        def place(name, data):
            p = os.path.join(here, name)
            open(p, 'wb').write(data)
            return p
        place('signer.der', cert_der)
        right, who = signer_says(sd['attributes'], sd['signature'], cert_der)
        # openssl's own word on it, as on any signature with the content beside it
        r2 = subprocess.run([OPENSSL, 'smime', '-verify', '-inform', 'DER', '-in', place('sig.p7', cms),
                             '-content', place('content.bin', signed), '-noverify', '-purpose', 'any',
                             '-out', place('out.bin', b'')], capture_output=True)
    if not right:
        faults.append("the signature is not the signer's")
    own = r2.stderr.decode('utf-8', 'replace').strip().splitlines()
    own = own[-1] if own else ''
    if r2.returncode != 0 or 'successful' not in own.lower():
        faults.append("openssl does not confirm the signature (%s)" % (own or 'no word'))
    y, mo, d, h, mi, s = struct.unpack_from('<H5B', stamp)
    print('%s: the key of the platform of "%s"; time stamp %04d-%02d-%02d %02d:%02d:%02d UTC; the signature is %s for it' % (
        path, who.strip().replace(' = ', '='), y, mo, d, h, mi, s, 'right' if not faults else 'WRONG'))
    for f in faults:
        print('  ' + f)
    print("  openssl's own check: %s" % own)
    if cert:
        c = openssl(['x509', '-in', cert, '-outform', 'DER'])
        print('  made with the certificate given: %s' % ('yes' if c == cert_der else 'no'))
    return 0 if not faults else 1


def sign_kernel(key, cert, source, target):
    """The kernel with its signature after it, for a stick whose loader is
    signed: the kernel's bytes, a PKCS#7 SignedData of them (the content
    beside it), then eight bytes: the mark FSG1 and the signature's length.
    The loader takes the last eight as the mark of a signed kernel and checks
    the signature against the digest of this certificate it holds
    (boot/efi/verify.c). A kernel signed before is signed anew.
    The kernel is given the digest of this certificate too, where it keeps
    its key (kernel/update.fd: an update is checked against it there), so
    that the digest is under the kernel's own signature."""
    data = open(source, 'rb').read()
    if len(data) >= 8 and data[-8:-4] == KERNEL_MARK:
        said = struct.unpack('<I', data[-4:])[0]
        if said <= len(data) - 8:
            data = data[:len(data) - 8 - said]
    cert_der = openssl(['x509', '-in', cert, '-outform', 'DER'])
    # (A kernel of before December 7, 2026 has no place for it: nothing is put)
    data = bytearray(data)
    put_kernel_key(data, cert_der)
    version = put_kernel_version(data)
    cms = detached_cms(cert_der, key, bytes(data))
    open(target, 'wb').write(bytes(data) + cms + KERNEL_MARK + struct.pack('<I', len(cms)))
    print('%s: the kernel signed as %s (%d bytes of kernel, %d of signature%s)' % (
        source, target, len(data), len(cms), '; version ' + version if version else ''))


def check_kernel(path, cert=None):
    data = open(path, 'rb').read()
    if len(data) < 8 + 40 or data[-8:-4] != KERNEL_MARK:
        print('%s: the kernel is not signed (a signed loader will not start it)' % path)
        return 1
    length = struct.unpack('<I', data[-4:])[0]
    if length > len(data) - 8:
        print('%s: the signature of the kernel is not whole' % path)
        return 1
    kernel, cms = data[:len(data) - 8 - length], data[len(data) - 8 - length:-8]
    faults = []
    # What the loader does (boot/efi/verify.c), step by step
    if cms[1] & 0x82 != 0x82 or cms[32:41] != OID_SHA256:
        faults.append("the digest's kind is not where the loader looks for it (SHA-256, from the 32nd byte)")
    sd = read_detached(cms)
    attributes = attributes_of(sd['attributes'])
    if attributes.get(OID_CONTENT_TYPE) != [OID_DATA]:
        faults.append('the signed attributes do not say what the content is')
    if attributes.get(OID_MESSAGE_DIGEST) != [hashlib.sha256(kernel).digest()]:
        faults.append('the signed digest is not the kernel\'s')
    if sd['signature_algorithm'] != der(0x30, der(0x06, OID_SHA256_RSA), SHA1_NULL):
        faults.append('the signature is not of the kind SHA-256 with RSA')
    if not sd['certificates']:
        faults.append('no certificate is in the signature')
        who = 'nobody'
    else:
        right, who = signer_says(sd['attributes'], sd['signature'], sd['certificates'][0])
        if not right:
            faults.append("the signature is not the signer's")
        print('  a loader holds this certificate\'s digest as its key: SHA-256 %s'
              % hashlib.sha256(sd['certificates'][0]).hexdigest())
    # The kernel's own key (kernel/update.fd): the 33 bytes before the mark of where they end
    end = kernel.find(KERNEL_KEY_END)
    if end >= 33 and sd['certificates']:
        if kernel[end - 33:end] == hashlib.sha256(sd['certificates'][0]).digest() + b'K':
            print('  the kernel keeps this certificate\'s digest as its key (an update is checked against it there)')
        else:
            faults.append("the kernel keeps another key's digest: it was not put in before signing")
    if kernel_version(kernel):
        print('  version %s' % kernel_version(kernel))
    print('%s: the kernel signed by "%s" (%d bytes of kernel, %d of signature); the signature is %s for it' % (
        path, who, len(kernel), len(cms), 'right' if not faults else 'WRONG'))
    for f in faults:
        print('  ' + f)
    if cert:
        c = openssl(['x509', '-in', cert, '-outform', 'DER'])
        print('  made with the certificate given: %s' % ('yes' if sd['certificates'] == [c] else 'no'))
    return 0 if not faults else 1


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'keygen':
        keygen(a[1], a[2], 'Fides OS')
    elif len(a) == 4 and a[0] == 'keygen':
        keygen(a[1], a[2], a[3])
    elif len(a) == 5 and a[0] == 'sign':
        sign(*a[1:])
    elif len(a) == 2 and a[0] == 'check':
        sys.exit(check(a[1]))
    elif len(a) == 3 and a[0] == 'check':
        sys.exit(check(a[1], a[2]))
    elif len(a) == 4 and a[0] == 'platform-key':
        platform_key(*a[1:])
    elif len(a) == 2 and a[0] == 'check-pk':
        sys.exit(check_platform_key(a[1]))
    elif len(a) == 3 and a[0] == 'check-pk':
        sys.exit(check_platform_key(a[1], a[2]))
    elif len(a) == 5 and a[0] == 'sign-kernel':
        sign_kernel(*a[1:])
    elif len(a) == 2 and a[0] == 'check-kernel':
        sys.exit(check_kernel(a[1]))
    elif len(a) == 3 and a[0] == 'check-kernel':
        sys.exit(check_kernel(a[1], a[2]))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
