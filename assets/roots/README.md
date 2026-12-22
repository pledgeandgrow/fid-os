# The root certificates a stick of Fides OS ships with

`ROOTS.PEM` is the file the kernel reads as the certificates it trusts for
https (`kernel/x509.fd`: every secure page's chain must end at one of
them). It goes on every stick `scripts/mkusb.sh` makes, so a stick made
here opens https pages on its own. Until December 22, 2026 the file was not
in the tree: whoever built a volume put it there by hand, and without it
every https page was refused.

## What it is

The root certificates of Mozilla's CA certificate program: the store every
browser trusts by default. This copy was taken from Node.js v24.10.0, which
carries them (`tls.rootCertificates`), on December 22, 2026: 146
certificates, 102 with an RSA key, 4 with ECDSA on P-256 and 40 with ECDSA
on P-384.

    sha256  d575f98d368ee25f946ed37ba720685d5033d084271c8c40738855afc14dfe97

The lines between the certificates say whose each is; the kernel passes
over them.

## Making it again

When the store changes (roots are added, and some are taken out or
distrusted), the file is made again from the Node installed on the machine
— nothing is downloaded — and checked against what the kernel's reader
takes (the limits are read from `kernel/x509.fd`):

    python -I -B scripts/mkroots.py node assets/roots/ROOTS.PEM
    python -I -B scripts/mkroots.py check assets/roots/ROOTS.PEM

A bundle in the form curl's `ca-bundle.crt` has is written the same way by
`mkroots.py pem <in> <out>`.

## License

The certificates are published by their issuers to be trusted; each is the
property of its issuer. Mozilla's store (`certdata.txt`), which this list
is derived from, is under the Mozilla Public License 2.0: its text is
beside this file (`LICENSE-MPL-2.0.txt`).

## What the kernel does not check

- Whether a root is still trusted by Mozilla: a PEM file does not carry
  the day from which a root is distrusted (Mozilla keeps some in its store
  with such a day), nor a root's own end date.
- A certificate's key usage, and whether a signer may sign
  (`basicConstraints`).
- Keys other than RSA and ECDSA on P-256 and P-384: a root with another is
  left out, and the TLS client says how many were (`[tls] left out of
  ROOTS.PEM`).

A file of one's own may take the place of this one on a stick:
`bash scripts/mkusb.sh <file>=ROOTS.PEM`.
