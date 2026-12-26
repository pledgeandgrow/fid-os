#!/usr/bin/env python3
# mkroots.py — the root certificates a stick of Fides OS ships with
# (assets/roots/ROOTS.PEM)
#
#   python -I -B scripts/mkroots.py node <out.pem>            the certificates Node carries
#   python -I -B scripts/mkroots.py pem <in.pem> <out.pem>    a bundle written again the same way
#   python -I -B scripts/mkroots.py check <file.pem>          what the kernel's reader makes of it
#
# `node`: Node, installed on the host by other software (nothing is
# downloaded), carries the root certificates of Mozilla's program
# (tls.rootCertificates: what every browser and Node trust by default). They
# are written one after another, each before it a few lines saying whose it
# is: a comment, which the kernel passes over (it reads a certificate only
# between its BEGIN and END lines).
#
# `check`: the file against the limits of kernel/x509.fd and services/secure/chain.fd, read from their
# source: how many a stick may trust (XR_MAX), how long a name may be
# (XR_NLEN - XR_SUBJ), how long a certificate may be (X_INFO - X_DER), and
# the keys taken (RSA, ECDSA on P-256 and P-384). Exit 1 when one would be
# left out.
import base64
import hashlib
import json
import re
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RSA_OID = '1.2.840.113549.1.1.1'
EC_OID = '1.2.840.10045.2.1'
CURVES = {'1.2.840.10045.3.1.7': 'ECDSA P-256', '1.3.132.0.34': 'ECDSA P-384'}
# The names of the attributes a root's name is written in
ATTRS = {'2.5.4.3': 'Common Name', '2.5.4.6': 'Country', '2.5.4.7': 'Locality',
         '2.5.4.8': 'State', '2.5.4.10': 'Organization', '2.5.4.11': 'Unit',
         '2.5.4.97': 'Serial number', '1.2.840.113549.1.9.1': 'Email',
         '0.9.2342.19200300.100.1.25': 'Domain', '2.5.4.5': 'Serial',
         '2.5.4.9': 'Street', '2.5.4.17': 'Postcode'}


# ─── DER ───────────────────────────────────────────────────────────────────

def tlv(d, at):
    """The object at `at`: (tag, where its content begins, how long it is, what follows it)"""
    tag = d[at]
    p = at + 1
    n = d[p]
    p += 1
    if n >= 0x80:
        count = n & 0x7F
        n = int.from_bytes(d[p:p + count], 'big')
        p += count
    return tag, p, n, p + n


def whole(d, obj):
    """How many bytes the object takes with its tag and its length"""
    p = obj[1]
    for q in range(p - 1, max(p - 7, -1), -1):
        if d[q] & 0x80 and (d[q] & 0x7F) == p - q - 1:
            return obj[3] - (q - 1)
    return obj[3] - (p - 2)


def oid(d, at, n):
    v = d[at:at + n]
    out = [str(v[0] // 40), str(v[0] % 40)]
    cur = 0
    for b in v[1:]:
        cur = (cur << 7) | (b & 0x7F)
        if b < 0x80:
            out.append(str(cur))
            cur = 0
    return '.'.join(out)


def walk(d, at, end):
    out = []
    while at < end:
        tag, p, n, nxt = tlv(d, at)
        out.append((tag, p, n, nxt))
        at = nxt
    return out


def name_lines(d, name):
    """A Name (a SEQUENCE OF SET OF SEQUENCE) as [type, value] pairs"""
    out = []
    for _, s1, n1, _e1 in walk(d, name[1], name[3]):
        for _, s2, n2, _e2 in walk(d, s1, s1 + n1):
            a = walk(d, s2, s2 + n2)
            if len(a) < 2:
                continue
            t = oid(d, a[0][1], a[0][2])
            tag, p, n = a[1][0], a[1][1], a[1][2]
            try:
                val = d[p:p + n].decode('utf-8' if tag == 12 else 'latin1')
            except Exception:
                val = d[p:p + n].decode('latin1', 'replace')
            out.append((ATTRS.get(t, t), val))
    return out


def parse(der):
    """What a certificate holds, as x509.fd reads it"""
    seq_cert = walk(der, 0, len(der))[0]
    seq_tbs = walk(der, seq_cert[1], seq_cert[3])[0]
    inner = walk(der, seq_tbs[1], seq_tbs[3])
    at = 1 if inner[0][0] == 0xA0 else 0
    subject, spki = inner[at + 4], inner[at + 5]
    alg = walk(der, spki[1], spki[3])[0]              # the AlgorithmIdentifier
    alg_parts = walk(der, alg[1], alg[3])             # its OID, its parameters
    alg_oid = oid(der, alg_parts[0][1], alg_parts[0][2])
    key = 'other'
    if alg_oid == RSA_OID:
        key = 'RSA'
    elif alg_oid == EC_OID:
        key = CURVES.get(oid(der, alg_parts[1][1], alg_parts[1][2]), 'other')
    return {'der': len(der), 'subject': whole(der, subject), 'names': name_lines(der, subject), 'key': key}


def certificates(text):
    """[(der, parse)] of every certificate in a PEM text"""
    out = []
    for m in re.finditer(r'-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----', text, re.S):
        der = base64.b64decode(''.join(m.group(1).split()))
        out.append((der, parse(der)))
    return out


# ─── The kernel's limits ───────────────────────────────────────────────────

def limits():
    """XR_MAX and XR_NLEN - XR_SUBJ as services/secure/chain.fd has them, X_INFO -
    X_DER as kernel/x509.fd does"""
    src = ''.join(open(os.path.join(HERE, '..', *p.split('/')), encoding='utf-8', errors='replace').read()
                  for p in ('kernel/x509.fd', 'services/secure/chain.fd'))

    def const(name):
        m = re.search(r'const %s: i64 = (0x[0-9A-Fa-f]+|\d+);' % re.escape(name), src)
        if not m:
            sys.stderr.write('mkroots: %s not found in kernel/x509.fd or services/secure/chain.fd\n' % name)
            sys.exit(2)
        return int(m.group(1), 0)
    return const('XR_MAX'), const('XR_NLEN') - const('XR_SUBJ'), const('X_INFO') - const('X_DER')


# ─── Writing ───────────────────────────────────────────────────────────────

def write(path, certs, source):
    out = ['# Root certificates Fides OS trusts: the stores every browser trusts by default,',
           '# as %s.' % source,
           '# Made by scripts/mkroots.py; services/secure/chain.fd reads it (ROOTS.PEM of the stick).',
           '# The lines between the certificates say whose each is; the kernel passes over them.',
           '']
    for der, r in certs:
        for t, v in r['names']:
            out.append('# %s = %s' % (t, v.replace('\n', ' ')))
        b64 = base64.b64encode(der).decode('ascii')
        out.append('-----BEGIN CERTIFICATE-----')
        out += [b64[i:i + 64] for i in range(0, len(b64), 64)]
        out.append('-----END CERTIFICATE-----')
        out.append('')
    with open(path, 'wb') as f:
        f.write(('\n'.join(out)).encode('utf-8'))


def check(path):
    xr_max, xr_subj, x_der = limits()
    certs = certificates(open(path, 'r', encoding='latin1').read())
    bad = 0
    keys = {}
    for der, r in certs:
        keys[r['key']] = keys.get(r['key'], 0) + 1
        why = []
        if r['der'] > x_der:
            why.append('%d bytes, more than the %d the kernel decodes' % (r['der'], x_der))
        if r['subject'] > xr_subj:
            why.append('a name of %d bytes, more than the %d the kernel keeps' % (r['subject'], xr_subj))
        if r['key'] == 'other':
            why.append('a key that is not RSA, P-256 or P-384')
        if why:
            bad += 1
            print('left out: %s -- %s' % ('; '.join(v for _t, v in r['names'][:3]) or '(no name)', '; '.join(why)))
    if len(certs) > xr_max:
        bad += len(certs) - xr_max
        print('left out: %d of them, more than the %d the kernel keeps' % (len(certs) - xr_max, xr_max))
    print('%s: %d certificates (%s); sha256 %s' % (
        path, len(certs), ', '.join('%s %d' % kv for kv in sorted(keys.items())),
        hashlib.sha256(open(path, 'rb').read()).hexdigest()))
    return 1 if bad else 0


def main():
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == 'node':
        version = subprocess.run(['node', '--version'], capture_output=True, text=True, check=True).stdout.strip()
        text = subprocess.run(['node', '-e',
                               "process.stdout.write(JSON.stringify(require('tls').rootCertificates))"],
                              capture_output=True, text=True, check=True).stdout
        certs = []
        for pem in json.loads(text):
            der = base64.b64decode(''.join(re.search(r'-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----',
                                                     pem, re.S).group(1).split()))
            certs.append((der, parse(der)))
        write(args[1], certs, 'Node %s carries them (tls.rootCertificates)' % version)
        print('%s: %d certificates from Node %s' % (args[1], len(certs), version))
        return 0
    if len(args) >= 3 and args[0] == 'pem':
        certs = certificates(open(args[1], 'r', encoding='latin1').read())
        write(args[2], certs, 'taken from %s' % os.path.basename(args[1]))
        print('%s: %d certificates' % (args[2], len(certs)))
        return 0
    if len(args) >= 2 and args[0] == 'check':
        return check(args[1])
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.exit(main())
