#!/usr/bin/env python3
# mkecpki.py — an ECDSA P-256 chain for trying the kernel's TLS clients
# against a server on this machine (scripts/tests/tls_server.py), in the shape
# scripts/mktlspki.py makes its RSA ones: a root that may sign, and a server
# under it for localhost, 10.0.2.2 and 127.0.0.1. Nothing here is for anything
# but a test: the keys are in the open.
#
# Usage: python3 mkecpki.py <directory>
#   Makes (again each time) <directory>/e.crt, e.key, e.chain.crt and e.pem
#   (the root's, for ROOTS.PEM).
import os
import subprocess
import sys

DAYS = 825


def run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('%s failed:\n%s%s' % (' '.join(args[:3]), r.stdout, r.stderr))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    d = sys.argv[1]
    os.makedirs(d, exist_ok=True)
    root_key = os.path.join(d, 'e-root.key')
    root_crt = os.path.join(d, 'e-root.crt')
    srv_key = os.path.join(d, 'e.key')
    srv_crt = os.path.join(d, 'e.crt')
    csr = os.path.join(d, 'e.csr')
    ext = os.path.join(d, 'e.ext')
    # The root: an ECDSA P-256 certificate that may sign
    run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256',
         '-nodes', '-keyout', root_key, '-out', root_crt, '-days', '3650',
         '-subj', '/CN=Fides test root e', '-sha256',
         '-addext', 'basicConstraints=critical,CA:TRUE',
         '-addext', 'keyUsage=critical,keyCertSign,cRLSign'])
    # The server, signed by the root with ECDSA and SHA-256
    run(['openssl', 'req', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256',
         '-nodes', '-keyout', srv_key, '-out', csr, '-subj', '/CN=Fides test server e'])
    with open(ext, 'w', newline='\n') as f:
        f.write('subjectAltName=DNS:localhost,IP:10.0.2.2,IP:127.0.0.1\n'
                'basicConstraints=CA:FALSE\n'
                'keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n')
    run(['openssl', 'x509', '-req', '-in', csr, '-CA', root_crt, '-CAkey', root_key,
         '-CAcreateserial', '-out', srv_crt, '-days', str(DAYS), '-extfile', ext, '-sha256'])
    with open(os.path.join(d, 'e.chain.crt'), 'w', newline='\n') as f:
        f.write(open(srv_crt).read() + open(root_crt).read())
    with open(os.path.join(d, 'e.pem'), 'w', newline='\n') as f:
        f.write(open(root_crt).read())
    for junk in os.listdir(d):
        if junk.endswith('.csr') or junk.endswith('.srl') or junk.endswith('.ext'):
            os.remove(os.path.join(d, junk))
    print('mkecpki: %s: the ECDSA chain e made (its root is the trusted one)' % d)


if __name__ == '__main__':
    main()
