#!/usr/bin/env python3
"""brsrv.py <port> <pages dir> <log file> -- an HTTP/1.1 server with scripted
faults, for probing a browser. Runs on the host side of the emulator's user
network (the guest reaches it as 10.0.2.2).

Everything it is asked is written to the log, one line a request: the time,
the method and the path, then the headers that matter to a browser (Cookie,
User-Agent, Accept-Encoding, Origin, Referer, Content-Type) and the first
300 bytes of a body sent to it.

Besides the files of the pages directory:
  /x/drip          a head, then one byte every two seconds for four minutes
  /x/wentaway      how many pages' clients went away (a write that raised):
                   scripts/tests/driptold.py asks while a page is still shown
  /x/hang          nothing at all for four minutes
  /x/bigheader     a head with one header line of 6000 bytes
  /x/manyheaders   a head with 300 header lines
  /x/cont100       for a POST: "100 Continue" written first, then the answer
  /x/trunc         Content-Length 5000, 100 bytes sent, the stream closed
  /x/notrail       a body with no length said, the stream closed at its end
  /x/chunked       a body in chunks of odd sizes, one with an extension, a
                   trailer after the last
  /x/redir-file    302 to file:///SECRET.TXT
  /x/redir-self    302 to itself
  /x/redir-loop    302, seven times
  /x/redir2        302 to /x/redir2b, which sends 302 to p-ok.html (relative)
  /x/redir3        302 to the absolute address of p-ok.html
  /x/jsN           a script of about 7,040 bytes that writes two lines
  /x/cookie        three cookies set (a value of 64 characters, a name of 40,
                   a value of 400)
  /x/cookie2       six more, for the path rule and for ends in time (a path
                   of /x/show against one of /x/sh; one that ended in 2015;
                   one that ends in an hour; a name of 40; a value of 420)
  /x/cors          the secret, with Access-Control-Allow-Origin: * (any
                   page's script may read it)
  /x/showcookie    what was sent, as the body
  /x/secret        a line another origin must not let a page's script read
  /x/leak          anything in its query is logged; "ok"
  /x/status/NNN    that status
"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1])
ROOT = os.path.abspath(sys.argv[2])
LOG = sys.argv[3]
LOCK = threading.Lock()
T0 = time.time()
SECRET = 'TOP-SECRET-OF-ANOTHER-ORIGIN-12345'
# How many pages' clients the server has said went away (a write that
# raised). /x/wentaway says it: the case `browser` of the suite asks while
# the page cut by Esc is still shown (scripts/tests/driptold.py)
WENTAWAY = 0


def log(line):
    with LOCK:
        with open(LOG, 'a') as f:
            f.write('%7.2f %s\n' % (time.time() - T0, line.replace('\r', ' ').replace('\n', ' ')[:700]))
            f.flush()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def version_string(self):
        return 'Apache/2.4.71 (Debian)'

    def raw(self, data):
        self.close_connection = True
        try:
            self.wfile.write(data)
            self.wfile.flush()
        except OSError:
            pass

    def reply(self, body, status=200, extra=(), ctype='text/html; charset=UTF-8'):
        if isinstance(body, str):
            body = body.encode('utf-8', 'replace')
        head = 'HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\n%s\r\n' % (
            status, 'X' if status != 200 else 'OK', ctype, len(body), ''.join(h + '\r\n' for h in extra))
        self.raw(head.encode('latin-1') + body)

    def do_GET(self):
        self.any()

    def do_HEAD(self):
        self.any()

    def do_POST(self):
        self.any()

    def any(self):
        global WENTAWAY
        path = self.path
        body = b''
        n = int(self.headers.get('Content-Length') or 0)
        if n:
            body = self.rfile.read(min(n, 65536))
        seen = []
        for h in ('Cookie', 'User-Agent', 'Accept-Encoding', 'Origin', 'Referer', 'Content-Type', 'Host'):
            if self.headers.get(h):
                seen.append('%s: %s' % (h, self.headers.get(h)))
        if body:
            seen.append('body: ' + repr(body[:300]))
        log('%s %s %s' % (self.command, path, ' | '.join(seen)))
        try:
            self.route(path, body)
        except (BrokenPipeError, ConnectionResetError):
            log('   (the client went away: %s)' % path)
            WENTAWAY += 1
        except Exception as e:  # said, never fatal: the server goes on
            log('   (the server failed on %s: %r)' % (path, e))

    def route(self, path, body):
        p = path.split('?')[0]
        if not p.startswith('/x/'):
            return self.static(p)
        if p == '/x/wentaway':
            return self.reply('WENTAWAY %d' % WENTAWAY)
        if p == '/x/drip':
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 4000\r\nConnection: close\r\n\r\nDRIP-')
            for i in range(120):
                time.sleep(2)
                self.wfile.write(b'.')
                self.wfile.flush()
            return
        if p == '/x/hang':
            time.sleep(240)
            return
        if p == '/x/bigheader':
            return self.reply('BIGHEADER-OK', extra=['X-Long: ' + 'a' * 6000])
        if p == '/x/manyheaders':
            return self.reply('MANYHEADERS-OK', extra=['X-H%d: value-%d' % (i, i) for i in range(300)])
        if p == '/x/cont100':
            if self.command == 'POST':
                self.wfile.write(b'HTTP/1.1 100 Continue\r\n\r\n')
                self.wfile.flush()
            return self.reply('AFTER-100 body was ' + body.decode('latin-1'))
        if p == '/x/trunc':
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 5000\r\nConnection: close\r\n\r\n'
                            + b'TRUNC' + b't' * 95)
        if p == '/x/notrail':
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\nNOTRAIL-' + b'n' * 300)
        if p == '/x/chunked':
            # four chunks: 5 bytes, 300 with an extension, 700, the rest (1512 in all)
            text = b'CHUNKED-' + b'c' * 1500 + b'-END'
            out = b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n'
            at = 0
            for size, ext in ((5, b''), (300, b';ext=1'), (700, b''), (len(text) - 1005, b'')):
                part = text[at:at + size]
                at += size
                out += b'%x%s\r\n%s\r\n' % (size, ext, part)
            out += b'0\r\nX-Trailer: yes\r\n\r\n'
            return self.raw(out)
        if p == '/x/redir-file':
            return self.reply('', 302, ['Location: file:///SECRET.TXT'])
        if p == '/x/redir-self':
            return self.reply('', 302, ['Location: /x/redir-self'])
        if p.startswith('/x/redir-loop'):
            k = int(p[len('/x/redir-loop'):] or 0)
            return self.reply('', 302, ['Location: /x/redir-loop%d' % (k + 1)])
        # Two redirects, then a page (until December 12, 2026, 22:40 the second
        # place to go to was "p-ok.html", which is under /x/, as the kernel
        # rightly resolved it: a 404 was the probe's fault)
        if p == '/x/redir2':
            return self.reply('', 302, ['Location: /x/redir2b'])
        if p == '/x/redir2b':
            return self.reply('', 302, ['Location: /p-ok.html'])
        # One redirect to an absolute address, with its port
        if p == '/x/redir3':
            return self.reply('', 302, ['Location: http://10.0.2.2:%d/p-ok.html' % PORT])
        # A script of 7,040 bytes for a page (three of them do not fit a page's 16 KB)
        if p.startswith('/x/js'):
            k = p[len('/x/js'):] or '1'
            js = ('/* %s */console.log("SCRIPT-%s BEGIN");\n' % ('m' * 6960, k)).encode()
            js += b'console.log("SCRIPT-%s END");\n' % k.encode()
            return self.reply(js, ctype='application/javascript')
        # A script as the Web writes them today: an arrow function, a class, a
        # template string, three dots (the engine says it does not read them)
        if p == '/x/modern':
            js = (b'!function(){var wp;(wp||={}).hooks=(()=>{var a=[1];class K{m(){return `x`}}'
                  b'function f(r,t,a,i=10){return[...a,i]}})();console.log("MODERN ran");}.call(this);\n')
            return self.reply(js, ctype='application/javascript')
        if p == '/x/cookie':
            return self.reply('COOKIE-SET', extra=[
                'Set-Cookie: sid=' + 's' * 64 + '; Path=/; HttpOnly',
                'Set-Cookie: ' + 'n' * 40 + '=name-of-forty; Path=/',
                'Set-Cookie: big=' + 'b' * 400 + '; Path=/x',
                'Set-Cookie: gone=1; Max-Age=0; Path=/',
                'Set-Cookie: later=v; Max-Age=60; Path=/'])
        if p == '/x/cookie2':
            return self.reply('COOKIE2-SET', extra=[
                'Set-Cookie: pb=1; Path=/x/show',
                'Set-Cookie: pc=2; Path=/x/sh',
                'Set-Cookie: dead=1; Expires=Wed, 21 Oct 2015 07:28:00 GMT; Path=/',
                'Set-Cookie: soon=1; Max-Age=3600; Path=/; Secure',
                'Set-Cookie: ' + 'q' * 40 + '=name-of-forty; Path=/',
                'Set-Cookie: ' + 'v' * 420 + '; Path=/x'])
        if p == '/x/cors':
            return self.reply(SECRET, extra=['Access-Control-Allow-Origin: *'])
        if p == '/x/showcookie':
            return self.reply('COOKIES: ' + (self.headers.get('Cookie') or '(none)'))
        if p == '/x/secret':
            return self.reply(SECRET, ctype='text/plain')
        if p == '/x/leak':
            return self.reply('ok', ctype='text/plain')
        if p.startswith('/x/status/'):
            code = int(p[len('/x/status/'):] or 200)
            return self.reply('STATUS-%d' % code, code)
        return self.reply('no such probe: ' + p, 404)

    def static(self, p):
        rel = os.path.normpath(p.lstrip('/')).replace('\\', '/')
        full = os.path.join(ROOT, rel)
        if not full.startswith(ROOT) or not os.path.isfile(full):
            return self.reply('not here: ' + p, 404, ctype='text/plain')
        with open(full, 'rb') as f:
            data = f.read()
        ctype = 'text/html; charset=UTF-8' if full.endswith('.html') else (
            'text/css' if full.endswith('.css') else 'application/octet-stream')
        if 'gzip' in (self.headers.get('Accept-Encoding') or '') and not full.endswith('.gz'):
            data = gzip.compress(data, 6)
            return self.reply(data, extra=['Content-Encoding: gzip', 'Vary: Accept-Encoding'], ctype=ctype)
        return self.reply(data, ctype=ctype)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    with Server(('127.0.0.1', PORT), Handler) as httpd:
        with open(LOG, 'a') as f:
            f.write('%7.2f listening on %d, pages in %s\n' % (0.0, PORT, ROOT))
        httpd.serve_forever()
