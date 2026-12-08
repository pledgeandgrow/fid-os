#!/usr/bin/env python3
# mailserver.py — SMTP and IMAP servers over TLS, to test kernel/mailclient.fd
# against.
#
# Three listeners in WSL next to QEMU, where the guest reaches them as
# 10.0.2.2; every one uses the test chain of scripts/tests/tlspki (a), TLS 1.3:
#   port 4650  SMTP with TLS from the first byte (implicit TLS, like 465)
#   port 4651  SMTP in the clear that takes STARTTLS (like 587)
#   port 4993  IMAP4rev1 with TLS from the first byte (like 993)
#
# SMTP: EHLO, AUTH PLAIN (any credentials, logged), MAIL, RCPT, DATA (the
#   message is logged), QUIT.  IMAP: LOGIN (any credentials), LIST, SELECT,
#   FETCH n (BODY[]), LOGOUT; three messages are kept in INBOX.
# Not a mail server: nothing is delivered anywhere, and every login passes.
#
# Usage: mailserver.py            (the log goes to stdout)
import base64, os, socket, ssl, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
CHAIN = os.path.join(HERE, "tlspki", "a.chain.crt")
KEY = os.path.join(HERE, "tlspki", "a.key")

SMTP_TLS = 4650
SMTP_STARTTLS = 4651
IMAP_TLS = 4993

MESSAGES = [
    b"From: alice@example.org\r\nTo: bob@example.org\r\nSubject: first\r\n"
    b"Date: Tue, 02 Dec 2026 10:00:00 +0000\r\n\r\nHello from message one.\r\n",
    b"From: carol@example.net\r\nTo: bob@example.org\r\nSubject: second\r\n"
    b"Date: Tue, 02 Dec 2026 10:01:00 +0000\r\n\r\nSecond body, a little longer.\r\n",
    b"From: dave@example.com\r\nTo: bob@example.org\r\nSubject: third\r\n"
    b"Date: Tue, 02 Dec 2026 10:02:00 +0000\r\n\r\nThird.\r\n",
]


def log(name, *parts):
    print(time.strftime("%H:%M:%S"), name, *parts, flush=True)


def tls_context():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(CHAIN, KEY)
    return ctx


def smtp_talk(conn, n, advertise_starttls, send_greeting=True):
    """The SMTP dialogue on a connection that is already TLS (or plain)."""
    name = "smtp[%d]" % n
    f = conn.makefile("rb")

    def say(code, text):
        conn.sendall(("%d %s" % (code, text)).encode() + b"\r\n")
        log(name, "S:", code, text)

    if send_greeting:
        say(220, "fides.test SMTP-TLS ready")
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode(errors="replace").rstrip()
        log(name, "C:", text)
        cmd = text.split(" ", 1)[0].upper()
        if cmd == "EHLO":
            lines = ["250-fides.test", "250-8BITMIME", "250-SIZE 10485760"]
            if advertise_starttls:
                lines.append("250-STARTTLS")
            lines.append("250 AUTH PLAIN")
            conn.sendall(("\r\n".join(lines) + "\r\n").encode())
            log(name, "S:", " / ".join(lines))
        elif cmd == "AUTH":
            parts = line.split()
            ok = False
            if len(parts) >= 3 and parts[1].upper() == b"PLAIN":
                try:
                    _, user, password = base64.b64decode(parts[2]).split(b"\0", 2)
                    ok = True
                except ValueError:
                    ok = False
            if ok:
                log(name, "AUTH: user=%s password=%s" % (user.decode(), password.decode()))
                say(235, "ok")
            else:
                say(535, "not a PLAIN credential")
        elif cmd == "MAIL" or cmd == "RCPT" or cmd == "RSET" or cmd == "NOOP":
            say(250, "ok")
        elif cmd == "DATA":
            say(354, "end with CRLF.CRLF")
            data = bytearray()
            while True:
                l = f.readline()
                if not l:
                    break
                data += l
                if l == b".\r\n":
                    break
            log(name, "DATA", len(data), "bytes:", bytes(data[:96]))
            say(250, "queued")
        elif cmd == "QUIT":
            say(221, "bye")
            break
        else:
            say(500, "unknown")
    try:
        conn.close()
    except OSError:
        pass


def serve_tls(conn, n):
    """Implicit TLS: the first byte is already a TLS record."""
    name = "conn[%d]" % n
    try:
        conn.settimeout(60)
        tls = tls_context().wrap_socket(conn, server_side=True)
        port = tls.getsockname()[1]
        log(name, "TLS up:", tls.version(), tls.cipher()[0], "port", port)
        if port == IMAP_TLS:
            imap_talk(tls, n)
        else:
            smtp_talk(tls, n, advertise_starttls=False)
    except (ssl.SSLError, OSError, ValueError) as e:
        log(name, "ended:", type(e).__name__, e)
        try:
            conn.close()
        except OSError:
            pass


def serve_starttls(conn, n):
    """SMTP in the clear until STARTTLS, then TLS."""
    name = "smtp-plain[%d]" % n
    conn.settimeout(60)
    try:
        f = conn.makefile("rb")
        conn.sendall(b"220 fides.test SMTP (STARTTLS) ready\r\n")
        go = False
        while True:
            line = f.readline()
            if not line:
                return
            text = line.decode(errors="replace").rstrip()
            log(name, "C:", text)
            cmd = text.split(" ", 1)[0].upper()
            if cmd == "EHLO":
                conn.sendall(b"250-fides.test\r\n250-STARTTLS\r\n250 AUTH PLAIN\r\n")
                log(name, "S: 250-fides.test / 250-STARTTLS / 250 AUTH PLAIN")
            elif cmd == "STARTTLS":
                conn.sendall(b"220 go ahead\r\n")
                log(name, "S: 220 go ahead")
                go = True
                break
            elif cmd == "QUIT":
                conn.sendall(b"221 bye\r\n")
                break
            else:
                conn.sendall(b"500 unknown (STARTTLS first)\r\n")
        f.close()
        if not go:
            conn.close()
            return
        tls = tls_context().wrap_socket(conn, server_side=True)
        log(name, "TLS up:", tls.version())
        smtp_talk(tls, n, advertise_starttls=False, send_greeting=False)
    except (ssl.SSLError, OSError, ValueError) as e:
        log(name, "ended:", type(e).__name__, e)
        try:
            conn.close()
        except OSError:
            pass


def imap_talk(tls, n):
    name = "imap[%d]" % n
    f = tls.makefile("rb")

    def send(raw):
        log(name, "S:", raw[:100])
        tls.sendall(raw)

    send(b"* OK [CAPABILITY IMAP4rev1 AUTH=PLAIN] fides.test IMAP4rev1 ready\r\n")
    box = None
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode(errors="replace").rstrip()
        log(name, "C:", text)
        parts = text.split(" ")
        if len(parts) < 2:
            send(b"* BAD no tag\r\n")
            continue
        tag, cmd = parts[0], parts[1].upper()
        if cmd == "LOGIN":
            send(("%s OK LOGIN done\r\n" % tag).encode())
        elif cmd == "LIST":
            send(b'* LIST (\\HasNoChildren) "/" INBOX\r\n')
            send(b'* LIST (\\HasNoChildren) "/" Sent\r\n')
            send(("%s OK LIST done\r\n" % tag).encode())
        elif cmd == "SELECT" or cmd == "EXAMINE":
            box = " ".join(parts[2:]).strip('" ')
            send(b"* 3 EXISTS\r\n")
            send(b"* 0 RECENT\r\n")
            send(("%s OK [READ-WRITE] SELECT done\r\n" % tag).encode())
        elif cmd == "FETCH":
            if box is None:
                send(("%s NO no mailbox selected\r\n" % tag).encode())
                continue
            try:
                num = int(parts[2]) - 1
            except ValueError:
                num = -1
            if num < 0 or num >= len(MESSAGES):
                send(("%s NO no such message\r\n" % tag).encode())
                continue
            msg = MESSAGES[num]
            tls.sendall(b"* %d FETCH (BODY[] {%d}\r\n" % (num + 1, len(msg)))
            tls.sendall(msg)
            tls.sendall(b")\r\n")
            log(name, "S: * %d FETCH (BODY[] {%d}) ... )" % (num + 1, len(msg)))
            send(("%s OK FETCH done\r\n" % tag).encode())
        elif cmd == "LOGOUT":
            send(b"* BYE IMAP4rev1 Server logging out\r\n")
            send(("%s OK LOGOUT done\r\n" % tag).encode())
            break
        else:
            send(("%s BAD unknown command\r\n" % tag).encode())
    try:
        tls.close()
    except OSError:
        pass


def listener(port, handler, counter):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(8)
    log("mailserver", "listening on", port)
    while True:
        conn, addr = s.accept()
        counter[0] += 1
        log("mailserver", "connection from", addr[0], addr[1], "-> port", port)
        threading.Thread(target=handler, args=(conn, counter[0]), daemon=True).start()


def main():
    counter = [0]
    threading.Thread(target=listener, args=(SMTP_TLS, serve_tls, counter), daemon=True).start()
    threading.Thread(target=listener, args=(SMTP_STARTTLS, serve_starttls, counter), daemon=True).start()
    threading.Thread(target=listener, args=(IMAP_TLS, serve_tls, counter), daemon=True).start()
    log("mailserver", "up: smtps %d, starttls %d, imap %d" % (SMTP_TLS, SMTP_STARTTLS, IMAP_TLS))
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
