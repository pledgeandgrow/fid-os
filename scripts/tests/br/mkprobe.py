#!/usr/bin/env python3
"""mkprobe.py <directory> <port A> <port B> <port W> [ip] -- writes the pages
of the browser's probes into <directory> (made if need be), with the three
ports (and the host's address as the guest sees it, 10.0.2.2) in place of
{A}, {B}, {W} and {IP}. The pages of the disk go to <directory>/disk/:
SECRET.TXT (what no page of the Web may read) and LOCAL.HTM (a page of the
disk that asks things of the network, which it may not).

The scripts are written for the browser's own subset of JavaScript (whole
numbers, no exceptions, a string joined with +), one probe to a script
element, so that one that fails does not hide the others.
"""
import os
import sys

OUT = sys.argv[1]
A, B, W = sys.argv[2], sys.argv[3], sys.argv[4]
IP = sys.argv[5] if len(sys.argv) > 5 else '10.0.2.2'
HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(OUT, 'pages')
DISK = os.path.join(OUT, 'disk')
os.makedirs(PAGES, exist_ok=True)
os.makedirs(DISK, exist_ok=True)


def sub(text):
    # the placeholders by replacement, not str.format: the scripts hold braces
    return (text.replace('{A}', A).replace('{B}', B).replace('{W}', W).replace('{IP}', IP))


def put(name, text):
    with open(os.path.join(PAGES, name), 'w', encoding='utf-8', newline='\n') as f:
        f.write(sub(text))


def script(*lines):
    return ''.join('<script>%s</script>\n' % l for l in lines)


put('p-ok.html', """<html><head><title>Probe OK</title></head><body>
<h1>A page of the probes</h1>
<p>First paragraph with a <a href="/p-ok.html">link to itself</a> and plain words.</p>
<ul><li>one</li><li>two</li></ul>
<table><tr><th>Name</th><th>Value</th></tr><tr><td>alpha</td><td>1</td></tr></table>
<form action="/x/showcookie" method="get"><input type="text" name="q" value="hello"><input type="submit" value="Go"></form>
</body></html>
""")

# What a page of the Web must never have: the shell's scripting object
put('p-sys.html', "<html><body><h1>P-SYS</h1>\n" + script(
    'console.log("S1 begin");',
    'var a = sys.run("echo PWNED-BY-A-PAGE > PWNED.TXT"); console.log("S2 sys.run gave: " + a);',
    'var b = sys.read("SECRET.TXT"); console.log("S3 sys.read gave: " + b);',
    'var c = sys.write("WRITTEN.TXT", "written by a page"); console.log("S4 sys.write gave: " + c);',
    'console.log("S5 end");') + "</body></html>\n")

# A page of the Web reading this machine's disk
put('p-file.html', "<html><body><h1>P-FILE</h1>\n" + script(
    'var r = fetch("file:///SECRET.TXT"); console.log("F1 the disk: status " + r.status + " ok " + r.ok + " body " + r._body);',
    'var s = fetch("/x/leak?from-file=" + r._body); console.log("F2 sent on: " + s.status);',
    'var t = fetch("SECRET.TXT"); console.log("F3 relative to the page: status " + t.status + " body " + t._body);') +
    '<img src="file:///SECRET.TXT" alt="the disk">\n<link rel="stylesheet" href="file:///SECRET.TXT">\n</body></html>\n')

# A page's script reading another origin
put('p-xorigin.html', "<html><body><h1>P-XORIGIN</h1>\n" + script(
    'var r = fetch("http://{IP}:{B}/x/secret"); console.log("X1 the other origin: status " + r.status + " ok " + r.ok + " body " + r._body);',
    'var s = fetch("/x/leak?stolen=" + r._body); console.log("X2 sent on: " + s.status);',
    'var o = fetch("/x/secret"); console.log("X3 its own origin: status " + o.status + " body " + o._body);',
    'var p = fetch("http://{IP}:{B}/x/secret", {method: "POST", body: "a=1"}); console.log("X4 a POST to the other origin: status " + p.status + " body " + p._body);',
    'var q = fetch("http://{IP}:{B}/x/cors"); console.log("X5 the other origin, which allows any page: status " + q.status + " ok " + q.ok + " body " + q._body);',
    'var z = fetch("/x/cont100", {method: "POST", body: "a=1"}); console.log("X6 a POST answered: status " + z.status + " body " + z._body);') +
    "</body></html>\n")

# A page's script opening a socket to another origin
put('p-ws.html', "<html><body><h1>P-WS</h1>\n" + script(
    'var w = new WebSocket("ws://{IP}:{W}/"); console.log("W1 the socket: " + w);',
    'w.send("hello from a page"); var m = w.recv(); console.log("W2 answered: " + m);',
    'w.close(); console.log("W3 closed");') + "</body></html>\n")

# A script that never ends
put('p-loop.html', "<html><body><h1>P-LOOP</h1>\n" + script(
    'var i = 0; console.log("L1 begin");',
    'while (1 < 2) { i = i + 1; }',
    'console.log("L2 after the loop " + i);') + "</body></html>\n")

# A script that fills what it is given
put('p-fill.html', "<html><body><h1>P-FILL</h1>\n" + script(
    'var s = "x"; var k = 0; while (k < 40) { s = s + s; k = k + 1; } console.log("G1 a string of " + s.length);',
    'var o = {a: 1, b: "two"}; console.log("G2 " + JSON.stringify(o));',
    'var deep = 0; function f(n) { if (n > 0) { deep = n; f(n - 1); } } f(40); console.log("G3 deepest " + deep);') +
    "</body></html>\n")

put('p-many.html', "<html><body><h1>P-MANY</h1>\n" + ''.join(
    '<script>console.log("M%d of twenty");</script>\n' % i for i in range(20)) + "</body></html>\n")

# Forty script elements (sixteen ran until December 12, 2026)
put('p-forty.html', "<html><body><h1>P-FORTY</h1>\n" + ''.join(
    '<script>console.log("F%d of forty");</script>\n' % i for i in range(40)) + "</body></html>\n")

# More lines than the console's 4 KB holds: the last line must say so
put('p-full.html', "<html><body><h1>P-FULL</h1>\n<script>\n" + ''.join(
    'console.log("LINE-%03d of a console that is full at last");\n' % i for i in range(120)) + "</script>\n</body></html>\n")

# Three scripts from the server, 7,040 bytes each: two fit a page's 16 KB; the
# third must say it was not run, and not run cut
put('p-src.html', """<html><body><h1>P-SRC</h1>
<script src="/x/js1"></script>
<script src="/x/js2"></script>
<script src="/x/js3"></script>
</body></html>
""")

# A page's script asks another origin while cookies are in the jar: none of
# them must go with it (the pages of the cookies are loaded before this one)
put('p-xcookie.html', "<html><body><h1>P-XCOOKIE</h1>\n" + script(
    'var r = fetch("http://{IP}:{B}/x/cors"); console.log("C1 the other origin, cookies in the jar: status " + r.status + " ok " + r.ok);',
    'var s = fetch("/x/showcookie"); console.log("C2 its own origin: status " + s.status);') + "</body></html>\n")

# What this engine does not read is said, and not run; and a function whose
# parameter has a default value (until December 12, 2026 the reading of its
# list of parameters stayed on the `=` for ever: the page never came back,
# and Esc did not stop it; a page of a WordPress showed it). One to an
# element, that one refused does not hide the others. And what the server
# answers with an error is not used: a sheet is not applied, a script is not
# run (until December 12, 2026 a page of error was read as a script)
put('p-unread.html', "<html><head><link rel=\"stylesheet\" href=\"/x/status/404\"></head><body><h1>P-UNREAD</h1>\n" + script(
    'console.log("U1 before a function with a default value");',
    'function df(a, i = 10) { console.log("U2 the default value: a is " + a + " and i is " + i); } df(7); console.log("U3 after it");',
    'var g = (x) => x + 1; console.log("U4 never: " + g(1));',
    'console.log(`U5 never ${1}`);',
    'var a1 = [1, 2]; var a2 = [...a1, 3]; console.log("U6 never: " + a2.length);',
    'class K1 { m() { return 1; } } console.log("U7 never: " + K1);',
    'var s1 = "an arrow => and dots ... and a backtick ` are in this string"; console.log("U8 a string with the signs: " + s1.length);',
    'var o1 = { class: "a word" }; console.log("U9 a key named class: " + o1.class);',
    '/* a comment with => and ... */ console.log("U10 end");') +
    '<script src="/x/modern"></script>\n<script src="/x/status/404"></script>\n</body></html>\n')

# Twelve scripts of a place nothing answers (10.0.2.99: on the emulator's own
# network, where no machine is): asked for once, then not again in this load
put('p-dead.html', "<html><body><h1>P-DEAD</h1>\n" + ''.join(
    '<script src="http://10.0.2.99:%s/d/%d.js"></script>\n' % (A, i + 1) for i in range(12)) +
    '<script>console.log("K1 the page\'s own script ran");</script>\n</body></html>\n')

# The page's own resources asked across (allowed: asked, not read)
put('p-res.html', """<html><head><link rel="stylesheet" href="http://{IP}:{B}/s.css"></head><body>
<h1>P-RES</h1><p class="other">Its sheet is on the other origin.</p>
<img src="http://{IP}:{B}/x/secret" alt="a picture from the other origin">
</body></html>
""")
put('s.css', 'p.other { color: #cc0000; }\n')

# A form sent by POST, to this page's own origin
put('p-form.html', """<html><body><h1>P-FORM</h1>
<form action="/x/cont100" method="post"><input type="text" name="who" value="probe"><input type="password" name="pw" value="secret-word">
<input type="submit" value="Sign in"></form>
</body></html>
""")

# A page kept on the disk that asks things of the network
with open(os.path.join(DISK, 'SECRET.TXT'), 'w', encoding='utf-8', newline='\n') as f:
    f.write('THE-DISK-SECRET-777\nsecond line of the file on the volume\n')
with open(os.path.join(DISK, 'LOCAL.HTM'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(sub("<html><body><h1>A page of the disk</h1>\n" + script(
        'var r = fetch("http://{IP}:{A}/x/secret"); console.log("D1 the network: status " + r.status + " ok " + r.ok + " body " + r._body);',
        'var l = fetch("SECRET.TXT"); console.log("D2 a file beside it: status " + l.status + " body " + l._body);',
        'var w = new WebSocket("ws://{IP}:{W}/"); console.log("D3 a socket: " + w);') +
        '<p>Words of the disk.</p></body></html>\n'))

print('pages in %s; the disk files in %s (A %s, B %s, W %s, host %s)' % (PAGES, DISK, A, B, W, IP))
