"""driptold.py [seconds] [url] — run by the case `browser` of
scripts/qemu-regress.sh next to QEMU, after Esc cut the dripping page
(/x/drip) and before the browser is left: asks the page's server (brsrv.py
on 127.0.0.1:18641) whether it has said that the client went away
(/x/wentaway), twice a second, until it has or the time is up (30 s unless
said; the place asked is the server's unless a second argument names it,
for a try of this script alone). What it prints joins the case's log:
    drip: the server was told the client went away 4.2 s after it was asked
    drip: the server was not told in 30 s (the page still shown; it says 0)
Written on December 13, 2026: until then the browser did not ask the card
for what it brought in while a page was shown, so a server whose page was
cut was told only when the browser was left — and the suite's check of the
server's log, read when the case ended, passed or failed by a second."""
import sys
import time
import urllib.request

URL = sys.argv[2] if len(sys.argv) > 2 else 'http://127.0.0.1:18641/x/wentaway'
limit = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
t0 = time.time()
told, last = 0, 'no answer'
while True:
    try:
        with urllib.request.urlopen(URL, timeout=3) as r:
            words = r.read().decode('ascii', 'replace').split()
        told = int(words[1]) if len(words) > 1 else 0
        last = 'it says %d' % told
    except Exception as e:  # asked again
        last = repr(e)[:120]
    if told > 0 or time.time() - t0 >= limit:
        break
    time.sleep(0.5)
if told > 0:
    print('drip: the server was told the client went away %.1f s after it was asked (the page still shown)' % (time.time() - t0))
else:
    print('drip: the server was not told in %.0f s (the page still shown; %s)' % (limit, last))
