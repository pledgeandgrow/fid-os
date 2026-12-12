#!/usr/bin/env python3
# guest_clients.py — clients of the kernel's own servers, to test them.
#
# QEMU's user network can forward ports of the host to the guest (hostfwd).
# Through them this speaks to the kernel as something outside its machine
# would:
#
#   udp <port> [text]   a datagram to the guest's port, and the answer
#                       expected: the same bytes (the command "udpecho")
#   tcp <port> [text]   an HTTP/1.0 request line to the guest's port, and
#                       the page expected (the command "serve")
#   refused <port>      a connection to a port nobody serves in the guest:
#                       expected to be closed at once, not left waiting
#
# It prints what came, and ends with 0 when it was as expected, 1 when not.
#
# Run it from an "@run" line of scripts/qemu-typer.sh — qemu-try.sh pipes
# that in — once the kernel's server is waiting (the line before it has
# been typed), with the ports forwarded:
#
# (the Linux side's ports are the suite's own: 8080 and 9090 are ports other
# programs take; the kernel's servers keep theirs)
#   ARGS="-netdev user,id=n0,hostfwd=tcp:127.0.0.1:18080-:8080,\
# hostfwd=udp:127.0.0.1:19090-:9090 -device e1000,netdev=n0" \
#   bash scripts/qemu-try.sh "udpecho 9090" \
#       "@run python3 <this file's path> udp 19090" "serve 8080" \
#       "@run python3 <this file's path> tcp 18080" "@sendkey esc"
import socket, sys, time

MODE = sys.argv[1] if len(sys.argv) > 2 else ""
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
WAIT = 20  # seconds for an answer


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def udp(port, text):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(WAIT)
    log("udp: sending %r to 127.0.0.1:%d" % (text, port))
    s.sendto(text, ("127.0.0.1", port))
    try:
        data, addr = s.recvfrom(4096)
    except socket.timeout:
        log("udp: no answer in %d s" % WAIT)
        return 1
    log("udp: %r came back from %s" % (data, addr))
    if data == text:
        log("udp: OK — the same bytes came back")
        return 0
    log("udp: NOT what was sent")
    return 1


def tcp(port, line):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(WAIT)
    log("tcp: connecting to 127.0.0.1:%d" % port)
    s.connect(("127.0.0.1", port))
    request = (line + "\r\nHost: test\r\n\r\n").encode()
    log("tcp: %r" % request)
    s.sendall(request)
    chunks = []
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    except socket.timeout:
        log("tcp: the page did not end in %d s" % WAIT)
    s.close()
    data = b"".join(chunks)
    log("tcp: %d bytes came back:" % len(data))
    for text in data.decode(errors="replace").splitlines():
        log("    |", text)
    if data.startswith(b"HTTP/1.0 200 OK\r\n") and line.encode() in data:
        log("tcp: OK — the page says what was asked")
        return 0
    log("tcp: NOT a page answering the request")
    return 1


def refused(port):
    # A port the kernel serves on purpose: it must answer at once, so the
    # other side is not left waiting
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(WAIT)
    t0 = time.time()
    log("refused: connecting to 127.0.0.1:%d, where nobody serves" % port)
    s.connect(("127.0.0.1", port))
    try:
        data = s.recv(4096)
    except ConnectionResetError:
        data = b""
    s.close()
    dt = time.time() - t0
    log("refused: the connection was closed %.1f s after it opened" % dt)
    if data == b"" and dt < 3:
        log("refused: OK — said no at once")
        return 0
    log("refused: NOT refused at once")
    return 1


if MODE == "udp":
    sys.exit(udp(PORT, (sys.argv[3] if len(sys.argv) > 3 else "hello over udp").encode()))
elif MODE == "tcp":
    sys.exit(tcp(PORT, sys.argv[3] if len(sys.argv) > 3 else "GET /hello HTTP/1.0"))
elif MODE == "refused":
    sys.exit(refused(PORT))
else:
    sys.stderr.write(__doc__)
    sys.exit(2)
