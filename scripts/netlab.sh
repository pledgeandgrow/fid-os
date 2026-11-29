#!/bin/bash
# netlab.sh — a small network on the host side of QEMU, for trying the
# kernel's clients against: an HTTP server (port 80), an SMTP sink (2525)
# and an SMPP simulator (2775), all in WSL next to QEMU, where the guest
# reaches them as 10.0.2.2. scripts/qemu-try.sh runs it with NETLAB=1, by
# path inside WSL:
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
servers=$(jobs -p)
# Until they listen (up to ten seconds)
i=0
while [ $i -lt 40 ]; do
  listening=$(python3 - <<'EOF'
import socket
open_ = 0
for port in (80, 2525, 2775):
    s = socket.socket()
    s.settimeout(0.2)
    if s.connect_ex(("127.0.0.1", port)) == 0:
        open_ += 1
    s.close()
print(open_)
EOF
)
  [ "$listening" = "3" ] && break
  sleep 0.25
  i=$((i + 1))
done
echo "netlab: $listening of 3 servers listening" >> "$log.netlab"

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
} >> "$log"
rm -f "$log.netlab"
exit 0
