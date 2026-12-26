#!/bin/bash
# netlab.sh — a small network on the host side of QEMU, for trying the
# kernel's clients against: an HTTP server (port 80), an SMTP sink (2525)
# and an SMPP simulator (2775), all in WSL next to QEMU, where the guest
# reaches them as 10.0.2.2; and, when the test certificates are there
# (scripts/mktlspki.py), HTTPS servers for the TLS client (8443 to 8446, each
# with another chain; 8447 the first chain with AES-128-GCM alone; 8448 the
# first chain with secp256r1 alone, so that a second Hello is asked for; 8449
# and 8452 TLS 1.2, the first and the fourth chain; 8454 the first chain over
# TLS 1.2 with AES-128-GCM alone; 8450 TLS 1.2 with the ECDSA chain of
# scripts/mkecpki.py; 8451 a hello cut down on the way, before the server on
# 8453). The ports are fixed: never two labs at once.
# scripts/qemu-try.sh runs it with NETLAB=1, by path inside WSL:
#
#   netlab.sh <kernel.bin> <log> <boot quarter-seconds> <settle
#             quarter-seconds> <commands> <total quarter-seconds> [QEMU arguments...]
#
# It starts the servers, runs scripts/qemu-typer.sh with the same arguments,
# and at the end appends what the servers saw to the serial log.
here=$(cd "$(dirname "$0")" && pwd)
bin=$1; log=$2
work=$(dirname "$log")
cd "$(dirname "$bin")" || exit 1
# (A folder Windows has just made anew may not be written from WSL for a moment:
# a server whose log cannot be opened does not start. Five seconds at most)
for _ in $(seq 50); do { : > "$work/.netlab"; } 2> /dev/null && break; sleep 0.1; done
rm -f "$work/.netlab"

# A page of port 80, the plain way (the case `brpriv`: an address in plain
# http that is not to be tried the secure way, because that host takes no
# secure connection when it is reached by the machine's own address)
printf '<!doctype html>\n<html><head><title>PLAIN80</title></head><body><h1>PLAIN80</h1><p>A page on port 80, fetched the plain way.</p></body></html>\n' > /tmp/p-plain-80.html
python3 -m http.server 80 --directory /tmp > "$work/netlab-http.log" 2>&1 &
python3 "$here/tests/smtp_sink.py" 2525 > "$work/netlab-smtp.log" 2>&1 &
python3 "$here/tests/smpp_sim.py" 2775 > "$work/netlab-smpp.log" 2>&1 &
# The TLS client's servers: the chains scripts/mktlspki.py makes (trusted,
# signed in the PSS form, for another name, of a root not trusted)
ports="80 2525 2775"
if [ -f "$here/tests/tlspki/a.chain.crt" ]; then
  for chain in a b c d; do
    case "$chain" in a) port=8443 ;; b) port=8444 ;; c) port=8445 ;; d) port=8446 ;; esac
    # The server's key log (what it derives) goes next to its log: for
    # comparing with what the guest's `fetchv` says it derives
    TLS_KEYLOG="$work/netlab-tls-$chain.keylog" \
    python3 "$here/tests/tls_server.py" "$port" "$here/tests/tlspki/$chain.chain.crt" "$here/tests/tlspki/$chain.key" \
      > "$work/netlab-tls-$chain.log" 2>&1 &
  done
  # And the first chain with AES-128-GCM alone: the client's other suite
  TLS_KEYLOG="$work/netlab-tls-aes.keylog" \
  python3 "$here/tests/tls_server.py" 8447 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" aes \
    > "$work/netlab-tls-aes.log" 2>&1 &
  ports="$ports 8443 8444 8445 8446 8447"
  # The first chain on port 443, for 127.0.0.1 alone (the emulator's guest
  # reaches that as 10.0.2.2, and nothing else does): what a browser tries
  # first for an address in plain http on port 80 (kernel/webget.fd, the case
  # `brpriv`). Reached by the machine's own address, port 443 is closed, and
  # the plain way is gone
  BIND=127.0.0.1 python3 "$here/tests/tls_server.py" 443 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" \
    > "$work/netlab-tls-443.log" 2>&1 &
  ports="$ports 443"
  # The client's second Hello (December 17, 2026): the first chain with
  # secp256r1 alone for the key exchange, so that a hello carrying an X25519
  # key alone is asked again (a HelloRetryRequest)
  TLS_KEYLOG="$work/netlab-tls-p256.keylog" \
  python3 "$here/tests/tls_server.py" 8448 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" p256 \
    > "$work/netlab-tls-p256.log" 2>&1 &
  # TLS 1.2: the first chain, and the fourth (of a root nobody trusts)
  TLS_KEYLOG="$work/netlab-tls-tls12.keylog" \
  python3 "$here/tests/tls_server.py" 8449 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" tls12 \
    > "$work/netlab-tls-tls12.log" 2>&1 &
  python3 "$here/tests/tls_server.py" 8452 "$here/tests/tlspki/d.chain.crt" "$here/tests/tlspki/d.key" tls12 \
    > "$work/netlab-tls-d12.log" 2>&1 &
  # The first chain over TLS 1.2 with AES-128-GCM alone (8449 takes ChaCha20)
  python3 "$here/tests/tls_server.py" 8454 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" tls12aes \
    > "$work/netlab-tls-tls12aes.log" 2>&1 &
  # A hello cut down on the way: scripts/tests/tls_mitm.py takes
  # supported_versions out of the client's hello before a server that speaks
  # both versions, which then answers TLS 1.2 with the mark of a cut-down hello
  python3 "$here/tests/tls_server.py" 8453 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" wide \
    > "$work/netlab-tls-wide.log" 2>&1 &
  python3 "$here/tests/tls_mitm.py" 8451 8453 > "$work/netlab-tls-mitm.log" 2>&1 &
  ports="$ports 8448 8449 8451 8452 8453 8454"
  # The first chain, on a connection the server keeps after an answer
  # (HTTP/1.1's own way: the case `kept`, the client's keeping of a connection
  # between the files of a place)
  KEEPALIVE=1 python3 "$here/tests/tls_server.py" 8460 "$here/tests/tlspki/a.chain.crt" "$here/tests/tlspki/a.key" \
    > "$work/netlab-tls-keep.log" 2>&1 &
  ports="$ports 8460"
  # TLS 1.2 with the chain of scripts/mkecpki.py (ECDSA), ChaCha20-Poly1305
  if [ -f "$here/tests/tlspki/e.chain.crt" ]; then
    python3 "$here/tests/tls_server.py" 8450 "$here/tests/tlspki/e.chain.crt" "$here/tests/tlspki/e.key" tls12chacha \
      > "$work/netlab-tls-ec.log" 2>&1 &
    ports="$ports 8450"
  fi
fi
# The browser's servers (the case `browser`): scripts/tests/brsrv.py, the pages of
# scripts/tests/br/pages and faults made to order, on 18641 (the page's own
# origin) and on 18642 (another origin); scripts/tests/wssrv.py on 18643, a
# socket that echoes
if [ -f "$here/tests/brsrv.py" ] && [ -d "$here/tests/br/pages" ]; then
  python3 "$here/tests/brsrv.py" 18641 "$here/tests/br/pages" "$work/netlab-br-a.log" > /dev/null 2>&1 &
  # The server of 18642 answers on this machine's own address too (the case
  # `brpriv`: for the emulator's guest it is then another site, whose files
  # are asked for in truth when they are not blocked; the suite takes the
  # same address for the page)
  BR_BIND="$(hostname -I 2>/dev/null | cut -d' ' -f1)" python3 "$here/tests/brsrv.py" 18642 "$here/tests/br/pages" "$work/netlab-br-b.log" > /dev/null 2>&1 &
  python3 "$here/tests/wssrv.py" 18643 "$work/netlab-br-ws.log" > /dev/null 2>&1 &
  ports="$ports 18641 18642 18643"
fi
# The simulated Wi-Fi radio (the cases `wifi`): scripts/tests/wifisim.py plays
# two access points on the guest's COM2, a socket QEMU listens on (port 19500)
# when the case's arguments give it one; it keeps trying until QEMU listens
# (not counted below: QEMU is not up yet)
if [ -f "$here/tests/wifisim.py" ]; then
  python3 "$here/tests/wifisim.py" --connect --wait 120 > "$work/netlab-wifisim.log" 2>&1 &
fi
servers=$(jobs -p)
# Until they listen (up to ten seconds)
i=0
while [ $i -lt 40 ]; do
  listening=$(NETLAB_PORTS="$ports" python3 - <<'EOF'
import os
import socket
open_ = 0
for port in map(int, os.environ['NETLAB_PORTS'].split()):
    s = socket.socket()
    s.settimeout(0.2)
    if s.connect_ex(("127.0.0.1", port)) == 0:
        open_ += 1
    s.close()
print(open_)
EOF
)
  [ "$listening" = "$(echo $ports | wc -w)" ] && break
  sleep 0.25
  i=$((i + 1))
done
echo "netlab: $listening of $(echo $ports | wc -w) servers listening ($ports)" >> "$log.netlab"

tr -d '\r' < "$here/qemu-typer.sh" | sh -s -- "$@"

kill $servers 2>/dev/null
wait $servers 2>/dev/null
{
  cat "$log.netlab" 2>/dev/null
  echo
  echo "===== netlab: what the servers saw ====="
  echo "--- SMTP (port 2525)"; cat "$work/netlab-smtp.log" 2>/dev/null
  echo "--- SMPP (port 2775)"; cat "$work/netlab-smpp.log" 2>/dev/null
  echo "--- HTTP (port 80)";   tail -n 12 "$work/netlab-http.log" 2>/dev/null
  for chain in a b c d aes p256 tls12 ec mitm d12 wide tls12aes keep; do
    if [ -f "$work/netlab-tls-$chain.log" ]; then
      echo "--- TLS ($chain)"; cat "$work/netlab-tls-$chain.log"
      # (its key log, what the server derived, stays in netlab-tls-$chain.keylog:
      # next to what the guest's `fetchv` prints, when the two are compared)
    fi
  done
  if [ -f "$work/netlab-tls-443.log" ]; then
    echo "--- TLS (443: the secure way tried first for an address in plain http on port 80)"
    cat "$work/netlab-tls-443.log"
  fi
  echo "--- the browser's servers (18641, 18642; the socket on 18643)"
  cat "$work/netlab-br-a.log" "$work/netlab-br-b.log" "$work/netlab-br-ws.log" 2>/dev/null
  echo "--- the Wi-Fi simulator (COM2, port 19500)"
  cat "$work/netlab-wifisim.log" 2>/dev/null
} >> "$log"
rm -f "$log.netlab"
exit 0
