#!/usr/bin/env python3
# tpmemu.py - a small TPM 2.0, for the emulator's tests of kernel/tpm.fd and
# kernel/tpmseal.fd (nothing else was at hand: no swtpm on this machine). It
# speaks what QEMU's `-tpmdev emulator` speaks (the control protocol of
# tpm_ioctl.h and the TPM's commands themselves over the data channel).
#
#   python3 tpmemu.py <control socket> [<state file>]
#   QEMU: -chardev socket,id=chrtpm,path=<control socket> \
#         -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis,tpmdev=tpm0
#
# What it does: one SHA-256 bank of 24 PCRs; TPM2_Startup, Shutdown,
# SelfTest, ReadClock, GetCapability, GetRandom, PCR_Read, PCR_Extend,
# CreatePrimary (RSA 2048 under the owner hierarchy), Create and Load (a
# data object under it, protected as a TPM protects it: an integrity HMAC
# and AES-128-CFB under keys made from the parent's seed and the hierarchy's
# proof by KDFa), StartAuthSession (policy and trial sessions), PolicyPCR,
# Unseal, FlushContext. The owner hierarchy's seed and proof and the PCRs
# are kept in the state file between runs, as a TPM keeps them between boots.
#
# What it is not: a TPM. It has no dictionary attack logic, no NV memory, no
# permanent handles but the hierarchies, one authorization at a time, and
# little checking of what a real TPM checks. That the kernel's bytes are
# taken by a real TPM was not seen.
#
# Its answers are its own where it refuses a command it does not know (0x190)
# and where an object's policy does not hold at Unseal (0x99): a TPM's numbers
# for these were not checked against its text. Its PolicyPCR does not compare
# the PCRs with those it is given: the policy made with them is compared at
# Unseal.
#
# Run with the kernel in QEMU on December 12, 2026, through two boots of one
# machine (`luks seal`, `luks open <disk> <part> tpm`, and the refusal, said
# in words, after a PCR changed).
#
#   python3 tpmemu.py --selftest    seal and unseal with a twin of the kernel's
#                                   commands (kernel/tpmseal.fd), in this process

import hashlib
import hmac
import json
import os
import socket
import struct
import sys
import threading
import time
import traceback

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

TPM_ST_NO_SESSIONS = 0x8001
TPM_ST_SESSIONS = 0x8002

RC_INITIALIZE = 0x100
RC_FAILURE = 0x101
RC_COMMAND_CODE = 0x190
RC_HANDLE = 0x183
RC_VALUE = 0x188
RC_SIZE = 0x185
RC_SYNTAX = 0x18C
RC_SESSION = 0x18E
RC_POLICY_FAIL = 0x99
RC_INTEGRITY = 0x197
RC_TYPE = 0x1A2
RC_AUTH_UNAVAILABLE = 0x1E7

CC_CreatePrimary = 0x131
CC_Clear = 0x126
CC_SelfTest = 0x143
CC_Startup = 0x144
CC_Shutdown = 0x145
CC_StartAuthSession = 0x176
CC_GetCapability = 0x17A
CC_GetRandom = 0x17B
CC_PCR_Read = 0x17E
CC_PolicyPCR = 0x17F
CC_PCR_Extend = 0x182
CC_ReadClock = 0x18C
CC_Create = 0x153
CC_Load = 0x157
CC_Unseal = 0x15E
CC_FlushContext = 0x165

NAMES = {CC_CreatePrimary: 'CreatePrimary', CC_Clear: 'Clear', CC_SelfTest: 'SelfTest', CC_Startup: 'Startup',
         CC_Shutdown: 'Shutdown', CC_StartAuthSession: 'StartAuthSession', CC_GetCapability: 'GetCapability',
         CC_GetRandom: 'GetRandom', CC_PCR_Read: 'PCR_Read', CC_PolicyPCR: 'PolicyPCR', CC_PCR_Extend: 'PCR_Extend',
         CC_ReadClock: 'ReadClock', CC_Create: 'Create', CC_Load: 'Load', CC_Unseal: 'Unseal',
         CC_FlushContext: 'FlushContext'}
# The handles each command takes
HANDLES = {CC_CreatePrimary: 1, CC_Create: 1, CC_Load: 1, CC_Unseal: 1, CC_PCR_Extend: 1, CC_PolicyPCR: 1,
           CC_FlushContext: 1}
# Whether the command is allowed an authorization
AUTHED = {CC_CreatePrimary, CC_Create, CC_Load, CC_Unseal, CC_PCR_Extend}

ALG_RSA = 0x0001
ALG_KEYEDHASH = 0x0008
ALG_SHA256 = 0x000B
ALG_AES = 0x0006
ALG_CFB = 0x0043
ALG_NULL = 0x0010

# The control protocol (QEMU's backends/tpm/tpm_ioctl.h): a command number
# of four bytes, big; then the request; then the answer
CMD_GET_CAPABILITY = 1
CMD_INIT = 2
CMD_SHUTDOWN = 3
CMD_GET_TPMESTABLISHED = 4
CMD_SET_LOCALITY = 5
CMD_CANCEL_TPM_CMD = 9
CMD_RESET_TPMESTABLISHED = 11
CMD_STOP = 14
CMD_SET_DATAFD = 16
CMD_SET_BUFFERSIZE = 17
CMD_GET_INFO = 18
CTRL_LEN = {CMD_GET_CAPABILITY: 0, CMD_INIT: 4, CMD_SHUTDOWN: 0, CMD_GET_TPMESTABLISHED: 0, CMD_SET_LOCALITY: 4,
            CMD_RESET_TPMESTABLISHED: 4, CMD_STOP: 0, CMD_SET_DATAFD: 0, CMD_SET_BUFFERSIZE: 4, CMD_GET_INFO: 16}
CAPS = (1 | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 7) | (1 << 10) | (1 << 12) | (1 << 13))


class Bad(Exception):
    def __init__(self, rc):
        Exception.__init__(self, 'TPM said 0x%x' % rc)
        self.rc = rc


def t2b(b):
    return struct.pack('>H', len(b)) + b


def small_primes(limit):
    sieve = bytearray([1]) * limit
    sieve[0] = sieve[1] = 0
    for i in range(2, int(limit ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(sieve[i * i::i]))
    return [i for i in range(limit) if sieve[i]]


SMALL_PRIMES = small_primes(5000)


def is_probable_prime(n):
    """Miller-Rabin, 48 rounds with bases made from the number itself (the
    chance that a composite passes is past 4^-48, if SHA-256 scatters)"""
    for p in SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    seed = n.to_bytes((n.bit_length() + 7) // 8, 'big')
    for i in range(48):
        a = int.from_bytes(hashlib.sha256(seed + struct.pack('>I', i)).digest(), 'big') % (n - 3) + 2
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


def prime_from(pseed, label):
    """A prime of 1024 bits made from a seed: always the same one (the first
    odd number of the seed's bytes and after it that is prime)"""
    base = int.from_bytes(hmac.new(pseed, label, hashlib.sha256).digest() * 4, 'big')
    base |= (1 << 1023) | 1
    step = 0
    while True:
        c = base + 2 * step
        step += 1
        if (c - 1) % 65537 == 0:
            continue
        if is_probable_prime(c):
            return c


class Buf:
    """What a command is read from"""

    def __init__(self, b, at=0):
        self.b = b
        self.p = at

    def u8(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def u16(self):
        v = struct.unpack_from('>H', self.b, self.p)[0]
        self.p += 2
        return v

    def u32(self):
        v = struct.unpack_from('>I', self.b, self.p)[0]
        self.p += 4
        return v

    def take(self, n):
        v = self.b[self.p:self.p + n]
        if len(v) != n:
            raise Bad(RC_SIZE)
        self.p += n
        return v

    def t2b(self):
        return self.take(self.u16())

    def left(self):
        return len(self.b) - self.p


def kdfa(key, label, context, bits):
    """KDFa of the TPM (Part 1): HMAC-SHA256 under the key, a counter before
    the label, a zero after it, then the context, then the bits wanted"""
    out = b''
    i = 1
    while len(out) * 8 < bits:
        out += hmac.new(key, struct.pack('>I', i) + label + b'\x00' + context + struct.pack('>I', bits),
                        hashlib.sha256).digest()
        i += 1
    return out[:bits // 8]


def protect(parent_seed, parent_proof, name, sensitive, seed):
    """A private area as a TPM makes it for a child of a primary key"""
    sym = kdfa(parent_seed, b'STORAGE', name, 128)
    int_key = kdfa(parent_proof, b'INTEGRITY', b'', 256)
    inner = hmac.new(int_key, sensitive + seed, hashlib.sha256).digest() + sensitive + seed
    enc = Cipher(algorithms.AES(sym), modes.CFB(bytes(16))).encryptor()
    sealed = enc.update(inner) + enc.finalize()
    outer = hmac.new(int_key, sealed, hashlib.sha256).digest() + sealed
    return t2b(outer)


def unprotect(parent_seed, parent_proof, name, private):
    outer = private
    if len(outer) < 34:
        raise Bad(RC_INTEGRITY)
    mac, sealed = outer[:32], outer[32:]
    sym = kdfa(parent_seed, b'STORAGE', name, 128)
    int_key = kdfa(parent_proof, b'INTEGRITY', b'', 256)
    if hmac.new(int_key, sealed, hashlib.sha256).digest() != mac:
        raise Bad(RC_INTEGRITY)
    dec = Cipher(algorithms.AES(sym), modes.CFB(bytes(16))).decryptor()
    inner = dec.update(sealed) + dec.finalize()
    mac2, rest = inner[:32], inner[32:]
    if hmac.new(int_key, rest, hashlib.sha256).digest() != mac2:
        raise Bad(RC_INTEGRITY)
    # TPMT_SENSITIVE: the type, the way in (empty), the seed, the sensitive
    s = Buf(rest)
    start = s.p
    stype = s.u16()
    s.t2b()
    seed = s.t2b()
    data = s.t2b()
    sensitive = rest[start:s.p]
    return stype, sensitive, seed, data


def parse_public(b):
    """TPMT_PUBLIC at the cursor: what it says, and its bytes"""
    start = b.p
    typ = b.u16()
    name_alg = b.u16()
    attrs = b.u32()
    auth_policy = b.t2b()
    params = {}
    if typ == ALG_RSA:
        params['sym'] = (b.u16(), b.u16(), b.u16())
        params['scheme'] = b.u16()
        params['bits'] = b.u16()
        params['exponent'] = b.u32()
        unique = b.t2b()
    elif typ == ALG_KEYEDHASH:
        params['scheme'] = b.u16()
        if params['scheme'] == 0x000A:
            params['hash'] = b.u16()
            params['kdf'] = b.u16()
        elif params['scheme'] == 0x0005:
            params['hash'] = b.u16()
        unique = b.t2b()
    else:
        raise Bad(RC_COMMAND_CODE)
    if name_alg != ALG_SHA256:
        raise Bad(RC_VALUE)
    return {'type': typ, 'attrs': attrs, 'auth_policy': auth_policy, 'unique': unique, 'params': params,
            'raw': b.b[start:b.p]}


def rsa_public_raw(pub, modulus):
    p = pub['params']
    return (struct.pack('>HHI', ALG_RSA, ALG_SHA256, pub['attrs']) + t2b(pub['auth_policy']) +
            struct.pack('>HHHHHI', p['sym'][0], p['sym'][1], p['sym'][2], p['scheme'], p['bits'], p['exponent']) +
            t2b(modulus))


def parse_pcr_selection(b):
    """TPML_PCR_SELECTION at the cursor: [(hash, the bytes that select)], and its bytes"""
    start = b.p
    n = b.u32()
    sel = []
    for _ in range(n):
        # TPMS_PCR_SELECTION: the bank, then one byte saying how many select, then them
        h = b.u16()
        sel.append((h, b.take(b.u8())))
    return sel, b.b[start:b.p]


def selected(sel):
    """The PCRs a selection names, in its order, as long as they are"""
    out = []
    for _, s in sel:
        for i in range(24):
            if i // 8 < len(s) and s[i // 8] & (1 << (i % 8)):
                out.append(i)
    return out


class Obj:
    def __init__(self, typ, attrs, auth_policy, name, seed, data, policy_needed=True):
        self.type = typ
        self.attrs = attrs
        self.auth_policy = auth_policy
        self.name = name
        self.seed = seed
        self.data = data


class Session:
    def __init__(self, handle, kind, digest_alg):
        self.handle = handle
        self.kind = kind
        self.digest_alg = digest_alg
        self.policy = bytes(32)


class Tpm:
    def __init__(self, state_file=None, log=print):
        self.lock = threading.RLock()
        self.state_file = state_file
        self.log = log
        self.owner_seed = os.urandom(32)
        self.owner_proof = os.urandom(32)
        self.pcrs = [bytes(32)] * 24
        self.primaries = {}
        self.reset_count = 0
        self.reset_volatile()
        if state_file and os.path.exists(state_file):
            try:
                st = json.load(open(state_file))
                self.owner_seed = bytes.fromhex(st['owner_seed'])
                self.owner_proof = bytes.fromhex(st['owner_proof'])
                self.pcrs = [bytes.fromhex(x) for x in st['pcrs']]
                self.primaries = st.get('primaries', {})
                self.log('tpmemu: the state of before taken from %s' % state_file)
            except (OSError, ValueError, KeyError) as e:
                self.log('tpmemu: the state file could not be read (%s): a new TPM' % e)
        self.persist()

    def primary_pq(self, pseed):
        """The two primes of the primary key of a seed: made once, then kept"""
        have = self.primaries.get(pseed.hex())
        if have:
            return bytes.fromhex(have)
        pq = prime_from(pseed, b'p').to_bytes(128, 'big') + prime_from(pseed, b'q').to_bytes(128, 'big')
        self.primaries[pseed.hex()] = pq.hex()
        self.persist()
        return pq

    def reset_volatile(self):
        """What a reset of the machine does: nothing loaded, no session, the PCRs at zero"""
        self.started = False
        self.objects = {}
        self.sessions = {}
        self.next_obj = 1
        self.next_ses = 1
        self.pcrs = [bytes(32)] * 24

    def persist(self):
        if not self.state_file:
            return
        tmp = self.state_file + '.new'
        with open(tmp, 'w') as f:
            json.dump({'owner_seed': self.owner_seed.hex(), 'owner_proof': self.owner_proof.hex(),
                       'pcrs': [p.hex() for p in self.pcrs], 'primaries': self.primaries}, f)
        os.replace(tmp, self.state_file)

    # ── the commands ────────────────────────────────────────────────────────

    def composite(self, sel):
        """The digest of the PCRs a selection names, as PolicyPCR takes it"""
        h = hashlib.sha256()
        for alg, s in sel:
            h.update(s)
            if alg == ALG_SHA256:
                for i in range(24):
                    if i // 8 < len(s) and s[i // 8] & (1 << (i % 8)):
                        h.update(self.pcrs[i])
        return h.digest()

    def command(self, req):
        with self.lock:
            try:
                return self._command(req)
            except Bad as e:
                return self.answer(0, e.rc)
            except Exception:
                self.log('tpmemu: a fault of its own:\n' + traceback.format_exc())
                return self.answer(0, RC_FAILURE)

    def answer(self, tag, rc, handles=b'', params=b'', session=None):
        """A response as the TPM writes it: on an error nothing but the head;
        with sessions the size of the parameters before them, and one session after"""
        if rc != 0:
            return struct.pack('>HII', TPM_ST_NO_SESSIONS, 10, rc)
        if tag != TPM_ST_SESSIONS:
            body = handles + params
            return struct.pack('>HII', TPM_ST_NO_SESSIONS, 10 + len(body), 0) + body
        auth = struct.pack('>IHBH', session, 0, 0, 0)
        body = handles + struct.pack('>I', len(params)) + params + auth
        return struct.pack('>HII', TPM_ST_SESSIONS, 10 + len(body), 0) + body

    def _command(self, req):
        if len(req) < 10:
            raise Bad(RC_SIZE)
        tag, size, cc = struct.unpack_from('>HII', req, 0)
        name = NAMES.get(cc, '0x%x' % cc)
        rc = 0
        try:
            if size != len(req):
                raise Bad(RC_SIZE)
            b = Buf(req, 10)
            handles = [b.u32() for _ in range(HANDLES.get(cc, 0))]
            auths = []
            if tag == TPM_ST_SESSIONS:
                auth_size = b.u32()
                end = b.p + auth_size
                while b.p < end:
                    session = b.u32()
                    b.t2b()
                    attrs = b.u8()
                    b.t2b()
                    auths.append((session, attrs))
            if cc not in NAMES:
                raise Bad(RC_COMMAND_CODE)
            if cc == CC_Startup:
                kind = b.u16()
                if self.started:
                    raise Bad(RC_INITIALIZE)
                self.started = True
                out = self.answer(tag, 0)
            elif cc == CC_Shutdown:
                b.u16()
                self.started = False
                out = self.answer(tag, 0)
            elif cc == CC_SelfTest:
                b.u8()
                out = self.answer(tag, 0)
            elif cc == CC_ReadClock:
                info = struct.pack('>QQIII', int(time.monotonic() * 1000), int(time.monotonic() * 1000),
                                   self.reset_count, 0, 1)
                out = self.answer(tag, 0, b'', info)
            elif cc == CC_Clear:
                self.owner_seed = os.urandom(32)
                self.owner_proof = os.urandom(32)
                self.pcrs = [bytes(32)] * 24
                self.primaries = {}
                self.reset_volatile()
                self.started = True
                self.persist()
                out = self.answer(tag, 0, session=auths[0][0] if auths else None)
            elif cc == CC_GetCapability:
                cap = b.u32()
                prop = b.u32()
                b.u32()
                if cap == 6:
                    # TPM_PT_FAMILY_INDICATOR, MANUFACTURER, FIRMWARE_VERSION_1
                    val = {0x100: int.from_bytes(b'2.0\x00', 'big'), 0x105: int.from_bytes(b'FIDE', 'big'),
                           0x10B: 0x00010000}.get(prop)
                    body = b'\x00' + struct.pack('>II', 6, 1 if val is not None else 0)
                    if val is not None:
                        body += struct.pack('>II', prop, val)
                elif cap == 7:
                    body = b'\x00' + struct.pack('>II', 7, 1) + struct.pack('>HB', ALG_SHA256, 3) + b'\xff\xff\xff'
                else:
                    body = b'\x00' + struct.pack('>II', cap, 0)
                out = self.answer(tag, 0, b'', body)
            elif cc == CC_GetRandom:
                want = b.u16()
                if want > 256:
                    raise Bad(RC_SIZE)
                out = self.answer(tag, 0, b'', t2b(os.urandom(want)))
            elif cc == CC_PCR_Read:
                sel, raw = parse_pcr_selection(b)
                picks = selected(sel)
                body = struct.pack('>I', self.reset_count + 1) + raw + struct.pack('>I', len(picks))
                for i in picks:
                    body += t2b(self.pcrs[i])
                out = self.answer(tag, 0, b'', body)
            elif cc == CC_PCR_Extend:
                idx = handles[0]
                if idx >= 24:
                    raise Bad(RC_VALUE)
                for _ in range(b.u32()):
                    if b.u16() != ALG_SHA256:
                        raise Bad(RC_VALUE)
                    dig = b.take(32)
                    self.pcrs[idx] = hashlib.sha256(self.pcrs[idx] + dig).digest()
                self.persist()
                out = self.answer(tag, 0, session=auths[0][0] if auths else None)
            elif cc == CC_CreatePrimary:
                if handles[0] != 0x40000001:
                    raise Bad(RC_HANDLE)
                sc = Buf(b.t2b())
                sc.t2b()
                sc.t2b()
                pub = parse_public(Buf(b.t2b()))
                b.t2b()
                parse_pcr_selection(b)
                if pub['type'] != ALG_RSA or pub['params']['bits'] != 2048:
                    raise Bad(RC_VALUE)
                # A primary is always the same key under a hierarchy: made from
                # the hierarchy's seed and what was asked of it (a TPM does
                # so too: a key sealed under it is opened after a restart)
                seed = kdfa(self.owner_seed, b'PRIMARY', pub['raw'], 256)
                pq = self.primary_pq(seed)
                modulus = (int.from_bytes(pq[:128], 'big') * int.from_bytes(pq[128:], 'big')).to_bytes(256, 'big')
                pub_raw = rsa_public_raw(pub, modulus)
                oname = hashlib.sha256(pub_raw).digest()
                sensitive = struct.pack('>H', ALG_RSA) + t2b(b'') + t2b(seed) + t2b(pq)
                private = protect(self.owner_seed, self.owner_proof, oname, sensitive, seed)
                handle = 0x80000000 + self.next_obj
                self.next_obj += 1
                self.objects[handle] = Obj(ALG_RSA, pub['attrs'], pub['auth_policy'], oname, seed, pq)
                out = self.answer(tag, 0, struct.pack('>I', handle), private + t2b(pub_raw) + t2b(oname),
                                  auths[0][0] if auths else None)
            elif cc == CC_Create:
                parent = self.objects.get(handles[0])
                if parent is None:
                    raise Bad(RC_HANDLE)
                sc = Buf(b.t2b())
                sc.t2b()
                data = sc.t2b()
                pub = parse_public(Buf(b.t2b()))
                b.t2b()
                parse_pcr_selection(b)
                if pub['type'] == ALG_KEYEDHASH:
                    if len(data) > 128:
                        raise Bad(RC_SIZE)
                else:
                    raise Bad(RC_COMMAND_CODE)
                seed = os.urandom(32)
                oname = hashlib.sha256(pub['raw']).digest()
                sensitive = struct.pack('>H', ALG_KEYEDHASH) + t2b(b'') + t2b(seed) + t2b(data)
                private = protect(parent.seed, self.owner_proof, oname, sensitive, seed)
                creation_hash = hashlib.sha256(private + pub['raw']).digest()
                ticket = struct.pack('>HI', 0x8024, 0x40000001) + t2b(creation_hash)
                out = self.answer(tag, 0, b'', private + t2b(pub['raw']) + t2b(b'') + t2b(creation_hash) + ticket,
                                  auths[0][0] if auths else None)
            elif cc == CC_Load:
                parent = self.objects.get(handles[0])
                if parent is None:
                    raise Bad(RC_HANDLE)
                private = b.t2b()
                pub = parse_public(Buf(b.t2b()))
                oname = hashlib.sha256(pub['raw']).digest()
                stype, sensitive, seed, data = unprotect(parent.seed, self.owner_proof, oname, private)
                if stype != pub['type']:
                    raise Bad(RC_INTEGRITY)
                handle = 0x80000000 + self.next_obj
                self.next_obj += 1
                self.objects[handle] = Obj(pub['type'], pub['attrs'], pub['auth_policy'], oname, seed, data)
                out = self.answer(tag, 0, struct.pack('>I', handle), t2b(oname), auths[0][0] if auths else None)
            elif cc == CC_StartAuthSession:
                b.u32()
                b.u32()
                b.t2b()
                b.t2b()
                kind = b.u8()
                if b.u16() != ALG_NULL:
                    b.u16()
                    b.u16()
                if b.u16() != ALG_SHA256:
                    raise Bad(RC_VALUE)
                if kind not in (0x03, 0x81):
                    raise Bad(RC_FAILURE)
                handle = 0x02000000 + self.next_ses
                self.next_ses += 1
                self.sessions[handle] = Session(handle, kind, ALG_SHA256)
                out = self.answer(tag, 0, b'', struct.pack('>I', handle) + t2b(os.urandom(32)))
            elif cc == CC_PolicyPCR:
                ses = self.sessions.get(handles[0])
                if ses is None:
                    raise Bad(RC_HANDLE)
                sel, raw = parse_pcr_selection(b)
                dig = b.t2b()
                if self.composite(sel) != dig:
                    # The caller's digest is not what the PCRs are
                    raise Bad(RC_VALUE)
                cp = hashlib.sha256(bytes(32) + b'\xff' + raw + dig).digest()
                ses.policy = hashlib.sha256(ses.policy + struct.pack('>I', CC_PolicyPCR) + cp).digest()
                out = self.answer(tag, 0)
            elif cc == CC_Unseal:
                obj = self.objects.get(handles[0])
                if obj is None:
                    raise Bad(RC_HANDLE)
                if obj.type != ALG_KEYEDHASH:
                    raise Bad(RC_TYPE)
                if tag != TPM_ST_SESSIONS or not auths:
                    raise Bad(RC_AUTH_UNAVAILABLE)
                ses = self.sessions.get(auths[0][0])
                if ses is None:
                    raise Bad(RC_SESSION)
                if ses.kind != 0x03:
                    raise Bad(RC_AUTH_UNAVAILABLE)
                if ses.policy != obj.auth_policy:
                    raise Bad(RC_POLICY_FAIL)
                if (auths[0][1] & 1) == 0:
                    del self.sessions[ses.handle]
                out = self.answer(tag, 0, b'', t2b(obj.data), ses.handle)
            elif cc == CC_FlushContext:
                h = handles[0]
                if h in self.objects:
                    del self.objects[h]
                elif h in self.sessions:
                    del self.sessions[h]
                else:
                    raise Bad(RC_HANDLE)
                out = self.answer(tag, 0)
            else:
                raise Bad(RC_COMMAND_CODE)
        except Bad as e:
            rc = e.rc
            out = self.answer(tag, rc)
        if self.log:
            self.log('tpmemu: %-18s %s' % (name, 'ok' if rc == 0 else 'refused: 0x%x' % rc))
        return out


# ── QEMU's control and data channels ─────────────────────────────────────────

def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


def ctrl_loop(conn, tpm, start_data):
    def read(n):
        """n bytes of the control channel, and any handle passed with them"""
        got = b''
        fds = []
        while len(got) < n:
            msg, anc, _flags, _addr = conn.recvmsg(n - len(got), socket.CMSG_SPACE(4))
            if not msg:
                raise EOFError('QEMU closed the control channel')
            got += msg
            for level, kind, data in anc:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    import array
                    fds.extend(array.array('i', data))
        return got, fds

    def write(b):
        conn.sendall(b)

    try:
        while True:
            # (a handle may come with the command's number itself, or with
            # what follows it: both are kept)
            head, fds = read(4)
            cmd = struct.unpack('>I', head)[0]
            body, more = read(CTRL_LEN.get(cmd, 0))
            fds = fds + more
            if cmd == CMD_GET_CAPABILITY:
                write(struct.pack('>Q', CAPS))
            elif cmd == CMD_INIT:
                with tpm.lock:
                    tpm.reset_volatile()
                    tpm.persist()
                log('tpmemu: CMD_INIT (a reset of the machine)')
                write(struct.pack('>I', 0))
            elif cmd == CMD_SHUTDOWN:
                log('tpmemu: CMD_SHUTDOWN')
                write(struct.pack('>I', 0))
                break
            elif cmd == CMD_GET_TPMESTABLISHED:
                write(struct.pack('>IB3x', 0, 0))
            elif cmd in (CMD_SET_LOCALITY, CMD_RESET_TPMESTABLISHED):
                write(struct.pack('>I', 0))
            elif cmd == CMD_CANCEL_TPM_CMD:
                # (the guest gave up on a command: a command here has
                # already been answered by the time this is read)
                write(struct.pack('>I', 0))
            elif cmd == CMD_STOP:
                write(struct.pack('>I', 0))
            elif cmd == CMD_SET_DATAFD:
                if not fds:
                    log('tpmemu: no data channel came with CMD_SET_DATAFD')
                    write(struct.pack('>I', RC_FAILURE))
                    continue
                log('tpmemu: the data channel is given')
                write(struct.pack('>I', 0))
                start_data(fds[0])
            elif cmd == CMD_SET_BUFFERSIZE:
                write(struct.pack('>IIII', 0, 4096, 1024, 4096))
            elif cmd == CMD_GET_INFO:
                info = b'{"manufac":[1,"Fides OS"],"TPM2Info":{"Manufacturer":"FIDE:1","Model":"tpmemu"}}'
                write(struct.pack('>III', 0, len(info), len(info)) + info)
            else:
                log('tpmemu: a control command not known: %d' % cmd)
                write(struct.pack('>I', RC_COMMAND_CODE))
    except (EOFError, OSError):
        log('tpmemu: the control channel is closed')
    finally:
        try:
            conn.close()
        except OSError:
            pass


def data_loop(tpm, fd):
    def read_exact(n):
        got = b''
        while len(got) < n:
            piece = os.read(fd, n - len(got))
            if not piece:
                raise EOFError('the data channel is closed')
            got += piece
        return got

    try:
        while True:
            head = read_exact(10)
            size = struct.unpack_from('>I', head, 2)[0]
            if size < 10 or size > 4096:
                log('tpmemu: a command of %d bytes: not taken' % size)
                continue
            req = head + read_exact(size - 10)
            resp = tpm.command(req)
            os.write(fd, resp)
    except (EOFError, OSError):
        log('tpmemu: the data channel is closed')


def serve(path, state_file):
    if os.path.exists(path):
        os.unlink(path)
    tpm = Tpm(state_file, log)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(path)
    srv.listen(1)
    log('tpmemu: waiting for the emulator at %s (its state in %s)' % (path, state_file or 'nothing'))
    conn, _ = srv.accept()
    started = threading.Event()

    def start_data(fd):
        # (the descriptor is used as it came: a file object made of it would
        # close it when nothing names the object any more, as its first use
        # here showed)
        if started.is_set():
            return
        started.set()
        threading.Thread(target=data_loop, args=(tpm, fd), daemon=True).start()

    ctrl_loop(conn, tpm, start_data)
    srv.close()
    try:
        os.unlink(path)
    except OSError:
        pass
    log('tpmemu: ended')


# ── the self-test: a twin of the kernel's commands ───────────────────────────

def pw_session():
    return struct.pack('>I', 9) + struct.pack('>IHBH', 0x40000009, 0, 0, 0)


def twin_seal(tpm, key, pcr7, pcr8):
    """What kernel/tpmseal.fd does to seal `key`, byte for byte"""
    # TPML_PCR_SELECTION: PCR 7 and 8 of SHA-256
    sel = struct.pack('>IHB', 1, ALG_SHA256, 3) + b'\x80\x01\x00'
    comp = hashlib.sha256(sel[7:] + pcr7 + pcr8).digest()
    cp = hashlib.sha256(bytes(32) + b'\xff' + sel + comp).digest()
    policy = hashlib.sha256(bytes(32) + struct.pack('>I', CC_PolicyPCR) + cp).digest()
    req = struct.pack('>HII', TPM_ST_SESSIONS, 67, CC_CreatePrimary) + struct.pack('>I', 0x40000001) + pw_session()
    req += struct.pack('>HHH', 4, 0, 0)                                  # inSensitive
    req += struct.pack('>H', 26)                                          # inPublic
    req += struct.pack('>HHI', ALG_RSA, ALG_SHA256, 0x43803000) + t2b(b'')
    req += struct.pack('>HHHHHI', ALG_AES, 0x80, ALG_CFB, ALG_NULL, 0x800, 0) + t2b(b'')
    req += struct.pack('>H', 0) + struct.pack('>I', 0)
    assert len(req) == 67
    r = tpm.command(req)
    assert struct.unpack_from('>I', r, 6)[0] == 0, hex(struct.unpack_from('>I', r, 6)[0])
    parent = struct.unpack_from('>I', r, 10)[0]
    req = struct.pack('>HII', TPM_ST_SESSIONS, 87 + len(key), CC_Create) + struct.pack('>I', parent) + pw_session()
    req += struct.pack('>HHH', 4 + len(key), 0, len(key)) + key
    req += struct.pack('>H', 46) + struct.pack('>HHI', ALG_KEYEDHASH, ALG_SHA256, 0x42400000) + t2b(policy)
    req += struct.pack('>HH', ALG_NULL, 0) + struct.pack('>H', 0) + struct.pack('>I', 0)
    assert len(req) == 87 + len(key), len(req)
    r = tpm.command(req)
    assert struct.unpack_from('>I', r, 6)[0] == 0, hex(struct.unpack_from('>I', r, 6)[0])
    pl = struct.unpack_from('>H', r, 14)[0]
    pu = struct.unpack_from('>H', r, 16 + pl)[0]
    private = r[14:16 + pl]
    public = r[16 + pl:18 + pl + pu]
    return private + public, policy, sel, comp


def twin_unseal(tpm, rec, sel, comp):
    """What kernel/tpmseal.fd does to open it"""
    req = struct.pack('>HII', TPM_ST_SESSIONS, 67, CC_CreatePrimary) + struct.pack('>I', 0x40000001) + pw_session()
    req += struct.pack('>HHH', 4, 0, 0) + struct.pack('>H', 26)
    req += struct.pack('>HHI', ALG_RSA, ALG_SHA256, 0x43803000) + t2b(b'')
    req += struct.pack('>HHHHHI', ALG_AES, 0x80, ALG_CFB, ALG_NULL, 0x800, 0) + t2b(b'')
    req += struct.pack('>H', 0) + struct.pack('>I', 0)
    r = tpm.command(req)
    assert struct.unpack_from('>I', r, 6)[0] == 0
    parent = struct.unpack_from('>I', r, 10)[0]
    req = struct.pack('>HII', TPM_ST_NO_SESSIONS, 59, CC_StartAuthSession)
    req += struct.pack('>IIH', 0x40000007, 0x40000007, 32) + os.urandom(32) + struct.pack('>HBH', 0, 3, ALG_NULL)
    req += struct.pack('>H', ALG_SHA256)
    assert len(req) == 59
    r = tpm.command(req)
    assert struct.unpack_from('>I', r, 6)[0] == 0, hex(struct.unpack_from('>I', r, 6)[0])
    ses = struct.unpack_from('>I', r, 10)[0]
    req = struct.pack('>HII', TPM_ST_NO_SESSIONS, 58, CC_PolicyPCR) + struct.pack('>I', ses) + sel + t2b(comp)
    r = tpm.command(req)
    rc = struct.unpack_from('>I', r, 6)[0]
    assert rc == 0, hex(rc)
    pl = struct.unpack_from('>H', rec, 0)[0]
    pu = struct.unpack_from('>H', rec, 2 + pl)[0]
    req = struct.pack('>HII', TPM_ST_SESSIONS, 31 + pl + pu, CC_Load) + struct.pack('>I', parent) + pw_session() + rec
    r = tpm.command(req)
    rc = struct.unpack_from('>I', r, 6)[0]
    assert rc == 0, hex(rc)
    obj = struct.unpack_from('>I', r, 10)[0]
    req = struct.pack('>HII', TPM_ST_SESSIONS, 27, CC_Unseal) + struct.pack('>I', obj)
    req += struct.pack('>I', 9) + struct.pack('>IHBH', ses, 0, 0, 0)
    r = tpm.command(req)
    return struct.unpack_from('>I', r, 6)[0], r


def selftest():
    tpm = Tpm(None, log)
    tpm.command(struct.pack('>HII', TPM_ST_NO_SESSIONS, 12, CC_Startup) + struct.pack('>H', 0))
    key = os.urandom(64)
    # The kernel measured its first 64 KB into PCR 8 at its start
    d8 = hashlib.sha256(b'kernel').digest()
    tpm.command(struct.pack('>HII', TPM_ST_SESSIONS, 65, CC_PCR_Extend) + struct.pack('>I', 8) + pw_session() +
                struct.pack('>IH', 1, ALG_SHA256) + d8)
    pcr7, pcr8 = bytes(32), hashlib.sha256(bytes(32) + d8).digest()
    rec, policy, sel, comp = twin_seal(tpm, key, pcr7, pcr8)
    print('sealed: %d bytes kept (private %d, public %d); the policy %s...' % (
        len(rec), struct.unpack_from('>H', rec, 0)[0], struct.unpack_from('>H', rec, 2 + struct.unpack_from('>H', rec, 0)[0])[0],
        policy.hex()[:16]))
    assert key not in rec and key.hex() not in rec.hex()
    rc, r = twin_unseal(tpm, rec, sel, comp)
    assert rc == 0 and r[16:16 + struct.unpack_from('>H', r, 14)[0]] == key, (hex(rc), r)
    print('unsealed in the same start: the key came back')
    # Another machine (another hierarchy): nothing opens
    tpm2 = Tpm(None, None)
    tpm2.command(struct.pack('>HII', TPM_ST_NO_SESSIONS, 12, CC_Startup) + struct.pack('>H', 0))
    tpm2.command(struct.pack('>HII', TPM_ST_SESSIONS, 65, CC_PCR_Extend) + struct.pack('>I', 8) + pw_session() +
                 struct.pack('>IH', 1, ALG_SHA256) + d8)
    try:
        twin_unseal(tpm2, rec, sel, comp)
        raise SystemExit('another machine opened it')
    except AssertionError as e:
        print('another machine: its TPM refused to load the record (%s)' % e)
    # Another start (PCR 8 is not what it was): the policy does not hold
    tpm.command(struct.pack('>HII', TPM_ST_SESSIONS, 65, CC_PCR_Extend) + struct.pack('>I', 8) + pw_session() +
                struct.pack('>IH', 1, ALG_SHA256) + bytes(32))
    comp2 = hashlib.sha256(sel[7:] + pcr7 + hashlib.sha256(pcr8 + bytes(32)).digest()).digest()
    rc, r = twin_unseal(tpm, rec, sel, comp2)
    assert rc == RC_POLICY_FAIL, hex(rc)
    print('another start: TPM2_Unseal said 0x%x (its policy did not hold)' % rc)
    # A record changed: not loaded
    bad = bytearray(rec)
    bad[len(bad) // 2] ^= 1
    try:
        twin_unseal(tpm, bytes(bad), sel, comp2)
        raise SystemExit('a changed record was loaded')
    except AssertionError as e:
        print('a record with one bit changed: refused (%s)' % e)
    # The PCRs are read as the kernel reads them (one at a time)
    for idx, want in ((7, pcr7), (8, hashlib.sha256(pcr8 + bytes(32)).digest())):
        sel1 = struct.pack('>IHB', 1, ALG_SHA256, 3) + bytes([0, 0, 0])
        sel1 = sel1[:7] + bytes([1 << (idx % 8) if idx < 8 else 0, 1 << (idx % 8) if 8 <= idx < 16 else 0, 0])
        r = tpm.command(struct.pack('>HII', TPM_ST_NO_SESSIONS, 20, CC_PCR_Read) + sel1)
        assert struct.unpack_from('>I', r, 6)[0] == 0
        assert struct.unpack_from('>H', r, 28)[0] == 32 and r[30:62] == want, r
    print('PCR_Read of one PCR: as the kernel reads it')
    print('self-test: all good')


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == '--selftest':
        selftest()
        return
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    serve(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)


main()
