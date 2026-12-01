#!/usr/bin/env python3
# tls_server.py — an HTTPS server for trying the kernel's TLS client against
# (the `fetch https://` command of kernel/tlsclient.fd). It runs next to QEMU,
# where the guest sees it as 10.0.2.2; scripts/netlab.sh starts four of them,
# one for each chain of scripts/mktlspki.py.
#
# What it answers, over TLS 1.3 alone, with HTTP/1.1 and the connection
# closed after each answer:
#
#   /hello            a short text
#   /page.html        a page of two kilobytes
#   /size/N           N bytes of lines that can be told apart (line 100071 of
#                     the file is "line 100071 of N"), by their length
#   /chunked/N        the same, in chunks of a thousand bytes
#   /redirect/N       302, to /size/N on the same server
#   anything else     404
#
# Every request is written to its standard output, one line each.
#
# Usage: python3 tls_server.py <port> <chain.crt> <server.key> [cipher]
#   cipher: "chacha" to offer ChaCha20-Poly1305 alone, "aes" for AES-GCM alone,
#           anything else for both (the client's choice is then seen)
import hashlib
import os
import socket
import ssl
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# (the fifth argument: a suite the server offers alone)
CIPHERS = {'chacha': 'TLS_CHACHA20_POLY1305_SHA256', 'aes': 'TLS_AES_128_GCM_SHA256'}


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
        elif path == '/hello':
            data = b"Fides OS over TLS 1.3: hello from the test server.\nTwo lines, both in the clear now.\n"
            headers['Content-Type'] = 'text/plain'
        elif path == '/page.html':
            data = ('<html><head><title>Fides OS</title></head><body>\n<h1>It works</h1>\n<p>' + 'The quick brown fox jumps over the lazy dog. ' * 28
                    + '</p>\n</body></html>\n').encode()
            headers['Content-Type'] = 'text/html'
        else:
            self.send_error(404)
            return
        if n is not None:
            data = body(n)
            headers['Content-Type'] = 'application/octet-stream'
        self.send_response(status)
        self.send_header('Content-Type', headers.get('Content-Type', 'application/octet-stream'))
        if kind == 'chunked':
            self.send_header('Transfer-Encoding', 'chunked')
        else:
            self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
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
        self.close_connection = True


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
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    # One suite alone: through OpenSSL's own configuration (a TLS 1.3 suite is
    # not Python's set_ciphers to choose), read by the process once it starts
    # again with the file named
    if len(sys.argv) > 4 and sys.argv[4] in CIPHERS and not os.environ.get('OPENSSL_CONF'):
        conf = os.path.join(tempfile.gettempdir(), 'fides-openssl-' + sys.argv[4] + '.cnf')
        with open(conf, 'w', newline='\n') as f:
            f.write('openssl_conf = openssl_init\n'
                    '[openssl_init]\n'
                    'ssl_conf = ssl_configuration\n'
                    '[ssl_configuration]\n'
                    'system_default = tls_default\n'
                    '[tls_default]\n'
                    'CipherSuites = %s\n' % CIPHERS[sys.argv[4]])
        os.environ['OPENSSL_CONF'] = conf
        os.execv(sys.executable, [sys.executable] + sys.argv)
    ctx.load_cert_chain(chain, key)
    if os.environ.get('TLS_KEYLOG'):
        # What the server derives, for comparing with what the guest says
        # it derives (`fetchv`): the format of NSS's key log
        ctx.keylog_filename = os.environ['TLS_KEYLOG']
    global SERVER_CTX
    SERVER_CTX = ctx
    httpd = Server(('0.0.0.0', port), Handler)
    print('tls_server: port %d, chain %s' % (port, chain), flush=True)
    httpd.serve_forever()


if __name__ == '__main__':
    main()
