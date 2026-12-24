# htmldiff.py — the comparison of the page layer's HTML reader with Chrome:
# what engine/tools/htmldump.fd makes of a page beside what Chrome makes of
# the same bytes (engine/tools/chromedom.py), a line a node.
#
#   python -I -B -X utf8 engine/tools/htmldiff.py <page.html> [<page.html>... or a directory] [--show=N] [--quiet]
#
# Both read one copy of the page: the page as it is, with two things more in
# its head. One is a line, a Content-Security-Policy meta that allows no
# script: a browser's scripts change the tree as they run, and the reader runs
# none, so the tree compared is the tree before any script's doing. The other
# is Chrome's own probe (the script of chromedom.py that writes the tree),
# which that policy lets through: it is part of the tree both sides read. The
# copy is written in the page's own directory (so that what the page refers to
# relatively is found) and removed after; KEEP=1 leaves it and both sides'
# lines under build/page/.
#
# The copy's line goes after the head's own tag when the page has one at its
# head (comments, the document type and the html tag looked past), else after
# the document type, else first: a meta written before an html tag would have
# the tree built otherwise (a head element made for it, the page's own head
# tag then ignored).
#
# For each page: "ok" when every line is the same, else how many lines differ
# and the first of them (both sides, with the lines before). Exit 0 when
# every page is ok.
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHROMEDOM = os.path.join(HERE, 'chromedom.py')


def dump_exe():
    return os.path.join(ROOT, 'build', 'htmldump.exe')


CSP = b'<meta http-equiv="Content-Security-Policy" content="script-src \'nonce-fides-probe\'">'


def probe(rules=False, styles=False):
    """The reference's probe (chromedom.py's script, without boxes; with the rules when asked, and the computed
    values of chromedom.STYLE_PROPS with styles): it is in the copy both sides read."""
    sys.path.insert(0, HERE)
    import chromedom
    return (chromedom.SCRIPT.replace('__BOXES__', 'false').replace('__RULES__', 'true' if rules else 'false')
            .replace('__STYLES__', 'true' if styles else 'false')
            .replace('__STYLE_PROPS__', json.dumps(chromedom.STYLE_PROPS) if styles else '[]')
            .replace('__NONCE__', chromedom.NONCE).encode('ascii'))


# An address of the network, in the copy both sides read, is made to fail at once without the
# network being asked: the letters of its scheme are replaced (the same number of them, so that
# the engine's side can do the same in place: tests/htmltree_checks.fd). Chrome is told to
# resolve no name as well (engine/tools/chromedom.py). A page read from a file whose address is
# written without its scheme (//host/x) asks for a file of a machine of that name, and that
# takes long to fail: the document was dumped while the parser still waited for a style sheet
# (measured on December 23, 2026: the same page gave 69 elements three times, 1081 once).
SCHEMES = ((b'http://', b'xxxx://'), (b'https://', b'xxxxx://'))
NO_SCHEME = re.compile(rb'=["\']//|=//')


def dead_network(data):
    for live, dead in SCHEMES:
        data = re.sub(live, dead, data, flags=re.I)
    return NO_SCHEME.sub(lambda m: m.group(0)[:2] + b'xx', data)


def copy_bytes(raw, rules=False, at=None, styles=False):
    """The copy of the page both sides read: the two lines in its head (where probe_offset says),
    and no address that could ask the network. With the rules' probe when asked, the styles' too."""
    if at is None:
        at = probe_offset(raw)
    # The page's bytes only: the probe's own text holds addresses (the names of
    # the namespaces), and the page's bytes are what the engine's side rewrites
    # in the same way (tests/htmltree_checks.fd).
    dead = dead_network(raw)
    return dead[:at] + CSP + probe(rules, styles) + dead[at:]


def ws(b):
    return b in b' \t\n\r\f'


def tag_end(raw, i):
    """Where the tag that begins at i (at its `<`) ends: past its `>`; len(raw) when there is none."""
    j = i + 1
    while j < len(raw):
        if raw[j:j + 1] == b'>':
            return j + 1
        if raw[j:j + 1] == b'"' or raw[j:j + 1] == b"'":
            q = raw[j:j + 1]
            j += 1
            while j < len(raw) and raw[j:j + 1] != q:
                j += 1
        j += 1
    return len(raw)


def csp_offset(raw):
    """Where the policy's line goes in the page's bytes."""
    i = 0
    # a byte order mark, white space, comments and the document type are looked past
    if raw[:3] == b'\xef\xbb\xbf':
        i = 3
    top = i
    while True:
        while i < len(raw) and ws(raw[i]):
            i += 1
        if raw[i:i + 4].lower() == b'<!--':
            j = raw.find(b'-->', i + 4)
            i = len(raw) if j < 0 else j + 3
        elif raw[i:i + 9].lower() == b'<!doctype' and (i + 9 >= len(raw) or ws(raw[i + 9]) or raw[i + 9:i + 10] == b'>'):
            i = tag_end(raw, i)
        else:
            break
    after_doctype = i
    # the html tag, then the head tag: the line goes after it
    if raw[i:i + 5].lower() == b'<html' and (i + 5 >= len(raw) or ws(raw[i + 5]) or raw[i + 5:i + 6] in (b'>', b'/')):
        i = tag_end(raw, i)
        while True:
            while i < len(raw) and ws(raw[i]):
                i += 1
            if raw[i:i + 4].lower() == b'<!--':
                j = raw.find(b'-->', i + 4)
                i = len(raw) if j < 0 else j + 3
            else:
                break
        if raw[i:i + 5].lower() == b'<head' and (i + 5 >= len(raw) or ws(raw[i + 5]) or raw[i + 5:i + 6] in (b'>', b'/')):
            return tag_end(raw, i)
    return after_doctype if after_doctype > top else top


def probe_offset(raw, at_end=None):
    """Where the two lines go in the page's bytes: in the head (see above), or
    before the last </html> (at the end when there is none) when the page is
    read with FIDES_PROBE=end, or with `at_end` given and true: the lines in
    the head make the html and head elements before what follows the document
    type, and a page that asks what becomes of a token met before them (a
    comment, an end tag) is asked wrong."""
    if at_end is None:
        at_end = os.environ.get('FIDES_PROBE', '') == 'end'
    if not at_end:
        return csp_offset(raw)
    low = raw.lower()
    j = low.rfind(b'</html')
    while j >= 0:
        if j + 6 >= len(raw) or ws(raw[j + 6]) or raw[j + 6:j + 7] == b'>':
            return j
        j = low.rfind(b'</html', 0, j)
    return len(raw)


def lines_of(path):
    with open(path, encoding='utf-8', newline='') as h:
        return h.read().replace('\r\n', '\n').split('\n')


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=300)


def compare(page, show, quiet, keep_dir=None):
    with open(page, 'rb') as h:
        raw = h.read()
    if raw.lstrip()[:5].lower() == b'<?xml':
        return None, 'an XML document: not held'
    at = probe_offset(raw)
    name, ext = os.path.splitext(page)
    copy = name + '.fides-copy' + ext
    with open(copy, 'wb') as h:
        h.write(copy_bytes(raw, at=at))
    base = os.path.join(ROOT, 'build', 'page')
    try:
        ref = os.path.join(base, os.path.basename(name) + '.chrome')
        mine = os.path.join(base, os.path.basename(name) + '.mine')
        os.makedirs(base, exist_ok=True)
        r = run([sys.executable, '-I', '-B', '-X', 'utf8', CHROMEDOM, copy, ref])
        if r.returncode != 0:
            return None, 'Chrome gave no lines: ' + (r.stdout + r.stderr).strip()[:200]
        r = run([dump_exe(), copy])
        if r.returncode != 0:
            return None, 'the reader failed (exit %d): %s' % (r.returncode, (r.stdout + r.stderr).strip()[:200])
        with open(mine, 'w', encoding='utf-8', newline='\n') as h:
            h.write(r.stdout.replace('\r\n', '\n'))
        a, b = lines_of(ref), lines_of(mine)
        if a and a[-1] == '':
            a.pop()
        if b and b[-1] == '':
            b.pop()
    finally:
        try:
            os.remove(copy)
        except OSError:
            pass
    if a == b:
        return len(a), 'ok'
    # the first line that differs
    n = min(len(a), len(b))
    first = n
    for i in range(n):
        if a[i] != b[i]:
            first = i
            break
    # how many lines differ: the simplest count, by the longest common subsequence
    # is dear on a long page; what is said is how many lines each side has and
    # where they part
    out = ['%d lines Chrome, %d the reader; they part at line %d' % (len(a), len(b), first + 1)]
    lo = max(0, first - 2)
    for i in range(lo, min(first + show, n)):
        # the probe's own text is not shown
        if '(function () {' in a[i] and '(function () {' in b[i]:
            continue
        mark = '  ' if a[i] == b[i] else '* '
        out.append(mark + 'chrome %4d %s' % (i + 1, a[i][:200]))
        if a[i] != b[i]:
            out.append(mark + 'reader %4d %s' % (i + 1, b[i][:200]))
    if len(a) > n:
        for i in range(n, min(len(a), n + 3)):
            out.append('* chrome %4d %s' % (i + 1, a[i][:200]))
    if len(b) > n:
        for i in range(n, min(len(b), n + 3)):
            out.append('* reader %4d %s' % (i + 1, b[i][:200]))
    return len(a), '\n'.join(out)


def main():
    a = sys.argv[1:]
    show, quiet = 8, False
    pages = []
    for x in a:
        if x.startswith('--show='):
            show = int(x[7:])
        elif x == '--quiet':
            quiet = True
        elif os.path.isdir(x):
            for f in sorted(os.listdir(x)):
                if f.lower().endswith(('.html', '.htm')):
                    pages.append(os.path.join(x, f))
        else:
            pages.append(x)
    if not pages:
        print(__doc__)
        return 2
    if not os.path.exists(dump_exe()):
        print('htmldiff: no %s (python -I -B engine/tools/buildtool.py <fid.exe> engine htmldump)' % dump_exe())
        return 2
    bad = 0
    total = 0
    for page in pages:
        n, say = compare(page, show, quiet, os.environ.get('KEEP'))
        if n is None:
            print('%-28s %s' % (os.path.basename(page), say))
            bad += 1
            continue
        total += n
        if say == 'ok':
            if not quiet:
                print('%-28s ok (%d lines)' % (os.path.basename(page), n))
        else:
            bad += 1
            print('%-28s DIFFERS' % os.path.basename(page))
            print(say)
    print('%d page(s), %d differ; %d lines compared' % (len(pages), bad, total))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
