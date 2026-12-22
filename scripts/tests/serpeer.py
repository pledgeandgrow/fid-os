#!/usr/bin/env python3
# serpeer.py — the other end of a serial line QEMU makes a TCP socket of
# (-chardev socket,id=X,host=127.0.0.1,port=N,server=on,wait=off), for the
# case `userial` of scripts/qemu-regress.sh: it connects, sends its text,
# and prints what came from the guest within the seconds given.
#
# Usage: serpeer.py <port> <text to send> <seconds> [<delay>|answer]
#   (the text sent <delay> seconds after the connection, 0.3 by default; or,
#   with `answer`, half a second after the first bytes of the guest: an
#   adapter told to reset drops what came before it, and when the guest takes
#   the adapter no count of seconds can say. With 8 seconds the case failed
#   in one whole run of December 21, 2026, and passed in the other)
#   Run in the background (`@run sh -c "python3 serpeer.py ... &"`): the
#   guest is typed at while it listens; what it heard is printed when the
#   time is up.
import socket
import sys
import time


def main():
    port, text, secs = int(sys.argv[1]), sys.argv[2], float(sys.argv[3])
    how = sys.argv[4] if len(sys.argv) > 4 else '0.3'
    delay = secs if how == 'answer' else float(how)
    s = None
    for _ in range(40):
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=2)
            break
        except OSError:
            time.sleep(0.25)
    if s is None:
        print('serpeer: nothing listens on port %d' % port)
        return 1
    got = b''
    end = time.time() + secs
    s.settimeout(0.25)
    at = time.time() + delay
    while time.time() < at:
        try:
            part = s.recv(4096)
            if part:
                if how == 'answer' and not got:
                    at = time.time() + 0.5
                got += part
        except socket.timeout:
            pass
    s.sendall(text.encode() + b'\r\n')
    print('serpeer: sent %r' % (text + '\r\n'))
    while time.time() < end:
        try:
            part = s.recv(4096)
            if not part:
                break
            got += part
        except socket.timeout:
            pass
    print('serpeer: received %r' % got.decode(errors='replace'))
    s.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
