#!/usr/bin/env python3
# wifisim_check.py — did the guest get through the simulator's networks?
#
# Reads the log of scripts/tests/wifisim.py (its "wifisim: ..." lines) and
# looks for the steps of a join, in order:
#
#   lab  (FidesLab, WPA2):  connected, auth, assoc, 4way msg2 mic ok, 4way
#                           msg4 mic ok, 4way done, dhcp offer, dhcp ack
#   open (FidesOpen):       connected, auth, assoc, dhcp offer, dhcp ack
#
# then, when asked, the traffic after it: --arp (an ARP reply for .1),
# --ping N (N echo replies), --udp (a UDP echo), --dns. A line that says
# FAILED, a frame the simulator could not handle, a resync, or a refusal
# fails the check (--lenient lets those by). Each step is printed ok or
# MISSING; exit 0 when all are there.
#
# Usage: wifisim_check.py <wifisim log> [--network lab|open] [--arp]
#                         [--ping N] [--udp] [--dns] [--lenient]
import argparse
import re
import sys

STEPS = {
    "lab": [
        ("connected", r"^wifisim: connected"),
        ("auth", r"^wifisim: auth \S+ FidesLab$"),
        ("assoc", r"^wifisim: assoc \S+ FidesLab aid \d+$"),
        ("4way msg1", r"^wifisim: 4way msg1 "),
        ("4way msg2 mic ok", r"^wifisim: 4way msg2 mic ok"),
        ("4way msg3", r"^wifisim: 4way msg3 "),
        ("4way msg4 mic ok", r"^wifisim: 4way msg4 mic ok"),
        ("4way done", r"^wifisim: 4way done "),
        ("dhcp offer", r"^wifisim: dhcp offer 192\.168\.77\.\d+"),
        ("dhcp ack", r"^wifisim: dhcp ack 192\.168\.77\.\d+"),
    ],
    "open": [
        ("connected", r"^wifisim: connected"),
        ("auth", r"^wifisim: auth \S+ FidesOpen$"),
        ("assoc", r"^wifisim: assoc \S+ FidesOpen aid \d+$"),
        ("dhcp offer", r"^wifisim: dhcp offer 192\.168\.77\.\d+"),
        ("dhcp ack", r"^wifisim: dhcp ack 192\.168\.77\.\d+"),
    ],
}

BAD = [r"FAILED", r"frame not handled", r"refused", r"not associated", r"before its keys", r"ccmp replay",
       r"unprotected data", r"replay counter", r"eapol replay", r"without LLC", r"bad frame", r"short frame", r"resync",
       r"not understood", r"4way timeout", r"differs"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--network", choices=["lab", "open"], default="lab")
    ap.add_argument("--arp", action="store_true")
    ap.add_argument("--ping", type=int, default=0)
    ap.add_argument("--udp", action="store_true")
    ap.add_argument("--dns", action="store_true")
    ap.add_argument("--lenient", action="store_true")
    a = ap.parse_args()
    try:
        with open(a.log, encoding="utf-8", errors="replace") as f:
            lines = [l.rstrip("\r\n") for l in f if l.startswith("wifisim: ")]
    except OSError as e:
        print("wifisim_check: %s" % e)
        return 2
    steps = list(STEPS[a.network])
    if a.arp:
        steps.append(("arp reply", r"^wifisim: arp reply "))
    for i in range(a.ping):
        steps.append(("ping reply %d" % (i + 1), r"^wifisim: ping reply seq=\d+"))
    if a.udp:
        steps.append(("udp echo", r"^wifisim: udp echo \d+ bytes"))
    if a.dns:
        steps.append(("dns", r"^wifisim: dns \S+ type 1 -> "))
    failed = 0
    at = 0
    for name, pat in steps:
        rx = re.compile(pat)
        while at < len(lines) and not rx.search(lines[at]):
            at += 1
        if at < len(lines):
            print("wifisim_check: %s: ok" % name)
            at += 1
        else:
            print("wifisim_check: %s: MISSING" % name)
            failed += 1
            at = 0
            # the steps after it are still looked for, from the start
    bad = [l for l in lines if any(re.search(p, l) for p in BAD)]
    for l in bad:
        print("wifisim_check: %s %s" % ("(let by)" if a.lenient else "BAD", l))
    if bad and not a.lenient:
        failed += 1
    print("wifisim_check: %s" % ("all steps seen" if failed == 0 else "%d problem(s)" % failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
