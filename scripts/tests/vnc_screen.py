#!/usr/bin/env python3
# vnc_screen.py PORT WIDTH HEIGHT: what a person does who drags the window of
# a virtual machine's screen to another size, done over QEMU's VNC server on this
# machine's own address. The card tells the guest the screen has this size now (0 by 0:
# the screen is gone). It stays connected a moment, for QEMU to pass it on.
import socket
import struct
import sys
import time


def have(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise SystemExit("vnc_screen: the server closed the connection")
        b += c
    return b


port, w, h = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
s = socket.create_connection(("127.0.0.1", port), 10)
have(s, 12)
s.sendall(b"RFB 003.008\n")
kinds = have(s, have(s, 1)[0])
if 1 not in kinds:
    raise SystemExit("vnc_screen: the server wants a password")
s.sendall(b"\x01")
if struct.unpack(">I", have(s, 4))[0] != 0:
    raise SystemExit("vnc_screen: not let in")
s.sendall(b"\x01")
old = struct.unpack(">HH", have(s, 4))
# Raw pictures, and screens of any size (-308)
s.sendall(struct.pack(">BxHii", 2, 2, 0, -308))
s.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, 16, 16))
time.sleep(0.5)
s.sendall(struct.pack(">BxHHBxIHHHHI", 251, w, h, 1, 0, 0, 0, w, h, 0))
time.sleep(2)
s.close()
print("vnc_screen: %d by %d asked for (it was %d by %d)" % (w, h, old[0], old[1]))
