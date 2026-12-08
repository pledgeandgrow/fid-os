#!/usr/bin/env python3
# jqref.py — the query language of kernel/jq.fd written a second time, in
# Python: the same subset, the same numbers (integers whole, the rest in
# ten-thousandths cut toward zero at every step) and the same messages. It
# makes the answers that the kernel's `jq test` compares its own with
# (scripts/tests/jqcases.py writes the file of cases with it).
#
# Usage: jqref.py '<query>'           the input is JSON on standard input
#        jqref.py -y|-t '<query>'     the input is YAML / TOML (PyYAML, tomllib)
#        jqref.py -r|-p ...           strings as they are / indented
#
# The subset is the one kernel/jq.fd's first lines name. Not jq: variables,
# def, reduce, foreach, as, assignment, try/catch, label, regular
# expressions, dates, env, input, format strings, and the doubles (1/3 is
# 0.3333 here).
import math
import re
import sys
from decimal import Decimal

try:
    import tomllib
    import yaml
except ImportError:       # JSON alone stays usable
    tomllib = yaml = None

SCALE = 10000
VMAX = 2 ** 63 - 1
RMAX = 922337203685477          # what 64 bits hold in ten-thousandths
TOOBIG = "the number is too large for this jq, which keeps 64 bits"
JQ_DEPTH = 120


class R:
    """A real: its value times 10000, kept in an integer"""
    __slots__ = ("q",)

    def __init__(self, q):
        self.q = q


class JqError(Exception):
    pass


class JqSyntax(JqError):
    pass


# ─── Numbers ──────────────────────────────────────────────────────────────

def isnum(v):
    return isinstance(v, (int, R)) and not isinstance(v, bool)


def q(v):
    if isinstance(v, R):
        return v.q
    if v > RMAX // SCALE:
        return RMAX
    if v < -(RMAX // SCALE):
        return -RMAX
    return v * SCALE


def mkint(i):
    if i > VMAX or i < -VMAX:
        raise JqError(TOOBIG)
    return i


def mkreal(qq):
    if qq > RMAX or qq < -RMAX:
        raise JqError(TOOBIG)
    return R(qq)


def whole(v):
    if isinstance(v, int):
        return v
    qq = v.q
    return qq // SCALE if qq >= 0 else -((-qq) // SCALE)


def tdiv(a, b):
    """a / b toward zero (b not zero)"""
    if a >= 0:
        return a // b
    return -((-a) // b)


def num_text(v):
    if isinstance(v, int):
        return str(v)
    qq = v.q
    sign = "-" if qq < 0 else ""
    qq = abs(qq)
    frac = qq % SCALE
    fd = 4
    while fd > 1 and frac % 10 == 0:
        frac //= 10
        fd -= 1
    return "%s%d.%0*d" % (sign, qq // SCALE, fd, frac)


class NumReader:
    """kernel/jsonval.fd's reader of a number, in Python (it never counts in
    anything but 64-bit integers)"""

    def __init__(self, text, at):
        self.t = text
        self.p = at

    def c(self):
        return self.t[self.p] if self.p < len(self.t) else ""

    def fail(self, why):
        raise JqError(why)


def read_number(text, at):
    """A number from `at` in `text`: (its value here, the place after)"""
    r = NumReader(text, at)
    neg = 0
    if r.c() == "-":
        neg = 1
        r.p += 1
    if r.p >= len(r.t):
        r.fail("a number is not one")
    v = 0
    digits = 0
    if r.c() == "0":
        r.p += 1
        digits = 1
    else:
        while r.c().isdigit():
            d = ord(r.c()) - 48
            if v > (VMAX - d) // 10:
                r.fail("a number is too large")
            v = v * 10 + d
            r.p += 1
            digits += 1
    if digits == 0:
        r.fail("a number is not one")
    isreal = 0
    scale = 1
    fd = 0
    if r.c() == ".":
        isreal = 1
        r.p += 1
        while r.c().isdigit():
            d = ord(r.c()) - 48
            if fd < 4:
                if v > (VMAX - d) // 10:
                    r.fail("a number is too large")
                v = v * 10 + d
                scale *= 10
                fd += 1
            r.p += 1
            digits += 1000
        if digits < 1000:
            r.fail("a number is not one")
    if r.c() in ("e", "E"):
        isreal = 1
        r.p += 1
        eneg = 0
        if r.c() == "-":
            eneg = 1
            r.p += 1
        elif r.c() == "+":
            r.p += 1
        e = 0
        ed = 0
        while r.c().isdigit():
            if e < 1000:
                e = e * 10 + (ord(r.c()) - 48)
            r.p += 1
            ed += 1
        if ed == 0 or e > 18:
            r.fail("a number's exponent is not one")
        while e > 0:
            if eneg:
                if scale > VMAX // 10:
                    r.fail("a number is too small")
                scale *= 10
            else:
                if v > VMAX // 10:
                    r.fail("a number is too large")
                v *= 10
            e -= 1
    if isreal:
        if v // scale > RMAX // SCALE:
            r.fail("a number is too large")
        rem = v % scale
        if rem > VMAX // SCALE:
            frac = rem // (scale // SCALE)
        else:
            frac = (rem * SCALE) // scale
        v = (v // scale) * SCALE + frac
    if neg:
        v = -v
    return (R(v) if isreal else v), r.p


def fixed_from_text(text):
    return read_number(text, 0)[0]


# ─── Saying values ────────────────────────────────────────────────────────

def tname(v):
    if v is None:
        return "null"
    if v is True or v is False:
        return "boolean"
    if isnum(v):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


def jstr(s):
    out = ['"']
    for c in s:
        o = ord(c)
        if c == '"' or c == "\\":
            out.append("\\" + c)
        elif c == "\n":
            out.append("\\n")
        elif c == "\r":
            out.append("\\r")
        elif c == "\t":
            out.append("\\t")
        elif o < 32 or o == 127:
            out.append("\\u00%02x" % o)
        else:
            out.append(c)
    out.append('"')
    return "".join(out)


def dump(v, pretty=False, raw=False, ind=0):
    t = tname(v)
    if t == "string":
        if raw:
            return v
        return jstr(v)
    if t == "null":
        return "null"
    if t == "boolean":
        return "true" if v else "false"
    if t == "number":
        return num_text(v)
    if t == "array":
        if not v:
            return "[]"
        if pretty:
            return "[\n" + ",\n".join("  " * (ind + 1) + dump(e, True, False, ind + 1) for e in v) + \
                   "\n" + "  " * ind + "]"
        return "[" + ",".join(dump(e, False, False, ind + 1) for e in v) + "]"
    if not v:
        return "{}"
    if pretty:
        return "{\n" + ",\n".join("  " * (ind + 1) + dump(k, True, False, ind + 1) + ": " +
                                  dump(e, True, False, ind + 1) for k, e in v.items()) + "\n" + "  " * ind + "}"
    return "{" + ",".join(dump(k, False, False, ind + 1) + ":" + dump(e, False, False, ind + 1)
                          for k, e in v.items()) + "}"


# ─── Messages ─────────────────────────────────────────────────────────────

def cannot(prep, v, what=""):
    msg = ""
    if prep:
        msg += prep + " "
    msg += "%s (%s)" % (tname(v), dump(v))
    if what:
        msg += " " + what
    return msg


def two(a, what, b):
    return "%s (%s) and %s (%s) %s" % (tname(a), dump(a), tname(b), dump(b), what)


def index_msg(x, k):
    t = tname(k)
    if t == "string":
        with_ = '"%s"' % k
    elif t == "number":
        with_ = "number"
    else:
        with_ = t
    return "Cannot index %s with %s" % (tname(x), with_)


def truthy(v):
    return v is not None and v is not False


def order(v):
    t = tname(v)
    if t == "boolean":
        return 1 if v is False else 2
    return {"null": 0, "number": 3, "string": 4, "array": 5, "object": 6}[t]


def compare(a, b):
    oa, ob = order(a), order(b)
    if oa != ob:
        return -1 if oa < ob else 1
    t = tname(a)
    if t == "null" or t == "boolean":
        return 0
    if t == "number":
        qa, qb = q(a), q(b)
        if isinstance(a, int) and isinstance(b, R) and abs(a) > RMAX // SCALE:
            return 1 if a > 0 else -1
        if isinstance(b, int) and isinstance(a, R) and abs(b) > RMAX // SCALE:
            return -1 if b > 0 else 1
        return -1 if qa < qb else (1 if qa > qb else 0)
    if t == "string":
        return -1 if a.encode() < b.encode() else (1 if a.encode() > b.encode() else 0)
    if t == "array":
        for x, y in zip(a, b):
            c = compare(x, y)
            if c:
                return c
        return (len(a) > len(b)) - (len(a) < len(b))
    ka, kb = sorted(a.keys()), sorted(b.keys())
    if len(ka) != len(kb):
        return -1 if len(ka) < len(kb) else 1
    for x, y in zip(ka, kb):
        c = compare(x, y)
        if c:
            return c
        c = compare(a[x], b[y])
        if c:
            return c
    return 0


def same(a, b):
    return compare(a, b) == 0


# ─── Reading the query ────────────────────────────────────────────────────

OPS2 = {"..": "DOTDOT", "==": "==", "!=": "!=", "<=": "<=", ">=": ">=", "//": "//"}
OPS1 = set(".[]{}()|,:?<>+-*/%")
STR_ESC = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
KEYWORDS = {"then", "elif", "else", "end", "as", "def", "reduce", "foreach", "try", "catch",
            "label", "import", "include"}


def tokenize(q):
    """(kind, value) tokens: num, str (a literal part), interp, field, ident, op"""
    out, i, n = [], 0, len(q)
    while i < n:
        c = q[i]
        if c in " \t\r\n":
            i += 1
        elif c == "#":
            while i < n and q[i] != "\n":
                i += 1
        elif c.isdigit() or (c == "." and i + 1 < n and q[i + 1].isdigit()):
            j = i
            while j < n and q[j].isdigit():
                j += 1
            if q[j:j + 2] == "." and j + 1 < n and q[j + 1].isdigit():
                j += 1
                while j < n and q[j].isdigit():
                    j += 1
            k = j
            if q[k:k + 1] in ("e", "E"):
                k += 1
                if q[k:k + 1] in ("+", "-"):
                    k += 1
                if k < n and q[k].isdigit():
                    while k < n and q[k].isdigit():
                        k += 1
                    j = k
            text = q[i:j]
            i = j
            try:
                out.append(("num", read_number(text, 0)[0]))
            except JqError:
                raise JqSyntax("a number of the query is not one")
        elif c == "." and i + 1 < n and (q[i + 1].isalpha() or q[i + 1] == "_"):
            j = i + 1
            while j < n and (q[j].isalnum() or q[j] == "_"):
                j += 1
            out.append(("field", q[i + 1:j]))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (q[j].isalnum() or q[j] == "_"):
                j += 1
            out.append(("ident", q[i:j]))
            i = j
        elif c == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise JqSyntax("a string of the query is not ended")
                ch = q[i]
                if ch == '"':
                    i += 1
                    out.append(("str", "".join(buf)))
                    break
                if ch == "\\":
                    if i + 1 >= n:
                        raise JqSyntax("a string of the query is not ended")
                    e = q[i + 1]
                    if e == "(":
                        i += 2
                        out.append(("str", "".join(buf)))
                        out.append(("interp", None))
                        break
                    if e in STR_ESC:
                        buf.append(STR_ESC[e])
                        i += 2
                    elif e == "u":
                        h = q[i + 2:i + 6]
                        if len(h) != 4 or any(x not in "0123456789abcdefABCDEF" for x in h):
                            raise JqSyntax("a string of the query has a \\u that is not four hex digits")
                        cp = int(h, 16)
                        i += 6
                        if 0xD800 <= cp <= 0xDBFF and q[i:i + 2] == "\\u":
                            h2 = q[i + 2:i + 6]
                            if len(h2) != 4 or any(x not in "0123456789abcdefABCDEF" for x in h2):
                                raise JqSyntax("a string of the query has a \\u that is not four hex digits")
                            lo = int(h2, 16)
                            if 0xDC00 <= lo <= 0xDFFF:
                                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00)
                                i += 6
                        buf.append(chr(cp))
                    else:
                        raise JqSyntax("a string of the query has an escape that is not one")
                else:
                    buf.append(ch)
                    i += 1
        elif c == "@":
            out.append(("op", "|"))
            i += 1
        elif c == ":" and i + 1 < n and q[i + 1] == ":":
            out.append(("op", ";"))
            i += 2
        elif q[i:i + 2] in OPS2:
            out.append(("op", q[i:i + 2]))
            i += 2
        elif c in OPS1:
            out.append(("op", c))
            i += 1
        else:
            raise JqSyntax("the query has a character that is not read here (try @ for | and :: for ;)")
    return out


class Parser:
    def __init__(self, tokens, qtext):
        self.t = tokens
        self.i = 0
        self.qtext = qtext

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def at_op(self, *ops):
        k, v = self.peek()
        return k == "op" and v in ops

    def at_word(self, w):
        k, v = self.peek()
        return k == "ident" and v == w

    def expect_op(self, op):
        if not self.at_op(op):
            raise JqSyntax("the query lacks a bracket, a colon or a parenthesis somewhere")
        self.take()

    def pipe(self):
        left = self.comma()
        while self.at_op("|"):
            self.take()
            left = ("pipe", left, self.comma())
        return left

    def comma(self):
        left = self.alt()
        while self.at_op(","):
            self.take()
            left = ("comma", left, self.alt())
        return left

    def alt(self):
        left = self.or_()
        while self.at_op("//"):
            self.take()
            left = ("alt", left, self.or_())
        return left

    def or_(self):
        left = self.and_()
        while self.at_word("or"):
            self.take()
            left = ("or", left, self.and_())
        return left

    def and_(self):
        left = self.cmp()
        while self.at_word("and"):
            self.take()
            left = ("and", left, self.cmp())
        return left

    def cmp(self):
        left = self.add()
        if self.at_op("==", "!=", "<", "<=", ">", ">="):
            code = self.take()[1]
            return ("cmp", code, left, self.add())
        return left

    def add(self):
        left = self.mul()
        while self.at_op("+", "-"):
            code = self.take()[1]
            left = ("arith", code, left, self.mul())
        return left

    def mul(self):
        left = self.unary()
        while self.at_op("*", "/", "%"):
            code = self.take()[1]
            left = ("arith", code, left, self.unary())
        return left

    def unary(self):
        if self.at_op("-"):
            self.take()
            return ("neg", self.postfix())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            k, v = self.peek()
            if k == "field":
                self.take()
                e = ("index", e, ("lit", v))
            elif self.at_op("["):
                self.take()
                if self.at_op("]"):
                    self.take()
                    e = ("iterate", e)
                elif self.at_op(":"):
                    self.take()
                    hi = self.pipe()
                    self.expect_op("]")
                    e = ("slice", e, None, hi)
                else:
                    first = self.pipe()
                    if self.at_op(":"):
                        self.take()
                        hi = None if self.at_op("]") else self.pipe()
                        self.expect_op("]")
                        e = ("slice", e, first, hi)
                    else:
                        self.expect_op("]")
                        e = ("index", e, first)
            elif self.at_op("?"):
                self.take()
                e = ("try", e)
            else:
                return e

    def string_expr(self):
        parts = []
        while True:
            parts.append(("lit", self.take()[1]))
            if self.peek()[0] == "interp":
                self.take()
                e = self.pipe()
                self.expect_op(")")
                parts.append(e)
                if self.peek()[0] != "str":
                    break
            else:
                break
        if len(parts) == 1:
            return parts[0]
        return ("interp", parts)

    def entry(self):
        k, v = self.peek()
        if k == "ident":
            self.take()
            key, shorthand = ("lit", v), ("index", ("identity",), ("lit", v))
        elif k == "str":
            key, shorthand = self.string_expr(), None
        elif k == "num":
            self.take()
            key, shorthand = ("lit", v), None
        elif self.at_op("("):
            self.take()
            key, shorthand = self.pipe(), None
            self.expect_op(")")
        else:
            raise JqSyntax("a key of an object is not read")
        if self.at_op(":"):
            self.take()
            return key, self.alt()
        if shorthand is None:
            raise JqSyntax("a key of an object has no value")
        return key, shorthand

    def object(self):
        pairs = []
        if not self.at_op("}"):
            while True:
                pairs.append(self.entry())
                if self.at_op(","):
                    self.take()
                    continue
                break
        self.expect_op("}")
        return ("object", pairs)

    def if_(self):
        branches = []
        els = None
        while True:
            cond = self.pipe()
            if not self.at_word("then"):
                raise JqSyntax("if has no then")
            self.take()
            branches.append((cond, self.pipe()))
            if self.at_word("elif"):
                self.take()
                continue
            if self.at_word("else"):
                self.take()
                els = self.pipe()
            break
        if not self.at_word("end"):
            raise JqSyntax("if has no end")
        self.take()
        return ("if", branches, els)

    def primary(self):
        k, v = self.peek()
        if k is None:
            raise JqSyntax("the query ends early")
        if k == "field":
            self.take()
            return ("index", ("identity",), ("lit", v))
        if k == "num":
            self.take()
            return ("lit", v)
        if k == "str":
            return self.string_expr()
        if k == "ident":
            if v in ("true", "false", "null"):
                self.take()
                return ("lit", {"true": True, "false": False, "null": None}[v])
            if v == "if":
                self.take()
                return self.if_()
            if v in KEYWORDS or v in ("and", "or"):
                raise JqSyntax("not in the subset: " + v)
            self.take()
            args = []
            if self.at_op("("):
                self.take()
                args.append(self.pipe())
                while self.at_op(";"):
                    self.take()
                    args.append(self.pipe())
                self.expect_op(")")
            return ("func", v, args)
        if k == "op":
            if v == ".":
                self.take()
                if self.peek()[0] == "str":
                    return ("index", ("identity",), self.string_expr())
                return ("identity",)
            if v == "(":
                self.take()
                e = self.pipe()
                self.expect_op(")")
                return e
            if v == "[":
                self.take()
                if self.at_op("]"):
                    self.take()
                    return ("array", None)
                e = self.pipe()
                self.expect_op("]")
                return ("array", e)
            if v == "{":
                self.take()
                return self.object()
            if v == "DOTDOT":
                raise JqSyntax("not in the subset: .. (recurse is)")
        raise JqSyntax("the query has a part that is not read here")


def parse(q):
    p = Parser(tokenize(q), q)
    e = p.pipe()
    if p.i != len(p.t):
        raise JqSyntax("the query is not read after: " + str(p.t[p.i][1]))
    return e


# ─── The query at work ────────────────────────────────────────────────────

def ev(n, v):
    t = n[0]
    if t == "identity":
        return [v]
    if t == "lit":
        return [n[1]]
    if t == "pipe":
        out = []
        for a in ev(n[1], v):
            out.extend(ev(n[2], a))
        return out
    if t == "comma":
        return ev(n[1], v) + ev(n[2], v)
    if t == "alt":
        got = []
        try:
            got = [a for a in ev(n[1], v) if truthy(a)]
        except JqError:
            pass
        return got if got else ev(n[2], v)
    if t == "or" or t == "and":
        out = []
        for a in ev(n[1], v):
            if t == "or" and truthy(a):
                out.append(True)
            elif t == "and" and not truthy(a):
                out.append(False)
            else:
                for b in ev(n[2], v):
                    out.append(truthy(b))
        return out
    if t == "cmp":
        out = []
        for b in ev(n[3], v):
            for a in ev(n[2], v):
                c = compare(a, b)
                out.append({"==": c == 0, "!=": c != 0, "<": c < 0, "<=": c <= 0,
                            ">": c > 0, ">=": c >= 0}[n[1]])
        return out
    if t == "arith":
        out = []
        for b in ev(n[3], v):
            for a in ev(n[2], v):
                out.append(arith(n[1], a, b))
        return out
    if t == "neg":
        out = []
        for a in ev(n[1], v):
            if not isnum(a):
                raise JqError(cannot("", a, "cannot be negated"))
            out.append(mkint(-a) if isinstance(a, int) else mkreal(-a.q))
        return out
    if t == "try":
        try:
            return ev(n[1], v)
        except JqError:
            return []
    if t == "index":
        out = []
        for s in ev(n[1], v):
            for k in ev(n[2], v):
                out.append(index(s, k))
        return out
    if t == "iterate":
        out = []
        for s in ev(n[1], v):
            if isinstance(s, list):
                out.extend(s)
            elif isinstance(s, dict):
                out.extend(s.values())
            else:
                raise JqError(cannot("Cannot iterate over", s))
        return out
    if t == "slice":
        out = []
        los = ev(n[2], v) if n[2] is not None else [None]
        his = ev(n[3], v) if n[3] is not None else [None]
        for s in ev(n[1], v):
            for lo in los:
                for hi in his:
                    out.append(slice_(s, lo, hi))
        return out
    if t == "array":
        return [[]] if n[1] is None else [ev(n[1], v)]
    if t == "object":
        out = []
        pairs = n[1]

        def build(i, acc):
            if i == len(pairs):
                out.append(acc)
                return
            for k in ev(pairs[i][0], v):
                kn = key_node(k)
                for val in ev(pairs[i][1], v):
                    d = dict(acc)
                    d[kn] = val
                    build(i + 1, d)
        build(0, {})
        return out
    if t == "interp":
        out = []
        parts = n[1]

        def build(i, pre):
            if i == len(parts):
                out.append(pre)
                return
            if parts[i][0] == "lit":
                build(i + 1, pre + parts[i][1])
                return
            for o in ev(parts[i], v):
                build(i + 1, pre + (o if isinstance(o, str) else dump(o)))
        build(0, "")
        return out
    if t == "if":
        out = []

        def branch(bi, c):
            if truthy(c):
                out.extend(ev(n[1][bi][1], v))
            elif bi + 1 < len(n[1]):
                for c2 in ev(n[1][bi + 1][0], v):
                    branch(bi + 1, c2)
            elif n[2] is not None:
                out.extend(ev(n[2], v))
            else:
                out.append(v)
        for c in ev(n[1][0][0], v):
            branch(0, c)
        return out
    if t == "func":
        return builtin(n[1], n[2], v)
    raise JqError("not in the subset")


def key_node(k):
    t = tname(k)
    if t == "string":
        return k
    if t in ("number", "boolean", "null"):
        return dump(k)
    raise JqError(cannot("Cannot use", k, "as a key of an object"))


def index(x, k):
    tk = tname(k)
    tx = tname(x)
    if tk == "string":
        if tx == "null":
            return None
        if tx == "object":
            return x.get(k)
        raise JqError(index_msg(x, k))
    if tk == "number":
        if tx == "null":
            return None
        if tx == "array":
            i = whole(k)
            if i < -1000000000 or i > 1000000000:
                return None
            if i < 0:
                i += len(x)
            return x[i] if 0 <= i < len(x) else None
        raise JqError(index_msg(x, k))
    raise JqError(index_msg(x, k))


def slice_(x, lo, hi):
    tx = tname(x)
    for b in (lo, hi):
        if b is not None and not isnum(b):
            raise JqError(cannot("Cannot index", x, "with an object"))
    if tx == "null":
        return None
    if tx not in ("string", "array"):
        raise JqError(cannot("Cannot index", x, "with an object"))
    n = len(x)
    a = 0 if lo is None else whole(lo)
    b = n if hi is None else whole(hi)
    if a < 0:
        a += n
    if b < 0:
        b += n
    a, b = max(0, min(n, a)), max(0, min(n, b))
    if b < a:
        b = a
    return x[a:b]


# ─── Arithmetic ───────────────────────────────────────────────────────────

def op_add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if isnum(a) and isnum(b):
        if isinstance(a, int) and isinstance(b, int):
            return mkint(a + b)
        return mkreal(q(a) + q(b))
    if isinstance(a, str) and isinstance(b, str):
        return a + b
    if isinstance(a, list) and isinstance(b, list):
        return a + b
    if isinstance(a, dict) and isinstance(b, dict):
        r = dict(a)
        r.update(b)
        return r
    raise JqError(two(a, "cannot be added", b))


def op_sub(a, b):
    if isnum(a) and isnum(b):
        if isinstance(a, int) and isinstance(b, int):
            return mkint(a - b)
        return mkreal(q(a) - q(b))
    if isinstance(a, list) and isinstance(b, list):
        return [x for x in a if not any(same(x, y) for y in b)]
    raise JqError(two(a, "cannot be subtracted", b))


def qmul(a, b):
    sa, sb = abs(a), abs(b)
    if sa != 0 and sb != 0 and sa > VMAX // sb:
        raise JqError("the numbers are too large to be multiplied here (more than 303700000 each)")
    m = (sa * sb) // SCALE
    return -m if (a < 0) != (b < 0) else m


def intmul(a, b):
    if a == 0 or b == 0:
        return 0
    sa, sb = abs(a), abs(b)
    if sa > VMAX // sb:
        raise JqError(TOOBIG)
    m = sa * sb
    return -m if (a < 0) != (b < 0) else m


def deep_merge(a, b):
    r = dict(a)
    for k, vb in b.items():
        if k in r and isinstance(r[k], dict) and isinstance(vb, dict):
            r[k] = deep_merge(r[k], vb)
        else:
            r[k] = vb
    return r


def repeat_count(n):
    w = whole(n)
    if isinstance(n, R) and n.q > 0 and n.q % SCALE != 0:
        w += 1
    return w


def op_mul(a, b):
    if isnum(a) and isnum(b):
        if isinstance(a, int) and isinstance(b, int):
            return intmul(a, b)
        return mkreal(qmul(q(a), q(b)))
    if isinstance(a, str) and isnum(b):
        n = repeat_count(b)
        if n <= 0:
            return None
        return a * n
    if isinstance(a, dict) and isinstance(b, dict):
        return deep_merge(a, b)
    raise JqError(two(a, "cannot be multiplied", b))


def op_div(a, b):
    if isinstance(a, str) and isinstance(b, str):
        if b == "":
            raise JqError("split input and separator must not be empty")
        return a.split(b)
    if isnum(a) and isnum(b):
        qb = q(b)
        if qb == 0:
            raise JqError(two(a, "cannot be divided because the divisor is zero", b))
        m = (abs(q(a)) * SCALE) // abs(qb)
        return mkreal(-m if (q(a) < 0) != (qb < 0) else m)
    raise JqError(two(a, "cannot be divided", b))


def op_rem(a, b):
    if isnum(a) and isnum(b):
        ib = whole(b)
        if ib == 0:
            raise JqError(two(a, "cannot be divided because the divisor is zero", b))
        ia = whole(a)
        m = abs(ia) % abs(ib)
        return -m if ia < 0 and m != 0 else m
    raise JqError(two(a, "cannot be divided", b))


def arith(op, a, b):
    return {"+": op_add, "-": op_sub, "*": op_mul, "/": op_div, "%": op_rem}[op](a, b)


# ─── The functions ────────────────────────────────────────────────────────

def chars(s):
    return len(s)


def need_str(v, f):
    if not isinstance(v, str):
        raise JqError(cannot("", v, "is not a string: " + f))
    return v


def values_of(v):
    if isinstance(v, list):
        return list(v)
    if isinstance(v, dict):
        return list(v.values())
    raise JqError(cannot("Cannot iterate over", v))


def scalar_text(e):
    t = tname(e)
    if t == "string":
        return e
    if t in ("number", "boolean", "null"):
        return dump(e)
    raise JqError(cannot("Cannot use", e, "as a text"))


def isqrt(n):
    return math.isqrt(n)


def rounded(kind, v):
    if not isnum(v):
        raise JqError(cannot("", v, "is not a number: floor, ceil and round want one"))
    if isinstance(v, int):
        return v
    qq = v.q
    w = whole(v)
    frac = abs(qq) % SCALE
    if kind == "floor":
        if qq < 0 and frac != 0:
            w -= 1
    elif kind == "ceil":
        if qq > 0 and frac != 0:
            w += 1
    else:
        if frac * 2 >= SCALE:
            w += -1 if qq < 0 else 1
    return mkint(w)


def pow_(x, e):
    neg = e < 0
    if neg:
        e = -e
    if isinstance(x, int) and not neg:
        result, base = 1, x
        while e > 0:
            if e & 1:
                result = intmul(result, base)
            e >>= 1
            if e > 0:
                base = intmul(base, base)
        return mkint(result)
    qq = q(x)
    if neg:
        if qq == 0:
            raise JqError("pow: zero has no negative power")
        nq = 100000000 // abs(qq)
        qq = -nq if qq < 0 else nq
    r = SCALE
    while e > 0:
        if e & 1:
            r = qmul(r, qq)
        e >>= 1
        if e > 0:
            qq = qmul(qq, qq)
    return mkreal(r)


def utf8_at(b, i):
    """(code point, bytes) of the character at i; raises ValueError"""
    c = b[i]
    if c < 0x80:
        return c, 1
    if 0xC2 <= c <= 0xDF:
        n, lo, hi, cp = 2, 0x80, 0x7FF, c & 0x1F
    elif 0xE0 <= c <= 0xEF:
        n, lo, hi, cp = 3, 0x800, 0xFFFF, c & 0x0F
    elif 0xF0 <= c <= 0xF4:
        n, lo, hi, cp = 4, 0x10000, 0x10FFFF, c & 0x07
    else:
        raise ValueError()
    if i + n > len(b):
        raise ValueError()
    for k in range(1, n):
        if b[i + k] & 0xC0 != 0x80:
            raise ValueError()
        cp = (cp << 6) | (b[i + k] & 63)
    if cp < lo or cp > hi:
        raise ValueError()
    if (c == 0xE0 and b[i + 1] < 0xA0) or (c == 0xED and b[i + 1] > 0x9F) or \
       (c == 0xF0 and b[i + 1] < 0x90) or (c == 0xF4 and b[i + 1] > 0x8F):
        raise ValueError()
    return cp, n


def explode(s):
    b = s.encode()
    out, i = [], 0
    while i < len(b):
        cp, n = utf8_at(b, i)
        out.append(cp)
        i += n
    return out


def sorted_by(keys_and_elems, stable=True):
    return sorted(keys_and_elems, key=lambda ke: Cmp(ke[0]))


class Cmp:
    def __init__(self, v):
        self.v = v

    def __lt__(self, o):
        return compare(self.v, o.v) < 0


def keyed(v, f):
    return [(ev(f, e), e) for e in v]


def to_entries(v):
    if not isinstance(v, dict):
        raise JqError(cannot("Cannot iterate over", v))
    return [{"key": k, "value": e} for k, e in v.items()]


def from_entries(arr):
    r = {}
    for e in arr:
        if isinstance(e, dict):
            k = None
            for c in ("key", "k", "name", "Name", "K", "Key"):
                if c in e:
                    k = e[c]
                    break
            val = None
            for c in ("value", "v", "Value", "V"):
                if c in e:
                    val = e[c]
                    break
        elif isinstance(e, list) and len(e) == 2:
            k, val = e
        else:
            k, val = e, None
        r[key_node(k)] = val
    return r


def bi_range(v, args):
    if len(args) == 1:
        los, his, sts = [0], ev(args[0], v), [1]
    else:
        los, his = ev(args[0], v), ev(args[1], v)
        sts = [1] if len(args) == 2 else ev(args[2], v)
    out = []
    for h in his:
        for l in los:
            for st in sts:
                for b in (h, l, st):
                    if not isnum(b):
                        raise JqError(cannot("", b, "is not a number: the bounds of a range must be numeric"))
                if q(st) == 0:
                    raise JqError("range: the step is zero")
                if isinstance(h, int) and isinstance(l, int) and isinstance(st, int):
                    x, sq = l, st
                    while (sq > 0 and x < h) or (sq < 0 and x > h):
                        out.append(x)
                        x = mkint(x + sq)
                else:
                    xq, hq, sq = q(l), q(h), q(st)
                    while (sq > 0 and xq < hq) or (sq < 0 and xq > hq):
                        out.append(mkreal(xq))
                        xq += sq
                        if len(out) > 200000:
                            raise JqError("out of nodes (the file is too much for one tree)")
    return out


def walk_(f, v, depth=0):
    if depth > JQ_DEPTH:
        raise JqError("walk: the value is nested too deep")
    if isinstance(v, list):
        r = []
        for e in v:
            r.extend(walk_(f, e, depth + 1))
        return ev(f, r)
    if isinstance(v, dict):
        out = []

        def obj(pairs, acc):
            if not pairs:
                out.extend(ev(f, acc))
                return
            k, val = pairs[0]
            for o in walk_(f, val, depth + 1):
                d = dict(acc)
                d[k] = o
                obj(pairs[1:], d)
        obj(list(v.items()), {})
        return out
    return ev(f, v)


def paths_(x, path, f, depth=0):
    if depth > JQ_DEPTH:
        raise JqError("paths: the value is nested too deep")
    out = []
    if isinstance(x, list) or isinstance(x, dict):
        items = list(enumerate(x)) if isinstance(x, list) else list(x.items())
        for k, val in items:
            np = path + [k]
            if f is None:
                out.append(np)
            else:
                for o in ev(f, val):
                    if truthy(o):
                        out.append(np)
            out.extend(paths_(val, np, f, depth + 1))
    return out


def recurse_(v, f):
    out, stack = [], [v]
    while stack:
        x = stack.pop(0)
        out.append(x)
        if f is None:
            kids = list(x) if isinstance(x, list) else (list(x.values()) if isinstance(x, dict) else [])
        else:
            try:
                kids = ev(f, x)
            except JqError:
                kids = []
        stack[:0] = kids
    return out


def bi_del(arg, v):
    if arg[0] != "index" or arg[1][0] != "identity" or arg[2][0] != "lit":
        raise JqError("del: only .name or .[n] is in the subset")
    k = arg[2][1]
    if isinstance(v, dict) and isinstance(k, str):
        return {a: b for a, b in v.items() if a != k}
    if isinstance(v, list) and isnum(k):
        i = whole(k)
        if i < -1000000000 or i > 1000000000:
            i = -1
        if i < 0:
            i += len(v)
        return [x for n, x in enumerate(v) if n != i]
    return v


def bi_getpath(v, p):
    if not isinstance(p, list):
        raise JqError("Path must be specified as an array")
    cur = v
    for k in p:
        tk, tc = tname(k), tname(cur)
        fits = (tk == "string" and tc in ("object", "null")) or (tk == "number" and tc in ("array", "null"))
        cur = index(cur, k) if fits else None
    return cur


def builtin(name, args, v):
    arity = len(args)
    nm = name

    def arg_stream(i):
        return ev(args[i], v)

    if arity == 0:
        if nm == "empty":
            return []
        if nm == "length":
            t = tname(v)
            if t == "null":
                return [0]
            if t == "boolean":
                raise JqError(cannot("", v, "has no length"))
            if t == "number":
                return [mkint(abs(v)) if isinstance(v, int) else R(abs(v.q))]
            if t == "string":
                return [chars(v)]
            return [len(v)]
        if nm in ("keys", "keys_unsorted"):
            if isinstance(v, dict):
                ks = list(v.keys())
                return [sorted(ks, key=lambda s: s.encode()) if nm == "keys" else ks]
            if isinstance(v, list):
                return [list(range(len(v)))]
            raise JqError(cannot("", v, "has no keys"))
        if nm == "type":
            return [tname(v)]
        if nm == "not":
            return [not truthy(v)]
        if nm == "add":
            vals = values_of(v)
            if not vals:
                return [None]
            acc = vals[0]
            for x in vals[1:]:
                acc = op_add(acc, x)
            return [acc]
        if nm in ("any", "all"):
            tr = [truthy(x) for x in values_of(v)]
            return [any(tr) if nm == "any" else all(tr)]
        if nm == "first":
            return [index(v, 0)]
        if nm == "last":
            return [index(v, -1)]
        if nm == "to_entries":
            return [to_entries(v)]
        if nm == "tostring":
            return [v if isinstance(v, str) else dump(v)]
        if nm == "tojson":
            return [dump(v)]
        if nm == "tonumber":
            if isnum(v):
                return [v]
            if not isinstance(v, str):
                raise JqError(cannot("", v, "is not a string or a number: tonumber wants one"))
            try:
                node = load_json(v)
            except JqError:
                node = None
            if not isnum(node):
                raise JqError("Cannot parse '%s' as a number" % v)
            return [node]
        if nm == "fromjson":
            if not isinstance(v, str):
                raise JqError(cannot("", v, "is not a string: fromjson wants one"))
            try:
                return [load_json(v)]
            except JqError as e:
                raise JqError("%s (while parsing '%s')" % (e, v))
        if nm in ("ascii_downcase", "ascii_upcase"):
            need_str(v, "ascii_downcase and ascii_upcase want one")
            if nm == "ascii_downcase":
                return ["".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in v)]
            return ["".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in v)]
        if nm == "reverse":
            if isinstance(v, str):
                b = v.encode()
                out, i = b"", len(b)
                while i > 0:
                    j = i - 1
                    while j > 0 and b[j] & 0xC0 == 0x80:
                        j -= 1
                    out = b[j:i] + out
                    i = j
                return [out.decode()]
            if v is None:
                return [[]]
            if not isinstance(v, list):
                raise JqError(cannot("Cannot reverse", v))
            return [v[::-1]]
        if nm == "sort":
            if not isinstance(v, list):
                raise JqError(cannot("", v, "cannot be sorted, as it is not an array"))
            return [sorted(v, key=Cmp)]
        if nm == "unique":
            if not isinstance(v, list):
                raise JqError(cannot("", v, "cannot be sorted, as it is not an array"))
            s = sorted(v, key=Cmp)
            out = []
            for e in s:
                if not out or not same(out[-1], e):
                    out.append(e)
            return [out]
        if nm in ("min", "max"):
            vals = values_of(v)
            if not vals:
                return [None]
            best = vals[0]
            for e in vals[1:]:
                c = compare(e, best)
                if (nm == "min" and c < 0) or (nm == "max" and c > 0):
                    best = e
            return [best]
        if nm == "flatten":
            return [flat(v, 2000000000)]
        if nm in ("floor", "ceil", "round"):
            return [rounded({"floor": "floor", "ceil": "ceil", "round": "round"}[nm], v)]
        if nm in ("fabs", "abs"):
            if not isnum(v):
                raise JqError(cannot("", v, "has no absolute value: fabs and abs want a number"))
            return [mkint(abs(v)) if isinstance(v, int) else R(abs(v.q))]
        if nm == "sqrt":
            if not isnum(v):
                raise JqError(cannot("", v, "has no square root: sqrt wants a number"))
            if q(v) < 0:
                raise JqError(cannot("", v, "has no square root"))
            return [mkreal(isqrt(q(v) * SCALE))]
        if nm == "recurse":
            return recurse_(v, None)
        if nm == "paths":
            return paths_(v, [], None)
        if nm == "explode":
            need_str(v, "explode wants one")
            try:
                return [explode(v)]
            except ValueError:
                raise JqError(cannot("", v, "is not UTF-8: explode wants it so"))
        if nm == "implode":
            if not isinstance(v, list):
                raise JqError(cannot("", v, "is not an array: implode wants one of numbers"))
            out = []
            for cp in v:
                if not isinstance(cp, int) or isinstance(cp, bool):
                    raise JqError("implode: the input must be an array of numbers")
                if cp < 0 or cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
                    raise JqError("implode: a number is not a character (0 to 1114111, none of the surrogates)")
                out.append(chr(cp))
            return ["".join(out)]
        if nm in ("trim", "ltrim", "rtrim"):
            need_str(v, "trim, ltrim and rtrim want one")
            ws = " \t\n\r\x0b\x0c"
            if nm == "trim":
                return [v.strip(ws)]
            if nm == "ltrim":
                return [v.lstrip(ws)]
            return [v.rstrip(ws)]
        if nm == "toarray":
            return [v if isinstance(v, list) else [v]]
        if nm in ("values", "nulls", "booleans", "numbers", "strings", "arrays", "objects", "iterables", "scalars"):
            t = tname(v)
            yes = {"values": t != "null", "nulls": t == "null", "booleans": t == "boolean",
                   "numbers": t == "number", "strings": t == "string", "arrays": t == "array",
                   "objects": t == "object", "iterables": t in ("array", "object"),
                   "scalars": t not in ("array", "object")}[nm]
            return [v] if yes else []
        if nm == "error":
            raise JqError(dump(v))
        raise JqError("%s/%d is not in the subset of jq here" % (nm, arity))

    if nm == "select":
        return [v for c in arg_stream(0) if truthy(c)]
    if nm == "map":
        if not isinstance(v, list):
            raise JqError(cannot("Cannot iterate over", v))
        out = []
        for e in v:
            out.extend(ev(args[0], e))
        return [out]
    if nm == "map_values":
        if isinstance(v, list):
            out = []
            for e in v:
                r = ev(args[0], e)
                if r:
                    out.append(r[0])
            return [out]
        if isinstance(v, dict):
            r = {}
            for k, e in v.items():
                o = ev(args[0], e)
                if o:
                    r[k] = o[0]
            return [r]
        raise JqError(cannot("Cannot iterate over", v))
    if nm in ("any", "all"):
        tr = [truthy(x) for e in values_of(v) for x in ev(args[0], e)]
        return [any(tr) if nm == "any" else all(tr)]
    if nm == "range":
        return bi_range(v, args)
    if nm == "with_entries":
        if not isinstance(v, dict):
            raise JqError(cannot("Cannot iterate over", v))
        mapped = []
        for e in to_entries(v):
            mapped.extend(ev(args[0], e))
        return [from_entries(mapped)]
    if nm in ("sort_by", "group_by", "unique_by", "min_by", "max_by"):
        if not isinstance(v, list):
            raise JqError(cannot("", v, "cannot be sorted, as it is not an array"))
        pairs = keyed(v, args[0])
        if nm in ("min_by", "max_by"):
            if not pairs:
                return [None]
            best = pairs[0]
            for p in pairs[1:]:
                c = compare(p[0], best[0])
                if (nm == "min_by" and c < 0) or (nm == "max_by" and c > 0):
                    best = p
            return [best[1]]
        s = sorted_by(pairs)
        if nm == "sort_by":
            return [[e for _, e in s]]
        out, prevk = [], None
        for k, e in s:
            new = prevk is None or not same(prevk, k)
            if nm == "unique_by":
                if new:
                    out.append(e)
            else:
                if new:
                    out.append([])
                out[-1].append(e)
            prevk = k
        return [out]
    if nm == "recurse":
        return recurse_(v, args[0])
    if nm == "paths":
        return paths_(v, [], args[0])
    if nm == "walk":
        return walk_(args[0], v)
    if nm == "del":
        return [bi_del(args[0], v)]
    if arity == 2 and nm == "pow":
        out = []
        for y in arg_stream(1):
            for x in arg_stream(0):
                if not isnum(x):
                    raise JqError(cannot("", x, "is not a number: pow wants numbers"))
                if not isinstance(y, int) or isinstance(y, bool):
                    raise JqError(cannot("", y, "is not an integer: pow wants a whole exponent here, as four decimals are kept"))
                if y > 100000 or y < -100000:
                    raise JqError("pow: the exponent is more than 100000 from zero")
                out.append(pow_(x, y))
        return out
    if arity == 2 and nm == "limit":
        out = []
        for n in arg_stream(0):
            if not isnum(n):
                raise JqError(cannot("", n, "is not a number: limit wants a count"))
            many = whole(n)
            if many > 0:
                out.extend(ev(args[1], v)[:many])
        return out

    s = arg_stream(0)
    if nm == "has":
        out = []
        for k in s:
            t = tname(v)
            if t == "object" and isinstance(k, str):
                out.append(k in v)
            elif t == "array" and isnum(k):
                i = whole(k)
                if i < -1000000000 or i > 1000000000:
                    i = -1
                if i < 0:
                    i += len(v)
                out.append(0 <= i < len(v))
            else:
                raise JqError("Cannot check whether %s has a %s key" % (tname(v), tname(k)))
        return out
    if nm == "first":
        return s[:1]
    if nm == "last":
        return s[-1:] if s else []
    if nm == "error":
        raise JqError(dump(s[0]) if s and not isinstance(s[0], str) else (s[0] if s else "null"))
    if nm in ("startswith", "endswith"):
        need_str(v, "startswith() and endswith() require string inputs")
        out = []
        for x in s:
            need_str(x, "startswith() and endswith() require string inputs")
            out.append(v.startswith(x) if nm == "startswith" else v.endswith(x))
        return out
    if nm in ("ltrimstr", "rtrimstr"):
        out = []
        for x in s:
            if not isinstance(v, str) or not isinstance(x, str) or x == "":
                out.append(v)
            elif nm == "ltrimstr":
                out.append(v[len(x):] if v.startswith(x) else v)
            else:
                out.append(v[:-len(x)] if v.endswith(x) else v)
        return out
    if nm == "join":
        out = []
        for x in s:
            if not isinstance(x, str):
                raise JqError(cannot("", x, "is not a string: join wants one as its separator"))
            if not isinstance(v, list):
                raise JqError(cannot("Cannot iterate over", v))
            out.append(x.join("" if e is None else scalar_text(e) for e in v))
        return out
    if nm == "split":
        out = []
        for x in s:
            need_str(v, "split input must be a string")
            if not isinstance(x, str):
                raise JqError(cannot("", x, "is not a string: split input and separator must be strings"))
            if x == "":
                raise JqError("split input and separator must not be empty")
            out.append(v.split(x))
        return out
    if nm == "flatten":
        out = []
        for x in s:
            if not isnum(x):
                raise JqError(cannot("", x, "is not a number: flatten wants a depth"))
            out.append(flat(v, whole(x)))
        return out
    if nm == "getpath":
        return [bi_getpath(v, p) for p in s]
    raise JqError("%s/%d is not in the subset of jq here" % (nm, arity))


def flat(v, depth):
    if not isinstance(v, list):
        raise JqError(cannot("Cannot iterate over", v))
    out = []

    def go(src, d):
        for e in src:
            if isinstance(e, list) and d > 0:
                go(e, d - 1)
            else:
                out.append(e)
    go(v, depth)
    return out


# ─── Reading the input ────────────────────────────────────────────────────

class JsonReader:
    """kernel/jsonval.fd's reader of JSON, in Python: the same answers to
    what is not JSON"""

    def __init__(self, text):
        self.t = text
        self.p = 0
        self.n = len(text)

    def c(self):
        return self.t[self.p] if self.p < self.n else ""

    def ws(self):
        while self.c() in (" ", "\t", "\n", "\r"):
            self.p += 1

    def hex4(self):
        h = self.t[self.p:self.p + 4]
        if len(h) != 4 or any(x not in "0123456789abcdefABCDEF" for x in h):
            raise JqError("a string's \\u is not four hex digits")
        self.p += 4
        return int(h, 16)

    def string(self):
        self.p += 1
        out = []
        while True:
            ch = self.c()
            if ch == "":
                raise JqError("a string is not ended")
            if ch == '"':
                self.p += 1
                return "".join(out)
            if ch == "\\":
                self.p += 1
                e = self.c()
                if e == "":
                    raise JqError("a string is not ended")
                self.p += 1
                if e == "u":
                    cp = self.hex4()
                    if 0xD800 <= cp <= 0xDBFF and self.t[self.p:self.p + 2] == "\\u":
                        save = self.p
                        self.p += 2
                        try:
                            lo = self.hex4()
                        except JqError:
                            raise JqError("a string's \\u is not four hex digits")
                        if 0xDC00 <= lo <= 0xDFFF:
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00)
                        else:
                            self.p = save
                    out.append(chr(cp))
                elif e in STR_ESC:
                    out.append(STR_ESC[e])
                else:
                    raise JqError("a string's escape is not one")
            elif ord(ch) < 32:
                raise JqError("a string holds a character it may not")
            else:
                out.append(ch)
                self.p += 1

    def value(self, depth):
        if depth > 64:
            raise JqError("the file is nested too deep")
        self.ws()
        if self.p >= self.n:
            raise JqError("a value is not there")
        ch = self.c()
        if ch == "{":
            self.p += 1
            o = {}
            self.ws()
            if self.c() == "}":
                self.p += 1
                return o
            while True:
                self.ws()
                if self.c() != '"':
                    raise JqError("an object's key is not a string")
                k = self.string()
                self.ws()
                if self.c() != ":":
                    raise JqError("an object has no colon")
                self.p += 1
                val = self.value(depth + 1)
                o[k] = val
                self.ws()
                if self.p >= self.n:
                    raise JqError("an object is not ended")
                ch = self.c()
                self.p += 1
                if ch == "}":
                    return o
                if ch != ",":
                    raise JqError("an object has a comma or a brace missing")
        if ch == "[":
            self.p += 1
            a = []
            self.ws()
            if self.c() == "]":
                self.p += 1
                return a
            while True:
                a.append(self.value(depth + 1))
                self.ws()
                if self.p >= self.n:
                    raise JqError("an array is not ended")
                ch = self.c()
                self.p += 1
                if ch == "]":
                    return a
                if ch != ",":
                    raise JqError("an array has a comma or a bracket missing")
        if ch == '"':
            return self.string()
        for word, val in (("true", True), ("false", False), ("null", None)):
            if ch == word[0]:
                if self.t[self.p:self.p + len(word)] == word:
                    self.p += len(word)
                    return val
                raise JqError("%s is not %s" % (word, word))
        v, after = read_number(self.t, self.p)
        self.p = after
        return v


def load_json(text):
    r = JsonReader(text)
    v = r.value(0)
    r.ws()
    if r.p != r.n:
        raise JqError("something follows the value")
    return v


def convert(v):
    """What PyYAML or tomllib made, as the values here"""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return mkint(v)
    if isinstance(v, float):
        # (as the kernel reads the text of it: four decimals, or an error)
        return read_number(repr(v), 0)[0]
    if isinstance(v, (list, tuple)):
        return [convert(e) for e in v]
    if isinstance(v, dict):
        return {str(k) if not isinstance(k, str) else k: convert(e) for k, e in v.items()}
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def load(text, kind):
    if kind == "j":
        return load_json(text)
    if kind == "y":
        if yaml is None:
            raise JqError("no YAML reader here (PyYAML missing)")
        return convert(yaml.safe_load(text))
    if kind == "t":
        if tomllib is None:
            raise JqError("no TOML reader here")
        return convert(tomllib.loads(text))
    raise JqError("no such kind of input")


def run(query, text, kind="j"):
    """(list of answers as text | None, error message | None)"""
    try:
        tree = parse(query)
        v = load(text, kind)
        return ev(tree, v), None
    except JqError as e:
        return None, str(e)


def main():
    argv = sys.argv[1:]
    kind, raw, pretty = "j", False, False
    while argv and argv[0].startswith("-") and len(argv[0]) == 2:
        if argv[0] in ("-y", "-t"):
            kind = argv[0][1]
        elif argv[0] == "-r":
            raw = True
        elif argv[0] == "-p":
            pretty = True
        argv = argv[1:]
    if len(argv) != 1:
        print(__doc__)
        return 2
    text = sys.stdin.buffer.read().decode("utf-8")
    outs, err = run(argv[0], text, kind)
    if err is not None:
        sys.stdout.write("jq: error: %s\n" % err)
        return 5
    for o in outs:
        sys.stdout.write(dump(o, pretty, raw) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
