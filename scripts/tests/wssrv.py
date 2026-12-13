#!/usr/bin/env python3
"""wssrv.py <port> <log file> -- a WebSocket echo server (RFC 6455): every
connection is logged with the path and the Origin header the page sent; a
text frame is answered with the same text, a ping with a pong, a close with
a close. Runs on the host side of the emulator's user network.
"""
import base64
import hashlib
import struct
import sys
import threading
import time
from socketserver import BaseRequestHandler, ThreadingTCPServer

PORT = int(sys.argv[1])
LOG = sys.argv[2]
LOCK = threading.Lock()
T0 = time.time()


def log(line):
    with LOCK:
        with open(LOG, 'a') as f:
            f.write('%7.2f %s\n' % (time.time() - T0, line[:400]))
            f.flush()


def frame(opcode, data):
    head = bytes([0x80 | opcode])
    n = len(data)
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += bytes([126]) + struct.pack('!H', n)
    else:
        head += bytes([127]) + struct.pack('!Q', n)
    return head + data


class Echo(BaseRequestHandler):
    def handle(self):
        self.request.settimeout(120)
        data = b''
        while b'\r\n\r\n' not in data and len(data) < 16384:
            part = self.request.recv(4096)
            if not part:
                return
            data += part
        head = data.split(b'\r\n\r\n', 1)[0].decode('latin-1')
        first = head.split('\r\n')[0]
        fields = {}
        for line in head.split('\r\n')[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                fields[k.strip().lower()] = v.strip()
        log('connect %s | Origin: %s | Host: %s' % (first, fields.get('origin', '(none)'), fields.get('host', '')))
        key = fields.get('sec-websocket-key')
        if not key:
            self.request.sendall(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n')
            return
        accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        self.request.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                             b'Sec-WebSocket-Accept: ' + accept + b'\r\n\r\n')
        buf = b''
        while True:
            try:
                while len(buf) < 2:
                    part = self.request.recv(65536)
                    if not part:
                        log('closed by the client')
                        return
                    buf += part
                b0, b1 = buf[0], buf[1]
                n = b1 & 0x7F
                at = 2
                if n == 126:
                    while len(buf) < 4:
                        buf += self.request.recv(65536)
                    n = struct.unpack('!H', buf[2:4])[0]
                    at = 4
                elif n == 127:
                    while len(buf) < 10:
                        buf += self.request.recv(65536)
                    n = struct.unpack('!Q', buf[2:10])[0]
                    at = 10
                masked = b1 & 0x80
                if masked:
                    while len(buf) < at + 4:
                        buf += self.request.recv(65536)
                    mask = buf[at:at + 4]
                    at += 4
                while len(buf) < at + n:
                    buf += self.request.recv(65536)
                payload = bytearray(buf[at:at + n])
                buf = buf[at + n:]
                if masked:
                    for i in range(len(payload)):
                        payload[i] ^= mask[i % 4]
                opcode = b0 & 0x0F
                if opcode == 8:
                    log('close frame')
                    self.request.sendall(frame(8, bytes(payload[:2])))
                    return
                if opcode == 9:
                    log('ping')
                    self.request.sendall(frame(10, bytes(payload)))
                elif opcode in (1, 2):
                    log('%s %r' % ('text' if opcode == 1 else 'binary', bytes(payload)[:120]))
                    self.request.sendall(frame(opcode, bytes(payload)))
            except OSError as e:
                log('ended: %r' % (e,))
                return


class Server(ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    with open(LOG, 'a') as f:
        f.write('%7.2f listening on %d\n' % (0.0, PORT))
    with Server(('127.0.0.1', PORT), Echo) as srv:
        srv.serve_forever()
