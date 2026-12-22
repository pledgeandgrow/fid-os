#!/usr/bin/env python3
# btbad.py — a tracker and a seeder for trying kernel/torrent.fd against,
# and the .torrent files that hold what no torrent should.
#
# Usage:
#   btbad.py mk <directory>
#       writes the .torrent files of the case `torrent` of
#       scripts/qemu-regress.sh (names of 8.3, as a test disk keeps them):
#         GOOD.TOR      the torrent btserver.py makes: 150000 bytes in five
#                       pieces, asked of the tracker on 16969
#         BIGLEN.TOR    the same, with a length of twenty figures in its info
#         BIGSTR.TOR    an announce that is a string whose length is of
#                       twenty figures
#         BIGPORT.TOR   an announce with a port of twenty figures
#         DEEP.TOR      an info of 200,000 dictionaries one inside the other
#         BIGPEERS.TOR  the torrent of GOOD, asked of a tracker that answers
#                       a list of peers whose length is of twenty figures
#         BIGFAIL.TOR   the same, of a tracker that refuses with a reason
#                       whose length is of twenty figures
#       A number is read by the kernel as digits multiplied by ten, and the
#       language checks every multiplication: until December 17, 2026 each
#       of the four numbers of twenty figures stopped the machine, and the
#       nested dictionaries had it call itself 200,000 deep.
#   btbad.py serve <tracker port> <peer port> <refusing tracker port>
#       the tracker and the seeder of btserver.py (the same payload and the
#       same .torrent as mk wrote), and on the third port a tracker that
#       answers /bigpeers and /bigfail as said above, 404 to anything else.
#       It ends by itself when the whole payload was asked for and both of
#       the refusing answers went, or after three minutes
import http.server
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TRACKER_PORT = 16969
PEER_PORT = 16881
BAD_PORT = 16970
TWENTY = b"99999999999999999999"


def bstr(x):
    return str(len(x)).encode() + b":" + x


def load_btserver(out_torrent, tracker_port, peer_port):
    # btserver.py makes its .torrent where its first argument says, and
    # reads its two ports from the next ones; nothing is served until its
    # main() is called
    sys.argv = ["btserver.py", out_torrent, str(tracker_port), str(peer_port)]
    import btserver
    return btserver


def mk(directory):
    os.makedirs(directory, exist_ok=True)
    b = load_btserver(os.path.join(directory, "GOOD.TOR"), TRACKER_PORT, PEER_PORT)
    announce = b"http://10.0.2.2:%d/announce" % TRACKER_PORT
    info = b.info_benc
    if b"6:lengthi150000e" not in info:
        sys.exit("btbad: btserver.py's info is not as expected: " + repr(info[:60]))
    files = {
        "GOOD.TOR": b.torrent_benc,
        "BIGLEN.TOR": b"d8:announce" + bstr(announce) + b"4:info"
                      + info.replace(b"6:lengthi150000e", b"6:lengthi" + TWENTY + b"e", 1) + b"e",
        "BIGSTR.TOR": b"d8:announce" + TWENTY + b":" + announce + b"4:info" + info + b"e",
        "BIGPORT.TOR": b"d8:announce" + bstr(b"http://10.0.2.2:" + TWENTY + b"/announce") + b"4:info" + info + b"e",
        "DEEP.TOR": b"d8:announce" + bstr(announce) + b"4:info" + b"d" * 200000 + b"ee",
        "BIGPEERS.TOR": b"d8:announce" + bstr(b"http://10.0.2.2:%d/bigpeers" % BAD_PORT) + b"4:info" + info + b"e",
        "BIGFAIL.TOR": b"d8:announce" + bstr(b"http://10.0.2.2:%d/bigfail" % BAD_PORT) + b"4:info" + info + b"e",
    }
    for name, content in files.items():
        with open(os.path.join(directory, name), "wb") as f:
            f.write(content)
        print("btbad: %s: %d bytes" % (name, len(content)))
    print("btbad: payload sha256=%s" % b.PAYLOAD_SHA256)


class Refusing(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        Refusing.seen.append(path)
        print("refusing tracker: " + path, flush=True)
        if path.startswith("/bigpeers"):
            body = b"d5:peers" + TWENTY + b":e"
        elif path.startswith("/bigfail"):
            body = b"d14:failure reason" + TWENTY + b":e"
        else:
            body = b"d14:failure reason4:nonee"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(tracker_port, peer_port, bad_port):
    b = load_btserver("/dev/null", tracker_port, peer_port)
    state = {"last": False, "closed": False, "since": time.time()}

    real_log = b.log
    real_peer = b.serve_peer

    def logged(*parts):
        real_log(*parts)
        # The last of the five pieces is 4
        if "piece 4 asked for" in " ".join(str(p) for p in parts):
            state["last"] = True

    def peer(sock):
        real_peer(sock)
        if state["last"]:
            state["closed"] = True

    # peer_loop looks its serving function up by name when a peer comes
    b.log = logged
    b.serve_peer = peer
    threading.Thread(target=b.peer_loop, daemon=True).start()
    good = http.server.HTTPServer(("127.0.0.1", tracker_port), b.TrackerHandler)
    threading.Thread(target=good.serve_forever, daemon=True).start()
    bad = http.server.HTTPServer(("127.0.0.1", bad_port), Refusing)
    threading.Thread(target=bad.serve_forever, daemon=True).start()
    print("btbad: tracker on %d, seeder on %d, the refusing tracker on %d" % (tracker_port, peer_port, bad_port), flush=True)
    while time.time() - state["since"] < 180:
        if state["closed"] and "/bigpeers" in Refusing.seen and "/bigfail" in Refusing.seen:
            break
        time.sleep(0.5)
    time.sleep(1)
    print("btbad: ending after %d s (the whole payload asked: %s; refused: %s)" % (
        int(time.time() - state["since"]), state["closed"], " ".join(Refusing.seen)), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "mk":
        mk(sys.argv[2])
    elif len(sys.argv) == 5 and sys.argv[1] == "serve":
        serve(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        sys.exit(__doc__)
