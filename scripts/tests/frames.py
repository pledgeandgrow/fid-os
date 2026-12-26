#!/usr/bin/env python3
# frames.py — frames for `fuzzread frame` and segments for `fuzzread tcp`: the
# seeds of the suite's case `packets`
#
#   python scripts/tests/frames.py <frames file> <segments file>
#
# Each file is a container of the kernel's fuzzer (kernel/fuzzer.fd): records of
# a length of four bytes, big-endian, and the bytes. The frames are sound, to
# the address QEMU gives a machine (10.0.2.15, 52:54:00:12:34:56), and there is
# one of each kind the packet program (services/packets/) reads: what the
# fuzzer changes in them reaches the code behind the first checks.
import struct, sys

ME, GW = bytes.fromhex('525400123456'), bytes.fromhex('525500000202')
IP_ME, IP_GW = bytes([10, 0, 2, 15]), bytes([10, 0, 2, 2])
LL_ME = bytes.fromhex('fe80000000000000505400fffe123456')
LL_GW = bytes.fromhex('fe80000000000000000000000000 0002'.replace(' ', ''))
G_ME = bytes.fromhex('fec0000000000000505400fffe123456')
ALL = bytes.fromhex('ff020000000000000000000000000001')


def total(b):
    if len(b) & 1:
        b += b'\0'
    s = sum(struct.unpack('>%dH' % (len(b) // 2), b))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def eth(kind, body, to=ME):
    return (to + GW + struct.pack('>H', kind) + body).ljust(60, b'\0')


def ip4(proto, body, src=IP_GW, dst=IP_ME, options=b'', pieces=0x4000):
    h = struct.pack('>BBHHHBBH', 0x45 + len(options) // 4, 0, 20 + len(options) + len(body), 7, pieces, 64, proto, 0) + src + dst + options
    return eth(0x0800, h[:10] + struct.pack('>H', total(h)) + h[12:] + body)


def udp(sport, dport, data, src=IP_GW, dst=IP_ME, **k):
    u = struct.pack('>HHHH', sport, dport, 8 + len(data), 0) + data
    u = u[:6] + struct.pack('>H', total(src + dst + struct.pack('>HH', 17, len(u)) + u) or 0xFFFF) + u[8:]
    return ip4(17, u, src, dst, **k)


def seg(sport, dport, seq, ack, flags, data=b'', options=b'', src=IP_GW, dst=IP_ME, nh=6):
    t = struct.pack('>HHIIBBHHH', sport, dport, seq, ack, (5 + len(options) // 4) << 4, flags, 8192, 0, 0) + options + data
    pseudo = src + dst + (struct.pack('>HH', 6, len(t)) if len(src) == 4 else struct.pack('>II', len(t), 6))
    return t[:16] + struct.pack('>H', total(pseudo + t)) + t[18:]


def ip6(nh, body, src=LL_GW, dst=LL_ME, hops=255, before=b'', first=None):
    return eth(0x86DD, struct.pack('>IHBB', 0x60000000, len(before) + len(body), nh if first is None else first, hops) + src + dst + before + body)


def icmp6(kind, body, src=LL_GW, dst=LL_ME, **k):
    m = struct.pack('>BBH', kind, 0, 0) + body
    return ip6(58, m[:2] + struct.pack('>H', total(src + dst + struct.pack('>II', len(m), 58) + m)) + m[4:], src, dst, **k)


def arp(op, src=IP_GW, dst=IP_ME):
    return eth(0x0806, struct.pack('>HHBBH', 1, 0x0800, 6, 4, op) + GW + src + ME + dst)


SYN_OPTIONS = bytes.fromhex('020405b4') + bytes.fromhex('0402') + b'\x01' + bytes.fromhex('030307') + b'\0\0'
echo = struct.pack('>BBHHH', 8, 0, 0, 1, 1) + bytes(range(32))
echo = echo[:2] + struct.pack('>H', total(echo)) + echo[4:]
reply = b'\0' + echo[1:2] + b'\0\0' + echo[4:]
reply = reply[:2] + struct.pack('>H', total(reply)) + reply[4:]
bootp = (bytes([2, 1, 6, 0]) + bytes(12) + IP_ME + IP_GW + bytes(212)).ljust(236, b'\0') + bytes.fromhex('638253633501 0536040a000202 ff'.replace(' ', ''))
target = LL_ME
unreachable = struct.pack('>BBHI', 11, 0, 0, 0) + bytes(28)
unreachable = unreachable[:2] + struct.pack('>H', total(unreachable)) + unreachable[4:]
prefix = bytes([3, 4, 64, 0xC0]) + struct.pack('>III', 86400, 14400, 0) + G_ME[:8] + bytes(8)

FRAMES = [
    arp(1), arp(2), arp(1, dst=IP_GW),
    ip4(1, echo), ip4(1, reply), ip4(1, unreachable),
    udp(53, 53001, bytes(12) + b'answer'), udp(67, 68, bootp), udp(9, 51820, bytes(148)), udp(7, 7, b''),
    udp(5, 7000, b'with options', options=bytes([148, 4, 0, 0])), udp(5, 7000, b'a piece', pieces=0x2000),
    ip4(6, seg(80, 9001, 1000, 0, 2, options=SYN_OPTIONS)), ip4(6, seg(80, 49152, 1000, 1, 0x12, options=SYN_OPTIONS)),
    ip4(6, seg(80, 9001, 1001, 1, 0x18, b'GET / HTTP/1.0\r\n\r\n')), ip4(6, seg(80, 9001, 1001, 1, 0x11)), ip4(6, seg(80, 9001, 1001, 1, 4)),
    ip4(47, bytes(40)), eth(0x88CC, bytes(60)),
    icmp6(128, struct.pack('>HH', 1, 1) + b'echo'), icmp6(129, struct.pack('>HH', 0x4636, 1) + b'echo'),
    icmp6(134, struct.pack('>BBHII', 64, 0, 1800, 0, 0) + bytes([1, 1]) + GW + prefix, dst=ALL),
    icmp6(135, bytes(4) + target + bytes([1, 1]) + GW), icmp6(136, struct.pack('>I', 0x60000000) + LL_GW + bytes([2, 1]) + GW),
    ip6(17, struct.pack('>HHHH', 53, 7001, 12, 0x1234) + b'four'),
    ip6(6, seg(80, 49152, 5, 6, 0x18, b'bytes', src=LL_GW, dst=LL_ME)),
    icmp6(128, struct.pack('>HH', 1, 2) + b'behind', before=bytes([60, 0, 1, 4, 0, 0, 0, 0]) + bytes([58, 0, 1, 4, 0, 0, 0, 0]), first=0),
    ip6(44, bytes([17, 0, 0, 1, 0, 0, 0, 9]) + bytes(16)),
]
SEGMENTS = [
    seg(80, 9001, 1000, 0, 2, options=SYN_OPTIONS), seg(80, 49152, 1000, 1, 0x12, options=SYN_OPTIONS),
    seg(80, 49152, 1001, 1, 0x18, b'HTTP/1.0 200 OK\r\n\r\nhello'), seg(80, 49152, 1001, 1, 0x11), seg(80, 49152, 1001, 1, 4),
]


def write(name, records):
    with open(name, 'wb') as f:
        for r in records:
            f.write(struct.pack('>I', len(r)) + r)


write(sys.argv[1], FRAMES)
write(sys.argv[2], SEGMENTS)
print('%d frames, %d segments' % (len(FRAMES), len(SEGMENTS)))
