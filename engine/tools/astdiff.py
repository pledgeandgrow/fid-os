# astdiff.py — does the parser make of each file of the corpus what the
# references make of it?
#
#   python -I -B engine/tools/astdiff.py <engine root> <acorn.mjs or ""> <corpus file or dir>... [--show=N] [--has=text]
#   python -I -B -X utf8 engine/tools/astdiff.py . "" <a directory of installed JavaScript> --host --max=N
#
# Three read each file. Node (V8) says whether it is JavaScript at all
# (tools/nodepos.js); acorn's ESTree tree is the reference's (tools/astref.js);
# the parser's is build/parsedump.exe (engine/tools/parsedump.fd). Both
# references are installed on the host by other software: nothing is downloaded.
#
#   Node refuses the file: the parser must refuse it too. (Where is not compared:
#     the places differ by design.)
#   Node reads it: the parser must read it; and where acorn reads it too, the
#     trees must be the same, line for line. Where acorn cannot read what Node
#     reads (a form newer than acorn), that is said apart and is no fault.
#
# A file whose name begins with m_ (or ends with .mjs) is a module.
#   --max=N   of a directory, N files spread evenly over it (a host corpus
#             has a thousand; the lexer's comparison has the same option)
# Exit 0 when every file agrees.
import os
import subprocess
import sys

ACORN_DEFAULT = r'C:\Users\pledg\AppData\Local\Programs\Antigravity IDE\resources\app\node_modules\acorn\dist\acorn.mjs'


def node_verdict(nodepos, src, mode, work):
    r = subprocess.run(['node', nodepos, src, mode, work], capture_output=True, text=True, errors='replace')
    first = r.stdout.split('\n')[0]
    if first == 'ok':
        return True, ''
    p = first.split(' ', 2)
    return False, (p[2] if len(p) > 2 else first)


def read_lines(path):
    with open(path, encoding='utf-8', errors='replace') as h:
        return h.read().split('\n')


def parse_dump(exe, src, mode, out_path):
    with open(out_path, 'w', encoding='utf-8', newline='\n') as out:
        subprocess.run([exe, src, mode], stdout=out, stderr=subprocess.DEVNULL, timeout=600)
    return read_lines(out_path)


def acorn_tree(astref, acorn, src, mode, path):
    with open(path, 'w', encoding='utf-8', newline='\n') as out:
        subprocess.run(['node', astref, acorn, src, mode], stdout=out, stderr=subprocess.DEVNULL, timeout=600)
    return [l for l in read_lines(path) if l != '']


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        print(__doc__)
        return 2
    where, acorn = a[0], a[1]
    if not os.path.exists(acorn):
        acorn = ACORN_DEFAULT
    files = []
    show = 6
    has = ''
    most = 0
    host = False
    for x in a[2:]:
        if x.startswith('--show='):
            show = int(x[7:])
        elif x.startswith('--has='):
            has = x[6:]
        elif x.startswith('--max='):
            most = int(x[6:])
        elif x == '--host':
            # the JavaScript other software installed: the mode of each file is
            # found, not claimed by its name
            host = True
        elif os.path.isdir(x):
            base = len(files)
            for root, _, names in os.walk(x):
                for n in sorted(names):
                    if n.endswith('.js') or n.endswith('.mjs') or n.endswith('.cjs'):
                        files.append(os.path.join(root, n))
            if most and len(files) - base > most:
                step = (len(files) - base) / float(most)
                files = files[:base] + [files[base + int(k * step)] for k in range(most)]
        else:
            files.append(x)
    if has:
        files = [f for f in files if has in f]
    build = os.path.join(where, 'build', 'ast')
    os.makedirs(build, exist_ok=True)
    exe = os.path.join(where, 'build', 'parsedump.exe')
    if not os.path.exists(exe):
        print('build parsedump first: python -I -B engine/tools/buildtool.py <fid.exe> engine parsedump')
        return 2
    astref = os.path.join(where, 'tools', 'astref.js')
    nodepos = os.path.join(where, 'tools', 'nodepos.js')

    bad_files = 0
    total_lines = 0
    refused = 0
    beyond = 0
    for i, f in enumerate(files):
        name = 'f%06d' % i
        named = os.path.basename(f).startswith('m_') or f.endswith('.mjs')
        mode = 'module' if named else 'script'
        rel = os.path.relpath(f, where)
        work = os.path.join(build, name + '.mjs')
        ref = None
        if host and not named:
            # The mode is found for the file, as nothing in its name says it:
            # V8 (Node 22 and later) reads a file written as a module whatever
            # its name says, so its verdict does not say which it is; acorn's
            # parser does (it reads the file in one mode at most)
            node_ok, nmsg = node_verdict(nodepos, f, 'script', work)
            if not node_ok:
                node_ok, nmsg = node_verdict(nodepos, f, 'module', work)
            if node_ok:
                ref = acorn_tree(astref, acorn, f, 'script', os.path.join(build, name + '.ref'))
                if ref and ref[0].startswith('error '):
                    ref2 = acorn_tree(astref, acorn, f, 'module', os.path.join(build, name + '.ref2'))
                    if not (ref2 and ref2[0].startswith('error ')):
                        mode, ref = 'module', ref2
        else:
            node_ok, nmsg = node_verdict(nodepos, f, mode, work)
        mine = parse_dump(exe, f, mode, os.path.join(build, name + '.mine'))
        mine_err = [l for l in mine if l.startswith('error ')]
        if not node_ok:
            refused += 1
            if not mine_err:
                bad_files += 1
                print('%s: Node refuses it (%s); the parser reads it' % (rel, nmsg[:90]))
            continue
        if mine_err:
            bad_files += 1
            print('%s: the parser refuses it (%s); Node reads it' % (rel, mine_err[0][:90]))
            continue
        if ref is None:
            ref = acorn_tree(astref, acorn, f, mode, os.path.join(build, name + '.ref'))
        mine = [l for l in mine if l != '']
        if ref and ref[0].startswith('error '):
            # acorn cannot read what Node reads
            beyond += 1
            continue
        total_lines += len(ref)
        if len(ref) != len(mine) or ref != mine:
            bad_files += 1
            shown = 0
            for j in range(max(len(ref), len(mine))):
                r = ref[j] if j < len(ref) else '<none>'
                m = mine[j] if j < len(mine) else '<none>'
                if r != m:
                    print('%s: line %d\n    acorn : %s\n    parser: %s' % (rel, j + 1, r[:150], m[:150]))
                    shown += 1
                    if shown >= show:
                        break
    print('%d files (%d Node refuses, %d beyond acorn), %d lines of tree held against acorn; %d files differ'
          % (len(files), refused, beyond, total_lines, bad_files))
    return 0 if bad_files == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
