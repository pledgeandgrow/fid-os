# gen_cssgolden.py — Chrome's answers about selectors, kept as a source file
# of the engine (tests/css_golden.fd) for tests/css_checks.fd to hold the
# reader of selectors to without Chrome.
#
#   python -I -B -X utf8 engine/tools/gen_cssgolden.py [--only=selectors|pages]
#
# Two kinds of answers, both measured by tools/chromedom.py (--rules):
#  - selectors: every selector of the lists VALID, DROPPED and OPEN of
#    tools/gen_cssprobes.py, and the forms of An+B (NTH_FORMS, in
#    li:nth-child()), is asked of Chrome alone, one page each: the
#    selector's rule, then a rule `div`. Kept: its rule stands (1). Dropped:
#    the div's stands and not its (0). Open: nothing stands after it (-1):
#    a block was left open and the rest of the sheet is in it.
#  - pages: the probe pages whose comparison the test holds (PAGE_TESTS):
#    the lines of Chrome's elements with the rules they meet, as the
#    engine's tool numbers them (build/cssmatch.exe: a style rule where it
#    stands). The probe's own two elements (the policy's meta and its
#    script) are not kept: the test reads the page without them.
# The pages are copied into tests/css/ with the sheets they link and
# import, for the test to read from the engine's root.
# Chrome 158.0.8127.90, December 22, 2026.
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import htmldiff  # noqa: E402
import gen_cssprobes  # noqa: E402

PROBE_DIR = os.path.join(ROOT, 'build', 'css-probe')
WORK = os.path.join(ROOT, 'build', 'css-golden')
OUT = os.path.join(ROOT, 'tests', 'css_golden.fd')
FIXTURES = os.path.join(ROOT, 'tests', 'css')
CHROMEDOM = os.path.join(HERE, 'chromedom.py')

PAGE_TESTS = ['match', 'sheets2', 'pattern']


def literal(text):
    """A string of Fid from a text of Python (what tools/gen_golden.py writes)."""
    out = []
    for ch in text:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ch == '\n':
            out.append('\\n')
        elif 32 <= o < 127:
            out.append(ch)
        else:
            out.append('\\u%04x' % o)
    return '"' + ''.join(out) + '"'


def chrome_lines(page):
    out = os.path.join(WORK, 'ask.out')
    r = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', CHROMEDOM, page, out, '--rules'],
                       capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        print('gen_cssgolden: Chrome gave no lines for %s: %s' % (os.path.basename(page), (r.stdout + r.stderr).strip()[:200]))
        return None
    return open(out, encoding='utf-8').read().split('\n')


def ask(selector):
    page = os.path.join(WORK, 'ask.html')
    with open(page, 'w', encoding='utf-8', newline='\n') as h:
        h.write('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>ask</title>\n<style>\n%s { color: red; }\ndiv { color: red; }\n</style>\n</head>\n<body>\n%s</body></html>\n'
                % (selector, gen_cssprobes.STAGE))
    lines = chrome_lines(page)
    if lines is None:
        return None
    rules = [l.split(' | ')[0] for l in lines if l.startswith('rule ')]
    texts = [l.partition(' | ')[2].strip() for l in lines if l.startswith('rule ')]
    if len(rules) == 0:
        return -1
    if len(rules) == 1 and texts[0] == 'div':
        return 0
    return 1


def selectors():
    questions = [(s, s) for s in gen_cssprobes.VALID]
    questions += [(s, s) for s in gen_cssprobes.DROPPED]
    questions += [(s, s) for s in gen_cssprobes.OPEN]
    questions += [('li:nth-child(%s)' % f, f) for f in gen_cssprobes.NTH_FORMS]
    answers = []
    for n, (sel, say) in enumerate(questions):
        a = ask(sel)
        if a is None:
            return None, None
        answers.append(a)
        if n % 25 == 0:
            print('  %d of %d: %s -> %s' % (n + 1, len(questions), say[:50], {1: 'kept', 0: 'dropped', -1: 'open'}[a]))
    return questions, answers


def pages():
    """For each page: the elements' rules as the engine numbers them, and the files it needs beside it."""
    found = []
    for name in PAGE_TESTS:
        src = os.path.join(PROBE_DIR, name + '.html')
        if not os.path.isfile(src):
            print('gen_cssgolden: no %s (python -I -B -X utf8 engine/tools/gen_cssprobes.py)' % src)
            return None
        raw = open(src, 'rb').read()
        at = htmldiff.probe_offset(raw)
        # beside the page (as tools/cssdiff.py makes it): what it links and imports is found there
        copy = os.path.join(PROBE_DIR, name + '.fides-copy.html')
        with open(copy, 'wb') as h:
            h.write(htmldiff.copy_bytes(raw, rules=True, at=at))
        try:
            lines = chrome_lines(copy)
        finally:
            try:
                os.remove(copy)
            except OSError:
                pass
        if lines is None:
            return None
        # the rule lines are numbered by Chrome as they stand; the probe's elements are passed over
        els = []
        for l in lines:
            m = re.match(r'^(\d+) element (.*)$', l)
            if not m:
                continue
            if m.group(2).startswith('meta http-equiv="Content-Security-Policy"') or m.group(2).startswith('script data-fides="probe"'):
                continue
            at2 = l.rfind(' | rules:')
            els.append(l[at2 + 9:].strip() if at2 >= 0 else '')
        found.append((name, els))
        print('  %s: %d elements' % (name, len(els)))
    return found


def copy_fixtures():
    """The pages compared and the sheets they link and import, into tests/css/. A page is put
    there as Chrome read it — its addresses made dead — without the copy's two lines."""
    os.makedirs(FIXTURES, exist_ok=True)
    n = 0
    for dirpath, dirnames, filenames in os.walk(PROBE_DIR):
        rel = os.path.relpath(dirpath, PROBE_DIR)
        for f in filenames:
            if f.endswith('.fices-copy') or '.chromedom-probe' in f:
                continue
            page = f.endswith('.html') and rel == '.'
            if page and f[:-5] not in PAGE_TESTS:
                continue
            src = os.path.join(dirpath, f)
            dest = os.path.join(FIXTURES, rel, f) if rel != '.' else os.path.join(FIXTURES, f)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if page:
                with open(src, 'rb') as h:
                    raw = h.read()
                with open(dest, 'wb') as h:
                    h.write(htmldiff.dead_network(raw))
            else:
                shutil.copyfile(src, dest)
            n += 1
    return n


def main():
    only = None
    for x in sys.argv[1:]:
        if x.startswith('--only='):
            only = x[7:]
    if os.path.exists(OUT):
        text = open(OUT, encoding='utf-8').read()
    else:
        text = ''
    os.makedirs(WORK, exist_ok=True)
    if only in (None, 'selectors'):
        questions, answers = selectors()
        if questions is None:
            return 2
    else:
        questions, answers = None, None
    if only in (None, 'pages'):
        found = pages()
        if found is None:
            return 2
        n = copy_fixtures()
        print('  %d files in %s' % (n, FIXTURES))
    else:
        found = None
    out = ['// engine/tests/css_golden.fd — Chrome\'s answers about selectors, for tests/css_checks.fd\n'
           '// to hold the reader of selectors to without Chrome.\n'
           '// GENERATED by tools/gen_cssgolden.py: do not edit.\n'
           '//\n'
           '// selector(i) is asked of Chrome alone, one page each: its rule, then a rule `div`.\n'
           '// answer(i): 1 its rule stands (kept); 0 the div\'s stands and not its (dropped);\n'
           '// -1 nothing stands after it (a block left open: the rest of the sheet is in it).\n'
           '// The forms of An+B are asked in li:nth-child().\n'
           '// page_file(i) is a page of tests/css/ (as Chrome read it: its addresses made dead);\n'
           '// page_<name>_elements(): how many elements it has (the copy\'s own two are not kept);\n'
           '// page_<name>_rules(k): the numbers of the style rules Chrome says its element k meets,\n'
           '// as build/cssmatch.exe numbers them (none: "").\n'
           '// Chrome 158.0.8127.90, December 22, 2026.\n'
           'module css_golden;\n\n']
    if questions is not None:
        out.append('pub const SELECTORS: i64 = %d;\n\n' % len(questions))
        out.append('// 1 kept, 0 dropped, - open\npub const ANSWERS: str = "%s";\n\n' % ''.join({1: '1', 0: '0', -1: '-'}[a] for a in answers))
        out.append('pub fn selector(i: i64) -> str {\n')
        for n, (sel, _) in enumerate(questions):
            out.append('    if i == %d {\n        return %s;\n    }\n' % (n, literal(sel)))
        out.append('    return "";\n}\n\n')
    if found is not None:
        out.append('pub const PAGES: i64 = %d;\n\n' % len(found))
        out.append('pub fn page_file(i: i64) -> str {\n')
        for n, (name, _) in enumerate(found):
            out.append('    if i == %d {\n        return %s;\n    }\n' % (n, literal('tests/css/%s.html' % name)))
        out.append('    return "";\n}\n\n')
        for n, (name, els) in enumerate(found):
            out.append('// %s\npub fn page_%s_elements() -> i64 {\n    return %d;\n}\n\n' % (name, name, len(els)))
            out.append('pub fn page_%s_rules(k: i64) -> str {\n' % name)
            for k, rules in enumerate(els):
                out.append('    if k == %d {\n        return %s;\n    }\n' % (k, literal(rules)))
            out.append('    return "?";\n}\n\n')
    with open(OUT, 'w', encoding='utf-8', newline='\n') as h:
        h.write(''.join(out))
    print('css_golden.fd: %s written (%d characters)' % (OUT, sum(len(x) for x in out)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
