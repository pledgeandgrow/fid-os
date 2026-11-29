#!/usr/bin/env python3
# smpp_sim.py — the SMPP interface of a short message service centre, for
# testing kernel/smpp.fd against.
#
# It logs every PDU it is sent, with what is in it, and answers as an SMSC
# would: the binds (0x01, 0x02, 0x09), submit_sm (0x04), enquire_link (0x15)
# and unbind (0x06). submit_sm is answered with a message id, and the message
# is logged — decoded as UCS-2 when data_coding is 8, as Latin 1 otherwise.
# Nothing is sent to any phone.
#
# Usage: smpp_sim.py [port]        (2775 by default; the log goes to stdout)
# Run it next to QEMU (scripts/netlab.sh does): the guest reaches it as
# 10.0.2.2.
import socket, struct, sys, threading, time

port = int(sys.argv[1]) if len(sys.argv) > 1 else 2775

COMMANDS = {
    0x01: "bind_transmitter", 0x02: "bind_receiver", 0x03: "bind_transceiver",
    0x04: "submit_sm", 0x05: "deliver_sm", 0x06: "unbind", 0x07: "replace_sm",
    0x08: "cancel_sm", 0x09: "query_sm", 0x15: "enquire_link",
}


def log(name, *parts):
    print(time.strftime("%H:%M:%S"), name, *parts, flush=True)


def cstr(buf, pos):
    """A C-Octet String: bytes up to the first 0, and where the next field starts."""
    end = buf.index(0, pos)
    return buf[pos:end].decode(errors="replace"), end + 1


def recv_exact(sock, n):
    data = bytearray()
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            return None
        data += part
    return bytes(data)


def serve(sock, n, counter):
    name = "smpp[%d]" % n
    while True:
        hdr = recv_exact(sock, 16)
        if hdr is None:
            break
        length, cmd, status, seq = struct.unpack(">IIII", hdr)
        if length < 16 or length > 65535:
            log(name, "a PDU of length %d: not SMPP, closing" % length)
            break
        body = recv_exact(sock, length - 16) if length > 16 else b""
        if body is None:
            break
        log(name, COMMANDS.get(cmd, "command 0x%08x" % cmd), "seq %d" % seq)
        reply = b""
        if cmd in (0x01, 0x02, 0x09):
            system_id, p = cstr(body, 0)
            password, p = cstr(body, p)
            system_type, p = cstr(body, p)
            log(name, "    system_id=%r password=%r system_type=%r interface 0x%02x"
                % (system_id, password, system_type, body[p]))
            reply = b"FidesSim\0"
        elif cmd == 0x04:
            service_type, p = cstr(body, 0)
            s_ton, s_npi, p = body[p], body[p + 1], p + 2
            source, p = cstr(body, p)
            d_ton, d_npi, p = body[p], body[p + 1], p + 2
            dest, p = cstr(body, p)
            esm, protocol_id, priority = body[p:p + 3]
            p += 3
            schedule, p = cstr(body, p)
            validity, p = cstr(body, p)
            registered, replace, coding, default_id, sm_len = body[p:p + 5]
            p += 5
            text = body[p:p + sm_len]
            try:
                shown = text.decode("utf-16-be") if coding == 8 else text.decode("latin-1")
            except UnicodeDecodeError:
                shown = repr(text)
            log(name, "    from %r (ton %d, npi %d) to %r (ton %d, npi %d)" % (source, s_ton, s_npi, dest, d_ton, d_npi))
            log(name, "    esm_class 0x%02x, data_coding %d, registered_delivery 0x%02x, service_type %r"
                % (esm, coding, registered, service_type))
            log(name, "    SMS: %r (%d characters)" % (shown, len(shown)))
            counter[0] += 1
            reply = ("fides-%d" % counter[0]).encode() + b"\0"
        elif cmd == 0x15:
            pass
        elif cmd == 0x06:
            pass
        else:
            status = 0x00000003        # ESME_RINVCMDID
        if cmd == 0x06:
            log(name, "unbind: closing")
        sock.sendall(struct.pack(">IIII", 16 + len(reply), cmd | 0x80000000, status, seq) + reply)
        if cmd == 0x06:
            break
    sock.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(8)
    print("smpp_sim: listening on port %d" % port, flush=True)
    n = 0
    counter = [0]
    while True:
        sock, peer = srv.accept()
        n += 1
        log("smpp[%d]" % n, "connection from %s:%d" % peer)
        threading.Thread(target=serve, args=(sock, n, counter), daemon=True).start()


if __name__ == "__main__":
    main()
