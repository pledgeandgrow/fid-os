# lexdiff.py — does the lexer make of each file of the corpus what the references
# make of it, token for token?
#
#   python -I -B engine/tools/lexdiff.py <engine root> <acorn.mjs or ""> <corpus file or dir>... [--show=N] [--has=text]
#   python -I -B engine/tools/lexdiff.py . "" <a directory of installed JavaScript> --host [--max=N]
#
# Two references, both installed on the host by other software (nothing is
# downloaded): acorn, for the tokens — tools/lexref.js has its PARSER read the
# file — and Node, which is V8, for the verdict — tools/nodepos.js has it
# compile the file. Where the two differ, V8 is the authority on whether a
# file is JavaScript at all.
#
# The name of a file says what it is (tools/gen_lex_corpus.py writes most):
#   x_  a LEXICAL error: Node refuses the file, and so does acorn's tokenizer.
#       The lexer must stop, in the token acorn's tokenizer was reading;
#   s_  a parser's refusal: Node refuses the file, acorn's tokenizer reads on.
#       The lexer reads on (no error); its tokens begin with acorn's parser's;
#   z_  what Node reads and acorn reads otherwise (/ab/ then a new line and g:
#       V8 one pattern with the flag g, acorn two statements): the lexer reads
#       it to its end as V8 does, and its tokens are not held against acorn's;
#   m_  a module (m_x_ and m_s_: the same in a module).
# For the others Node reads the file, acorn's parser reads it to the end, and
# the lexer's tokens are acorn's, to the end of the file.
# Every file is read four ways, and the name is a claim that is checked too.
# A template not ended is the one fault V8 says of elsewhere than acorn: at
# the end of the file ("Unexpected end of input"), and so does the lexer.
#
# Exit 0 when every file agrees.
import os
import re
import subprocess
import sys

ACORN_DEFAULT = r'C:\Users\pledg\AppData\Local\Programs\Antigravity IDE\resources\app\node_modules\acorn\dist\acorn.mjs'
RESERVED = {'break', 'case', 'catch', 'class', 'const', 'continue', 'debugger', 'default', 'delete', 'do', 'else', 'enum', 'export',
            'extends', 'false', 'finally', 'for', 'function', 'if', 'import', 'in', 'instanceof', 'new', 'null', 'return', 'super',
            'switch', 'this', 'throw', 'true', 'try', 'typeof', 'var', 'void', 'while', 'with'}
# Where acorn's tokenizer alone stops, and the lexer rightly goes on:
#   an escaped keyword (the lexer flags it; the parser says where it is wrong),
#   a strict code's octal (the lexer does not know the mode; the parser does),
#   a pattern's own faults (V8 reads the pattern when the pattern is first run,
#   not when the file is compiled; the pattern's reader says them).
EXCLUDED = re.compile(r'Escape sequence in keyword|strict|Invalid regular expression:')
# The probes of strict code are named so (tools/gen_lex_corpus.py): acorn's
# tokenizer alone is strict from a "use strict" at the start of the file, and
# refuses there what the lexer flags for the parser to refuse (octal escapes
# and numbers in strict code): the file says it is the parser's refusal.
STRICT_NAME = re.compile(r'_strict\.js$')


def norm(line):
    """A token line as one comparable tuple. The fourth field is the flags or
    the value: the kinds that carry a value (names, keywords, literals) tell
    which — a name may be called n."""
    parts = line.split(' ')
    start, end, kind = parts[0], parts[1], parts[2]
    rest = parts[3:]
    flags = ''
    value = ''
    if kind in RESERVED or kind in ('name', 'num', 'string', 'regexp', 'private', 'template', 'invalidTemplate'):
        if len(rest) >= 2:
            flags, value = rest[0], ' '.join(rest[1:])
        elif len(rest) == 1 and rest[0] != '':
            if rest[0] in ('n', 'e', 'ne') and kind in RESERVED:
                flags = rest[0]
            else:
                value = rest[0]
    elif rest:
        flags = rest[0]
    # a keyword after a dot: a name for acorn's parser, a keyword for the lexer
    if kind == 'name' and value in RESERVED:
        kind = value
    if kind == 'eof':
        # a line feed before the end of the file ends a statement anyhow
        flags = ''
    if kind == 'private':
        # acorn does not mark the escape of a private name's letter; the lexer does
        flags = flags.replace('e', '')
    return (int(start), int(end), ' '.join(x for x in (kind, flags, value) if x))


def read_tokens(path):
    """Every line as a tuple; an error line as ('error', offset, text)."""
    toks = []
    for line in open(path, encoding='utf-8', errors='replace').read().split('\n'):
        if not line:
            continue
        if line.startswith('error '):
            p = line.split()
            toks.append(('error', int(p[1]), ' '.join(p[2:])))
            break
        toks.append(norm(line.rstrip('\r')))
    return toks


def read_status(hints):
    """(where acorn stopped or None, where the token it was reading began or None, its message)"""
    with open(hints, encoding='utf-8', errors='replace') as h:
        first = h.readline().strip()
        second = h.readline().strip()
    message = second[4:] if second.startswith('msg ') else ''
    if first.startswith('bad'):
        p = first.split()
        start = int(p[2]) if len(p) > 2 else -1
        return int(p[1]), (None if start < 0 else start), message
    return None, None, ''


def kind_of(path):
    """(mode, kind) from the file's name: m_ or .mjs a module; x_, s_, z_ as above; else plain."""
    base = os.path.basename(path)
    mode = 'module' if base.endswith('.mjs') else 'script'
    kind = 'plain'
    if base.startswith('m_'):
        mode = 'module'
        base = base[2:]
    for k in ('x', 's', 'z'):
        if base.startswith(k + '_'):
            kind = k
    return mode, kind


def host_run(files, roots, acorn, build, exe, lexref, nodepos, show):
    """The files JavaScript already installed on the host has (nothing is
    downloaded): the same three readings, with the mode found for each file,
    and no claim from a name. Node's word is whether the file is JavaScript
    at all; acorn's parser gives the tokens as far as it reads; the lexer's
    tokens must be acorn's as far as acorn reads, and the lexer must not stop
    before the place acorn does. A file neither reads is counted and its
    beginning is held all the same."""
    def run_js(src, out, hints, mode):
        subprocess.run(['node', lexref, acorn, src, out, hints, mode, 'parse'], capture_output=True, text=True, errors='replace')

    def run_node(src, mode, work):
        r = subprocess.run(['node', nodepos, src, mode, work], capture_output=True, text=True, errors='replace')
        first = r.stdout.split('\n')[0]
        if first == 'ok':
            return None, ''
        p = first.split(' ', 2)
        return (int(p[1]) if len(p) > 1 else -1), (p[2] if len(p) > 2 else first)

    def run_lex(src, hints, mode, out_path):
        with open(out_path, 'w', encoding='utf-8', newline='\n') as out:
            subprocess.run([exe, src, hints, mode], stdout=out, stderr=subprocess.DEVNULL)
        return read_tokens(out_path)

    bad_files = 0
    total_tokens = 0
    stat = {'node': 0, 'acorn': 0, 'both': 0, 'neither': 0}
    for i, f in enumerate(files):
        name = 'f%05d' % i
        ref = os.path.join(build, name + '.ref')
        hints = os.path.join(build, name + '.hints')
        ref2 = os.path.join(build, name + '.ref2')
        hints2 = os.path.join(build, name + '.hints2')
        mine = os.path.join(build, name + '.mine')
        problems = []

        # 1. Node: the file is JavaScript if V8 compiles it as a script or as a module
        mode = 'module' if f.endswith('.mjs') else 'script'
        npos, nmsg = run_node(f, mode, os.path.join(build, name + '.nodepos.mjs'))
        if npos is not None and mode == 'script':
            npos2, nmsg2 = run_node(f, 'module', os.path.join(build, name + '.nodepos.mjs'))
            if npos2 is None:
                mode, npos, nmsg = 'module', None, ''
        node_ok = npos is None

        # 2. acorn's parser: the mode that reads further
        run_js(f, ref, hints, mode)
        r = read_tokens(ref)
        ppos, _, pmsg = read_status(hints)
        if ppos is not None and mode == 'script':
            run_js(f, ref2, hints2, 'module')
            r2 = read_tokens(ref2)
            ppos2, _, pmsg2 = read_status(hints2)
            if ppos2 is None or ppos2 > ppos:
                mode, r, ppos, pmsg, hints = 'module', r2, ppos2, pmsg2, hints2
        acorn_ok = ppos is None
        if node_ok and acorn_ok:
            stat['both'] += 1
        elif node_ok:
            stat['node'] += 1
        elif acorn_ok:
            stat['acorn'] += 1
        else:
            stat['neither'] += 1

        # 3. the lexer, with the hints of acorn's parser as far as it read
        m = run_lex(f, hints, mode, mine)
        err = [t for t in m if t[0] == 'error']
        if err and (acorn_ok or ppos > err[0][1]):
            problems.append('the lexer stops at %d (%s) where acorn reads on' % (err[0][1], err[0][2]))

        # 4. token for token, as far as acorn read
        for j, rt in enumerate(r):
            mt = m[j] if j < len(m) else None
            if mt != rt:
                at = rt[0]
                problems.append('token %d (at %d): acorn %s / lexer %s%s' % (
                    j + 1, at, rt[2], mt[2] if mt else 'nothing', '' if acorn_ok else ' (acorn stops at %d: %s)' % (ppos, pmsg)))
                break
        total_tokens += len(r)
        if problems:
            bad_files += 1
            for p in problems[:show]:
                print('%s: %s' % (os.path.relpath(f, roots[f]), p))
    print('%d files: Node and acorn read %d, Node alone %d, acorn alone %d, neither %d; %d tokens held against acorn; %d files differ'
          % (len(files), stat['both'], stat['node'], stat['acorn'], stat['neither'], total_tokens, bad_files))
    return 0 if bad_files == 0 else 1


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        print(__doc__)
        return 2
    # a name of the corpus may hold any character (names.js has mathematical letters)
    sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    where, acorn = a[0], a[1]
    if not os.path.exists(acorn):
        acorn = ACORN_DEFAULT
    files = []
    roots = {}
    show = 6
    has = ''
    host = False
    most = 0
    for x in a[2:]:
        if x.startswith('--show='):
            show = int(x[7:])
        elif x.startswith('--has='):
            has = x[6:]
        elif x == '--host':
            host = True
        elif x.startswith('--max='):
            most = int(x[6:])
        elif os.path.isdir(x):
            base = len(files)
            for root, _, names in os.walk(x):
                for n in sorted(names):
                    if n.endswith('.js') or n.endswith('.mjs') or (host and n.endswith('.cjs')):
                        files.append(os.path.join(root, n))
            if most and len(files) - base > most:
                step = (len(files) - base) / float(most)
                files = files[:base] + [files[base + int(k * step)] for k in range(most)]
            for f in files[base:]:
                roots[f] = os.path.dirname(os.path.abspath(x))
        else:
            files.append(x)
            roots[x] = os.path.dirname(os.path.abspath(x))
    if has:
        files = [f for f in files if has in f]
    build = os.path.join(where, 'build', 'lex')
    os.makedirs(build, exist_ok=True)
    exe = os.path.join(where, 'build', 'lexdump.exe')
    if not os.path.exists(exe):
        print('build lexdump first: python -I -B engine/tools/buildtool.py <fid.exe> engine lexdump')
        return 2
    lexref = os.path.join(where, 'tools', 'lexref.js')
    nodepos = os.path.join(where, 'tools', 'nodepos.js')
    if host:
        return host_run(files, roots, acorn, build, exe, lexref, nodepos, show)

    def run_js(src, out, hints, mode, how):
        subprocess.run(['node', lexref, acorn, src, out, hints, mode, how], capture_output=True, text=True, errors='replace')

    def run_node(src, mode, work):
        """(where Node refused the file or None, its message)"""
        r = subprocess.run(['node', nodepos, src, mode, work], capture_output=True, text=True, errors='replace')
        first = r.stdout.split('\n')[0]
        if first == 'ok':
            return None, ''
        p = first.split(' ', 2)
        return (int(p[1]) if len(p) > 1 else -1), (p[2] if len(p) > 2 else first)

    def run_lex(src, hints, mode, out_path):
        with open(out_path, 'w', encoding='utf-8', newline='\n') as out:
            subprocess.run([exe, src, hints, mode], stdout=out, stderr=subprocess.DEVNULL)
        return read_tokens(out_path)

    bad_files = 0
    total_tokens = 0
    counts = {'x': 0, 's': 0, 'z': 0, 'plain': 0}
    for i, f in enumerate(files):
        name = 'f%05d' % i
        ref = os.path.join(build, name + '.ref')
        hints = os.path.join(build, name + '.hints')
        mine = os.path.join(build, name + '.mine')
        tok_ref = os.path.join(build, name + '.tokref')
        tok_hints = os.path.join(build, name + '.tokhints')
        mode, kind = kind_of(f)
        rel = os.path.relpath(f, where)
        counts[kind] += 1
        problems = []

        # 1. the verdict: V8 compiles the file or does not, as the name says
        npos, nmsg = run_node(f, mode, os.path.join(build, name + '.nodepos.mjs'))
        if (npos is None) != (kind in ('plain', 'z')):
            problems.append(('Node reads a file named %s_' % kind) if npos is None
                            else 'Node refuses it at %d: %s' % (npos, nmsg))

        # 2. acorn's parser: its tokens and its hints
        run_js(f, ref, hints, mode, 'parse')
        r = read_tokens(ref)
        ppos, _, pmsg = read_status(hints)
        if not r and not (kind == 'x' and ppos == 0):
            # (`<!--` at the start of a module: acorn's tokenizer refuses it
            # before a token is given, so a file named m_x_ may have none)
            bad_files += 1
            print('%s: acorn read nothing of the file' % rel)
            continue
        if ppos is not None and kind == 'plain':
            problems.append("acorn's parser stops at %d in a file read whole: %s" % (ppos, pmsg))
        if ppos is None and kind == 'x':
            problems.append("acorn's parser reads to the end a file named x_")

        # 3. acorn's tokenizer alone: where it stops is a lexical error, unless its message says otherwise
        run_js(f, tok_ref, tok_hints, mode, 'tokenizer')
        tpos, tstart, message = read_status(tok_hints)
        # acorn's tokenizer ALONE reads every slash as a pattern's where a pattern could begin: it
        # stops on a division that is none in a file Node reads whole. So its stop is a lexical
        # error only in a file named x_ (Node refuses it); in any other it counts only when Node
        # refuses the file and acorn's parser got no less far.
        tok_stops = tpos is not None and not EXCLUDED.search(message) and not STRICT_NAME.search(os.path.basename(f))
        if tok_stops and kind != 'x' and npos is not None and (ppos is None or ppos >= tpos):
            problems.append("a lexical error acorn's tokenizer sees (%s) in a file named %s_" % (message, kind))
        lex_stops = tok_stops and kind == 'x'
        by_parser = False
        if not lex_stops and kind == 'x' and ppos is not None and not EXCLUDED.search(pmsg):
            # a fault acorn's tokenizer alone does not see and V8's scanner refuses: <!-- or --> in a
            # module, a digit right after a number. Where acorn's parser stopped, in or at the token it was reading
            by_parser = True
            lex_stops = True
            use = hints
            tpos, tstart, message = ppos, None, pmsg
        unterminated = lex_stops and message.startswith('Unterminated template')
        if lex_stops:
            # the hints of the run that reached the fault (a pattern's places, as far as it read)
            use = tok_hints
        else:
            use = tok_hints if kind == 'z' else hints

        # 4. the lexer, with the hints of the run that reached the fault
        if lex_stops:
            if kind != 'x':
                problems.append("a lexical error acorn's tokenizer sees (%s) in a file named %s_" % (message, kind))
            m = run_lex(f, use, mode, mine)
            err = [t for t in m if t[0] == 'error']
            if unterminated:
                # V8 says "Unexpected end of input" at the end of the file; the lexer errs there too
                at_end = bool(err) and err[0][1] == os.path.getsize(f)
                if not at_end:
                    problems.append("a template not ended: the lexer %s, the end of the file is %d"
                                    % ('stops at %d (%s)' % (err[0][1], err[0][2]) if err else 'goes on', os.path.getsize(f)))
            elif by_parser:
                low = r[-1][0] - 1 if r else 0
                high = (r[-1][1] if r else 0) + 3
                if not err or not (low <= err[0][1] <= high):
                    problems.append("acorn's parser stops at %d (%s), acorn's tokenizer reads on; the lexer %s"
                                    % (ppos, message, 'stops at %d (%s)' % (err[0][1], err[0][2]) if err else 'goes on'))
            else:
                low = tstart - 1 if tstart is not None else 0
                if not err or not (low <= err[0][1] <= tpos):
                    where_lex = 'goes on' if not err else 'stops at %d (%s)' % (err[0][1], err[0][2])
                    problems.append("acorn's tokenizer stops at %s in a token from %s (%s); the lexer %s"
                                    % (tpos, tstart, message, where_lex))
        else:
            m = run_lex(f, use, mode, mine)
            err = [t for t in m if t[0] == 'error']
            if err:
                problems.append("the lexer stops at %d (%s) where acorn's tokenizer reads on" % (err[0][1], err[0][2]))

        # 5. token for token: acorn's parser's tokens are the beginning of the lexer's
        # (a template not ended: acorn gives the quote or the brace before the text it cannot read; the lexer gives none;
        #  a fault by_parser: acorn gives the token the lexer refuses, or the one before it)
        if unterminated and r and r[-1][2] in ('`', '}'):
            r = r[:-1]
        if by_parser and r and err and r[-1][0] <= err[0][1] <= r[-1][1]:
            r = r[:-1]
        for j, rt in enumerate(r if kind != 'z' else []):
            mt = m[j] if j < len(m) else None
            if mt != rt:
                problems.append('line %d: acorn %s / lexer %s' % (j + 1, rt[2], mt[2] if mt else 'nothing'))
                break
        total_tokens += len(r)
        if problems:
            bad_files += 1
            for p in problems[:show]:
                print('%s: %s' % (rel, p))
    print('%d files (%d a lexical error, %d a parser\'s refusal, %d beyond acorn, %d plain), %d tokens held against acorn; %d files differ'
          % (len(files), counts['x'], counts['s'], counts['z'], counts['plain'], total_tokens, bad_files))
    return 0 if bad_files == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
