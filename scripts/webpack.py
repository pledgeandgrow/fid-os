#!/usr/bin/env python3
"""webpack.py <tree> <WEBKIT.PAK> [NAME=VALUE ...]: the engine of the browser as
one file (kernel/pack.fd says how it is made).

The tree is a root as a Linux program sees it: /opt/webkit, /usr/lib, /etc,
/usr/share. Its links are followed here, inside the tree: the file has none.
The first line of the head is the program that is started, engine/fidesweb.c;
the others are its environment."""
import os
import struct
import sys

PROGRAM = "/opt/webkit/bin/fidesweb"
ENV = ["LD_LIBRARY_PATH=/opt/webkit/lib", "WEBKIT_EXEC_PATH=/opt/webkit/bin", "WEBKIT_INJECTED_BUNDLE_PATH=/opt/webkit/lib",
       "GIO_MODULE_DIR=/usr/lib/x86_64-linux-gnu/gio/modules", "LIBGL_ALWAYS_SOFTWARE=1", "XDG_RUNTIME_DIR=/tmp", "HOME=/tmp",
       "LANG=C.UTF-8", "PATH=/usr/bin", "JSC_useJIT=0"]


def real(root, path, depth=0):
    """Where `path` of the tree is, its links followed as inside the root."""
    if depth > 40:
        return None
    at = root
    parts = [p for p in path.split("/") if p]
    for i, p in enumerate(parts):
        if p == "..":
            at = os.path.dirname(at) if at != root else root
            continue
        at = os.path.join(at, p)
        if os.path.islink(at):
            to = os.readlink(at)
            here = "" if to.startswith("/") else os.path.relpath(os.path.dirname(at), root)
            return real(root, "/".join([here if here != "." else "", to] + parts[i + 1:]), depth + 1)
    return at if os.path.exists(at) else None


def main():
    root, out, more = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:]
    entries, names, dirs, files = [[0, 0, b"", 1]], bytearray(), {}, {}
    queue = [(0, root)]
    while queue:
        at, path = queue.pop(0)
        if path in dirs:                        # a folder with two names: the same children
            entries[at][0:2] = entries[dirs[path]][0:2]
            continue
        dirs[path] = at
        kids = []
        for n in os.listdir(path):
            r = real(root, os.path.relpath(os.path.join(path, n), root))
            if r and (os.path.isdir(r) or os.path.isfile(r)):
                kids.append((os.fsencode(n), r))
        kids.sort()
        entries[at][0:2] = [len(entries), len(kids)]
        for n, r in kids:
            entries.append([0, 0, n, 1 if os.path.isdir(r) else 0])
            if os.path.isdir(r):
                queue.append((len(entries) - 1, r))
            else:
                files.setdefault(r, []).append(len(entries) - 1)
    where = []
    for e in entries:
        where.append(len(names))
        names += e[2]
    at = (4096 + len(entries) * 32 + len(names) + 4095) & ~4095
    for r, who in files.items():
        size = os.path.getsize(r)
        for i in who:
            entries[i][0:2] = [at, size]
        files[r] = at
        at += (size + 4095) & ~4095
    keep = {l.split("=")[0]: l for l in ENV}
    keep.update({l.split("=")[0]: l for l in more})
    text = "\n".join([PROGRAM] + list(keep.values())).encode() + b"\n\0"
    head = struct.pack("<8sQQQQQ", b"FIDPAK1\0", len(entries), 4096, 4096 + len(entries) * 32, len(names), at).ljust(64, b"\0") + text
    if len(head) > 4095:
        sys.exit("webpack: the environment is too long")
    with open(out + ".new", "wb") as f:
        f.write(head.ljust(4096, b"\0"))
        for e, w in zip(entries, where):
            f.write(struct.pack("<QQQII", e[0], e[1], w, len(e[2]), e[3]))
        f.write(names)
        for r, a in files.items():
            f.seek(a)
            with open(r, "rb") as g:
                while True:
                    b = g.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        f.truncate(at)
    os.replace(out + ".new", out)
    print("webpack: %d names, %d files, %.1f MB in %s" % (len(entries), len(files), at / 1048576, out))


main()
