#!/usr/bin/env python3
# capability-audit.py — what each kernel module may touch, and what it touches
#
# kernel/shell.fd's `use x with { ... };` lines say which hardware a module may
# touch itself (Port, PhysMem, Irq, Paging: checked by the compiler, as
# compiler-patch/0001-hardware-capabilities.patch says). This reads them, then
# counts in each module the calls that need each one, by the compiler's own
# list:
#
#   Port      p_inb p_inw p_inl p_outb p_outw p_outl
#   Irq       p_cli p_sti p_lidt p_idt_set_entry
#   Paging    p_cr0_write p_cr3_write p_cr4_write p_invlpg p_page_map p_page_unmap
#   PhysMem   p_mem_* p_phys_* p_volatile_*
#
# p_hlt needs none and is counted on its own. The entry module (shell.fd) is
# allowed whatever it grants, by the compiler's rule, and is not listed.
#
#   python3 scripts/capability-audit.py              the table, and a line for
#                                                   each module granted what
#                                                   it never calls
#   python3 scripts/capability-audit.py --memory a b lists, for the modules
#                                                   named, every direct memory
#                                                   access and how many of them
#                                                   read the typed line, the
#                                                   file reference or the shared
#                                                   scratch area
#   python3 scripts/capability-audit.py --check    the hole only shrinks: fails
#                                                   when a module holds the
#                                                   memory grant and is not in
#                                                   scripts/physmem-grants.txt,
#                                                   and when a name is there
#                                                   whose module lost it (then
#                                                   strike it). Run by every
#                                                   kernel build.
#   python3 scripts/capability-audit.py --write    writes that list as the
#                                                   tree is (after a grant was
#                                                   taken back)
#
# It reads only (but for --write, which writes the one list); it changes nothing
# else. Comment lines are not counted.

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KEPT = os.path.join(HERE, "physmem-grants.txt")

KINDS = {
    "Port": re.compile(r"\bp_(?:in|out)[bwl]\("),
    "Irq": re.compile(r"\bp_(?:cli|sti|lidt|idt_set_entry)\("),
    "Paging": re.compile(r"\bp_(?:cr0_write|cr3_write|cr4_write|invlpg|page_map|page_unmap)\("),
    "PhysMem": re.compile(r"\bp_(?:mem|phys|volatile)_\w*\("),
}
HLT = re.compile(r"\bp_hlt\(")
RAW = {
    "INPUT_BUF_ADDR": re.compile(r"\bINPUT_BUF_ADDR\b"),
    "LM_FS_REF": re.compile(r"\bLM_FS_REF\b"),
    "LM_GAME_SCRATCH": re.compile(r"\bLM_GAME_SCRATCH\b"),
}


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def code(path):
    """The module without its comments"""
    out = []
    for line in read(path).split("\n"):
        cut = len(line)
        q = None
        for i, c in enumerate(line):
            if q:
                if c == q:
                    q = None
            elif c in "\"'":
                q = c
            elif line.startswith("//", i):
                cut = i
                break
        out.append(line[:cut])
    return "\n".join(out)


def grants():
    shell = read(os.path.join(ROOT, "kernel", "shell.fd"))
    out = {}
    for m in re.finditer(r"^use (\w+) with \{([^}]*)\};", shell, re.M):
        out[m.group(1)] = [c.strip() for c in m.group(2).split(",") if c.strip()]
    return out


def with_memory():
    """The modules that hold the memory grant, sorted"""
    return sorted(n for n, caps in grants().items() if "PhysMem" in caps)


def kept():
    """The names in the kept list (one a line; from `#` to the end of a line is a comment)"""
    out = []
    for line in read(KEPT).split("\n"):
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def check(write):
    """The hole only shrinks: a module may lose the memory grant, never gain it"""
    have = with_memory()
    if write:
        with open(KEPT, "w", encoding="utf-8", newline="\n") as f:
            f.write(KEPT_HEAD % len(have))
            f.write("".join(n + "\n" for n in have))
        print("%s: %d names written" % (os.path.relpath(KEPT, ROOT), len(have)))
        return 0
    if not os.path.exists(KEPT):
        print("capability-audit: no %s (python3 scripts/capability-audit.py --write once)" % os.path.relpath(KEPT, ROOT))
        return 1
    was = kept()
    gained = sorted(set(have) - set(was))
    freed = sorted(set(was) - set(have))
    twice = sorted(set(n for n in was if was.count(n) > 1))
    for n in gained:
        print("capability-audit: `%s` holds the memory grant and is not in the kept list: it was given since the list "
              "was written (docs/fractal-vision.md says why a module is not to be given it)" % n)
    for n in freed:
        print("capability-audit: `%s` no longer holds the memory grant: strike it from %s (--write does)" % (
            n, os.path.relpath(KEPT, ROOT).replace(os.sep, "/")))
    for n in twice:
        print("capability-audit: `%s` is named twice in the kept list" % n)
    print("modules with the memory grant: %d; the kept list: %d" % (len(have), len(set(was))))
    return 1 if gained or freed or twice else 0


KEPT_HEAD = """\
# scripts/physmem-grants.txt — the kernel modules that hold the memory grant
# (PhysMem: the builtins p_mem_*, p_phys_*, p_volatile_*, with which a module
# writes any address).
#
# The grant is to be taken back, module by module, and never given:
#   python3 scripts/capability-audit.py --check
# (run by every kernel build) fails when a module holds it that is not named
# here, and when a name is here whose module no longer holds it (then the name
# is struck: --write writes the list as the tree is). A new module that needs
# raw memory is a decision, not a default: say so before adding its name.
#
# The first list: %d names, December 23, 2026. The order of work and what
# replaces what: docs/fractal-vision.md.
"""


# An array that belongs to a module (`var name: [i64; 5] = [...]` outside a
# function) is built on the stack of the kernel's start, and the name keeps its
# address: once the start has returned, others write over it. (Found December
# 25, 2026.) A place of kernel/layout.fd is used instead.
ARRAY = re.compile(r"^(?:pub )?var (\w+)\s*:\s*\[", re.M)


def arrays():
    bad = 0
    for p in sorted(glob.glob(os.path.join(ROOT, "kernel", "*.fd"))):
        for m in ARRAY.finditer(code(p)):
            print("capability-audit: %s: `%s` is an array that belongs to a module: its place is on the "
                  "stack of the kernel's start, which others write over; give it one in kernel/layout.fd" % (
                      os.path.basename(p), m.group(1)))
            bad = 1
    return bad


def main(argv):
    g = grants()
    modules = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "kernel", "*.fd")))
    if "--check" in argv:
        return check(False) | arrays()
    if "--write" in argv:
        return check(True)
    if "--memory" in argv:
        names = argv[argv.index("--memory") + 1:]
        print("| Module | Memory accesses | Of the typed line | Of the file reference | Of the scratch area |")
        print("|--------|----------------:|------------------:|----------------------:|--------------------:|")
        for name in names:
            c = code(os.path.join(ROOT, "kernel", name + ".fd"))
            total = len(KINDS["PhysMem"].findall(c))
            line = sum(len(RAW[k].findall(c)) for k in ("INPUT_BUF_ADDR",))
            ref = len(RAW["LM_FS_REF"].findall(c))
            scratch = len(RAW["LM_GAME_SCRATCH"].findall(c))
            print("| `%s` | %d | %d | %d | %d |" % (name, total, line, ref, scratch))
        return 0
    unused = []
    print("| Module | Granted | Port calls | Memory calls | Irq calls | Paging calls | hlt |")
    print("|--------|---------|-----------:|--------------:|----------:|-------------:|----:|")
    for name in modules:
        c = code(os.path.join(ROOT, "kernel", name + ".fd"))
        have = g.get(name)
        if have is None:
            if re.search(r"^module (shell|minimal);", c, re.M):
                continue            # an entry module: it grants, it is not granted to
            have = []
        uses = {k: len(r.findall(c)) for k, r in KINDS.items()}
        print("| `%s` | %s | %d | %d | %d | %d | %d |" % (
            name, ", ".join(have) if have else "nothing",
            uses["Port"], uses["PhysMem"], uses["Irq"], uses["Paging"], len(HLT.findall(c))))
        for cap in have:
            if uses.get(cap, 0) == 0:
                unused.append((name, cap))
    print()
    print("modules with a grant: %d | granted a capability they never call: %d" % (
        sum(1 for n in modules if g.get(n)), len(unused)))
    for name, cap in unused:
        print("  %-12s holds %-7s and calls nothing that needs it" % (name, cap))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
