# pagesuite.py — the page layer's HTML reader against Chrome on every page of
# its corpus, in one command: the rule pages written by hand
# (engine/tests/page), the document types (tools/gen_doctypes.py), the probe
# pages (tools/gen_pageprobes.py; some with Chrome's probe in the head, the
# ones that ask of a token met before the html element is made with it at the
# end of the page), and, when directories are named, the pages in them (the
# real pages of the host).
#
#   python -I -B -X utf8 engine/tools/pagesuite.py [<directory or page.html>...]
#
# tools/htmldiff.py does the comparison of each set; here the pages are made
# and the sums gathered. Exit 0 when every line of every page is Chrome's.
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(cmd, env=None):
    return subprocess.run(cmd, capture_output=True, text=True, errors='replace', env=env, timeout=3600)


def gen(name):
    r = run([sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(HERE, name), ROOT + os.sep + 'build'])
    line = (r.stdout + r.stderr).strip().splitlines()
    print('  %s' % (line[-1] if line else '%s: nothing said' % name))
    return r.returncode


def diff(pages, at_end):
    env = dict(os.environ)
    if at_end:
        env['FIDES_PROBE'] = 'end'
    else:
        env.pop('FIDES_PROBE', None)
    r = run([sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(HERE, 'htmldiff.py')] + pages + ['--quiet'], env)
    out = r.stdout
    bad = [line.split()[0] for line in out.splitlines()
           if 'DIFFERS' in line or 'Chrome gave no lines' in line or 'the reader failed' in line or 'not held' in line]
    last = out.strip().splitlines()[-1] if out.strip() else ''
    try:
        parts = last.replace('page(s), ', ' ').replace(' differ;', ' ').split()
        n, differ, lines = int(parts[0]), int(parts[1]), int(parts[2])
    except (IndexError, ValueError):
        n, differ, lines = len(pages), len(pages) or 1, 0
    return n, differ, lines, bad, out


def pages_of(where):
    if os.path.isdir(where):
        return [os.path.join(where, f) for f in sorted(os.listdir(where)) if f.lower().endswith(('.html', '.htm'))]
    return [where]


def main():
    if not os.path.exists(os.path.join(ROOT, 'build', 'htmldump.exe')):
        print('pagesuite: no build/htmldump.exe (python -I -B engine/tools/buildtool.py <fid.exe> engine htmldump)')
        return 2
    print('the pages are made:')
    if gen('gen_doctypes.py') != 0 or gen('gen_pageprobes.py') != 0:
        print('pagesuite: a generator failed')
        return 2
    sets = [
        ('the rule pages', os.path.join(ROOT, 'tests', 'page'), False),
        ('the document types', os.path.join(ROOT, 'build', 'page-doctype'), False),
        ('the probes, the probe in the head', os.path.join(ROOT, 'build', 'page-probe'), False),
        ('the probes, the probe at the end', os.path.join(ROOT, 'build', 'page-probe-end'), True),
    ]
    for x in sys.argv[1:]:
        sets.append((x, x, False))
    total = bad_total = lines_total = 0
    for name, where, at_end in sets:
        pages = pages_of(where)
        if not pages:
            print('%-36s no pages' % name[:36])
            continue
        n, differ, lines, bad, out = diff(pages, at_end)
        total += n
        bad_total += differ
        lines_total += lines
        print('%-36s %4d pages, %3d differ, %6d lines %s' % (name[:36], n, differ, lines, ' '.join(os.path.basename(b) for b in bad)[:300]))
        if differ and not os.environ.get('QUIET'):
            print('\n'.join('    ' + line for line in out.splitlines() if line.startswith(('@@', ' ')) or 'DIFFERS' in line)[:3000])
    print('in all: %d pages, %d differ; %d lines compared' % (total, bad_total, lines_total))
    return 0 if bad_total == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
