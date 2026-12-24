#!/usr/bin/env python3
# tls_server.py — an HTTPS server for trying the kernel's TLS client against
# (the `fetch https://` command of kernel/tlsclient.fd). It runs next to QEMU,
# where the guest sees it as 10.0.2.2; scripts/netlab.sh starts one for each
# chain of scripts/mktlspki.py and scripts/mkecpki.py, in the modes below.
#
# What it answers, with HTTP/1.1 and the connection closed after each answer
# (KEEPALIVE=1 in the environment: the connection is kept after an answer
# instead, HTTP/1.1's own way — for the client's keeping of a connection
# between the files of a place, kernel/webget.fd, the case `kept`):
#
#   /hello            a short text, saying the version the connection took
#   /page.html        a page of two kilobytes
#   /size/N           N bytes of lines that can be told apart (line 100071 of
#                     the file is "line 100071 of N"), by their length
#   /chunked/N        the same, in chunks of a thousand bytes
#   /redirect/N       302, to /size/N on the same server
#   /cache/NAME       a short text that the server says is fresh for five
#                     minutes (Cache-Control: max-age=300)
#   /nostore/NAME     the same, which it says may not be kept (no-store)
#   /biglen           Content-Length of twenty figures, ten bytes sent, the
#                     stream closed: a number too long to be read (until
#                     December 17, 2026 the machine stopped on it)
#   /bigchunk         a chunk line of twenty-four figures: the same
#   anything else     404
#
# Every request is written to its standard output, one line each, and every
# connection too ("TLS <cipher> from <address>").
#
# Usage: python3 tls_server.py <port> <chain.crt> <server.key> [mode]
#   mode (TLS 1.3 alone unless said):
#     "chacha"         ChaCha20-Poly1305 alone;  "aes": AES-128-GCM alone;
#     (nothing else)   both (the client's choice is then seen)
#     "p256"           both, and secp256r1 alone for the key exchange: a
#                      client whose hello carries an X25519 key alone is
#                      asked again (a HelloRetryRequest), as a server with
#                      that curve alone asks one
#     "tls12"          TLS 1.2 alone, any of its ECDHE AEAD suites
#     "tls12chacha"    TLS 1.2 alone, its ChaCha20-Poly1305 suites alone
#     "tls12aes"       TLS 1.2 alone, its AES-128-GCM suites alone
#     "wide"           TLS 1.2 to TLS 1.3, as most servers are (the server
#                      scripts/tests/tls_mitm.py stands before)
import hashlib
import os
import socket
import ssl
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# What a mode puts into OpenSSL's configuration (read by the process when it
# starts: a TLS 1.3 suite or the groups are not Python's to choose)
SETTINGS = {
    'chacha': 'CipherSuites = TLS_CHACHA20_POLY1305_SHA256\n',
    'aes': 'CipherSuites = TLS_AES_128_GCM_SHA256\n',
    'p256': 'Groups = P-256\n',
    'tls12chacha': 'CipherString = ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-RSA-CHACHA20-POLY1305\n',
    'tls12aes': 'CipherString = ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256\n',
}

# The connection is kept after an answer (HTTP/1.1's own way) when the
# environment says KEEPALIVE=1; else each answer says the connection is closed
KEEPALIVE = os.environ.get('KEEPALIVE') == '1'


def body(n):
    # Lines that say where they are; always the same for the same N
    out = []
    made = 0
    k = 0
    while made < n:
        k += 1
        line = 'line %d of %d\n' % (k, n)
        if made + len(line) > n:
            line = ('x' * (n - made - 1)) + '\n' if n - made > 1 else 'x'
        out.append(line)
        made += len(line)
    return ''.join(out).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = self.path
        n = None
        status, kind, headers = 200, 'size', {}
        if path.startswith('/size/') or path.startswith('/chunked/'):
            kind = path.split('/')[1]
            try:
                n = int(path.split('/')[2])
            except (IndexError, ValueError):
                n = None
            if n is None or n < 0 or n > 4000000:
                self.send_error(404)
                return
        elif path.startswith('/redirect/'):
            try:
                n = int(path.split('/')[2])
            except (IndexError, ValueError):
                n = None
            if n is None or n < 0 or n > 4000000:
                self.send_error(404)
                return
            self.send_response(302)
            self.send_header('Location', '/size/%d' % n)
            self.send_header('Content-Length', '0')
            self.end_headers()
            self.wfile.flush()
            print('GET %s -> 302 /size/%d' % (path, n), flush=True)
            return
        elif path == '/biglen':
            # A length of twenty figures: more than the kernel's arithmetic
            # keeps. Ten bytes, and the stream ends: cut off. (Written on
            # December 17, 2026: until that day the machine stopped on it)
            data = b'BIGLEN-end'
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Content-Length', '99999999999999999999')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(data)
            self.wfile.flush()
            self.close_connection = True
            return
        elif path == '/bigchunk':
            # A chunk line of twenty-four figures: the same
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Transfer-Encoding', 'chunked')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(b'ffffffffffffffffffffffff\r\nBIGCHUNK-end\r\n')
            self.wfile.flush()
            self.close_connection = True
            return
        elif path == '/hello':
            # The version this connection took, as "TLS 1.3" or "TLS 1.2"
            ver = (self.connection.version() or 'TLS ?').replace('TLSv', 'TLS ')
            data = ('Fides OS over %s: hello from the test server.\n'
                    'Two lines, both in the clear now.\n' % ver).encode()
            headers['Content-Type'] = 'text/plain'
        elif path == '/page.html':
            data = ('<html><head><title>Fides OS</title></head><body>\n<h1>It works</h1>\n<p>' + 'The quick brown fox jumps over the lazy dog. ' * 28
                    + '</p>\n</body></html>\n').encode()
            headers['Content-Type'] = 'text/html'
        elif path.startswith('/cache/') or path.startswith('/nostore/'):
            # A part the server says is fresh for five minutes, or says may
            # not be kept (the cache of a page's parts, kernel/webget.fd);
            # its name is said in it
            name = path.split('/', 2)[2] or 'x'
            data = ('part %s of the test server\n' % name).encode()
            headers['Content-Type'] = 'text/plain'
            headers['Cache-Control'] = 'max-age=300' if path.startswith('/cache/') else 'no-store'
        else:
            self.send_error(404)
            return
        if n is not None:
            data = body(n)
            headers['Content-Type'] = 'application/octet-stream'
        self.send_response(status)
        self.send_header('Content-Type', headers.get('Content-Type', 'application/octet-stream'))
        if 'Cache-Control' in headers:
            self.send_header('Cache-Control', headers['Cache-Control'])
        if kind == 'chunked':
            self.send_header('Transfer-Encoding', 'chunked')
        else:
            self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'keep-alive' if KEEPALIVE else 'close')
        self.end_headers()
        if kind == 'chunked':
            at = 0
            while at < len(data):
                piece = data[at:at + 1000]
                self.wfile.write(('%x\r\n' % len(piece)).encode() + piece + b'\r\n')
                at += len(piece)
            self.wfile.write(b'0\r\n\r\n')
        else:
            self.wfile.write(data)
        self.wfile.flush()
        print('GET %s -> %d %s %d bytes %s' % (path, status, kind, len(data), hashlib.sha256(data).hexdigest()[:16]),
              flush=True)
        # (kept for the next request when the environment says so)
        self.close_connection = not KEEPALIVE


class Server(ThreadingHTTPServer):
    daemon_threads = True

    # The listening socket is a plain one: what comes first is looked at
    # here, then the socket is wrapped and the handshake done, in the
    # request's own thread: a handshake that fails is said and gone, and
    # the server goes on
    def process_request_thread(self, request, client_address):
        request.settimeout(5)
        first = b''
        try:
            first = request.recv(65536, socket.MSG_PEEK)
        except Exception:
            pass
        if not first:
            # A socket opened and closed again (netlab.sh looks whether the
            # port listens that way)
            self.shutdown_request(request)
            return
        request.settimeout(60)
        try:
            tls = SERVER_CTX.wrap_socket(request, server_side=True)
        except Exception as e:
            print('TLS failed from %s: %s' % (client_address[0], e), flush=True)
            print('   first %d bytes: %s' % (len(first), first[:200].hex()), flush=True)
            self.shutdown_request(request)
            return
        print('TLS %s from %s' % (tls.cipher()[0], client_address[0]), flush=True)
        try:
            self.finish_request(tls, client_address)
        except Exception as e:
            print('request failed: %s' % e, flush=True)
        try:
            self.shutdown_request(request)
        except Exception:
            pass


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    port, chain, key = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    mode = sys.argv[4] if len(sys.argv) > 4 else ''
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    # A setting of OpenSSL's configuration (a TLS 1.3 suite, or the groups):
    # read by the process once it starts, so the file is written and the
    # process started again with it named
    if mode in SETTINGS and not os.environ.get('OPENSSL_CONF'):
        conf = os.path.join(tempfile.gettempdir(), 'fides-openssl-' + mode + '.cnf')
        with open(conf, 'w', newline='\n') as f:
            f.write('openssl_conf = openssl_init\n'
                    '[openssl_init]\n'
                    'ssl_conf = ssl_configuration\n'
                    '[ssl_configuration]\n'
                    'system_default = tls_default\n'
                    '[tls_default]\n' + SETTINGS[mode])
        os.environ['OPENSSL_CONF'] = conf
        os.execv(sys.executable, [sys.executable] + sys.argv)
    if mode in ('tls12', 'tls12chacha', 'tls12aes'):
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    elif mode == 'wide':
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(chain, key)
    if os.environ.get('TLS_KEYLOG'):
        # What the server derives, for comparing with what the guest says
        # it derives (`fetchv`): the format of NSS's key log
        ctx.keylog_filename = os.environ['TLS_KEYLOG']
    global SERVER_CTX
    SERVER_CTX = ctx
    # The address it listens on: every one, unless BIND names one (netlab.sh
    # keeps the server of port 443 to 127.0.0.1, which the emulator's guest
    # reaches as 10.0.2.2 and nothing else does: the case `brpriv`)
    httpd = Server((os.environ.get('BIND', '0.0.0.0'), port), Handler)
    print('tls_server: port %d, chain %s' % (port, chain), flush=True)
    httpd.serve_forever()


if __name__ == '__main__':
    main()
