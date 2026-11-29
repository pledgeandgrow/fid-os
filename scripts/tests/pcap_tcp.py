#!/usr/bin/env python3
# pcap_tcp.py — read a capture of the guest's network (QEMU's filter-dump
# writes pcap) and print each ARP and TCP packet on one line: the addresses,
# the flags, the sequence and acknowledgement numbers relative to the first
# packet of the connection, the length, and the text of the payload.
#
# Usage: pcap_tcp.py <capture.pcap>
# With QEMU (scripts/qemu-try.sh, where the file is relative to the work
# directory):
#   ARGS="-netdev user,id=n0 -device e1000,netdev=n0 -object filter-dump,id=f0,netdev=n0,file=dump.pcap"
import struct, sys

FLAGS = [(0x01, "FIN"), (0x02, "SYN"), (0x04, "RST"), (0x08, "PSH"), (0x10, "ACK")]

def ipv4(b):
    return ".".join(str(x) for x in b)

def main():
    data = open(sys.argv[1], "rb").read()
    magic = data[:4]
    endian = "<" if magic == b"\xd4\xc3\xb2\xa1" else ">"
    _, _, _, _, _, _, link = struct.unpack(endian + "IHHiIII", data[:24])
    at = 24
    base = {}
    while at + 16 <= len(data):
        _, _, incl, orig = struct.unpack(endian + "IIII", data[at:at + 16])
        frame = data[at + 16:at + 16 + incl]
        at += 16 + incl
        if len(frame) < 14:
            continue
        kind = struct.unpack(">H", frame[12:14])[0]
        if kind == 0x0806 and len(frame) >= 42:
            op = struct.unpack(">H", frame[20:22])[0]
            print("ARP  %-4s who-has %s tell %s" % ("reply" if op == 2 else "req  ",
                                                      ipv4(frame[38:42]), ipv4(frame[28:32])))
            continue
        if kind != 0x0800 or len(frame) < 34 or frame[23] != 6:
            continue
        ihl = (frame[14] & 0x0F) * 4
        t = frame[14 + ihl:]
        if len(t) < 20:
            continue
        sport, dport, seq, ack = struct.unpack(">HHII", t[:12])
        doff = (t[12] >> 4) * 4
        flags = "".join(n for bit, n in FLAGS if t[13] & bit)
        payload = t[doff:]
        if not sport and not dport:
            continue
        side = (ipv4(frame[26:30]), sport)
        first = base.setdefault(side, seq if t[13] & 0x02 else None)
        rel = lambda v, b: "?" if b is None else "+%d" % ((v - b) & 0xFFFFFFFF)
        text = payload.decode("latin-1").replace("\r", "\\r").replace("\n", "\\n")
        print("TCP %s:%d > %s:%d [%s] seq %s ack %s win %d len %d %s" % (
            ipv4(frame[26:30]), sport, ipv4(frame[30:34]), dport, flags,
            rel(seq, base.get(side)), rel(ack, base.get((ipv4(frame[30:34]), dport))),
            struct.unpack(">H", t[14:16])[0], len(payload), repr(text) if payload else ""))

if __name__ == "__main__":
    main()
