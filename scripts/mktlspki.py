#!/usr/bin/env python3
# mktlspki.py — certificates for trying the kernel's TLS client against a
# server on this machine (scripts/tests/tls_server.py): four chains, each of
# a root, an intermediate and a server, all RSA with SHA-256, made by openssl.
#
#   a: certificates signed in the usual form (PKCS #1 v1.5): the chain a
#      server that may be trusted shows
#   b: certificates signed in the PSS form
#   c: like a, but for another name (a client that asks for 10.0.2.2 must
#      refuse it)
#   d: like a, but its root is not one to trust (left out of ROOTS.PEM)
#
# The servers' names: localhost and 10.0.2.2 (where the guest sees the host).
# Nothing here is for anything but a test: the keys are in the open.
#
# Usage: python3 mktlspki.py <directory>
#   Makes (or leaves as they are) <directory>/{a,b,c,d}.crt, .key, .chain.crt
#   and .pem (the root's, for ROOTS.PEM: a.pem and b.pem are the trusted ones).
import os
import subprocess
import sys

DAYS = 825


def run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('%s failed:\n%s%s' % (' '.join(args[:3]), r.stdout, r.stderr))


def make_chain(d, name, san, pss):
    root_key, root_crt = os.path.join(d, name + '-root.key'), os.path.join(d, name + '-root.crt')
    mid_key, mid_crt = os.path.join(d, name + '-mid.key'), os.path.join(d, name + '-mid.crt')
    srv_key, srv_crt = os.path.join(d, name + '.key'), os.path.join(d, name + '.crt')
    ext = os.path.join(d, name + '.ext')

    def extensions(text):
        with open(ext, 'w', newline='\n') as f:
            f.write(text)

    sig = []
    if pss:
        sig = ['-sha256', '-sigopt', 'rsa_padding_mode:pss', '-sigopt', 'rsa_pss_saltlen:32',
               '-sigopt', 'rsa_mgf1_md:sha256']
    # The root: an RSA certificate that may sign (a certificate authority)
    run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', root_key, '-out', root_crt,
         '-days', '3650', '-subj', '/CN=Fides test root ' + name,
         '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign'] + sig)
    # The intermediate, signed by the root
    run(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-keyout', mid_key, '-out', os.path.join(d, name + '.csr'),
         '-subj', '/CN=Fides test intermediate ' + name])
    extensions('basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n')
    run(['openssl', 'x509', '-req', '-in', os.path.join(d, name + '.csr'), '-CA', root_crt, '-CAkey', root_key,
         '-CAcreateserial', '-out', mid_crt, '-days', str(DAYS), '-extfile', ext] + sig)
    # The server, signed by the intermediate
    run(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-keyout', srv_key, '-out', os.path.join(d, name + '.csr'),
         '-subj', '/CN=Fides test server ' + name])
    extensions('subjectAltName=' + ','.join(san) + '\nbasicConstraints=CA:FALSE\n'
               'keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n')
    run(['openssl', 'x509', '-req', '-in', os.path.join(d, name + '.csr'), '-CA', mid_crt, '-CAkey', mid_key,
         '-CAcreateserial', '-out', srv_crt, '-days', str(DAYS), '-extfile', ext] + sig)
    with open(os.path.join(d, name + '.chain.crt'), 'w', newline='\n') as f:
        f.write(open(srv_crt).read() + open(mid_crt).read())
    with open(os.path.join(d, name + '.pem'), 'w', newline='\n') as f:
        f.write(open(root_crt).read())


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    d = sys.argv[1]
    if os.path.exists(os.path.join(d, 'a.chain.crt')) and os.path.exists(os.path.join(d, 'd.pem')):
        print('%s: already there' % d)
        return
    os.makedirs(d, exist_ok=True)
    names = ['DNS:localhost', 'IP:10.0.2.2']
    make_chain(d, 'a', names, False)
    make_chain(d, 'b', names, True)
    make_chain(d, 'c', ['DNS:other.example'], False)
    make_chain(d, 'd', names, False)
    for junk in os.listdir(d):
        if junk.endswith('.csr') or junk.endswith('.srl') or junk.endswith('.ext'):
            os.remove(os.path.join(d, junk))
    print('%s: four chains made (a, b: trusted; c: another name; d: an untrusted root)' % d)


if __name__ == '__main__':
    main()
