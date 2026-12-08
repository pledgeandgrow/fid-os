#!/usr/bin/env python3
# matrixserver.py — mini Matrix Client-Server v3 homeserver over TLS 1.3
# to test kernel/matrixclient.fd against.
import http.server, json, os, ssl, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
CHAIN = os.path.join(HERE, "tlspki", "a.chain.crt")
KEY = os.path.join(HERE, "tlspki", "a.key")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8448

ROOMS = {"!test:fides": [{"sender": "@alice:fides", "body": "welcome to Fides Matrix"}]}
EVENT_N = 1

def log(*parts):
    print(time.strftime("%H:%M:%S"), "matrix:", *parts, flush=True)

class MatrixHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log(fmt % args)

    def send_json(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode()) if n > 0 else {}
        if self.path == "/_matrix/client/v3/login":
            user = body.get("user", "user")
            log("login", user)
            self.send_json(200, {"user_id": f"@{user}:fides", "access_token": "fides_tok_123456"})
        else:
            self.send_json(404, {"errcode": "M_NOT_FOUND"})

    def do_PUT(self):
        global EVENT_N
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode()) if n > 0 else {}
        if "/send/m.room.message/" in self.path:
            room = self.path.split("/rooms/")[1].split("/send/")[0]
            EVENT_N += 1
            eid = f"$ev{EVENT_N}"
            ROOMS.setdefault(room, []).append({"event_id": eid, "body": body.get("body", "")})
            log("send", room, body.get("body", ""))
            self.send_json(200, {"event_id": eid})
        else:
            self.send_json(404, {"errcode": "M_NOT_FOUND"})

    def do_GET(self):
        if "/messages" in self.path:
            room = self.path.split("/rooms/")[1].split("/messages")[0]
            self.send_json(200, {"chunk": ROOMS.get(room, [])})
        else:
            self.send_json(404, {"errcode": "M_NOT_FOUND"})

def main():
    srv = http.server.HTTPServer(("127.0.0.1", PORT), MatrixHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(CHAIN, KEY)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    log("listening on", PORT)
    srv.serve_forever()

if __name__ == "__main__":
    main()
