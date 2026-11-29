#!/usr/bin/env python3
# smtp_sink.py — an SMTP server to test kernel/smtp.fd against.
#
# It speaks just enough of RFC 5321 to take mail — EHLO, AUTH PLAIN, MAIL,
# RCPT, DATA, RSET, NOOP, QUIT — and logs the dialogue and every message it
# took. No TLS. AUTH is accepted for any PLAIN credentials, and logged. It is
# not a mail server: nothing is delivered anywhere.
#
# Usage: smtp_sink.py [port]        (2525 by default; the log goes to stdout)
# Run it next to QEMU (scripts/netlab.sh does): the guest reaches it as
# 10.0.2.2.
import base64, socket, sys, threading, time

port = int(sys.argv[1]) if len(sys.argv) > 1 else 2525
CRLF = b"\r\n"


def log(name, *parts):
    print(time.strftime("%H:%M:%S"), name, *parts, flush=True)


def serve(conn, n):
    name = "smtp[%d]" % n
    f = conn.makefile("rb")

    def say(code, text):
        conn.sendall(("%d %s" % (code, text)).encode() + CRLF)
        log(name, "S:", code, text)

    say(220, "fides.test SMTP sink ready")
    mail = None
    rcpts = []
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode(errors="replace").rstrip()
        log(name, "C:", text)
        cmd = text.split(" ", 1)[0].upper().encode()
        if cmd == b"EHLO":
            conn.sendall(b"250-fides.test\r\n250-8BITMIME\r\n"
                         b"250-SIZE 10485760\r\n250 AUTH PLAIN\r\n")
            log(name, "S: 250-fides.test / 250-8BITMIME / 250-SIZE 10485760 / 250 AUTH PLAIN")
        elif cmd == b"HELO":
            say(250, "fides.test")
        elif cmd == b"AUTH":
            parts = line.split()
            if len(parts) >= 3 and parts[1].upper() == b"PLAIN":
                try:
                    _, user, password = base64.b64decode(parts[2]).split(b"\0", 2)
                except ValueError:
                    say(535, "not a PLAIN credential")
                    continue
                log(name, "AUTH: user=%s password=%s" % (user.decode(), password.decode()))
                say(235, "ok")
            else:
                say(504, "only AUTH PLAIN")
        elif cmd == b"MAIL":
            if mail is not None:
                say(503, "nested MAIL")
                continue
            mail = line.split(None, 1)[1].strip().decode(errors="replace")
            say(250, "ok")
        elif cmd == b"RCPT":
            if mail is None:
                say(503, "MAIL comes first")
                continue
            rcpts.append(line.split(None, 1)[1].strip().decode(errors="replace"))
            say(250, "ok")
        elif cmd == b"DATA":
            if mail is None or not rcpts:
                say(503, "RCPT comes first")
                continue
            say(354, "end with a line holding one dot")
            body = bytearray()
            while True:
                part = f.readline()
                if not part or part == b".\r\n":
                    break
                if part.startswith(b".."):
                    part = part[1:]           # dot stuffing
                body += part
            say(250, "ok, queued as sink-%d" % n)
            log(name, "TOOK MAIL from %s to %s" % (mail, ", ".join(rcpts)))
            for part in body.split(CRLF):
                log(name, "    |", part.decode(errors="replace"))
            mail = None
            rcpts = []
        elif cmd == b"RSET":
            mail = None
            rcpts = []
            say(250, "ok")
        elif cmd == b"NOOP":
            say(250, "ok")
        elif cmd == b"QUIT":
            say(221, "bye")
            break
        else:
            say(500, "not understood")
    conn.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(8)
    print("smtp_sink: listening on port %d" % port, flush=True)
    n = 0
    while True:
        conn, peer = srv.accept()
        n += 1
        log("smtp[%d]" % n, "connection from %s:%d" % peer)
        threading.Thread(target=serve, args=(conn, n), daemon=True).start()


if __name__ == "__main__":
    main()
