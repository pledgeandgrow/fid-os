#!/usr/bin/env python3
# command-list.py — the commands of filecmds.fd, read from the source
#
# kernel/filecmds.fd's filecmds_dispatch() is asked before the shell's own
# chain, so every word it recognises is a command of the shell, and one that
# hides a command of the same name further down the chain. This reads the
# dispatch and pairs each word with the function it calls, the module that
# defines that function and the function's length in lines.
#
#   python3 scripts/command-list.py              the table
#   python3 scripts/command-list.py --words      one word per line, in order
#   python3 scripts/command-list.py --check docs/command-reference.md
#                                                which words the document does
#                                                not mention between backticks,
#                                                and which of the kernel's own
#                                                commands are hidden by one
#
# It reads only kernel/filecmds.fd, kernel/shell.fd and the function heads of
# kernel/*.fd; it changes nothing.

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def functions():
    """name -> (module, length in lines): the last definition wins, as `use`
    order would make ambiguous a name defined twice"""
    out = {}
    for path in glob.glob(os.path.join(ROOT, "kernel", "*.fd")):
        module = os.path.basename(path)[:-3]
        lines = read(path).split("\n")
        for i, line in enumerate(lines):
            m = re.match(r"^(?:pub )?fn (\w+)\(", line)
            if m:
                j = i
                while j < len(lines) and lines[j] != "}":
                    j += 1
                out[m.group(1)] = (module, j - i + 1)
    return out


def entries():
    """[(word, function, module, lines)] in the order the dispatch tests them"""
    source = read(os.path.join(ROOT, "kernel", "filecmds.fd"))
    body = source[source.index("pub fn filecmds_dispatch"):]
    defs = functions()
    token = re.compile(r'fc_is\(0, "([^"]+)" as i64\)|\b(cmd_\w+|fc_\w+)\(')
    rows, pending = [], []
    for t in token.finditer(body):
        if t.group(1):
            pending.append(t.group(1).strip())
        elif pending:
            fn = t.group(2)
            module, length = defs.get(fn, ("?", 0))
            for word in pending:
                rows.append((word, fn, module, length))
            pending = []
    return rows


def kernel_words():
    """The shell's own commands: each `// "name"` of its chain and the first
    word of each line of its help text"""
    shell = read(os.path.join(ROOT, "kernel", "shell.fd"))
    words = set(re.findall(r'// "([a-z0-9 /]+)"', shell))
    for m in re.finditer(r'const COMMANDS_\d: str = "(.*?)";', shell, re.S):
        for line in m.group(1).split("\\n"):
            first = line.split(" ")[0]
            if first:
                words.add(first)
    return words


def main(argv):
    rows = entries()
    if "--words" in argv:
        for word, _, _, _ in rows:
            print(word)
        return 0
    if "--check" in argv:
        doc = read(argv[argv.index("--check") + 1])
        own = kernel_words()
        missing = [w for w, _, _, _ in rows if "`%s`" % w not in doc]
        hidden = sorted({w for w, _, _, _ in rows if w in own})
        print("entries in filecmds_dispatch:", len(rows))
        print("not mentioned between backticks in the document:", missing)
        print("hiding a command of the kernel's own:", hidden)
        print("calls to a function that is not defined:", [r for r in rows if r[2] == "?"])
        return 1 if missing else 0
    print("| Command | Function | Module | Lines |")
    print("|---------|----------|--------|------:|")
    for word, fn, module, length in rows:
        print("| `%s` | `%s` | `%s` | %d |" % (word, fn, module, length))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
