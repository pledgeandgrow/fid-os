#!/usr/bin/env python3
# dropbad.py — a machine that sends to the kernel's drop receiver
# (kernel/drop.fd, `drop receive`) what no drop sends, through QEMU's
# forward of the receiver's port (8471).
#
# Usage: dropbad.py <port> <mode> [how many waits so far] [seconds after the line]
#   bighead    a head whose size begins with a byte of 128: more than any
#              whole number of 64 bits keeps. Until December 17, 2026 the
#              machine stopped on it (the language checks every
#              multiplication, and the size was read by multiplying), before
#              a word of the head was verified — and nothing of a head is
#              verified: the key comes with it
#   goodhead   a head as a drop sends one: a file of 1000 bytes named
#              A.TXT, and a public key of 32 bytes. Then nothing more: the
#              receiver shows its words and waits for a key
#
# What came back is printed; the connection is closed. The receiver must be
# waiting: with QEMU_LOG naming the guest's live log (as scripts/qemu-typer.sh
# gives a program run by `@run`), the head is not sent before the log says
# "drop: waiting for a machine" as many times as said (once by default), and
# a second after it.
import os
import socket
import sys
import time

MAGIC = b"FIDROP1\n"
WAITING = b"drop: waiting for a machine"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    port = int(sys.argv[1])
    mode = sys.argv[2]
    times = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    delay = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
    if mode == "bighead":
        name = b"A.TXT"
        # 0x8000000000000000: with a multiplication by 256 for each byte,
        # the eighth went past what a whole number of 64 bits keeps
        head = MAGIC + len(name).to_bytes(2, "big") + name + (1 << 63).to_bytes(8, "big") + bytes(range(32))
    elif mode == "goodhead":
        name = b"A.TXT"
        head = MAGIC + len(name).to_bytes(2, "big") + name + (1000).to_bytes(8, "big") + bytes(range(32))
    else:
        sys.exit("dropbad: no mode " + mode)

    log = os.environ.get("QEMU_LOG")
    waited = 0
    if log:
        deadline = time.time() + 25
        while True:
            try:
                with open(log, "rb") as f:
                    n = f.read().count(WAITING)
            except OSError:
                n = 0
            if n >= times:
                break
            if time.time() > deadline:
                print("dropbad: the log did not say %d times that a receiver waits (%d): the head is sent all the same" % (times, n))
                break
            time.sleep(0.25)
            waited += 0.25
    time.sleep(delay)
    s = socket.socket()
    s.settimeout(10)
    try:
        s.connect(("127.0.0.1", port))
    except OSError as e:
        print("dropbad: nobody listened on %d (%s)" % (port, e))
        return 1
    print("dropbad: connected after the receiver's %d. wait%s and %.1f s; the head sent (%s, %d bytes)" % (
        times, " (%.1f s waited for its line)" % waited if waited else "", delay, mode, len(head)))
    s.sendall(head)
    got = b""
    try:
        while len(got) < 40:
            c = s.recv(40 - len(got))
            if not c:
                break
            got += c
    except socket.timeout:
        pass
    except OSError as e:
        print("dropbad: the connection was reset while waiting for an answer (%s)" % e)
    if got:
        print("dropbad: answered %d bytes%s" % (len(got), ": its magic is a drop's" if got[:8] == MAGIC else ""))
    else:
        print("dropbad: nothing came back")
    s.close()
    time.sleep(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
