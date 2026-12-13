#!/bin/bash
# netlab.sh — a small network on the host side of QEMU, for trying the
# kernel's clients against: an HTTP server (port 80), an SMTP sink (2525)
# and an SMPP simulator (2775), all in WSL next to QEMU, where the guest
# reaches them as 10.0.2.2; and, when the test certificates are there
# (scripts/mktlspki.py), five HTTPS servers for the TLS client (8443 to 8446,
# each with another chain; 8447 the first chain with AES-128-GCM alone).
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
fi
# The browser's servers (the case `browser`): scripts/tests/brsrv.py, the pages of
# scripts/tests/br/pages and faults made to order, on 18641 (the page's own
# origin) and on 18642 (another origin); scripts/tests/wssrv.py on 18643, a
# socket that echoes
if [ -f "$here/tests/brsrv.py" ] && [ -d "$here/tests/br/pages" ]; then
  python3 "$here/tests/brsrv.py" 18641 "$here/tests/br/pages" "$work/netlab-br-a.log" > /dev/null 2>&1 &
  python3 "$here/tests/brsrv.py" 18642 "$here/tests/br/pages" "$work/netlab-br-b.log" > /dev/null 2>&1 &
  python3 "$here/tests/wssrv.py" 18643 "$work/netlab-br-ws.log" > /dev/null 2>&1 &
  ports="$ports 18641 18642 18643"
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
  for chain in a b c d aes; do
    if [ -f "$work/netlab-tls-$chain.log" ]; then
      echo "--- TLS ($chain)"; cat "$work/netlab-tls-$chain.log"
      # (its key log, what the server derived, stays in netlab-tls-$chain.keylog:
      # next to what the guest's `fetchv` prints, when the two are compared)
    fi
  done
  echo "--- the browser's servers (18641, 18642; the socket on 18643)"
  cat "$work/netlab-br-a.log" "$work/netlab-br-b.log" "$work/netlab-br-ws.log" 2>/dev/null
} >> "$log"
rm -f "$log.netlab"
exit 0
