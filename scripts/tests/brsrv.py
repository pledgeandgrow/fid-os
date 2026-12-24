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
  /x/biglen        Content-Length of twenty figures, ten bytes sent, the
                   stream closed: a number too long to be read (until
                   December 17, 2026 the machine stopped on it)
  /x/bigchunk      a chunk line of twenty-four figures: the same
  /x/notrail       a body with no length said, the stream closed at its end
  /x/dup           the head and the first 1,300 bytes of a body, then the same
                   bytes again, then the rest: more than the length says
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
  and, for answers in gzip (the browser asks for gzip since December 16, 2026;
  every file of the pages directory is sent in gzip when it is asked for):
  /x/gz-ok         a page of 120 paragraphs, in gzip;  /x/plain-ok: the same,
                   not in gzip (the two listings must be the same)
  /x/gz-chunked    that page in gzip, in chunks
  /x/gz-big        a page of 1,500,056 bytes (most of it blank), in gzip
  /x/gz-huge       a page of 3,000,057 bytes, in gzip: more than a machine with
                   little memory keeps (2 MB), not more than one with much (16 MB)
  /x/gz-bomb       100 MB of one letter, in gzip (about 100 KB): refused before
                   anything is undone, by the length its trailer tells
  /x/gz-bad        /x/gz-ok with the check in its trailer changed
  /x/gz-trail      a page in gzip whose trailer says it makes 10 bytes
  /x/gz-notgzip    "Content-Encoding: gzip" over a body that is not gzip
  /x/gz-cut        a body in gzip five bytes shorter than its head says
  /x/br            "Content-Encoding: br" (not asked for): refused unread
  /x/imgN          a photograph of 1.2 MB (more than the least room for one being
                   fetched: photo-noise.jpg of the pages directory)
  /x/many          a page of 70,000 one-letter paragraphs
  /x/bigtext       a page of 600 one-letter paragraphs, then 2,200 lines of 700
                   letters (1.54 MB of text)
  and, for what a private browser refuses (December 22, 2026; the case
  `brpriv` of the suite), each answering on both servers:
  /x/tpage?h=HOST[&n=K]  a page with a style sheet, a script and a picture on
                   HOST:18642, and a picture of its own site (/x/dot.png)
  /x/tone?h=HOST[&n=K]   a page with one picture on HOST:18642
  /x/t[K].css, /x/t[K].js, /x/t[K].png  what a tracker sends (with n=K on the
                   page: /x/tK.css and so on): each sets a cookie (tid=cssK,
                   tid=jsK, tid=pngK), so that the log shows whether one went back
  /x/dot.png       a picture of one pixel that sets nothing
  /x/kpage         a page whose sheet, script and picture (/x/kc/a.css, a.js,
                   a.png) are said to be fresh for five minutes and whose other
                   picture (/x/kn/b.png) are said nothing of, all on connections
                   the server keeps after an answer (the case `kept`: the
                   connection kept between the files of a place, and the cache
                   of a page's parts, kernel/webget.fd; each connection is
                   written to the log as "-- connection")
  /s/NAME         a page that says NAME (whether an address was gone to);
                   /s/link has one link, to /s/h3
  /x/search?q=WORDS  a page of results for WORDS (the words are said in it)
"""
import gzip
import os
import re
import struct
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PORT = int(sys.argv[1])
ROOT = os.path.abspath(sys.argv[2])
LOG = sys.argv[3]
LOCK = threading.Lock()
T0 = time.time()
SECRET = 'TOP-SECRET-OF-ANOTHER-ORIGIN-12345'
# A picture of one pixel, white, as PNG (the browser shows JPEG and PNG)
def _png1():
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(b'\x00\xff\xff\xff'))
            + chunk(b'IEND', b''))


PNG1 = _png1()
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
        # True: the answer was written (a route that answers through another
        # says so by this: on December 16, 2026 every route of gz_route
        # answered twice, its page and then "no such probe", because nothing
        # came back from reply to say it had answered)
        self.close_connection = True
        try:
            self.wfile.write(data)
            self.wfile.flush()
        except OSError:
            pass
        return True

    def reply(self, body, status=200, extra=(), ctype='text/html; charset=UTF-8'):
        if isinstance(body, str):
            body = body.encode('utf-8', 'replace')
        head = 'HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\n%s\r\n' % (
            status, 'X' if status != 200 else 'OK', ctype, len(body), ''.join(h + '\r\n' for h in extra))
        return self.raw(head.encode('latin-1') + body)

    def kept(self, body, extra=(), ctype='text/html; charset=UTF-8'):
        # An answer on a connection the server keeps after it (HTTP/1.1's own
        # way): for the files of /x/kpage (the case `kept` of the suite). Each
        # connection is written to the log as it is made (setup)
        if isinstance(body, str):
            body = body.encode('utf-8', 'replace')
        head = 'HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %d\r\n%s\r\n' % (
            ctype, len(body), ''.join(h + '\r\n' for h in extra))
        self.close_connection = False
        try:
            self.wfile.write(head.encode('latin-1') + body)
            self.wfile.flush()
        except OSError:
            pass
        return True

    def setup(self):
        BaseHTTPRequestHandler.setup(self)
        log('-- connection')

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
        for h in ('Cookie', 'User-Agent', 'Accept-Encoding', 'Origin', 'Referer', 'Content-Type', 'Host', 'Sec-GPC'):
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

    def query(self, path, name):
        # A parameter of the address's query (nothing when it is not there)
        try:
            return (parse_qs(urlsplit(path).query).get(name) or [''])[0]
        except Exception:
            return ''

    def route(self, path, body):
        p = path.split('?')[0]
        # (/s/ too: the pages that say their name, below; the rest is a file)
        if not p.startswith('/x/') and not p.startswith('/s/'):
            return self.static(p)
        if p == '/x/tpage' or p == '/x/tone':
            # A page with a tracker of another site: ?h=HOST, the address by
            # which the emulator's guest reaches this machine other than as
            # 10.0.2.2 (so that it is another site, and its server is this
            # one, which writes to the same log); ?n=K makes the tracker's
            # files /x/tK.css and so on, so that a page asked for twice (once
            # with the trackers blocked) is told apart in the log
            h = self.query(path, 'h')
            t = '/x/t%s' % self.query(path, 'n')
            if p == '/x/tpage':
                return self.reply(
                    '<html><head><title>TPAGE</title>'
                    '<link rel="stylesheet" href="http://%s:18642%s.css">'
                    '<script src="http://%s:18642%s.js"></script></head>'
                    '<body><h1>TPAGE</h1><img src="http://%s:18642%s.png">'
                    '<img src="/x/dot.png"><p>END-TPAGE</p></body></html>' % (h, t, h, t, h, t))
            return self.reply(
                '<html><head><title>TONE</title></head><body><h1>TONE</h1>'
                '<img src="http://%s:18642%s.png"><p>END-TONE</p></body></html>' % (h, t))
        m = re.match(r'^/x/t(\d*)\.(css|js|png)$', p)
        if m:
            kind = m.group(2)
            return self.reply({'css': 'body { color: #111111 }',
                               'js': 'console.log("TRACKER-JS RAN");',
                               'png': PNG1}[kind],
                              extra=['Set-Cookie: tid=%s%s; Path=/' % (kind, m.group(1))],
                              ctype={'css': 'text/css', 'js': 'application/javascript', 'png': 'image/png'}[kind])
        if p == '/x/dot.png':
            return self.reply(PNG1, ctype='image/png')
        if p == '/x/kpage':
            # A page whose sheet, script and picture (/x/kc/a.*) the server
            # says are fresh for five minutes, and a picture (/x/kn/b.png) it
            # says nothing of: all on connections the server keeps. Loaded
            # again, the first three are not asked for (the cache of a page's
            # parts, kernel/webget.fd: the case `kept` of the suite)
            return self.kept(
                '<html><head><title>KPAGE</title><link rel="stylesheet" href="/x/kc/a.css">'
                '<script src="/x/kc/a.js"></script></head>'
                '<body><h1>KPAGE</h1><img src="/x/kc/a.png"><img src="/x/kn/b.png"><p>END-KPAGE</p></body></html>')
        m = re.match(r'^/x/(kc|kn)/([a-z0-9]+)\.(css|js|png)$', p)
        if m:
            # kc: fresh for five minutes (Cache-Control: max-age=300); kn: nothing said
            kind = m.group(3)
            return self.kept({'css': 'body { color: #222222 }',
                              'js': 'console.log("KEPT-JS RAN");',
                              'png': PNG1}[kind],
                             extra=['Cache-Control: max-age=300'] if m.group(1) == 'kc' else [],
                             ctype={'css': 'text/css', 'js': 'application/javascript', 'png': 'image/png'}[kind])
        m = re.match(r'^/s/([a-z0-9]+)$', p)
        if m:
            # A page that says its name: the log says whether it was asked
            # for (the case `brpriv`: an address completed, a page gone to)
            name = m.group(1)
            if name == 'link':
                return self.reply('<html><head><title>L</title></head><body><h1>LINKS</h1>'
                                  '<p><a href="/s/h3">to h3</a></p></body></html>')
            return self.reply('<html><head><title>%s</title></head><body><h1>SEEN %s</h1></body></html>' % (name, name))
        if p == '/x/search':
            words = self.query(path, 'q')
            return self.reply(
                '<html><head><title>%s: results</title></head><body><h1>RESULTS</h1>'
                '<p>WORDS: %s</p><ul><li><a href="/p-ok.html">the first result</a></li>'
                '<li><a href="/x/plain-ok">the second result</a></li></ul></body></html>' % (words, words))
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
        if p == '/x/biglen':
            # A length of twenty figures: more than the kernel's arithmetic
            # keeps. Ten bytes, and the stream ends: cut off. (Written on
            # December 17, 2026: until that day the machine stopped on it)
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 99999999999999999999\r\nConnection: close\r\n\r\n'
                            + b'BIGLEN-end')
        if p == '/x/bigchunk':
            # A chunk line of twenty-four figures: the same
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n'
                            b'ffffffffffffffffffffffff\r\nBIGCHUNK-end\r\n')
        if p == '/x/notrail':
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\nNOTRAIL-' + b'n' * 300)
        if p == '/x/dup':
            # The head and the first part of the body, then THE SAME BYTES
            # AGAIN as new data, then the rest: more than the length says. A
            # body is what the length says (GZ_PAGE, 4,289 bytes), and no
            # more. (Written on December 16, 2026, after a page fetched plain
            # came out 123 bytes longer than it was served)
            first = (b'HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=UTF-8\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % len(GZ_PAGE)
                     + GZ_PAGE[:1300])
            self.wfile.write(first)
            self.wfile.flush()
            time.sleep(1)
            self.wfile.write(first)
            self.wfile.flush()
            time.sleep(0.5)
            self.wfile.write(GZ_PAGE[1300:])
            self.wfile.flush()
            self.close_connection = True
            return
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
        r = self.gz_route(p)
        if r is not None:
            return r
        return self.reply('no such probe: ' + p, 404)

    # The probes of answers in gzip (the module's docstring); None when `p`
    # is not one of them, True when it answered (raw says so)
    def gz_route(self, p):
        if p == '/x/plain-ok':
            return self.reply(GZ_PAGE)
        if p == '/x/gz-ok':
            return self.gz(GZ_PAGE)
        if p == '/x/gz-chunked':
            data = gz_of([GZ_PAGE])
            out = b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Encoding: gzip\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n'
            at = 0
            while at < len(data):
                part = data[at:at + 700]
                at += 700
                out += b'%x\r\n%s\r\n' % (len(part), part)
            out += b'0\r\n\r\n'
            return self.raw(out)
        if p == '/x/gz-big':
            return self.gz(b'<html><body><p>BIG-BEGIN</p>' + b' ' * 1500000 + b'<p>BIG-END</p></body></html>')
        if p == '/x/gz-huge':
            return self.gz(b'<html><body><p>HUGE-BEGIN</p>' + b' ' * 3000000 + b'<p>HUGE-END</p></body></html>')
        if p == '/x/gz-bomb':
            return self.reply(gz_of_parts([b'A' * 1000000] * 100), ctype='text/plain',
                              extra=['Content-Encoding: gzip', 'Vary: Accept-Encoding'])
        if p == '/x/gz-bad':
            data = bytearray(gz_of([GZ_PAGE]))
            data[-6] ^= 1
            return self.reply(bytes(data), extra=['Content-Encoding: gzip'])
        if p == '/x/gz-trail':
            data = bytearray(gz_of([GZ_PAGE]))
            data[-4:] = struct.pack('<I', 10)
            return self.reply(bytes(data), extra=['Content-Encoding: gzip'])
        if p == '/x/gz-notgzip':
            return self.reply(GZ_PAGE, extra=['Content-Encoding: gzip'])
        if p == '/x/gz-cut':
            data = gz_of([GZ_PAGE])
            return self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % (len(data) + 5)
                            + data[:-5])
        if p == '/x/br':
            return self.reply('BROTLI-NOT-READ', extra=['Content-Encoding: br'])
        if p.startswith('/x/img'):
            with open(os.path.join(ROOT, 'photo-noise.jpg'), 'rb') as f:
                return self.gz(f.read(), ctype='image/jpeg')
        if p == '/x/many':
            return self.reply('<html><body>' + '<p>x</p>' * 70000 + '</body></html>')
        if p == '/x/bigtext':
            return self.reply('<html><body>' + '<p>.</p>' * 600 + '<pre>' + ('\n'.join(['q' * 700] * 2200)) + '</pre></body></html>')
        return None

    def gz(self, plain, ctype='text/html; charset=UTF-8'):
        # As a file in gzip on the wire: made once of the whole plain body
        return self.reply(gz_of([plain]), extra=['Content-Encoding: gzip', 'Vary: Accept-Encoding'], ctype=ctype)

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


# The page of /x/gz-ok, /x/plain-ok and /x/gz-chunked
GZ_PAGE = ('<html><head><title>In gzip</title></head><body><h1>GZIP-OK</h1>'
           + ''.join('<p>Line %d: the quick brown fox</p>' % i for i in range(1, 121))
           + '</body></html>').encode()


def gz_of_parts(parts):
    """A file in gzip of the parts joined, made without the plain whole in
    memory at once (the bomb)"""
    co = zlib.compressobj(6, zlib.DEFLATED, -15)
    crc = 0
    n = 0
    out = bytearray(b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03')
    for part in parts:
        crc = zlib.crc32(part, crc)
        n += len(part)
        out += co.compress(part)
    out += co.flush()
    out += struct.pack('<II', crc, n & 0xFFFFFFFF)
    return bytes(out)


def gz_of(parts):
    return gzip.compress(b''.join(parts), 6)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    # BR_BIND: a second address to answer on as well. The case `brpriv` of the
    # suite wants the server of 18642 to be another site for the emulator's
    # guest, which reaches this machine's own network by its address there
    # (netlab.sh gives it): a tracker asked for with the blocker off is then
    # asked for in truth, and the log says so
    bind = os.environ.get('BR_BIND', '')
    also = []
    if bind:
        also.append(Server((bind, PORT), Handler))
    with Server(('127.0.0.1', PORT), Handler) as httpd:
        for other in also:
            threading.Thread(target=other.serve_forever, daemon=True).start()
        with open(LOG, 'a') as f:
            f.write('%7.2f listening on %d%s, pages in %s\n'
                    % (0.0, PORT, (' and on ' + bind) if bind else '', ROOT))
        httpd.serve_forever()
