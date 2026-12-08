#!/usr/bin/env python3
# wgpeer.py — a WireGuard responder on UDP for kernel/wireguard.fd to talk to.
#
# The protocol is in wgref.py (next to this file); this is the socket loop:
#   - a handshake initiation that passes is answered (and every step logged);
#   - what comes out of the tunnel is logged, and an echo request (a ping)
#     inside it is answered, as a host behind the peer would answer it.
# It is not a router: nothing is forwarded anywhere, and it takes any peer
# (any static key is accepted).
#
# Usage: wgpeer.py <port> [<psk>]      listen on 127.0.0.1 (51821 by default);
#                                    <psk> is a pre-shared key both sides
#                                    must have (64 hex digits), or nothing;
#                                    run it next to QEMU (the guest reaches
#                                    it as 10.0.2.2)
#        wgpeer.py <port> [<psk>] [<n,...>]  the n-th valid handshakes (counted
#                                    from 1) are left unanswered, to see the
#                                    kernel ask again
#        wgpeer.py --selftest         the whole handshake and both directions
#                                    of the transport in one process, and the
#                                    initiation packet that the kernel's
#                                    `wg debug` must produce byte for byte
#        wgpeer.py --pubkey           print the responder's public key
import socket, struct, sys, time, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wgref

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 51821
RESPONDER_PRIVATE = bytes([7] * 32)      # fixed, so `wg up <ip> <port> <pub>` can be typed
RESPONDER_PUBLIC = wgref.PUB(RESPONDER_PRIVATE)

# What `wg debug` makes the kernel use (kernel/wireguard.fd)
DEBUG_INITIATOR_STATIC = bytes(range(0x20, 0x40))
DEBUG_INITIATOR_EPHEMERAL = bytes(range(0x20))
DEBUG_SENDER_INDEX = 0x12345678
DEBUG_TAI64N = b"\x40" + bytes(11)
# The pre-shared key both sides must have (the second argument), or none
PSK = bytes.fromhex(sys.argv[2]) if len(sys.argv) > 2 and len(sys.argv[2]) == 64 else wgref.NO_PSK
SKIP = {int(x) for x in sys.argv[3].split(",") if x.isdigit()} if len(sys.argv) > 3 else set()


def log(*parts):
    print(time.strftime("%H:%M:%S"), "wgpeer:", *parts, flush=True)


# ─── The far end of the tunnel ────────────────────────────────────────────
# The peer is not a router: it only acts as one host behind itself, which
# answers an echo request (a ping) and lets everything else be seen.

PROTOCOLS = {1: "ICMP", 6: "TCP", 17: "UDP"}


def checksum(data):
    total = 0
    for i in range(0, len(data) - 1, 2):
        total += (data[i] << 8) | data[i + 1]
    if len(data) & 1:
        total += data[-1] << 8
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def text_ip(b):
    return ".".join(str(x) for x in b)


def describe(plain):
    """What an IPv4 packet is, in a line"""
    if len(plain) < 20 or plain[0] >> 4 != 4:
        return "%d bytes, not IPv4" % len(plain)
    ihl = (plain[0] & 15) * 4
    frag = (plain[6] & 0x1F) << 8 | plain[7]
    what = "%s %s -> %s, %d bytes" % (PROTOCOLS.get(plain[9], plain[9]), text_ip(plain[12:16]),
                                      text_ip(plain[16:20]), len(plain))
    if frag & 0x1FFF:
        what += " (fragment at %d%s)" % ((frag & 0x1FFF) * 8, ", more follow" if frag & 0x2000 else "")
    if plain[9] == 1 and len(plain) >= ihl + 8:
        what += ", ICMP type %d" % plain[ihl]
    return what


def host_behind_peer(plain):
    """The echo reply to an echo request in the tunnel (the host behind the
    peer answers to whatever address it was sent to); None for the rest"""
    if len(plain) < 28 or plain[0] >> 4 != 4:
        return None
    ihl = (plain[0] & 15) * 4
    if ihl < 20 or plain[9] != 1:
        return None
    if (plain[6] & 0x1F) << 8 | plain[7]:
        return None               # a fragment: the request is not whole here
    icmp = bytearray(plain[ihl:])
    if len(icmp) < 8 or icmp[0] != 8:
        return None
    icmp[0] = 0
    icmp[2] = icmp[3] = 0
    c = checksum(icmp)
    icmp[2] = c >> 8
    icmp[3] = c & 0xFF
    total = ihl + len(icmp)
    hdr = bytearray(plain[:ihl])
    hdr[2] = total >> 8
    hdr[3] = total & 0xFF
    hdr[6] = 0x40                # don't fragment, as the request had
    hdr[7] = 0
    hdr[8] = 64
    hdr[10] = hdr[11] = 0
    hdr[12:16], hdr[16:20] = plain[16:20], plain[12:16]
    c = checksum(hdr)
    hdr[10] = c >> 8
    hdr[11] = c & 0xFF
    return bytes(hdr) + bytes(icmp)


class Responder:
    """Handshakes seen and the sessions they made"""

    def __init__(self):
        self.sessions = {}       # our sender index -> (peer index, sending key, receiving key, seen counters)
        self.by_peer_index = {}  # the initiator's sender index -> our sender index
        self.next_index = 0x87654321
        self.last_timestamp = {}   # each peer's: its static public key -> the last time
        self.handshakes = 0

    def consume(self, pkt):
        """The packets to send back (a list)"""
        if not pkt:
            return []
        kind = pkt[0]
        if kind == 1:
            state = wgref.consume_initiation(pkt, RESPONDER_PRIVATE, None, PSK)
            if state is None:
                log("initiation refused (its keys, or the pre-shared key, are not ours)")
                return []
            who = state["static"].hex()[:8]
            if who in self.last_timestamp and state["timestamp"] <= self.last_timestamp[who]:
                log("initiation replayed (the timestamp is not newer)")
                return []
            self.last_timestamp[who] = state["timestamp"]
            self.handshakes += 1
            if self.handshakes in SKIP:
                log("handshake", self.handshakes, "from", who, "left unanswered (as asked)")
                return []
            ephemeral = os.urandom(32)
            our_index = self.next_index
            self.next_index = (self.next_index + 1) & 0xFFFFFFFF
            msg, sending, receiving = wgref.make_response(state, RESPONDER_PRIVATE, ephemeral, our_index, PSK)
            self.sessions[our_index] = {"peer": state["sender_index"], "sending": sending, "receiving": receiving,
                                        "counter": 0, "seen": set()}
            log("handshake", self.handshakes, "from", who, "answered from", hex(our_index),
                "(timestamp", state["timestamp"].hex() + ")")
            return [msg]
        if kind == 4:
            receiver_index, counter = struct.unpack("<IQ", pkt[4:16])
            s = self.sessions.get(receiver_index)
            if s is None:
                log("data for an unknown index", hex(receiver_index))
                return []
            opened = wgref.open_data_packet(pkt, s["receiving"])
            if opened is None:
                log("data packet failed its tag; packet:", pkt.hex())
                return []
            _, counter, plain = opened
            if counter in s["seen"]:
                log("data packet replayed:", counter)
                return []
            s["seen"].add(counter)
            out = []
            reply = host_behind_peer(plain)
            if reply is not None:
                log("in the tunnel:", describe(plain), "-> answered")
                out.append(wgref.data_packet(s["peer"], s["counter"], s["sending"], reply))
                s["counter"] += 1
            else:
                log("in the tunnel:", describe(plain), "(not answered)")
            return out
        log("unknown packet type", kind)
        return []

    def udp_loop(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", PORT))
        log("listening on UDP", PORT, "| public key", RESPONDER_PUBLIC.hex(),
            "| pre-shared key:", PSK.hex() if PSK != wgref.NO_PSK else "none")
        while True:
            pkt, addr = sock.recvfrom(4096)
            try:
                for out in self.consume(pkt):
                    sock.sendto(out, addr)
            except Exception as e:      # one bad packet must not stop the peer
                log("error:", type(e).__name__, e, "| packet:", pkt.hex())


def selftest():
    ok = True

    def check(name, got, want):
        nonlocal ok
        good = got == want
        ok = ok & good
        print(("PASS " if good else "FAIL ") + name)
        return good

    init = wgref.Initiator(DEBUG_INITIATOR_STATIC, RESPONDER_PUBLIC)
    msg = init.initiate(DEBUG_INITIATOR_EPHEMERAL, DEBUG_SENDER_INDEX, DEBUG_TAI64N)
    check("initiation is 148 bytes, type 1", (len(msg), msg[0]), (148, 1))
    state = wgref.consume_initiation(msg, RESPONDER_PRIVATE)
    check("responder takes the initiation", state is not None, True)
    bad = bytearray(msg)
    bad[50] ^= 1
    check("a changed encrypted_static is refused", wgref.consume_initiation(bytes(bad), RESPONDER_PRIVATE, {}), None)
    bad = bytearray(msg)
    bad[120] ^= 1
    check("a changed mac1 is refused", wgref.consume_initiation(bytes(bad), RESPONDER_PRIVATE), None)
    check("a static key not configured is refused", wgref.consume_initiation(msg, RESPONDER_PRIVATE, set()), None)
    check("any static key is taken when none are configured", wgref.consume_initiation(msg, RESPONDER_PRIVATE) is not None, True)
    resp, sending, receiving = wgref.make_response(state, RESPONDER_PRIVATE, bytes([9] * 32), 0x87654321)
    check("response is 92 bytes, type 2", (len(resp), resp[0]), (92, 2))
    check("initiator takes the response", init.consume_response(resp), 0)
    check("sending key (initiator)", init.sending_key.hex(), receiving.hex())
    check("receiving key (initiator)", init.receiving_key.hex(), sending.hex())
    bad = bytearray(resp)
    bad[50] ^= 1
    init2 = wgref.Initiator(DEBUG_INITIATOR_STATIC, RESPONDER_PUBLIC)
    init2.initiate(DEBUG_INITIATOR_EPHEMERAL, DEBUG_SENDER_INDEX, DEBUG_TAI64N)
    check("a changed encrypted_nothing is refused", init2.consume_response(bytes(bad)) != 0, True)
    d1 = wgref.data_packet(0x87654321, 0, init.sending_key, b"hello-over-wireguard")
    check("the responder reads the initiator's data",
          wgref.open_data_packet(d1, receiving), (0x87654321, 0, b"hello-over-wireguard"))
    d2 = wgref.data_packet(DEBUG_SENDER_INDEX, 0, sending, b"wg-echo: hello-over-wireguard")
    check("the initiator reads the responder's data",
          wgref.open_data_packet(d2, init.receiving_key), (DEBUG_SENDER_INDEX, 0, b"wg-echo: hello-over-wireguard"))
    bad = bytearray(d1)
    bad[20] ^= 1
    check("a changed data packet is refused", wgref.open_data_packet(bytes(bad), receiving), None)
    # The far end of the tunnel: an echo request is answered with the
    # addresses swapped and both checksums right
    icmp = bytearray(bytes(8) + b"ABCDEFGHIJKLMNOPQRSTUVWX")
    icmp[0] = 8
    c = checksum(icmp)
    icmp[2] = c >> 8
    icmp[3] = c & 0xFF
    ip = bytearray(20)
    ip[0] = 0x45
    ip[2] = (20 + len(icmp)) >> 8
    ip[3] = (20 + len(icmp)) & 0xFF
    ip[6] = 0x40
    ip[8] = 64
    ip[9] = 1
    ip[12:16] = bytes([10, 0, 2, 15])
    ip[16:20] = bytes([10, 9, 0, 1])
    c = checksum(ip)
    ip[10] = c >> 8
    ip[11] = c & 0xFF
    request = bytes(ip) + bytes(icmp)
    reply = host_behind_peer(request)
    check("the host behind the peer answers a ping",
          reply is not None and reply[9] == 1 and reply[20] == 0 and checksum(reply[20:]) == 0
          and checksum(reply[:20]) == 0 and reply[12:16] == bytes([10, 9, 0, 1])
          and reply[16:20] == bytes([10, 0, 2, 15]) and reply[28:] == request[28:], True)
    check("nothing else is answered (TCP)", host_behind_peer(bytes([0x45]) + bytes(39)), None)
    print("SELFTEST", "PASS" if ok else "FAIL")
    # For the kernel's `wg debug`: its initiation with the same fixed keys
    print("debug-initiation = " + msg.hex())
    return ok


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(0 if selftest() else 1)
    if "--pubkey" in sys.argv:
        print(RESPONDER_PUBLIC.hex())
        sys.exit(0)
    Responder().udp_loop()
