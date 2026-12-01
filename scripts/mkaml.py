#!/usr/bin/env python3
# mkaml.py — ACPI tables written by hand, in AML, for the kernel's reader
# (kernel/aml.fd) to load from the test disk (`amlload /FILE.BIN`) and to be
# asked about (`aml \_SB.BAT0._BST`).
#
#   python -I scripts/mkaml.py <out dir>
#
# writes, each an SSDT-shaped table with its checksum:
#   TESTAML.BIN   names of every constant kind, arithmetic, logic, strings,
#                 buffers, packages, aliases, methods with arguments, locals,
#                 branches and loops, buffer fields, fields over ports
#   BATTEST.BIN   a battery, an adapter, a lid and a thermal zone as a
#                 laptop's firmware describes them (their values are
#                 constants here: what a machine answers at the ports is
#                 its own)
#   EVENTEST.BIN  Mutex, Event, PowerResource, Processor, ThermalZone,
#                 IndexField, BankField, Alias, External: the named objects
#                 a reader must step over right
#
# The AML is assembled here byte by byte (no compiler is needed): the
# helpers below are the encoding the ACPI specification gives (a package
# length counts itself; a name is four characters, padded with '_').
import os
import sys

NAME_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def nm(s):
    """A NameSeg: four characters, padded with '_'"""
    s = s.upper()
    assert 1 <= len(s) <= 4 and all(c in NAME_CHARS for c in s), s
    return s.ljust(4, "_").encode()


def path(p):
    """A NameString: \\_SB.PCI0 -> the root character, the segments joined by dots"""
    out = b""
    if p.startswith("\\"):
        out += b"\\"
        p = p[1:]
    elif p.startswith("^"):
        # every caret is one more parent
        while p.startswith("^"):
            out += b"^"
            p = p[1:]
    parts = p.split(".")
    if len(parts) == 1:
        return out + nm(p)
    if len(parts) == 2:
        # the dual-name prefix comes first
        return out + b"\x2e" + nm(parts[0]) + nm(parts[1])
    # the multi-name prefix, then how many segments
    return out + b"\x2f" + bytes([len(parts)]) + b"".join(nm(seg) for seg in parts)


def plen(v):
    """A number in the encoding of a PkgLength (a field unit's width, a count of bits)"""
    assert 0 <= v < 0x40, v
    return bytes([v])


def pkg(body):
    """A PkgLength for `body`, counting itself, before the body"""
    n = len(body)
    # the lead byte keeps six bits (0..63) when alone, else its low four bits
    # and four more bits for every byte after it
    for lead, extra in ((0x00, 0), (0x40, 1), (0x80, 2), (0xC0, 3)):
        v = n + 1 + extra
        if v < (1 << (6 + 4 * extra)):
            if extra == 0:
                return bytes([v]) + body
            return bytes([lead | (v & 0xF)]) + (v >> 4).to_bytes(extra, "little") + body
    raise ValueError("package too long")


def integer(v):
    """The shortest constant for a value"""
    v &= 0xFFFFFFFFFFFFFFFF
    if v == 0:
        return b"\x00"
    if v == 1:
        return b"\x01"
    if v == 0xFFFFFFFFFFFFFFFF:
        return b"\xff"
    if v < 0x100:
        return b"\x0a" + bytes([v])
    if v < 0x10000:
        return b"\x0b" + v.to_bytes(2, "little")
    if v < 0x100000000:
        return b"\x0c" + v.to_bytes(4, "little")
    return b"\x0e" + v.to_bytes(8, "little")


def string(s):
    return b"\x0d" + s.encode() + b"\x00"


def buffer_(data, size=None):
    """Buffer (size) { data }: the size may exceed the data (the rest is zeros)"""
    if size is None:
        size = len(data)
    return b"\x11" + pkg(integer(size) + data)


def package(elements, count=None):
    """Package (count) { elements }"""
    if count is None:
        count = len(elements)
    assert count <= 0xFF
    return b"\x12" + pkg(bytes([count]) + b"".join(elements))


# ─── named objects ──────────────────────────────────────────────────────────
def name(n, value):
    return b"\x08" + path(n) + value


def method(n, args, body, serialized=False):
    return b"\x14" + pkg(path(n) + bytes([args | (0x08 if serialized else 0)]) + body)


def scope(n, body):
    return b"\x10" + pkg(path(n) + body)


def device(n, body):
    return b"\x5b\x82" + pkg(path(n) + body)


def thermal(n, body):
    return b"\x5b\x85" + pkg(path(n) + body)


def power_res(n, level, order, body):
    return b"\x5b\x84" + pkg(path(n) + bytes([level]) + order.to_bytes(2, "little") + body)


def processor(n, ident, addr, length, body):
    return b"\x5b\x83" + pkg(path(n) + bytes([ident]) + addr.to_bytes(4, "little") + bytes([length]) + body)


def region(n, space, base, length):
    """OperationRegion (n, space, base, length): space 0 memory, 1 ports, 2 PCI
    configuration, 3 the embedded controller"""
    return b"\x5b\x80" + path(n) + bytes([space]) + integer(base) + integer(length)


ACC_ANY, ACC_BYTE, ACC_WORD, ACC_DWORD, ACC_QWORD = 0, 1, 2, 3, 4


def _flags(access, lock, preserve):
    return access | (0x10 if lock else 0) | (0 if preserve else 0x20)


def _units(elements):
    return b"".join(nm(n) + plen(bits) for n, bits in elements)


def full_field(region_name, elements, access=ACC_BYTE, lock=False, preserve=True):
    """Field (region) { names }: an element is (name, bits)"""
    return b"\x5b\x81" + pkg(path(region_name) + bytes([_flags(access, lock, preserve)]) + _units(elements))


def index_field(index_name, data_name, elements, access=ACC_BYTE):
    return b"\x5b\x86" + pkg(path(index_name) + path(data_name) + bytes([access]) + _units(elements))


def bank_field(region_name, bank_name, bank_value, elements, access=ACC_BYTE):
    return b"\x5b\x87" + pkg(path(region_name) + path(bank_name) + integer(bank_value)
                             + bytes([access]) + _units(elements))


def alias(src, dst):
    return b"\x06" + path(src) + path(dst)


def external(n, kind, args):
    """External (n, type, arguments): type 8 a method"""
    return b"\x15" + path(n) + bytes([kind, args])


def mutex(n, flags=0):
    return b"\x5b\x01" + path(n) + bytes([flags])


def event(n):
    return b"\x5b\x02" + path(n)


# ─── terms ──────────────────────────────────────────────────────────────────
ZERO, ONE, ONES = b"\x00", b"\x01", b"\xff"
LOCAL = [bytes([0x60 + i]) for i in range(8)]
ARG = [bytes([0x68 + i]) for i in range(7)]
NOOP, BREAK, CONTINUE, BREAKPOINT = b"\xa3", b"\xa5", b"\x9a", b"\xcc"
REVISION, TIMER, DEBUG = b"\x5b\x30", b"\x5b\x33", b"\x5b\x31"

(ADD, SUB, MUL, DIV, MOD, SHL, SHR, AND, OR, XOR, NOT) = (
    b"\x72", b"\x74", b"\x77", b"\x78", b"\x85", b"\x79", b"\x7a", b"\x7b", b"\x7d", b"\x7f", b"\x80")
(CONCAT, INDEX, MID, TOBUF, TOSTR, TOINT, SIZEOF, DEREF, OBJTYPE, REFOF) = (
    b"\x73", b"\x88", b"\x9e", b"\x96", b"\x97", b"\x99", b"\x87", b"\x83", b"\x8e", b"\x71")
(LAND, LOR, LNOT, LEQ, LGT, LLT, LNE, LLE, LGE) = (
    b"\x90", b"\x91", b"\x92", b"\x93", b"\x94", b"\x95", b"\x92\x93", b"\x92\x94", b"\x92\x95")
(CREATE_DWORD, CREATE_WORD, CREATE_BYTE, CREATE_BIT, CREATE_QWORD) = (
    b"\x8a", b"\x8b", b"\x8c", b"\x8d", b"\x8f")
(STORE, RETURN, INCREMENT, DECREMENT) = b"\x70", b"\xa4", b"\x75", b"\x76"


def store(value, target):
    return STORE + value + target


def ret(value):
    return RETURN + value


def iff(pred, body, els=None):
    out = b"\xa0" + pkg(pred + body)
    if els is not None:
        out += b"\xa1" + pkg(els)
    return out


def while_(pred, body):
    return b"\xa2" + pkg(pred + body)


def binop(op, a, b, target=ZERO):
    """Add, Subtract, And, ...: the value goes to `target` (Zero: nowhere) and
    is the term's own value"""
    return op + a + b + target


def condref(source, target):
    return b"\x5b\x12" + source + target


def acquire(m, timeout=0xFFFF):
    return b"\x5b\x23" + path(m) + timeout.to_bytes(2, "little")


def release(m):
    return b"\x5b\x27" + path(m)


def sleep(ms):
    return b"\x5b\x22" + integer(ms)


def stall(us):
    return b"\x5b\x21" + integer(us)


def table(signature, aml, oem="FIDES", table_id="FIDESAML"):
    """A table with its 36-byte header and its checksum"""
    header = signature.encode() + b"\x00\x00\x00\x00" + bytes([2, 0])
    header += oem.encode().ljust(6, b" ") + table_id.encode().ljust(8, b" ")
    header += (1).to_bytes(4, "little") + b"INTL" + (0x20200117).to_bytes(4, "little")
    assert len(header) == 36
    body = bytearray(header + aml)
    body[4:8] = len(body).to_bytes(4, "little")
    body[9] = 0
    body[9] = (-sum(body)) & 0xFF
    assert sum(body) & 0xFF == 0
    return bytes(body)


# ─── the tables ─────────────────────────────────────────────────────────────
def test_aml():
    aml = b""
    # names of every constant kind
    aml += name("\\INT1", integer(0x7B)) + name("\\INT2", integer(0x1234))
    aml += name("\\INT3", integer(0x89ABCDEF)) + name("\\INT4", integer(0x1122334455667788))
    aml += name("\\ZERO", ZERO) + name("\\ONE", ONE) + name("\\ONES", ONES)
    aml += name("\\TEXT", string("Fides"))
    aml += name("\\BUF", buffer_(bytes([1, 2, 3, 4])))
    aml += name("\\BUF8", buffer_(bytes([9]), 8))
    aml += name("\\PKG", package([integer(5), integer(6), string("seven"), buffer_(bytes([8]))]))
    aml += name("\\EMPT", package([]))
    # arithmetic made where it is defined
    aml += name("\\SUM", binop(ADD, integer(20), integer(22)))
    aml += name("\\DIFF", binop(SUB, integer(100), integer(58)))
    aml += name("\\PROD", binop(MUL, integer(6), integer(7)))
    aml += name("\\QUOT", DIV + integer(100) + integer(7) + ZERO + ZERO)
    aml += name("\\MOD", binop(MOD, integer(100), integer(7)))
    aml += name("\\SHL", binop(SHL, ONE, integer(10)))
    aml += name("\\SHR", binop(SHR, integer(0x8000), integer(15)))
    aml += name("\\AND", binop(AND, integer(0xF0F0), integer(0xFF00)))
    aml += name("\\OR", binop(OR, integer(0xF0F0), integer(0x0F0F)))
    aml += name("\\XOR", binop(XOR, integer(0xFF00), integer(0xFFF0)))
    aml += name("\\NEG", binop(SUB, ZERO, integer(5)))
    # logic and comparisons
    aml += name("\\LAND", LAND + ONE + ONES)
    aml += name("\\LOR", LOR + ZERO + ONE)
    aml += name("\\LNOT", LNOT + ZERO)
    aml += name("\\LEQ", LEQ + integer(3) + integer(3))
    aml += name("\\LNE", LNE + integer(3) + integer(4))
    aml += name("\\LGT", LGT + integer(5) + integer(4))
    aml += name("\\LLT", LLT + integer(5) + integer(4))
    aml += name("\\LLE", LLE + integer(5) + integer(5))
    aml += name("\\LGE", LGE + integer(5) + integer(6))
    # strings, buffers, packages
    aml += name("\\CAT", CONCAT + string("ab") + string("cd") + ZERO)
    aml += name("\\LEN", SIZEOF + path("\\PKG"))
    aml += name("\\BLEN", SIZEOF + path("\\BUF"))
    aml += name("\\ELEM", INDEX + path("\\PKG") + integer(1) + ZERO)
    aml += name("\\MID", MID + string("Fides OS") + integer(1) + integer(3) + ZERO)
    aml += name("\\NUM", TOINT + string("0x2A") + ZERO)
    aml += name("\\HEX", b"\x9f" + integer(255) + ZERO)
    aml += name("\\DEC", b"\x9d" + integer(255) + ZERO)
    aml += name("\\ASB", TOBUF + string("abc") + ZERO)
    aml += name("\\TYP", OBJTYPE + path("\\PKG"))
    # aliases, and a scope with a device
    aml += alias("\\INT1", "\\ALIA")
    aml += scope("_SB", name("INSC", integer(77))
                 + device("DEV0", name("_HID", integer(0x030AD041)) + name("_UID", ONE)
                          + method("EVNT", 0, ret(string("device event")))))
    aml += name("\\FSC", path("_SB.INSC"))
    # methods
    aml += method("\\M0", 0, ret(integer(7)))
    aml += method("\\M1", 1, ret(binop(ADD, ARG[0], integer(1))))
    aml += method("\\M2", 2, store(binop(MUL, ARG[0], ARG[1]), LOCAL[0]) + ret(LOCAL[0]))
    aml += method("\\MSEQ", 2, store(ARG[0], LOCAL[0])
                  + iff(LEQ + LOCAL[0] + ONE, ret(string("one")), ret(string("other"))), serialized=True)
    aml += method("\\MCL", 0, ret(path("\\M1") + integer(41)))
    aml += method("\\MDVR", 0, DIV + integer(100) + integer(7) + LOCAL[0] + LOCAL[1] + ret(LOCAL[1]))
    # a loop: the sum of 1..n
    body = store(ZERO, LOCAL[0]) + store(ZERO, LOCAL[1])
    body += while_(LLE + LOCAL[1] + ARG[0], store(binop(ADD, LOCAL[0], LOCAL[1]), LOCAL[0]) + INCREMENT + LOCAL[1])
    aml += method("\\MSUM", 1, body + ret(LOCAL[0]))
    # a loop with a break and a continue
    body = store(ZERO, LOCAL[0]) + store(ZERO, LOCAL[1])
    body += while_(ONE, INCREMENT + LOCAL[1]
                   + iff(LEQ + LOCAL[1] + integer(3), CONTINUE)
                   + iff(LGT + LOCAL[1] + integer(6), BREAK)
                   + store(binop(ADD, LOCAL[0], LOCAL[1]), LOCAL[0]))
    aml += method("\\MBRK", 0, body + ret(LOCAL[0]))
    # a method in a scope, asked for by its path, and one that calls another
    aml += scope("_SB", method("DOUB", 1, ret(binop(SHL, ARG[0], ONE))))
    aml += method("\\M2X", 1, ret(path("_SB.DOUB") + ARG[0]))
    # buffer fields
    aml += name("\\BBUF", buffer_(bytes([0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88]), 8))
    aml += CREATE_BYTE + path("\\BBUF") + integer(2) + path("\\BBY2")      # CreateByteField (BBUF, 2, BBY2)
    aml += CREATE_WORD + path("\\BBUF") + integer(4) + path("\\BWD4")      # CreateWordField (BBUF, 4, BWD4)
    aml += CREATE_DWORD + path("\\BBUF") + ZERO + path("\\BDW0")           # CreateDWordField (BBUF, 0, BDW0)
    aml += name("\\BY2V", path("\\BBY2")) + name("\\BW4V", path("\\BWD4")) + name("\\BD0V", path("\\BDW0"))
    aml += method("\\BSET", 1, store(ARG[0], path("\\BBY2")) + ret(path("\\BBY2")))
    aml += method("\\BMK", 0, CREATE_BYTE + buffer_(bytes([0x5A])) + ZERO + path("\\BNEW") + ret(path("\\BNEW")))
    # small methods, one thing each: where a fault shows at once
    aml += method("\\MARG", 1, ret(ARG[0]))
    aml += method("\\MINC", 1, store(ARG[0], LOCAL[0]) + INCREMENT + LOCAL[0] + ret(LOCAL[0]))
    aml += method("\\MDEC", 1, store(ARG[0], LOCAL[0]) + DECREMENT + LOCAL[0] + ret(LOCAL[0]))
    aml += method("\\MLCM", 1, store(ARG[0], LOCAL[1]) + ret(LLE + LOCAL[1] + integer(4)))
    aml += method("\\MWHI", 1, store(ZERO, LOCAL[0])
                  + while_(LLT + LOCAL[0] + ARG[0], INCREMENT + LOCAL[0]) + ret(LOCAL[0]))
    aml += method("\\MDV2", 0, DIV + integer(100) + integer(7) + LOCAL[0] + LOCAL[1] + ret(LOCAL[0]))
    # fields over ports (0xB000: what a machine answers there is its own)
    aml += region("\\PREG", 1, 0xB000, 8)
    aml += full_field("\\PREG", [("PBY0", 8), ("PBY1", 8), ("PWD2", 16), ("PDT4", 32)])
    aml += method("\\PSET", 1, store(ARG[0], path("\\PBY1")) + ret(path("\\PBY1")))
    # mutex and event declarations, and the statements that do nothing here
    aml += mutex("\\MTX0", 5) + event("\\EVT0")
    aml += method("\\MLCK", 0, acquire("\\MTX0") + store(ONE, LOCAL[0]) + release("\\MTX0") + ret(LOCAL[0]))
    aml += method("\\MOSI", 0, ret(path("\\_OSI") + string("Windows 2015")))
    aml += method("\\MREV", 0, ret(path("\\_REV")))
    aml += method("\\MRV2", 0, ret(REVISION))
    # sleep and stall, bounded; no-ops
    aml += method("\\MSLP", 0, sleep(1) + stall(10) + NOOP + BREAKPOINT + ret(ONE))
    # named fields asked for by a path with carets, from inside the device
    aml += device("\\DEVX", name("_DDN", string("a device"))
                  + method("INR", 0, ret(path("^_DDN"))))
    return table("SSDT", aml, table_id="FIDESTA")


def battery_test():
    """A battery, an adapter, a lid and a thermal zone as a laptop's firmware
    describes them: their numbers are constants here"""
    bat = name("_HID", string("PNP0C0A")) + name("_UID", ONE)
    # present (bit 0) and a battery (bit 4): 0x1F is a discharging battery
    bat += method("_STA", 0, ret(integer(0x1F)))
    # power unit (1: mAh), design capacity, last full charge, the technology,
    # design voltage, the capacities the firmware warns at and low at,
    # the granularity, the model, the serial, the type, the date
    bat += name("_BIF", package([ONE, integer(0x1388), integer(0x1388), ONE, integer(0x2A30),
                                 integer(0x2A30), integer(0x2A30), integer(0x64), integer(0x64),
                                 string("FIDES"), string("BAT1"), string("LION"), string("0001")]))
    # state 2 (charging), remaining capacity 2600, present voltage 2500 mV
    bat += method("_BST", 0, ret(package([integer(2), integer(2800), integer(2600), integer(2500), integer(0x5A)])))
    bat += name("_BTM", integer(3600))
    bat += method("_BTP", 1, store(ARG[0], path("_BT0")) + ret(path("_BT0")))
    bat += name("_BT0", integer(0))
    ac = device("ACAD", name("_HID", string("ACPI0003")) + name("_UID", ZERO)
                + method("_PSR", 0, ret(ONE)))
    lid = device("LID0", name("_HID", string("PNP0C0D")) + method("_LID", 0, ret(ZERO)))
    zone = thermal("TZ00", name("_TMP", integer(0xAA8))                    # 55 degrees Celsius
                      + name("_CRT", integer(0xF56)) + name("_PSV", integer(0xE10)) + name("_HOT", integer(0xC80))
                      + method("_SCP", 1, store(ARG[0], path("_PSV")) + ret(path("_PSV"))))
    aml = scope("_SB", power_res("BATP", 0, 0, b"") + ac + device("BAT0", bat) + lid + zone)
    return table("SSDT", aml, table_id="FIDESBAT")


def named_test():
    inner = processor("CPU0", 0, 0x810, 6, name("_STA", integer(0xF)))
    inner += region("\\_SB.MMIO", 0, 0xFED00000, 0x100)
    inner += name("\\_SB.IDX0", integer(0)) + name("\\_SB.DAT0", integer(0))
    inner += index_field("\\_SB.IDX0", "\\_SB.DAT0", [("IFBY", 8), ("IFWD", 16)])
    inner += full_field("\\_SB.MMIO", [("MMBY", 8), ("MMDW", 32)])
    inner += name("\\_SB.BNK0", integer(2))
    inner += bank_field("\\_SB.MMIO", "\\_SB.BNK0", 2, [("BFBY", 8)])
    inner += external("\\_SB.EXTM", 8, 2)
    inner += thermal("TZ01", method("_TMP", 0, ret(integer(0xAA8))))
    aml = mutex("\\_SB.MTXA", 0) + event("\\_SB.EVTA")
    aml += scope("_SB", inner)
    aml += alias("\\_SB.CPU0", "\\_SB.PROC")
    # a PowerResource with a method in it, and a Device with a Mutex and an Event
    aml += power_res("\\_SB.PWRX", 1, 0x10, method("_ON", 0, ret(ONE)) + method("_OFF", 0, ret(ZERO)))
    aml += device("\\_SB.DVME", mutex("MTXE", 3) + event("EVTE") + method("_PS0", 0, ret(ONE)))
    return table("SSDT", aml, table_id="FIDESNAM")


def main():
    if len(sys.argv) != 2:
        sys.stderr.write(__doc__)
        sys.exit(2)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    tables = [("TESTAML.BIN", test_aml()), ("BATTEST.BIN", battery_test()), ("EVENTEST.BIN", named_test())]
    for fname, data in tables:
        with open(os.path.join(out, fname), "wb") as f:
            f.write(data)
        print("%-14s %5d bytes" % (fname, len(data)))


if __name__ == "__main__":
    main()
