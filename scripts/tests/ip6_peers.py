#!/usr/bin/env python3
# ip6_peers.py — servers on the host side of QEMU's user network, for the
# kernel's IPv6 clients (kernel/ipv6.fd).
#
# The guest reaches this side as fec0::2: QEMU's user network maps that
# address (its IPv6 nameserver address) to the loopback here. (fec0::3, the
# "host" address in QEMU's terms, answers ping but is told "no route" for
# UDP and TCP in QEMU 8.2.) So the servers listen on `::`.
#
# A program started by an "@run" line of scripts/qemu-typer.sh keeps that
# line waiting until it ends, which a server never does: `serve` therefore
# puts the server into a daemon (this process returns at once), the daemon
# writes what it sees into a log, and `report` prints that log for the
# test's (the "this side of QEMU" part of the serial log).
#
#   serve udp <port> [log]   A datagram server. Every datagram is answered
#                            with the same bytes; the first sender is
#                            remembered, and eight seconds on it is sent
#                            "hello from the host side" unasked — the
#                            kernel's `udpecho6 <port>`, waiting on the port
#                            the first datagram came from, answers it with
#                            the same bytes. Ends once that came back, or
#                            90 seconds after it started.
#   serve tcp <port> [log]   An HTTP/1.0 server: one plain page per
#                            connection (the request's first line is in
#                            it). Ends 60 seconds after its last connection,
#                            or 120 seconds after it started.
#   report <udp|tcp> <port>  The daemon's log (or `report <log>` with a path).
#
# A daemon's log is /tmp/fides-ip6-peers-<kind>-<port>.log unless the line
# names one. (The typer's "@BUILD" does not reach an "@run" line.)
#
# The ports 8091 to 8099 are the IPv6 tests'. Typed at the kernel's shell
# in this order (the emulator keeps a way back to a guest port only after
# the guest sent from it, hence the knock from the same port first):
#
#   @run python3 <this file> serve udp 8091
#   udp6 fec0::2 8091 knock
#   udpecho6 8091
#   @run python3 <this file> report udp 8091
import os, socket, sys, time

UNASKED = b"hello from the host side"


def say(*parts):
    print(time.strftime("%H:%M:%S"), "ip6-peers:", *parts, flush=True)


def log_path(kind, port):
    return "/tmp/fides-ip6-peers-%s-%d.log" % (kind, port)


def where(addr):
    """A peer as host:port (an IPv6 one in brackets)."""
    host, port = addr[0], addr[1]
    if ":" in host:
        return "[%s]:%d" % (host, port)
    return "%s:%d" % (host, port)


def daemon(logpath):
    """Into the background, with the log for stdout and stderr."""
    if os.fork() > 0:
        os._exit(0)
    os.setsid()
    out = os.open(logpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    os.dup2(out, 1)
    os.dup2(out, 2)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)


def serve_udp(port):
    s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("::", port))
    s.settimeout(1.0)
    peer = None
    unasked_at = None
    start = time.time()
    while time.time() - start < 90:
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            data = None
        if data is not None:
            say("udp %d: %r (%d bytes) from %s" % (port, data.decode(errors="replace"), len(data), where(addr)))
            s.sendto(data, addr)
            say("udp %d: answered %s with the same bytes" % (port, where(addr)))
            if data == UNASKED:
                say("udp %d: udpecho6 OK — the unasked datagram came back as it went" % port)
                return
            if peer is None:
                peer = addr
                unasked_at = time.time() + 8
        if unasked_at is not None and time.time() >= unasked_at:
            s.sendto(UNASKED, peer)
            say("udp %d: sent %r unasked to %s (the kernel's udpecho6 should answer it)" % (port, UNASKED.decode(), where(peer)))
            unasked_at = None
    say("udp %d: 90 seconds are over; ending" % port)


def serve_tcp(port):
    srv = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("::", port))
    srv.listen(4)
    srv.settimeout(1.0)
    start = time.time()
    last = start
    while time.time() - start < 120 and time.time() - last < 60:
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        conn.settimeout(10)
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 4096:
            try:
                chunk = conn.recv(1024)
            except OSError:
                chunk = b""
            if not chunk:
                break
            head += chunk
        lines = head.decode(errors="replace").split("\r\n")
        first = lines[0] if lines else ""
        host = next((line[5:].strip() for line in lines if line.lower().startswith("host:")), "")
        say("tcp %d: connection from %s: %r, host %r" % (port, where(addr), first, host))
        body = ("Hello from the host side over TCP/IPv6.\nYou asked: %s\nHost: %s\n" % (first, host)).encode()
        page = (b"HTTP/1.0 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: "
                + str(len(body)).encode() + b"\r\n\r\n" + body)
        conn.sendall(page)
        conn.shutdown(socket.SHUT_WR)
        # The other side's end of the stream, then the socket is closed
        conn.settimeout(3)
        try:
            while conn.recv(1024):
                pass
        except OSError:
            pass
        conn.close()
        say("tcp %d: answered 200 OK, %d bytes" % (port, len(page)))
        last = time.time()
    say("tcp %d: ending" % port)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "serve" and len(sys.argv) >= 4:
        kind, port = sys.argv[2], int(sys.argv[3])
        logpath = sys.argv[4] if len(sys.argv) >= 5 else log_path(kind, port)
        daemon(logpath)
        say("%s %d: listening on :: (pid %d, log %s)" % (kind, port, os.getpid(), logpath))
        if kind == "udp":
            serve_udp(port)
        elif kind == "tcp":
            serve_tcp(port)
        else:
            say("unknown service %r" % kind)
    elif mode == "report" and len(sys.argv) >= 3:
        if "/" in sys.argv[2]:
            logpath = sys.argv[2]
        elif len(sys.argv) >= 4:
            logpath = log_path(sys.argv[2], int(sys.argv[3]))
        else:
            logpath = None
        if logpath is None:
            say("report what: udp|tcp <port>, or a log's path")
        else:
            say("the log of", logpath)
            try:
                with open(logpath, encoding="utf-8", errors="replace") as f:
                    sys.stdout.write(f.read())
            except OSError as e:
                say("no log to report:", e)
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
