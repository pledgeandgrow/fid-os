#!/usr/bin/env python3
# vncpoint.py — absolute pointer events for QEMU's tablets, through its VNC
# server, for the cases `hid` and `virtio` of scripts/qemu-regress.sh.
#
# QEMU's monitor moves a pointer only by distances (mouse_move), which go to
# a relative device (the PS/2 mouse, a USB mouse, virtio-mouse); a tablet
# (usb-tablet, virtio-tablet) takes places only. A VNC client gives places:
# this one says the RFB protocol's least (version 3.8, no security, a shared
# session) and sends PointerEvent messages.
#
# Usage: vncpoint.py <port> <x>,<y>,<buttons> [<x>,<y>,<buttons> ...]
#   Each event 0.3 s after the one before; x and y in the screen's pixels
#   (the server says its size, printed), buttons a mask (1 left, 2 middle,
#   4 right).
import socket
import struct
import sys
import time


def recv_exact(s, n):
    data = b''
    while len(data) < n:
        part = s.recv(n - len(data))
        if not part:
            raise EOFError('the VNC server closed the connection')
        data += part
    return data


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    port = int(sys.argv[1])
    s = None
    for _ in range(20):
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=5)
            break
        except OSError:
            time.sleep(0.25)
    if s is None:
        print('vncpoint: no VNC server on port %d' % port)
        return 1
    version = recv_exact(s, 12)
    s.sendall(b'RFB 003.008\n')
    n = recv_exact(s, 1)[0]
    if n == 0:
        print('vncpoint: the server refused:', recv_exact(s, struct.unpack('>I', recv_exact(s, 4))[0]))
        return 1
    types = recv_exact(s, n)
    if 1 not in types:
        print('vncpoint: the server wants a password (types %s)' % list(types))
        return 1
    s.sendall(b'\x01')
    if struct.unpack('>I', recv_exact(s, 4))[0] != 0:
        print('vncpoint: security refused')
        return 1
    s.sendall(b'\x01')                       # ClientInit: shared
    w, h = struct.unpack('>HH', recv_exact(s, 4))
    recv_exact(s, 16)                        # the pixel format
    name = recv_exact(s, struct.unpack('>I', recv_exact(s, 4))[0])
    print('vncpoint: %s, screen %dx%d (%s)' % (version.decode().strip(), w, h, name.decode(errors='replace')))
    # SetEncodings: raw, and QEMU's "pointer type change" (-257). Without the
    # second QEMU takes the client for a relative one and sends distances
    # (to the PS/2 mouse), whatever the guest's pointer is
    s.sendall(struct.pack('>BBHii', 2, 0, 2, 0, -257))
    time.sleep(0.3)
    for ev in sys.argv[2:]:
        x, y, b = (int(v) for v in ev.split(','))
        s.sendall(struct.pack('>BBHH', 5, b, x, y))
        print('vncpoint: pointer at %d,%d buttons %d' % (x, y, b))
        time.sleep(0.3)
    time.sleep(0.3)
    s.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
