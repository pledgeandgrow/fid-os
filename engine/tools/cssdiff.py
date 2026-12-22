# cssdiff.py — the rules a page's elements meet: the style's parser and
# matcher (engine/cssparse.fd, engine/csssel.fd) against Chrome.
#
#   python -I -B -X utf8 engine/tools/cssdiff.py <page.html> [<page.html>... or a directory] [--show=N] [--quiet]
#
# Both read one copy of the page (as tools/htmldiff.py makes it: the
# policy's meta and Chrome's probe in the head, the probe with its rules).
# Chrome (engine/tools/chromedom.py --rules) numbers the style rules of the
# page as it parses them and says, on the line of every element, which of
# them the element meets; build/cssmatch.exe (engine/tools/cssmatch.fd)
# says the same from the engine's reading. The two are compared element by
# element, rule by rule. The selector as Chrome writes it is shown and not
# compared: the engine does not write a selector back.
#
# For each page: "ok", or how many elements differ and the first of them.
# Exit 0 when every page is ok.
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import htmldiff  # noqa: E402

MATCH_EXE = os.path.join(ROOT, 'build', 'cssmatch.exe')

# a line of an element of Chrome's tree, of a rule of either side
ELEMENT = re.compile(r'^\d+ element ')
RULE = re.compile(r'^rule \d+ parent -?\d+ \| ')


def match_exe():
    return MATCH_EXE


def rules_of(line):
    """The numbers after the last " | rules:" on a line (None when the line has none: the probe's own text may hold one)."""
    at = line.rfind(' | rules:')
    if at < 0:
        return None
    return [int(x) for x in line[at + 9:].split()]


def side(lines, mine):
    """The rules each element meets, in the order of the elements, and the rule lines (without what follows " | ")."""
    els, rules = [], []
    for line in lines:
        if (not mine and ELEMENT.match(line)) or (mine and line.startswith('el ')):
            els.append(rules_of(line) or [])
        elif RULE.match(line):
            rules.append(line.split(' | ')[0].strip())
    return els, rules


def compare(page, show, quiet):
    with open(page, 'rb') as h:
        raw = h.read()
    if raw.lstrip()[:5].lower() == b'<?xml':
        return None, 'an XML document: not held'
    at = htmldiff.probe_offset(raw)
    name, ext = os.path.splitext(page)
    copy = name + '.fides-copy' + ext
    with open(copy, 'wb') as h:
        h.write(raw[:at] + htmldiff.CSP + htmldiff.probe(rules=True) + raw[at:])
    base = os.path.join(ROOT, 'build', 'page')
    os.makedirs(base, exist_ok=True)
    ref = os.path.join(base, os.path.basename(name) + '.chrome-rules')
    mine = os.path.join(base, os.path.basename(name) + '.mine-rules')
    try:
        r = htmldiff.run([sys.executable, '-I', '-B', '-X', 'utf8', htmldiff.CHROMEDOM, copy, ref, '--rules'])
        if r.returncode != 0:
            return None, 'Chrome gave no lines: ' + (r.stdout + r.stderr).strip()[:200]
        r = htmldiff.run([match_exe(), copy])
        if r.returncode != 0:
            return None, 'the reader failed (exit %d): %s' % (r.returncode, (r.stdout + r.stderr).strip()[:200])
        with open(mine, 'w', encoding='utf-8', newline='\n') as h:
            h.write(r.stdout.replace('\r\n', '\n'))
        a, b = htmldiff.lines_of(ref), htmldiff.lines_of(mine)
    finally:
        try:
            os.remove(copy)
        except OSError:
            pass
    ca, ra = side(a, False)
    cb, rb = side(b, True)
    if ca == cb and ra == rb:
        return len(ca), 'ok'
    out = []
    if ra != rb:
        out.append('%d rules Chrome, %d the engine' % (len(ra), len(rb)))
        n = min(len(ra), len(rb))
        first = next((i for i in range(n) if ra[i] != rb[i]), n)
        for i in range(max(0, first - 1), min(first + 4, n)):
            mark = '  ' if ra[i] == rb[i] else '* '
            out.append(mark + 'chrome %s' % ra[i])
            out.append(mark + 'engine %s' % rb[i])
        if first >= n:
            for i in range(n, min(len(ra), n + 3)):
                out.append('* chrome %s   | %s' % (ra[i], rule_text(a, int(ra[i].split()[1]))))
            for i in range(n, min(len(rb), n + 3)):
                out.append('* engine %s' % rb[i])
    n = min(len(ca), len(cb))
    bad = [i for i in range(n) if ca[i] != cb[i]] + list(range(n, max(len(ca), len(cb))))
    out.append('%d elements Chrome, %d the engine; %d meet other rules' % (len(ca), len(cb), len(bad)))
    shown = 0
    ref_elements = [x for x in a if ELEMENT.match(x)]
    for i in bad:
        if shown >= show:
            break
        line = ref_elements[i] if i < len(ref_elements) else ''
        out.append('* %s' % line[:150])
        out.append('    chrome %s' % ' '.join(str(x) for x in (ca[i] if i < len(ca) else [])))
        out.append('    engine %s' % ' '.join(str(x) for x in (cb[i] if i < len(cb) else [])))
        shown += 1
    return len(ca), '\n'.join(out)


def rule_text(lines, no):
    for line in lines:
        if line.startswith('rule %d ' % no):
            return line.split(' | ', 1)[1] if ' | ' in line else ''
    return ''


def main():
    a = sys.argv[1:]
    show, quiet = 6, False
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
    if not os.path.exists(match_exe()):
        print('cssdiff: no %s (python -I -B engine/tools/buildtool.py <fid.exe> engine cssmatch)' % match_exe())
        return 2
    bad = 0
    total = 0
    for page in pages:
        n, say = compare(page, show, quiet)
        if n is None:
            print('%-28s %s' % (os.path.basename(page), say))
            bad += 1
            continue
        total += n
        if say == 'ok':
            if not quiet:
                print('%-28s ok (%d elements)' % (os.path.basename(page), n))
        else:
            bad += 1
            print('%-28s DIFFERS' % os.path.basename(page))
            print(say)
    print('%d page(s), %d differ; %d elements compared' % (len(pages), bad, total))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
