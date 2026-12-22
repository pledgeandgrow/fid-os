#!/usr/bin/env python3
# tls_mitm.py <port> <target port> -- stands between the kernel's TLS client
# and a test server, and does to the client's first hello what a downgrade
# does: takes supported_versions (RFC 8446) out of it, so that the server
# behind (scripts/tests/tls_server.py, mode "wide": TLS 1.2 to 1.3) answers
# TLS 1.2. A server whose own top version is 1.3 then writes the mark of a
# hello cut down on the way into its random ("DOWNGRD" and 1; RFC 8446
# 4.1.3), and a client that offered 1.3 must refuse the answer.
# Everything else is passed on as it came. Each connection is one line on the
# standard output.
import socket
import sys
import threading


def recv_exact(s, n):
    out = b''
    while len(out) < n:
        piece = s.recv(n - len(out))
        if not piece:
            return out
        out += piece
    return out


def u16(b, at):
    return (b[at] << 8) | b[at + 1]


def cut_down(hello):
    """The record of a ClientHello without its supported_versions: the new
    bytes, or None when the record is not one to change."""
    if len(hello) < 5 + 4 + 35 or hello[0] != 22 or hello[5] != 1:
        return None
    hs_len = (hello[6] << 16) | (hello[7] << 8) | hello[8]
    body = bytearray(hello[9:5 + ((hello[3] << 8) | hello[4])])
    if len(body) != hs_len:
        return None
    p = 2 + 32
    p += 1 + body[p]
    p += 2 + u16(body, p)
    p += 1 + body[p]
    ext_len = u16(body, p)
    if p + 2 + ext_len != len(body):
        return None
    kept, at, end, taken = bytearray(), p + 2, p + 2 + ext_len, 0
    while at + 4 <= end:
        t, ln = u16(body, at), u16(body, at + 2)
        if at + 4 + ln > end:
            return None
        if t == 43:
            taken += 1
        else:
            kept += body[at:at + 4 + ln]
        at += 4 + ln
    if taken == 0 or at != end:
        return None
    new = bytearray(body[:p])
    new += len(kept).to_bytes(2, 'big')
    new += kept
    # the record's length counts the handshake message's four bytes too
    head = bytearray(hello[:5])
    head[3:5] = (4 + len(new)).to_bytes(2, 'big')
    hs = bytearray([1]) + len(new).to_bytes(3, 'big') + new
    return bytes(head) + bytes(hs), taken


def pipe(a, b):
    try:
        while True:
            piece = a.recv(65536)
            if not piece:
                break
            b.sendall(piece)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RD)
        except OSError:
            pass


def serve(client, target):
    said = 'nothing came'
    try:
        client.settimeout(20)
        head = recv_exact(client, 5)
        if len(head) == 5 and head[0] == 22:
            hello = head + recv_exact(client, (head[3] << 8) | head[4])
            server = socket.create_connection(('127.0.0.1', target), timeout=20)
            server.settimeout(None)
            client.settimeout(None)
            changed = cut_down(hello)
            if changed is None:
                said = 'a record that is not a hello to change, passed on'
                server.sendall(hello)
            else:
                said = 'took supported_versions out of the hello (%d bytes kept)' % len(changed[0])
                server.sendall(changed[0])
            t = threading.Thread(target=pipe, args=(server, client), daemon=True)
            t.start()
            pipe(client, server)
            t.join(30)
            server.close()
        else:
            said = 'no handshake record from the client'
    except OSError as e:
        said = 'failed: %s' % e
    finally:
        client.close()
        print('mitm: %s' % said, flush=True)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    port, target = int(sys.argv[1]), int(sys.argv[2])
    lst = socket.socket()
    lst.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    lst.bind(('0.0.0.0', port))
    lst.listen(8)
    print('tls_mitm: port %d, the server behind on %d' % (port, target), flush=True)
    while True:
        client, _ = lst.accept()
        threading.Thread(target=serve, args=(client, target), daemon=True).start()


if __name__ == '__main__':
    main()
