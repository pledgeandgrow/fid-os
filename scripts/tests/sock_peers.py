#!/usr/bin/env python3
# sock_peers.py — the host side of QEMU's user network, for the sockets of a
# program beside the shell (user/socktest.asm; system calls 16 to 23).
#
# The guest reaches this side as 10.0.2.2. A program started by an "@run"
# line of scripts/qemu-typer.sh keeps that line waiting until it ends, which
# a server never does: `serve` therefore puts each server into a daemon (this
# process returns at once), every daemon appends what it sees to one log, and
# `report` prints that log (the "this side of QEMU" part of the serial log).
#
#   serve [log]   three daemons: an HTTP/1.0 server on port 8096 (one plain
#                 page per connection, the request's first line in it); a
#                 datagram server on 8097 (every datagram answered with the
#                 same bytes); and a client that, for sixty seconds, asks the
#                 guest's own server: it connects to 127.0.0.1:8098 — a
#                 forward of the emulator's to the guest's 8098 — sends
#                 "GET /from-the-host HTTP/1.0", and keeps what came.
#   report [log]  the log (by default /tmp/fides-sock-peers.log).
#
# The emulator needs the forward, so its arguments have
#   -netdev user,id=n0,hostfwd=tcp:127.0.0.1:8098-:8098 -device e1000,netdev=n0
# (The emulator's network answers a connect from this side at once whether
# or not the guest has a server on the port, so the client goes on asking
# until something came back.)
#
# The ports 8096 to 8099 are this test's alone.
import os, socket, sys, time

DEFAULT_LOG = "/tmp/fides-sock-peers.log"
CLIENT_SECONDS = 45
CLIENT_DELAY = 10


def say(logpath, *parts):
    with open(logpath, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S") + " sock-peers: " + " ".join(str(p) for p in parts) + "\n")


def daemon(kind, logpath):
    """A daemon of its own (started again under its own word on the command
    line, so that the next `serve` can do away with it), with nothing on
    this process's streams."""
    if os.fork() == 0:
        try:
            os.execv(sys.executable, [sys.executable, os.path.abspath(__file__),
                                      "__daemon", kind, logpath])
        except OSError as e:
            say(logpath, "could not start the %s daemon: %s" % (kind, e))
            os._exit(1)
    else:
        # The one that was started the usual way ends here
        os._exit(0)


def serve_tcp(logpath):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 8096))
    srv.listen(4)
    srv.settimeout(1.0)
    end = time.time() + 70
    while time.time() < end:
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
        first = head.decode(errors="replace").split("\r\n")[0] if head else ""
        say(logpath, "tcp 8096: connection from %s:%d: %r" % (addr[0], addr[1], first))
        body = ("Hello from the host side over TCP.\nYou asked: %s\n" % first).encode()
        page = (b"HTTP/1.0 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: "
                + str(len(body)).encode() + b"\r\n\r\n" + body)
        try:
            conn.sendall(page)
            conn.shutdown(socket.SHUT_WR)
            conn.settimeout(3)
            while conn.recv(1024):
                pass
        except OSError:
            pass
        conn.close()
        say(logpath, "tcp 8096: answered 200 OK, %d bytes" % len(page))
    say(logpath, "tcp 8096: 70 seconds are over; ending")


def serve_udp(logpath):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 8097))
    s.settimeout(1.0)
    end = time.time() + 70
    while time.time() < end:
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            continue
        say(logpath, "udp 8097: %r (%d bytes) from %s:%d" % (
            data.decode(errors="replace"), len(data), addr[0], addr[1]))
        s.sendto(data, addr)
        say(logpath, "udp 8097: answered %s:%d with the same bytes" % (addr[0], addr[1]))
    say(logpath, "udp 8097: 70 seconds are over; ending")


def client_tcp(logpath):
    # Not at once: the guest's program fetches a page and sends a datagram
    # before it listens (about ten seconds after it was started), and a
    # connection asked for earlier is one the emulator's network gives up on
    # its own — late pieces of it reach the guest's server just as it begins
    time.sleep(CLIENT_DELAY)
    end = time.time() + CLIENT_SECONDS
    tries = 0
    while time.time() < end:
        tries += 1
        c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        c.settimeout(3.0)
        try:
            c.connect(("127.0.0.1", 8098))
            c.sendall(b"GET /from-the-host HTTP/1.0\r\nHost: the-host-side\r\n\r\n")
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 4096:
                chunk = c.recv(1024)
                if not chunk:
                    break
                head += chunk
        except OSError as e:
            head = b""
            c.close()
            if tries == 1:
                say(logpath, "tcp 8098: the guest's server is not there yet (%s)" % e)
            time.sleep(1.0)
            continue
        c.close()
        if b"200 OK" in head:
            first = head.decode(errors="replace").split("\r\n")[0]
            say(logpath, "tcp 8098: the guest's server answered %r after %d tries" % (first, tries))
            return
        time.sleep(1.0)
    say(logpath, "tcp 8098: nothing came from the guest's server in %d seconds (%d tries)" % (
        CLIENT_SECONDS, tries))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    logpath = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_LOG
    if mode == "serve":
        # Fresh: what a run before left (its daemons end by themselves
        # after a while, but a second run may come before)
        try:
            os.unlink(logpath)
        except OSError:
            pass
        os.system("pkill -f 'sock_peers.py __daemon' 2>/dev/null")
        for kind in ("tcp", "udp", "client"):
            if os.fork() == 0:
                daemon(kind, logpath)
        time.sleep(1.0)
        say(logpath, "three daemons started: a page on 8096, datagrams on 8097, a client of 8098")
        sys.exit(0)
    elif mode == "__daemon":
        os.setsid()
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        kind = sys.argv[2]
        logpath = sys.argv[3]
        if kind == "tcp":
            serve_tcp(logpath)
        elif kind == "udp":
            serve_udp(logpath)
        else:
            client_tcp(logpath)
        os._exit(0)
    elif mode == "report":
        print("the log of", logpath)
        try:
            with open(logpath, encoding="utf-8", errors="replace") as f:
                sys.stdout.write(f.read())
        except OSError as e:
            print("sock-peers: no log to report:", e)
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
