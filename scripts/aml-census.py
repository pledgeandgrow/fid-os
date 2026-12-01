#!/usr/bin/env python3
# aml-census.py - what ACPI's language (AML) uses in the firmware's tables.
#
#   python -I scripts/aml-census.py [-v] [-names] [-o OP] [-x PATH] [-i] [-find S] TABLE.BIN...
#
# Each file is a table with a system description header (36 bytes) followed by
# AML (a DSDT or an SSDT); they are loaded in the order given, into one
# namespace, as the kernel's reader does (kernel/aml.fd). The walk has two
# phases, as a real interpreter's has: first every table is walked with the
# bodies of methods skipped (by their length), which puts every named object
# in the namespace; then the bodies are walked, because a name in operand
# position is a method call when it names a method, and how many arguments
# follow can only be known once every method is loaded (the External
# declarations of a table are not always right about it).
#
# Every term is located by its opcode's shape, every length and offset is
# bounded by the table's end, and a term that cannot be understood stops the
# walk, saying where. It prints what a reader must cover: the opcodes used
# (per table and in all), the objects by kind, the operation regions by
# space, the field elements, and the names a power-management reader looks
# for.
#
#   -v        per-table details
#   -names    the namespace: a path and its kind per line
#   -o OP     every occurrence of opcode OP (hex, "5B23" for an extended one),
#             with 16 bytes of context
#   -x PATH   the object at PATH as pseudo-ASL (a method, or a Name's value)
#   -i        with -x: every term is printed with its byte offset
#   -find S   the paths holding S
#   -u bit|byte
#             what a field offset written as tag 0x00 counts (bits in the
#             tables of Microsoft's compiler, the default there; bytes
#             otherwise)
#
# Only the Python standard library is used.
import collections
import sys

NAME_FIRST = set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ_')
NAME_CHARS = set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')

# ─── the shapes of the opcodes that take operands ─────────────────────────
# T: TermArg, a value (a name that is a method is a call: its arguments follow)
# G: Target, S: SuperName, N: NameString: located as one term, never a call
# M: a match opcode (one byte), B: one byte, W: the sync flags (two bytes)
# A leading "P" on the shape: the opcode is followed by a PkgLength that ends
# it all. The third field is 1 for a statement, 2 when the opcode yields a
# value.
SHAPES = {
    0x70: ('Store', 'T G', 1),
    0x71: ('RefOf', 'S', 2),
    0x72: ('Add', 'T T G', 2),
    0x73: ('Concatenate', 'T T G', 2),
    0x74: ('Subtract', 'T T G', 2),
    0x75: ('Increment', 'S', 1),
    0x76: ('Decrement', 'S', 1),
    0x77: ('Multiply', 'T T G', 2),
    0x78: ('Divide', 'T T G G', 2),
    0x79: ('ShiftLeft', 'T T G', 2),
    0x7A: ('ShiftRight', 'T T G', 2),
    0x7B: ('And', 'T T G', 2),
    0x7C: ('Nand', 'T T G', 2),
    0x7D: ('Or', 'T T G', 2),
    0x7E: ('Nor', 'T T G', 2),
    0x7F: ('Xor', 'T T G', 2),
    0x80: ('Not', 'T G', 2),
    0x81: ('FindSetLeftBit', 'T G', 2),
    0x82: ('FindSetRightBit', 'T G', 2),
    0x83: ('DeRefOf', 'T', 2),
    0x84: ('ConcatenateResTemplate', 'T T G', 2),
    0x85: ('Modulo', 'T T G', 2),
    0x86: ('Notify', 'T T', 1),
    0x87: ('SizeOf', 'S', 2),
    0x88: ('Index', 'T T G', 2),
    0x89: ('Match', 'T M T M T T G', 2),
    0x8A: ('CreateDWordField', 'T T N', 1),
    0x8B: ('CreateWordField', 'T T N', 1),
    0x8C: ('CreateByteField', 'T T N', 1),
    0x8D: ('CreateBitField', 'T T N', 1),
    0x8E: ('ObjectType', 'S', 2),
    0x8F: ('CreateQWordField', 'T T N', 1),
    0x90: ('LAnd', 'T T', 2),
    0x91: ('LOr', 'T T', 2),
    0x93: ('LEqual', 'T T', 2),
    0x94: ('LGreater', 'T T', 2),
    0x95: ('LLess', 'T T', 2),
    0x96: ('ToBuffer', 'T G', 2),
    0x97: ('ToString', 'T T G', 2),
    0x98: ('CopyObject', 'T G', 1),
    0x99: ('ToInteger', 'T G', 2),
    0x9D: ('ToDecimalString', 'T G', 2),
    0x9E: ('Mid', 'T T T G', 2),
    0x9F: ('ToHexString', 'T G', 2),
    0xA3: ('NoOp', '', 1),
    0xA4: ('Return', 'T', 1),
    0xA5: ('Break', '', 1),
    0x9A: ('Continue', '', 1),
    0xCC: ('BreakPoint', '', 1),
}
LNOT = {None: ('LNot', 'T', 2), 0x93: ('LNotEqual', 'T T', 2),
        0x94: ('LLessEqual', 'T T', 2), 0x95: ('LGreaterEqual', 'T T', 2)}
EXT = {
    0x01: ('Mutex', 'N B', 1),
    0x02: ('Event', 'N', 1),
    0x1F: ('LoadTable', 'PT T T T G', 1),
    0x12: ('CondRefOf', 'S G', 2),
    0x13: ('CreateField', '?N T T N', 1),     # "?": a PkgLength only when one is there
    0x21: ('Stall', 'T', 1),
    0x22: ('Sleep', 'T', 1),
    0x23: ('Acquire', 'N W', 1),
    0x24: ('Wait', 'N W', 1),
    0x25: ('Signal', 'N', 1),
    0x26: ('Reset', 'N', 1),
    0x27: ('Release', 'N', 1),
    0x20: ('Load', 'T G', 1),
    0x28: ('FromBCD', 'T G', 2),
    0x29: ('ToBCD', 'T G', 2),
    0x2A: ('Unload', 'T', 1),
    0x30: ('Revision', '', 2),
    0x31: ('Debug', '', 2),
    0x32: ('Fatal', 'B T T', 1),
    0x33: ('Timer', '', 2),
}
EXT_NAMED = {
    0x80: 'OperationRegion', 0x81: 'Field', 0x82: 'Device', 0x83: 'Processor',
    0x84: 'PowerResource', 0x85: 'ThermalZone', 0x86: 'IndexField', 0x87: 'BankField',
    0x88: 'DataRegion',
}
SCOPES = ('Scope', 'Device', 'ThermalZone', 'PowerResource')
SPACES = {0: 'SystemMemory', 1: 'SystemIO', 2: 'PCI_Config', 3: 'EmbeddedControl',
          4: 'SMBus', 5: 'SystemCMOS', 6: 'PciBarTarget', 7: 'IPMI',
          8: 'GeneralPurposeIo', 9: 'GenericSerialBus', 10: 'PCC'}
ACC = {0: 'AnyAcc', 1: 'ByteAcc', 2: 'WordAcc', 3: 'DWordAcc', 4: 'QWordAcc', 5: 'BufferAcc'}
UPDATE = ('Preserve', 'WriteAsOnes', 'WriteAsZeros')
MATCH = {0: 'MTR', 1: 'MEQ', 2: 'MLE', 3: 'MLT', 4: 'MGE', 5: 'MGT'}
OTYPES = {0: 'UnknownObj', 1: 'IntObj', 2: 'StrObj', 3: 'BuffObj', 4: 'PkgObj',
          5: 'FieldUnitObj', 6: 'DeviceObj', 7: 'EventObj', 8: 'MethodObj', 9: 'MutexObj',
          10: 'OpRegionObj', 11: 'PowerResObj', 12: 'ProcessorObj', 13: 'ThermalZoneObj',
          14: 'BuffFieldObj', 15: 'DDBHandleObj'}
WANTED = ('_BST', '_BIF', '_STA', '_PSR', '_PSV', '_CRT', '_TMP', '_LID', '_S3', '_S4', '_S5',
          '_BIX', '_BTP', '_BMA', '_BMS', '_HID', '_EC_', '_TC1', '_TC2', '_HOT', '_ADR')


class Bad(Exception):
    pass


def fmt_op(op):
    if op & 0xFF00 in (0x9200, 0x5B00):
        return '%02X%02X' % (op >> 8, op & 0xFF)
    return '%02X' % op


def opname(op):
    if op & 0xFF00 == 0x5B00:
        return EXT_NAMED.get(op & 0xFF) or EXT.get(op & 0xFF, ('?',))[0]
    if op & 0xFF00 == 0x9200:
        return LNOT[op & 0xFF][0]
    if op == 0x92:
        return LNOT[None][0]
    if op in SHAPES:
        return SHAPES[op][0]
    if 0x68 <= op <= 0x6E:
        return 'Arg%d' % (op - 0x68)
    if 0x60 <= op <= 0x67:
        return 'Local%d' % (op - 0x60)
    return {0x00: 'Zero', 0x01: 'One', 0xFF: 'Ones', 0x0A: 'ByteConst', 0x0B: 'WordConst',
            0x0C: 'DWordConst', 0x0E: 'QWordConst', 0x0D: 'String', 0x11: 'Buffer',
            0x12: 'Package', 0x13: 'VarPackage', 0x06: 'Alias', 0x08: 'Name', 0x10: 'Scope',
            0x14: 'Method', 0x15: 'External', 0xA0: 'If', 0xA1: 'Else', 0xA2: 'While',
            0x5C: 'NameString (root)', 0x5E: 'NameString (parent)', 0x2E: 'NameString (dual)',
            0x2F: 'NameString (multi)', 0x5F: 'NameString'}.get(op, '%02X' % op)


class Table:
    def __init__(self, path):
        self.path = path
        self.t = open(path, 'rb').read()
        self.sig = self.t[:4].decode('latin1')
        self.length = int.from_bytes(self.t[4:8], 'little')
        # what may be read: the AML, up to the length the header gives
        self.n = min(len(self.t), self.length) if 36 <= self.length <= len(self.t) else len(self.t)
        self.short = path.replace('\\', '/').split('/')[-1]
        # Microsoft's compiler (creator id "ACPI") counts a field offset
        # written as tag 0x00 in bits and keeps its lock and update rule in
        # the one access byte, like every compiler
        self.microsoft = self.t[28:32] == b'ACPI'


class Aml:
    """The walker: one namespace, tables loaded in turn"""

    def __init__(self, opts):
        self.o = opts
        self.tables = []
        self.ns = {}                 # path -> [kind, argc, table, offset, extra...]
        self.order = []
        self.methods = []            # (path, table, body start, body end)
        self.ops = collections.Counter()
        self.kinds = collections.Counter()
        self.spaces = collections.Counter()
        self.accs = collections.Counter()
        self.ftags = collections.Counter()
        self.exttypes = collections.Counter()
        self.argcounts = collections.Counter()
        self.serial = collections.Counter()
        self.regions = {}
        self.fields = {}
        self.trail = []
        self.errors = []
        self.short_pkg = 0
        self.no_pkg = 0
        self.missing = 0                 # operands a table left out
        self.missing_at = []
        self.overrun = 0                # blocks whose terms and length disagree
        self.ctx_hits = 0
        self.bad_argc = []           # calls whose arguments the Externals got wrong
        self.print_offsets = False
        self.out = sys.stdout
        self.depth = 0
        self.ti = 0
        self.phase = 1

    # ─── bounded reads ────────────────────────────────────────────────────
    def tb(self):
        return self.tables[self.ti]

    def need(self, a, k):
        tb = self.tb()
        if a < 36 or k < 0 or a + k > tb.n:
            raise Bad('%s: read of %d bytes at 0x%X is outside the AML (36..0x%X)' % (tb.short, k, a, tb.n))

    def u8(self, a):
        self.need(a, 1)
        return self.tb().t[a]

    def raw(self, a, k):
        self.need(a, k)
        return self.tb().t[a:a + k]

    def pkglen(self, a):
        """PkgLength at a: (value, bytes of its encoding). The lead byte's top
        two bits say 1, 2, 3 or 4 bytes; its low nibble is the LOW four bits
        of the value and each further byte the next eight (so 4C 07 is 0x7C)."""
        b = self.u8(a)
        if b & 0xC0 == 0x00:
            return b & 0x3F, 1
        if b & 0xC0 == 0x40:
            return (self.u8(a + 1) << 4) | (b & 0x0F), 2
        if b & 0xC0 == 0x80:
            return (self.u8(a + 2) << 12) | (self.u8(a + 1) << 4) | (b & 0x0F), 3
        return ((self.u8(a + 3) << 20) | (self.u8(a + 2) << 12) | (self.u8(a + 1) << 4)
                | (b & 0x0F), 4)

    def pkgend(self, a):
        """PkgLength at a: (end, bytes of its encoding). The value counts from
        the lead byte; a value under the encoding's own size is an empty
        package."""
        v, l = self.pkglen(a)
        if v < l:
            self.short_pkg += 1
            return a + l, l
        if a + v > self.tb().n:
            raise Bad('%s: PkgLength 0x%X at 0x%X runs past the end of the AML' % (self.tb().short, v, a))
        return a + v, l

    def stringend(self, a):
        """A String opcode at a (no length follows it): (first character, end
        after the NUL). A string without a NUL ends at the table's end."""
        tb = self.tb()
        b = a + 1
        e = b
        while e < tb.n and tb.t[e] != 0:
            e += 1
        if e < tb.n:
            e += 1
        else:
            self.errors.append('%s: the string at 0x%X has no end' % (tb.short, a))
        return b, e

    def count(self, op, a):
        self.ops[op] += 1
        if self.o.ctx is not None and op == self.o.ctx:
            self.ctx_hits += 1
            if self.ctx_hits <= 300:
                tb = self.tb()
                print('  %s 0x%05X: %s' % (tb.short, a, ' '.join('%02X' % c for c in tb.t[a:a + 16])), file=sys.stderr)

    # ─── names ────────────────────────────────────────────────────────────
    def is_seg(self, a):
        tb = self.tb()
        if a < 36 or a + 4 > tb.n or tb.t[a] not in NAME_FIRST:
            return False
        return all(c in NAME_CHARS for c in tb.t[a:a + 4])

    def seg(self, a):
        if not self.is_seg(a):
            raise Bad('%s: not a name segment at 0x%X (%r)' % (self.tb().short, a, bytes(self.raw(a, 4))))
        return self.tb().t[a:a + 4].decode(), a + 4

    def namestring(self, a):
        """NameString at a: (text, end); '.' between segments, a leading
        '\\' or '^'s as written, a NullName as ''"""
        s = ''
        if self.u8(a) == 0x5C:
            s = '\\'
            a += 1
        while self.u8(a) == 0x5E:
            s += '^'
            a += 1
        c = self.u8(a)
        if c == 0x00:
            return s, a + 1
        if c == 0x2E:
            x, a = self.seg(a + 1)
            y, a = self.seg(a)
            return s + x + '.' + y, a
        if c == 0x2F:
            cnt = self.u8(a + 1)
            if cnt == 0:
                raise Bad('%s: MultiNamePrefix with no segment at 0x%X' % (self.tb().short, a))
            a += 2
            parts = []
            for _ in range(cnt):
                x, a = self.seg(a)
                parts.append(x)
            return s + '.'.join(parts), a
        x, a = self.seg(a)
        return s + x, a

    # ─── the namespace ────────────────────────────────────────────────────
    def base(self, scope, ups):
        parts = scope.split('.') if scope else []
        if ups > len(parts):
            return None
        return parts[:len(parts) - ups] if ups else parts

    def resolve(self, text, scope):
        """The absolute path a name string names from `scope`: found where the
        lookup rule finds it (the scope, then each of its parents), else None"""
        if text.startswith('\\'):
            return text[1:] if text[1:] in self.ns else (None if text[1:] else '')
        ups = text.count('^')
        rel = text.split('^')[-1]
        base = self.base(scope, ups)
        if base is None:
            return None
        while True:
            p = '.'.join(base + [rel]) if base else rel
            if p in self.ns:
                return p
            if not base:
                return None
            base.pop()

    def place(self, text, scope):
        """Where an object named `text` defined from `scope` goes: the scope
        after its '^'s, then the name (the parents of an absolute path are
        made into scopes when they are not there yet)"""
        if text.startswith('\\'):
            p = ''
            for x in text[1:].split('.'):
                p = (p + '.' + x) if p else x
                if p not in self.ns and p != text[1:]:
                    self.ns[p] = ['Scope', 0, self.ti, 0]
                    self.order.append(p)
            return text[1:]
        base = self.base(scope, text.count('^'))
        rel = text.split('^')[-1]
        return '.'.join(base + [rel]) if base else rel

    def define(self, text, scope, kind, argc=0, at=0):
        p = self.place(text, scope)
        if p not in self.ns:
            self.order.append(p)
        self.ns[p] = [kind, argc, self.ti, at]
        self.kinds[kind] += 1
        return p

    def argc_of(self, text, scope, at=0):
        """Is the name a method here, and a call? Its argument count, else -1.
        A definition wins over an External declaration; an External says it
        only when it says MethodObj."""
        p = self.resolve(text, scope)
        if p is None or p not in self.ns:
            return -1
        k = self.ns[p]
        if k[0] == 'Method':
            if self.phase == 2 and len(k) > 5 and k[5] is not None and k[5] != k[1]:
                self.bad_argc.append('%s: %s is declared with %d arguments and defined with %d' % (self.tb().short, p, k[5], k[1]))
                k[5] = None
            return k[1]
        if k[0] == 'External':
            return k[1] if k[4] == 8 and k[1] != 0xFF else -1
        return -1

    # ─── one operand (TermArg, Target, SuperName, NameString) ─────────────
    def starts_operand(self, a):
        """Can the byte at a begin an operand? (A statement that cannot
        yield a value, a named object, anything else, the table's end: no.)"""
        if a >= self.tb().n:
            return False
        op = self.u8(a)
        if op in SHAPES or op in (0x00, 0x01, 0xFF, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x92):
            return True
        if op in (0x11, 0x12, 0x13, 0x5C, 0x5E, 0x2E, 0x2F) or 0x60 <= op <= 0x6E:
            return True
        if op == 0x5B:
            sub = self.u8(a + 1)
            return sub in EXT or sub in (0x30, 0x31, 0x33)
        return self.is_seg(a)

    def operand(self, a, scope, depth=0):
        """End of the operand at a. A name that is a method here is a call:
        its arguments follow."""
        if depth > 200:
            raise Bad('%s: operands nested deeper than 200 at 0x%X' % (self.tb().short, a))
        op = self.u8(a)
        if op == 0x5B:
            sub = self.u8(a + 1)
            if sub == 0x30 or sub == 0x31:
                self.count(0x5B00 | sub, a)
                return a + 2
            if sub == 0x33:
                self.count(0x5B33, a)
                return a + 3
            if sub not in EXT:
                raise Bad('%s: extended opcode 5B %02X at 0x%X is not one that yields a value' % (self.tb().short, sub, a))
            self.count(0x5B00 | sub, a)
            return self.shape(a + 2, EXT[sub][1], scope, depth)
        if op == 0x92:
            sub = self.u8(a + 1)
            self.count(0x92 if sub not in LNOT else 0x9200 | sub, a)
            return self.shape(a + (1 if sub not in LNOT else 2), LNOT.get(sub, LNOT[None])[1], scope, depth)
        if op in SHAPES:
            self.count(op, a)
            return self.shape(a + 1, SHAPES[op][1], scope, depth)
        if op in (0x00, 0x01, 0xFF):
            self.count(op, a)
            return a + 1
        if op == 0x0A:
            self.count(op, a)
            self.need(a, 2)
            return a + 2
        if op == 0x0B:
            self.count(op, a)
            self.need(a, 3)
            return a + 3
        if op == 0x0C:
            self.count(op, a)
            self.need(a, 5)
            return a + 5
        if op == 0x0E:
            self.count(op, a)
            self.need(a, 9)
            return a + 9
        if op == 0x0D:
            self.count(op, a)
            _b, e = self.stringend(a)
            return e
        if op in (0x11, 0x12, 0x13):
            self.count(op, a)
            e, _l = self.pkgend(a + 1)
            return e
        if 0x60 <= op <= 0x6E:
            self.count(op, a)
            return a + 1
        if op in (0x5C, 0x5E, 0x2E, 0x2F) or self.is_seg(a):
            self.count(op if op in (0x5C, 0x5E, 0x2E, 0x2F) else 0x5F, a)
            s, a = self.namestring(a)
            n = self.argc_of(s, scope, a)
            if n > 7:
                raise Bad('%s: method %s at 0x%X says it takes %d arguments' % (self.tb().short, s, a, n))
            for _ in range(max(n, 0)):
                # a call may pass fewer arguments than the method takes
                # (what cannot begin an operand is not one)
                if not self.starts_operand(a):
                    self.missing += 1
                    self.missing_at.append('%s 0x%X' % (self.tb().short, a))
                    break
                a = self.operand(a, scope, depth + 1)
            return a
        raise Bad('%s: the term at 0x%X (byte %02X) yields no value and is no statement' % (self.tb().short, a, op))

    def shape(self, a, sh, scope, depth):
        if sh[:1] == '?':
            # a PkgLength in every dialect but Microsoft's, whose compiler
            # leaves it out of CreateField (a name is never a length)
            b = self.u8(a)
            name_start = b in (0x5C, 0x5E, 0x2E, 0x2F) or self.is_seg(a)
            if name_start or self.tb().microsoft:
                sh = sh[1:]
                self.no_pkg += 1
            else:
                sh = 'P' + sh[1:]
        if sh.startswith('P'):
            e, _l = self.pkgend(a)
            return e
        for what in sh.split():
            if what == 'M':
                if self.u8(a) > 5:
                    raise Bad('%s: match opcode %02X at 0x%X' % (self.tb().short, self.u8(a), a))
                self.count(0x100 | self.u8(a), a)
                a += 1
            elif what == 'B':
                a += 1
            elif what == 'W':
                self.need(a, 2)
                a += 2
            else:
                # an operand may be missing in these tables (a comparison
                # with one): what cannot begin one is not one
                if not self.starts_operand(a):
                    self.missing += 1
                    self.missing_at.append('%s 0x%X' % (self.tb().short, a))
                    continue
                a = self.operand(a, scope, depth + 1)
        return a

    # ─── field lists ──────────────────────────────────────────────────────
    def fieldlist(self, a, end):
        """The units of a Field/IndexField/BankField list from a to end:
        (name, bit offset, bit length), in order. An offset is rounded up to
        the next byte first. Tag 0x03 counts bytes; tag 0x00 counts bits in
        the tables of Microsoft's compiler (see -u)."""
        tb = self.tb()
        unit00 = self.o.unit00 or ('bit' if tb.microsoft else 'byte')
        bit = 0
        while a < end:
            tag = tb.t[a]
            self.ftags[tag] += 1
            if tag == 0x00 or tag == 0x03:
                v, l = self.pkglen(a + 1)
                e = a + 1 + l
                if e > end:
                    raise Bad('%s: the offset element at 0x%X runs past the field list' % (tb.short, a))
                bit = (bit + 7) & ~7
                bit += v if (tag == 0x00 and unit00 == 'bit') else v * 8
                a = e
            elif tag == 0x01:                     # AccessField: AccessType AccessAttrib
                if a + 3 > end:
                    raise Bad('%s: AccessField at 0x%X runs past the field list' % (tb.short, a))
                self.accs[tb.t[a + 1]] += 1
                a += 3
            elif tag == 0x02:                     # ConnectField
                if self.u8(a + 1) == 0x11:
                    e, _l = self.pkgend(a + 2)
                else:
                    _s, e = self.namestring(a + 1)
                if e > end:
                    raise Bad('%s: ConnectField at 0x%X runs past the field list' % (tb.short, a))
                a = e
            elif tag in NAME_FIRST:
                name, a = self.seg(a)
                v, l = self.pkglen(a)
                if a + l > end:
                    raise Bad('%s: field %s at 0x%X runs past the field list' % (tb.short, name, a))
                yield name, bit, v              # the length is a count of bits
                bit += v
                a += l
            else:
                raise Bad('%s: the field list holds byte %02X at 0x%X' % (tb.short, tag, a))

    # ─── term lists ───────────────────────────────────────────────────────
    def termlist(self, a, end, scope):
        """Every term from a to end. The end is checked against what the
        terms say."""
        if self.depth > 200:
            raise Bad('%s: scopes nested deeper than 200 at 0x%X' % (self.tb().short, a))
        self.depth += 1
        first = a
        while a < end:
            self.trail.append(a)
            if len(self.trail) > 12:
                self.trail.pop(0)
            a = self.term(a, scope)
        self.depth -= 1
        if a != end:
            # the terms say where the list ends; a length that disagrees is
            # counted (these tables have some) and the terms win when they
            # say more, the length when it says more
            self.overrun += 1
            if a < end:
                a = end
        return a

    def block(self, b, e, scope):
        """A block from b to the end e its length gives: where it really ends"""
        return self.termlist(b, e, scope)

    def named(self, op, a, scope):
        """A named object at a (after its opcode). Returns (end, the scope it
        opens or None)"""
        if op == 0x06:                             # Alias
            s, a = self.namestring(a)
            d, a = self.namestring(a)
            self.define(d, scope, 'Alias')
            return a, None
        if op == 0x08:                             # Name
            s, a = self.namestring(a)
            e = self.operand(a, scope)
            self.define(s, scope, 'Name', 0, a)
            return e, None
        if op == 0x10:                             # Scope
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            p = self.place(s, scope)
            self.kinds['Scope'] += 1
            return self.block(b, e, p), None
        if op == 0x14:                             # Method
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            flags = self.u8(b)
            self.argcounts[flags & 7] += 1
            self.serial[(flags >> 3) & 1] += 1
            p = self.place(s, scope)
            declared = self.ns.get(p)
            self.methods.append((p, self.ti, b + 1, e, scope))
            # [kind, argc, table, flags at, declared argc or None]
            self.ns[p] = ['Method', flags & 7, self.ti, b, None if declared is None else declared[0]]
            self.kinds['Method'] += 1
            if p not in self.order:
                self.order.append(p)
            # the body is walked in the second phase
            return e, None
        if op == 0x15:                             # External
            s, a = self.namestring(a)
            typ = self.u8(a)
            argc = self.u8(a + 1)
            self.exttypes[typ] += 1
            p = self.place(s, scope)
            if p not in self.ns:
                self.order.append(p)
                self.ns[p] = ['External', argc, self.ti, a, typ]
                self.kinds['External'] += 1
            return a + 2, None
        raise Bad('not a named object: %02X' % op)

    def extnamed(self, sub, a, scope):
        if sub == 0x80:                            # OperationRegion
            s, b = self.namestring(a)
            at = b
            space = self.u8(b)
            b = self.operand(b + 1, scope)
            b = self.operand(b, scope)
            p = self.define(s, scope, 'OperationRegion', 0, at)
            self.spaces[space] += 1
            self.regions[p] = space
            return b, None
        if sub == 0x81:                            # Field
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            self.accs[self.u8(b)] += 1
            self.kinds['Field'] += 1
            rp = self.resolve(s, scope)
            for name, bit, ln in self.fieldlist(b + 1, e):
                p = self.define(name, scope, 'FieldUnit')
                self.fields[p] = (rp, bit, ln)
            return e, None
        if sub == 0x82:                            # Device
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            p = self.place(s, scope)
            if p not in self.ns:
                self.order.append(p)
            self.ns[p] = ['Device', 0, self.ti, 0]
            self.kinds['Device'] += 1
            return self.block(b, e, p), None
        if sub == 0x83:                            # Processor
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            self.define(s, scope, 'Processor')
            return e, None
        if sub == 0x84:                            # PowerResource
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            p = self.place(s, scope)
            if p not in self.ns:
                self.order.append(p)
            self.ns[p] = ['PowerResource', 0, self.ti, 0]
            self.kinds['PowerResource'] += 1
            # after the name: the system level (a byte), the resource order (two)
            return self.block(b + 3, e, p), None
        if sub == 0x85:                            # ThermalZone
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            p = self.place(s, scope)
            if p not in self.ns:
                self.order.append(p)
            self.ns[p] = ['ThermalZone', 0, self.ti, 0]
            self.kinds['ThermalZone'] += 1
            return self.block(b, e, p), None
        if sub == 0x86:                            # IndexField
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            d, b = self.namestring(b)
            self.accs[self.u8(b)] += 1
            self.kinds['IndexField'] += 1
            ip = self.resolve(s, scope)
            dp = self.resolve(d, scope)
            for name, bit, ln in self.fieldlist(b + 1, e):
                p = self.define(name, scope, 'FieldUnit')
                self.fields[p] = ('index', ip, dp, bit, ln)
            return e, None
        if sub == 0x87:                            # BankField
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            d, b = self.namestring(b)
            b = self.operand(b, scope)
            self.accs[self.u8(b)] += 1
            self.kinds['BankField'] += 1
            rp = self.resolve(s, scope)
            bp = self.resolve(d, scope)
            for name, bit, ln in self.fieldlist(b + 1, e):
                p = self.define(name, scope, 'FieldUnit')
                self.fields[p] = ('bank', rp, bp, bit, ln)
            return e, None
        if sub == 0x88:                            # Mutex
            e, l = self.pkgend(a)
            s, b = self.namestring(a + l)
            self.define(s, scope, 'Mutex')
            return e, None
        if sub == 0x89:                            # Event
            s, b = self.namestring(a)
            self.define(s, scope, 'Event')
            return b, None
        if sub == 0x8A:                            # DataRegion
            s, b = self.namestring(a)
            for _ in range(3):
                _x, b = self.namestring(b)
            self.define(s, scope, 'DataRegion')
            return b, None
        raise Bad('extended opcode 5B %02X is not a named object' % sub)

    def term(self, a, scope):
        """One term at a: its end"""
        op = self.u8(a)
        if op == 0x5B:
            sub = self.u8(a + 1)
            self.count(0x5B00 | sub, a)
            if sub in EXT_NAMED:
                e, _new = self.extnamed(sub, a + 2, scope)
                return e
            if sub in EXT:
                return self.shape(a + 2, EXT[sub][1], scope, 0)
            raise Bad('%s: extended opcode 5B %02X at 0x%X is not known' % (self.tb().short, sub, a))
        if op in (0x06, 0x08, 0x10, 0x14, 0x15):
            self.count(op, a)
            e, _new = self.named(op, a + 1, scope)
            return e
        if op in (0xA0, 0xA2):
            self.count(op, a)
            e, l = self.pkgend(a + 1)
            b = self.operand(a + 1 + l, scope)
            if b > e:
                # the condition alone is longer than the block's length (a
                # wrong length in the table): the terms still say where it ends
                self.overrun += 1
                e = b
            return self.block(b, e, scope)
        if op == 0xA1:
            self.count(op, a)
            e, l = self.pkgend(a + 1)
            return self.block(a + 1 + l, e, scope)
        return self.operand(a, scope)

    def load(self, path):
        tb = Table(path)
        self.ti = len(self.tables)
        self.tables.append(tb)
        if tb.sig not in ('DSDT', 'SSDT', 'PSDT'):
            return tb, 'no AML'
        self.trail = []
        stop = None
        try:
            self.termlist(36, tb.n, '')
        except Bad as ex:
            stop = str(ex)
            self.errors.append(stop + '  (after: %s)' % ' '.join('%05X' % x for x in self.trail))
        return tb, stop

    def walk_bodies(self):
        """The second phase: every method body, now that every method is known"""
        self.phase = 2
        for p, ti, b, e, scope in self.methods:
            self.ti = ti
            self.trail = []
            try:
                self.termlist(b, e, p)
            except Bad as ex:
                self.errors.append('in method \\%s: %s  (after: %s)' % (p, ex, ' '.join('%05X' % x for x in self.trail)))
                self.depth = 0

    # ─── the pseudo-ASL printer (for -x) ──────────────────────────────────
    def const_at(self, a):
        op = self.u8(a)
        if op == 0x00:
            return 0, a + 1
        if op == 0x01:
            return 1, a + 1
        if op == 0xFF:
            return 0xFFFFFFFFFFFFFFFF, a + 1
        if op == 0x0A:
            return self.u8(a + 1), a + 2
        if op == 0x0B:
            return int.from_bytes(self.raw(a + 1, 2), 'little'), a + 3
        if op == 0x0C:
            return int.from_bytes(self.raw(a + 1, 4), 'little'), a + 5
        if op == 0x0E:
            return int.from_bytes(self.raw(a + 1, 8), 'little'), a + 9
        return None, a

    def hx(self, v):
        return '0x%X' % v

    def pname(self, text, scope):
        p = self.resolve(text, scope)
        return text if p is None else ('\\' + p if p else '\\')

    def pexpr(self, a, scope, ind):
        """(text, end, kind) of the operand at a; kind 'name' when it is a
        plain name"""
        op = self.u8(a)
        pad = '    ' * ind
        if op in (0x00, 0x01, 0xFF, 0x0A, 0x0B, 0x0C, 0x0E):
            v, e = self.const_at(a)
            return self.hx(v), e, 'const'
        if op == 0x0D:
            b, e = self.stringend(a)
            return '"%s"' % self.tb().t[b:e - 1].decode('latin1'), e, 'str'
        if op == 0x11:
            e, l = self.pkgend(a + 1)
            sz, b = self.const_at(a + 1 + l)
            data = self.tb().t[b:e]
            body = ' '.join('%02X' % c for c in data[:24]) + (' /* %d bytes */' % len(data) if len(data) > 24 else '')
            return 'Buffer (%s) {%s}' % (self.hx(sz or 0), body), e, 'buf'
        if op in (0x12, 0x13):
            e, l = self.pkgend(a + 1)
            parts = []
            if op == 0x12:
                n = self.u8(a + 1 + l)     # the count is one byte
                b = a + 2 + l
            else:
                n, b = self.const_at(a + 1 + l)
            while b < e:
                t, b, _k = self.pexpr(b, scope, ind + 1)
                parts.append(t)
            text = 'Package (%s)' % (self.hx(n if n is not None else len(parts)) if op == 0x12 else self.hx(n or 0))
            if len(' '.join(parts)) + ind * 4 < 100:
                return text + ' {%s}' % (', '.join(parts)), e, 'pkg'
            return text + ' {\n' + pad + '    ' + (',\n' + pad + '    ').join(parts) + '\n' + pad + '}', e, 'pkg'
        if op in (0x5C, 0x5E, 0x2E, 0x2F) or self.is_seg(a):
            s, e = self.namestring(a)
            n = self.argc_of(s, scope, e)
            name = self.pname(s, scope)
            if n < 0:
                return name, e, 'name'
            args = []
            for _ in range(n):
                t, e, _k = self.pexpr(e, scope, ind)
                args.append(t)
            return '%s (%s)' % (name, ', '.join(args)), e, 'call'
        if 0x60 <= op <= 0x6E:
            return (('Local%d' % (op - 0x60)) if op <= 0x67 else ('Arg%d' % (op - 0x68))), a + 1, 'name'
        if op == 0x5B:
            sub = self.u8(a + 1)
            if sub == 0x30:
                return 'Revision', a + 2, 'const'
            if sub == 0x31:
                return 'Debug', a + 2, 'name'
            if sub == 0x33:
                return 'Timer (%s)' % ('Absolute' if self.u8(a + 2) else 'Relative'), a + 3, 'call'
            if sub not in EXT:
                raise Bad('extended opcode 5B %02X at 0x%X is not one that yields a value' % (sub, a))
            name, sh, _k = EXT[sub]
            return self.pop(a + 2, name, sh, scope, ind)
        if op == 0x92:
            sub = self.u8(a + 1)
            name, sh, _k = LNOT.get(sub, LNOT[None])
            return self.pop(a + (1 if sub not in LNOT else 2), name, sh, scope, ind)
        if op not in SHAPES:
            raise Bad('%s: the term at 0x%X (byte %02X) yields no value' % (self.tb().short, a, op))
        name, sh, _k = SHAPES[op]
        return self.pop(a + 1, name, sh, scope, ind)

    BIN = {'Add': '+', 'Subtract': '-', 'Multiply': '*', 'Divide': '/', 'Modulo': '%', 'ShiftLeft': '<<',
           'ShiftRight': '>>', 'And': '&', 'Or': '|', 'Xor': '^', 'Nand': '~&', 'Nor': '~|',
           'LEqual': '==', 'LGreater': '>', 'LGreaterEqual': '>=', 'LLess': '<', 'LLessEqual': '<=',
           'LNotEqual': '!=', 'LAnd': '&&', 'LOr': '||'}

    def pop(self, a, name, sh, scope, ind):
        if sh.startswith('P'):
            e, _l = self.pkgend(a)
            return '%s (/* %d bytes */)' % (name, e - a), e, 'call'
        args = []
        for what in sh.split():
            if what == 'M':
                args.append(MATCH[self.u8(a)])
                a += 1
            elif what == 'B':
                args.append(str(self.u8(a)))
                a += 1
            elif what == 'W':
                args.append('0x%X' % int.from_bytes(self.raw(a, 2), 'little'))
                a += 2
            else:
                t, a, k = self.pexpr(a, scope, ind)
                args.append(t)
        if name in self.BIN and len(args) >= 2:
            if len(args) == 2:
                return '(%s %s %s)' % (args[0], self.BIN[name], args[1]), a, 'call'
            if args[2] in ('0x0', 'Zero'):
                return '(%s %s %s)' % (args[0], self.BIN[name], args[1]), a, 'call'
            return '%s = (%s %s %s)' % (args[2], args[0], self.BIN[name], args[1]), a, 'call'
        if name == 'LNot':
            return '!%s' % args[0], a, 'call'
        if name == 'Store':
            return '%s = %s' % (args[1], args[0]), a, 'call'
        if name == 'CopyObject':
            return '%s := %s' % (args[1], args[0]), a, 'call'
        if name in ('Increment', 'Decrement'):
            return '%s%s' % (args[0], '++' if name == 'Increment' else '--'), a, 'call'
        if name == 'Return':
            return 'Return (%s)' % args[0], a, 'call'
        if name == 'DeRefOf':
            return '*%s' % args[0], a, 'call'
        if name == 'RefOf':
            return '&%s' % args[0], a, 'call'
        return '%s (%s)' % (name, ', '.join(args)), a, 'call'

    def print_fields(self, a, end, pad):
        bit = 0
        for name, bo, ln in self.fieldlist(a, end):
            if bo != bit:
                self.out.write('%s    Offset (0x%X),\n' % (pad, bo // 8))
                bit = bo
            self.out.write('%s    %-8s, %d,\n' % (pad, name, ln))
            bit = bo + ln

    def pstat(self, a, scope, ind):
        """Print the term at a; returns its end"""
        pad = '    ' * ind
        op = self.u8(a)
        where = ('/* %05X */ ' % a) if self.print_offsets else ''
        if op == 0x5B and self.u8(a + 1) in EXT_NAMED:
            sub = self.u8(a + 1)
            a2 = a + 2
            if sub == 0x80:                       # OperationRegion
                s, b = self.namestring(a2)
                space = self.u8(b)
                t1, b, _k = self.pexpr(b + 1, scope, ind)
                t2, b, _k = self.pexpr(b, scope, ind)
                self.out.write('%s%sOperationRegion (%s, %s, %s, %s)\n' % (pad, where, self.pname(s, scope), SPACES.get(space, '%d' % space), t1, t2))
                return b
            if sub == 0x81:                       # Field
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                fl = self.u8(b)
                self.out.write('%s%sField (%s, %s, %s, %s)\n%s{\n' % (pad, where, self.pname(s, scope), ACC.get(fl & 0xF, 'As(%d)' % (fl & 0xF)), 'Lock' if fl & 0x10 else 'NoLock', UPDATE[(fl >> 5) & 3], pad))
                self.print_fields(b + 1, e, pad)
                self.out.write('%s}\n' % pad)
                return e
            if sub in (0x82, 0x85):               # Device, ThermalZone
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                self.out.write('%s%s%s (%s)\n%s{\n' % (pad, where, EXT_NAMED[sub], self.pname(s, scope), pad))
                self.print_body(b, e, self.place(s, scope), ind + 1)
                self.out.write('%s}\n' % pad)
                return e
            if sub == 0x83:                       # Processor
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                self.out.write('%s%sProcessor (%s, 0x%X, 0x%X, 0x%X)\n' % (pad, where, self.pname(s, scope), self.u8(b), int.from_bytes(self.raw(b + 1, 4), 'little'), self.u8(b + 5)))
                return e
            if sub == 0x84:                       # PowerResource
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                self.out.write('%s%sPowerResource (%s, 0x%X, 0x%X)\n%s{\n' % (pad, where, self.pname(s, scope), self.u8(b), int.from_bytes(self.raw(b + 1, 2), 'little'), pad))
                self.print_body(b + 3, e, self.place(s, scope), ind + 1)
                self.out.write('%s}\n' % pad)
                return e
            if sub in (0x86, 0x87):               # IndexField, BankField
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                d, b = self.namestring(b)
                bank = ''
                if sub == 0x87:
                    t, b, _k = self.pexpr(b, scope, ind)
                    bank = ', %s' % t
                fl = self.u8(b)
                self.out.write('%s%s%s (%s, %s%s, %s, %s, %s)\n%s{\n' % (pad, where, EXT_NAMED[sub], self.pname(s, scope), self.pname(d, scope), bank, ACC.get(fl & 0xF, '%d' % (fl & 0xF)), 'Lock' if fl & 0x10 else 'NoLock', UPDATE[(fl >> 5) & 3], pad))
                self.print_fields(b + 1, e, pad)
                self.out.write('%s}\n' % pad)
                return e
            if sub == 0x88:                       # Mutex
                e, l = self.pkgend(a2)
                s, b = self.namestring(a2 + l)
                self.out.write('%s%sMutex (%s, 0x%X)\n' % (pad, where, self.pname(s, scope), self.u8(b)))
                return e
            if sub == 0x89:                       # Event
                s, b = self.namestring(a2)
                self.out.write('%s%sEvent (%s)\n' % (pad, where, self.pname(s, scope)))
                return b
            s, b = self.namestring(a2)            # DataRegion
            self.out.write('%s%sDataRegion (%s)\n' % (pad, where, self.pname(s, scope)))
            return b
        if op == 0x08:
            s, b = self.namestring(a + 1)
            t, e, _k = self.pexpr(b, scope, ind)
            self.out.write('%s%sName (%s, %s)\n' % (pad, where, self.pname(s, scope), t))
            return e
        if op == 0x06:
            s, b = self.namestring(a + 1)
            d, e = self.namestring(b)
            self.out.write('%s%sAlias (%s, %s)\n' % (pad, where, self.pname(s, scope), self.pname(d, scope)))
            return e
        if op == 0x15:
            s, b = self.namestring(a + 1)
            self.out.write('%s%sExternal (%s, %s%s)\n' % (pad, where, self.pname(s, scope), OTYPES.get(self.u8(b), self.u8(b)), '' if self.u8(b) != 8 else ', %d' % self.u8(b + 1)))
            return b + 2
        if op == 0x10:
            e, l = self.pkgend(a + 1)
            s, b = self.namestring(a + 1 + l)
            self.out.write('%s%sScope (%s)\n%s{\n' % (pad, where, self.pname(s, scope), pad))
            self.print_body(b, e, self.place(s, scope), ind + 1)
            self.out.write('%s}\n' % pad)
            return e
        if op == 0x14:
            e, l = self.pkgend(a + 1)
            s, b = self.namestring(a + 1 + l)
            flags = self.u8(b)
            self.out.write('%s%sMethod (%s, %d, %s)\n%s{\n' % (pad, where, self.pname(s, scope), flags & 7, 'Serialized' if flags & 8 else 'NotSerialized', pad))
            self.print_body(b + 1, e, self.place(s, scope), ind + 1)
            self.out.write('%s}\n' % pad)
            return e
        if op in (0xA0, 0xA2):
            e, l = self.pkgend(a + 1)
            t, b, _k = self.pexpr(a + 1 + l, scope, ind)
            self.out.write('%s%s%s (%s)\n%s{\n' % (pad, where, 'If' if op == 0xA0 else 'While', t, pad))
            self.print_body(b, e, scope, ind + 1)
            self.out.write('%s}\n' % pad)
            return e
        if op == 0xA1:
            e, l = self.pkgend(a + 1)
            self.out.write('%s%sElse\n%s{\n' % (pad, where, pad))
            self.print_body(a + 1 + l, e, scope, ind + 1)
            self.out.write('%s}\n' % pad)
            return e
        if op in (0xA3, 0xA5, 0x9A, 0xCC):
            self.out.write('%s%s%s\n' % (pad, where, {0xA3: 'NoOp', 0xA5: 'Break', 0x9A: 'Continue', 0xCC: 'BreakPoint'}[op]))
            return a + 1
        t, e, k = self.pexpr(a, scope, ind)
        if k == 'name':
            k2 = self.ns.get(self.resolve(t, scope))
            t = '%s   /* %s */' % (t, k2[0] if k2 else '?')
        self.out.write('%s%s%s\n' % (pad, where, t))
        return e

    def print_body(self, a, end, scope, ind):
        while a < end:
            a = self.pstat(a, scope, ind)


class Opts:
    pass


def main():
    o = Opts()
    o.verbose = o.names = False
    o.ctx = None
    o.show = o.offsets = False
    o.find = None
    o.unit00 = None
    files = []
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        x = args[i]
        if x == '-v':
            o.verbose = True
        elif x == '-names':
            o.names = True
        elif x == '-o':
            i += 1
            o.ctx = int(args[i], 16)
            if o.ctx > 0xFF:
                o.ctx = 0x5B00 | (o.ctx & 0xFF)
        elif x == '-x':
            o.show = args[i + 1].lstrip('\\')
            i += 1
        elif x == '-i':
            o.offsets = True
        elif x == '-u':
            o.unit00 = args[i + 1]
            i += 1
        elif x == '-find':
            o.find = args[i + 1]
            i += 1
        else:
            files.append(x)
        i += 1
    if not files:
        print(__doc__)
        return 2
    aml = Aml(o)
    aml.print_offsets = o.offsets
    rc = 0
    per_table = []
    for f in files:
        before = len(aml.order)
        tb, stop = aml.load(f)
        per_table.append((tb, len(aml.order) - before, stop))
    names_phase1 = len(aml.order)
    aml.walk_bodies()
    for tb, n, stop in per_table:
        print('%-12s %s %7d bytes  AML 36..0x%X  %4d names%s' % (tb.short, tb.sig, tb.length, tb.n, n, '  STOPPED: ' + stop if stop and stop != 'no AML' else ''))
    print('namespace: %d names; %d errors' % (len(aml.order), len(aml.errors)))
    for e in aml.errors[:40]:
        print('  ERROR ' + e)
        rc = 1
    print('kinds: %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(aml.kinds.items(), key=lambda kv: -kv[1])))
    print('methods by argument count 0..7: %s; serialized %d, not %d' % ([aml.argcounts[k] for k in range(8)], aml.serial[1], aml.serial[0]))
    print('operation regions by space: %s' % ', '.join('%s %d' % (SPACES.get(k, 'other %d' % k), v) for k, v in sorted(aml.spaces.items())))
    print('field access bytes: %s' % ', '.join('%d (type %d, %s, %s) %d' % (k, k & 0xF, 'Lock' if k & 0x10 else 'NoLock', UPDATE[(k >> 5) & 3], v) for k, v in sorted(aml.accs.items())))
    print('field list elements: %s' % ', '.join({0: 'tag 0x00 (an offset)', 1: 'tag 0x01 (AccessAs)', 2: 'tag 0x02 (a connection)', 3: 'tag 0x03 (an offset)'}.get(k, 'byte %02X' % k) + ' %d' % v for k, v in sorted(aml.ftags.items())))
    print('externals by type: %s' % ', '.join('%s %d' % (OTYPES.get(k, k), v) for k, v in sorted(aml.exttypes.items())))
    print('opcodes used, %d kinds:' % len(aml.ops))
    for k, v in sorted(aml.ops.items()):
        print('  %-6s %-24s %d' % (fmt_op(k), opname(k), v))
    if aml.short_pkg:
        print('packages of length 0 (empty strings): %d' % aml.short_pkg)
    if aml.no_pkg:
        print('CreateField without a length: %d' % aml.no_pkg)
    if aml.missing:
        print('operands left out (a call with fewer arguments, a comparison with one operand, and such): %d, at %s' % (aml.missing, ', '.join(aml.missing_at[:12])))
    if aml.overrun:
        print('blocks whose terms and length disagree: %d' % aml.overrun)
    if o.ctx is not None:
        print('opcode %s (%s): %d times' % (fmt_op(o.ctx), opname(o.ctx), aml.ctx_hits))
    if aml.bad_argc:
        print('calls whose declaration and definition disagree (%d):' % len(aml.bad_argc))
        for e in aml.bad_argc[:20]:
            print('  ' + e)
    if o.find:
        for p in aml.order:
            if o.find in p:
                print('  \\%-50s %s' % (p, aml.ns[p][0]))
    if o.names:
        for p in aml.order:
            k = aml.ns[p]
            extra = ''
            if p in aml.regions:
                extra = '  (%s)' % SPACES.get(aml.regions[p], aml.regions[p])
            if p in aml.fields:
                extra = '  %s' % (aml.fields[p],)
            if k[0] == 'Method':
                extra = '  (%d args)' % k[1]
            if k[0] == 'External':
                extra = '  (%s)' % OTYPES.get(k[4], k[4])
            print('  \\%-56s %s%s' % (p, k[0], extra))
    if o.show:
        # the path as typed (\_SB.PCI0, names of any length) finds its node
        want = o.show.lstrip('\\')
        k = aml.ns.get(want)
        if k is None:
            padded = '.'.join((x + '____')[:4] for x in want.split('.'))
            k = aml.ns.get(padded)
            o.show = padded
        if k is None:
            print('no object named \\%s' % o.show)
        elif k[0] == 'Method':
            p, ti, b, e, scope = [m for m in aml.methods if m[0] == o.show][0]
            aml.phase = 2
            aml.ti = ti
            print('Method (\\%s, %d, %s)  /* %s, body 0x%X..0x%X */' % (p, k[1], 'Serialized' if aml.u8(k[3]) & 8 else 'NotSerialized', aml.tables[ti].short, b, e))
            print('{')
            aml.print_body(b, e, p, 1)
            print('}')
        else:
            aml.phase = 2
            aml.ti = k[2]
            t, e, _kind = aml.pexpr(k[3], p if False else o.show.rpartition('.')[0], 0)
            print('\\%s = %s   /* %s */' % (o.show, t, k[0]))
    return rc


if __name__ == '__main__':
    sys.exit(main())
