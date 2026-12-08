#!/usr/bin/env python3
# btserver.py — BitTorrent HTTP tracker + seeder + .torrent generator
# to test kernel/torrent.fd against.
#
# Usage: btserver.py <out.torrent> [tracker_port] [peer_port]
import hashlib, http.server, socket, struct, sys, threading, time

OUT_TORRENT = sys.argv[1]
TRACKER_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 6969
PEER_PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 6881

# 150000 bytes, the same every time: 5 pieces of 32 KB (the last one shorter),
# each asked for in blocks of 16 KB as real peers want
PAYLOAD = bytes((i * 5 + (i >> 6) * 3 + 11) & 255 for i in range(150000))
PAYLOAD_SHA256 = hashlib.sha256(PAYLOAD).hexdigest()
PIECE_LEN = 32768

def bencode(v) -> bytes:
    if isinstance(v, int):
        return f"i{v}e".encode()
    if isinstance(v, bytes):
        return f"{len(v)}:".encode() + v
    if isinstance(v, str):
        b = v.encode()
        return f"{len(b)}:".encode() + b
    if isinstance(v, dict):
        out = bytearray(b"d")
        for k in sorted(v.keys()):
            out += bencode(k) + bencode(v[k])
        out += b"e"
        return bytes(out)
    raise TypeError(type(v))

pieces = b"".join(
    hashlib.sha1(PAYLOAD[i:i+PIECE_LEN]).digest()
    for i in range(0, len(PAYLOAD), PIECE_LEN)
)
info = {
    b"length": len(PAYLOAD),
    b"name": b"hello.txt",
    b"piece length": PIECE_LEN,
    b"pieces": pieces,
}
info_benc = bencode(info)
INFO_HASH = hashlib.sha1(info_benc).digest()
torrent_benc = bencode({
    b"announce": f"http://10.0.2.2:{TRACKER_PORT}/announce".encode(),
    b"info": info,
})
with open(OUT_TORRENT, "wb") as f:
    f.write(torrent_benc)

def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)

class TrackerHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log("tracker:", fmt % args)
    def do_GET(self):
        # Compact peer: 10.0.2.2 + PEER_PORT
        compact = socket.inet_aton("10.0.2.2") + struct.pack(">H", PEER_PORT)
        body = bencode({b"interval": 60, b"peers": compact})
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        c = sock.recv(n - len(buf))
        if not c:
            raise EOFError("short read")
        buf += c
    return bytes(buf)

def serve_peer(sock):
    sock.settimeout(30)
    try:
        hs = recv_exact(sock, 68)
        if hs[28:48] != INFO_HASH:
            log("peer: info_hash mismatch")
            return
        log("peer: handshake ok")
        sock.sendall(b"\x13BitTorrent protocol" + b"\x00" * 8 + INFO_HASH + b"-PY0001-000000000000")
        # Send unchoke (len=1, id=1)
        sock.sendall(struct.pack(">IB", 1, 1))
        while True:
            hdr = recv_exact(sock, 4)
            ml = struct.unpack(">I", hdr)[0]
            if ml == 0:
                continue
            body = recv_exact(sock, ml)
            mid = body[0]
            if mid == 2:  # interested
                log("peer: client interested")
            elif mid == 6:  # request
                idx, begin, length = struct.unpack(">III", body[1:13])
                off = idx * PIECE_LEN + begin
                chunk = PAYLOAD[off:off+length]
                if begin == 0:
                    log(f"peer: piece {idx} asked for")
                msg = struct.pack(">IBII", 9 + len(chunk), 7, idx, begin) + chunk
                sock.sendall(msg)
    except Exception as e:
        log("peer ended:", type(e).__name__, e)
    finally:
        try: sock.close()
        except OSError: pass

def peer_loop():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", PEER_PORT))
    s.listen(8)
    log("seeder listening on", PEER_PORT)
    while True:
        c, _ = s.accept()
        threading.Thread(target=serve_peer, args=(c,), daemon=True).start()

def main():
    log(f"wrote {OUT_TORRENT} ({len(torrent_benc)}B), payload={len(PAYLOAD)}B, info_hash={INFO_HASH.hex()}")
    log(f"payload sha256={PAYLOAD_SHA256}")
    threading.Thread(target=peer_loop, daemon=True).start()
    srv = http.server.HTTPServer(("127.0.0.1", TRACKER_PORT), TrackerHandler)
    log("tracker listening on", TRACKER_PORT)
    srv.serve_forever()

if __name__ == "__main__":
    main()
