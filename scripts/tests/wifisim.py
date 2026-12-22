#!/usr/bin/env python3
# wifisim.py — two 802.11 access points on a virtual radio, for the kernel's
# Wi-Fi stack (kernel/wlan.fd, kernel/wpa.fd) to join in QEMU.
#
# The radio is the guest's second serial port (COM2, 0x2F8), a QEMU chardev
# socket. Framing, both ways: "WF" (0x57 0x46), a little-endian u16 length,
# then one raw 802.11 MPDU (MAC header + body; no FCS, no radiotap). Garbage
# between frames is skipped: the reader looks for the magic again.
#
# The access points, on channel 6:
#   FidesLab   02:fd:00:00:00:01  WPA2-Personal, CCMP pairwise and group,
#              passphrase "fides-lab-pass"
#   FidesOpen  02:fd:00:00:00:02  open (no RSN, no Privacy)
# They beacon every 200 ms, answer probe requests, open-system
# authentication and association; FidesLab then runs the 4-way handshake as
# authenticator (EAPOL-Key descriptor 2, key info version 2: HMAC-SHA1 MIC,
# AES key wrap; the GTK in message 3). Behind each is a small network,
# 192.168.77.0/24: the AP is .1 (its MAC the BSSID) and answers ARP, DHCP
# (.50 and up, router and DNS .1, lease 3600), ICMP echo, UDP echo (port 7)
# and DNS (every A query is .1). Frames to the station: FromDS, addr1 the
# destination, addr2 the BSSID, addr3 the source; unicast under the TK,
# group-addressed under the GTK (key 1), a PN counter per key.
#
# Usage:
#   wifisim.py [--port 19500] [--connect | --listen] [--forever] [--debug]
#   wifisim.py --selftest
#
#   --connect (the default): QEMU is the server, this connects to it (and
#       keeps trying until QEMU listens, --wait seconds at most):
#         -chardev socket,id=wl,host=127.0.0.1,port=19500,server=on,wait=off
#         -serial chardev:wl
#       (after the -serial of COM1, so that this one is COM2)
#   --listen: this is the server, QEMU connects to it and keeps trying:
#         -chardev socket,id=wl,host=127.0.0.1,port=19500,reconnect=1
#         -serial chardev:wl
#   Without --forever it ends when the connection it had ends (QEMU gone).
#   --debug logs the keys derived and every frame in hex.
#   --selftest checks the cryptography against vectors (IEEE 802.11 J.4,
#       RFC 3394, IEEE 802.11 J.6.4, and the ones wpa.fd's `wpa test` uses),
#       then a station written here joins both networks in-process — the
#       4-way handshake, DHCP, ARP, ping, UDP echo, a CCMP frame changed and
#       one replayed, a wrong passphrase — and again over a TCP socket with
#       the framing and garbage in between. Exit 0 when all of it passed.
#
# Log: one line per event on stdout, "wifisim: ...", flushed each time.
#
# Python 3 with the `cryptography` package (AESCCM, AES key wrap).
import argparse
import hashlib
import hmac
import os
import select
import socket
import struct
import sys
import threading
import time
from collections import deque

from cryptography.hazmat.primitives.ciphers.aead import AESCCM
from cryptography.hazmat.primitives.keywrap import (InvalidUnwrap, aes_key_unwrap,
                                                    aes_key_wrap)

MAGIC = b"WF"
MAX_MPDU = 4096
BCAST = b"\xff" * 6
RSN_IE = bytes.fromhex("30140100000fac040100000fac040100000fac020000")
RATES_IE = bytes.fromhex("010882848b960c121824")
DS_IE = bytes([3, 1, 6])
CHANNEL = 6
SNAP = bytes.fromhex("aaaa03000000")
ET_IP, ET_ARP, ET_EAPOL = 0x0800, 0x0806, 0x888E

# Key info bits (IEEE 802.11-2016 12.7.2)
KI_VER2 = 0x0002
KI_PAIRWISE = 0x0008
KI_INSTALL = 0x0040
KI_ACK = 0x0080
KI_MIC = 0x0100
KI_SECURE = 0x0200
KI_ERROR = 0x0400
KI_REQUEST = 0x0800
KI_ENC = 0x1000

AP_IP = bytes([192, 168, 77, 1])
NETMASK = bytes([255, 255, 255, 0])
FIRST_LEASE = 50
LEASE_S = 3600


def mac_s(b):
    return ":".join("%02x" % x for x in b)


def mac_b(s):
    return bytes(int(x, 16) for x in s.split(":"))


def ip_s(b):
    return ".".join(str(x) for x in b)


# ─── Cryptography ─────────────────────────────────────────────────────────

def pmk_of(passphrase, ssid):
    """PBKDF2-HMAC-SHA1(passphrase, SSID, 4096), 32 bytes (802.11 J.4)"""
    if isinstance(passphrase, str):
        passphrase = passphrase.encode()
    if isinstance(ssid, str):
        ssid = ssid.encode()
    return hashlib.pbkdf2_hmac("sha1", passphrase, ssid, 4096, 32)


def prf(key, label, data, n):
    """IEEE 802.11 PRF-n (12.7.1.2): HMAC-SHA1(key, label || 0 || data || i)"""
    out = b""
    i = 0
    while len(out) < n:
        out += hmac.new(key, label + b"\x00" + data + bytes([i]), hashlib.sha1).digest()
        i += 1
    return out[:n]


def ptk_of(pmk, aa, spa, anonce, snonce):
    """The 48-byte PTK of CCMP: KCK, KEK, TK"""
    data = min(aa, spa) + max(aa, spa) + min(anonce, snonce) + max(anonce, snonce)
    return prf(pmk, b"Pairwise key expansion", data, 48)


def eapol_mic(kck, frame):
    """Key descriptor version 2: HMAC-SHA1, first 16 bytes"""
    return hmac.new(kck, frame, hashlib.sha1).digest()[:16]


def hdr_len(h):
    fc0, fc1 = h[0], h[1]
    ftype = (fc0 >> 2) & 3
    n = 24
    if ftype == 2:
        if (fc1 & 3) == 3:
            n += 6
        if fc0 & 0x80:
            n += 2
            if fc1 & 0x80:
                n += 4          # HT Control
    elif ftype == 0 and (fc1 & 0x80):
        n += 4
    return n


def ccmp_aad_nonce(hdr, pn):
    """AAD and nonce of CCMP (IEEE 802.11-2016 12.5.3.3.3, 12.5.3.3.4)"""
    fc0, fc1 = hdr[0], hdr[1]
    ftype = (fc0 >> 2) & 3
    qos = ftype == 2 and (fc0 & 0x80) != 0
    a4 = (fc1 & 3) == 3
    m0 = fc0 & 0x8F if ftype == 2 else fc0     # data: subtype bits 4-6 masked
    m1 = (fc1 & 0xC7) | 0x40                   # Retry, PwrMgt, MoreData masked; Protected
    if qos:
        m1 &= 0x7F                             # Order masked with a QoS Control field
    aad = bytes([m0, m1]) + hdr[4:22] + bytes([hdr[22] & 0x0F, 0])
    off = 24
    if a4:
        aad += hdr[24:30]
        off = 30
    prio = 0
    if qos:
        prio = hdr[off] & 0x0F
        aad += bytes([prio, 0])
    if ftype == 0:
        prio |= 0x10
    nonce = bytes([prio]) + hdr[10:16] + pn.to_bytes(6, "big")
    return aad, nonce


def ccmp_header(pn, keyid):
    p = pn.to_bytes(6, "little")
    return bytes([p[0], p[1], 0, 0x20 | ((keyid & 3) << 6)]) + p[2:]


def ccmp_encrypt(tk, hdr, pn, keyid, plain):
    """The body of a protected MPDU: CCMP header, ciphertext, 8-byte MIC"""
    aad, nonce = ccmp_aad_nonce(hdr, pn)
    return ccmp_header(pn, keyid) + AESCCM(tk, 8).encrypt(nonce, plain, aad)


def ccmp_pn(body):
    return (body[0] | body[1] << 8 | body[4] << 16 | body[5] << 24 |
            body[6] << 32 | body[7] << 40)


def ccmp_decrypt(tk, hdr, body):
    """(plaintext, pn, keyid), or None when the MIC is wrong"""
    if len(body) < 16 or not (body[3] & 0x20):
        return None
    pn = ccmp_pn(body)
    aad, nonce = ccmp_aad_nonce(hdr, pn)
    try:
        pt = AESCCM(tk, 8).decrypt(nonce, bytes(body[8:]), aad)
    except Exception:
        return None
    return pt, pn, body[3] >> 6


def kd_pad(kd):
    """Key data padded for the key wrap: 0xdd then zeros, a multiple of 8, 16 at least"""
    if len(kd) % 8 or len(kd) < 16:
        kd += b"\xdd"
        while len(kd) % 8 or len(kd) < 16:
            kd += b"\x00"
    return kd


def ies_of(b):
    """The elements of a body: {id: [payload, ...]} and the list of (id, payload)"""
    d, lst = {}, []
    i = 0
    while i + 2 <= len(b):
        eid, n = b[i], b[i + 1]
        if i + 2 + n > len(b):
            break
        d.setdefault(eid, []).append(b[i + 2:i + 2 + n])
        lst.append((eid, b[i + 2:i + 2 + n]))
        i += 2 + n
    return d, lst


def rsn_ok(rsn):
    """Does an RSN element's payload ask for CCMP (group and pairwise) and PSK?"""
    try:
        if struct.unpack_from("<H", rsn, 0)[0] != 1:
            return "version"
        group = rsn[2:6]
        npw = struct.unpack_from("<H", rsn, 6)[0]
        pws = [rsn[8 + 4 * i:12 + 4 * i] for i in range(npw)]
        o = 8 + 4 * npw
        nak = struct.unpack_from("<H", rsn, o)[0]
        aks = [rsn[o + 2 + 4 * i:o + 6 + 4 * i] for i in range(nak)]
    except struct.error:
        return "short"
    if group != b"\x00\x0f\xac\x04":
        return "group cipher"
    if b"\x00\x0f\xac\x04" not in pws:
        return "pairwise cipher"
    if b"\x00\x0f\xac\x02" not in aks:
        return "akm"
    return None


# ─── Frames ───────────────────────────────────────────────────────────────

def mgmt_hdr(subtype, a1, a2, a3, seq):
    return bytes([subtype << 4, 0]) + b"\x00\x00" + a1 + a2 + a3 + struct.pack("<H", (seq & 0xFFF) << 4)


def data_hdr_fromds(a1, a2, a3, seq, protected):
    fc1 = 0x02 | (0x40 if protected else 0)
    return bytes([0x08, fc1]) + b"\x00\x00" + a1 + a2 + a3 + struct.pack("<H", (seq & 0xFFF) << 4)


def eapol_key(key_info, replay, nonce=b"\x00" * 32, rsc=b"\x00" * 8, key_data=b"",
              key_len=16, version=2):
    body = (bytes([2]) + struct.pack(">HH", key_info, key_len) + replay.to_bytes(8, "big") +
            nonce + b"\x00" * 16 + rsc + b"\x00" * 8 + b"\x00" * 16 +
            struct.pack(">H", len(key_data)) + key_data)
    return bytes([version, 3]) + struct.pack(">H", len(body)) + body


def eapol_parse(fr):
    """The fields of an EAPOL-Key frame, or None"""
    if len(fr) < 99 or fr[1] != 3:
        return None
    blen = struct.unpack_from(">H", fr, 2)[0]
    fr = fr[:4 + blen]
    if len(fr) < 99:
        return None
    kdl = struct.unpack_from(">H", fr, 97)[0]
    if 99 + kdl > len(fr):
        return None
    return {
        "frame": fr, "desc": fr[4], "info": struct.unpack_from(">H", fr, 5)[0],
        "replay": int.from_bytes(fr[9:17], "big"), "nonce": fr[17:49], "rsc": fr[65:73],
        "mic": fr[81:97], "kd": fr[99:99 + kdl],
    }


def mic_zeroed(fr):
    return fr[:81] + b"\x00" * 16 + fr[97:]


def with_mic(fr, kck):
    return fr[:81] + eapol_mic(kck, fr) + fr[97:]


def csum(b):
    if len(b) % 2:
        b += b"\x00"
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


def ip_packet(src, dst, proto, payload, ident=0):
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), ident & 0xFFFF, 0x4000, 64,
                    proto, 0, src, dst)
    h = h[:10] + struct.pack("!H", csum(h)) + h[12:]
    return h + payload


def udp_packet(src, dst, sport, dport, payload, ident=0):
    u = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
    pseudo = src + dst + struct.pack("!BBH", 0, 17, len(u))
    c = csum(pseudo + u) or 0xFFFF
    u = u[:6] + struct.pack("!H", c) + u[8:]
    return ip_packet(src, dst, 17, u, ident)


def dhcp_options(b):
    o, i = {}, 0
    while i < len(b):
        t = b[i]
        if t == 0:
            i += 1
            continue
        if t == 255 or i + 1 >= len(b):
            break
        n = b[i + 1]
        o[t] = b[i + 2:i + 2 + n]
        i += 2 + n
    return o


# ─── The access points ────────────────────────────────────────────────────

class Sta:
    """What an AP keeps of a station"""

    def __init__(self, mac):
        self.mac = mac
        self.state = "none"        # none, auth, assoc, 4way1, 4way3, done
        self.aid = 0
        self.rsn = None            # the RSN element of its association request
        self.anonce = None
        self.replay = 0
        self.sent_replays = set()
        self.ptk = None
        self.tries = 0
        self.last_tx = 0.0
        self.tx_pn = 0
        self.rx_pn = {}            # TID (or 16: no QoS) -> the last PN taken
        self.ip = None

    @property
    def kck(self):
        return self.ptk[:16]

    @property
    def kek(self):
        return self.ptk[16:32]

    @property
    def tk(self):
        return self.ptk[32:48]


class Bss:
    def __init__(self, ssid, bssid, passphrase=None):
        self.ssid = ssid.encode()
        self.bssid = bssid
        self.secure = passphrase is not None
        self.pmk = pmk_of(passphrase, ssid) if self.secure else None
        self.gtk = os.urandom(16) if self.secure else None
        self.gtk_id = 1
        self.gtk_pn = 0
        self.seq = 0
        self.stas = {}
        self.leases = {}           # mac -> last byte of the address
        self.next_aid = 1

    def next_seq(self):
        self.seq = (self.seq + 1) & 0xFFF
        return self.seq

    def lease_for(self, mac):
        if mac not in self.leases:
            self.leases[mac] = FIRST_LEASE + len(self.leases)
        return bytes([192, 168, 77, self.leases[mac]])


class AccessPoints:
    """Both access points. handle() takes a frame from the radio; frames for
    the radio go to send(frame, droppable)"""

    def __init__(self, send, log, debug=False, passphrase="fides-lab-pass", beacon_s=0.2):
        self.send = send
        self.log = log
        self.debug = debug
        self.beacon_s = beacon_s
        self.bsses = [
            Bss("FidesLab", mac_b("02:fd:00:00:00:01"), passphrase),
            Bss("FidesOpen", mac_b("02:fd:00:00:00:02")),
        ]
        self.t0 = time.monotonic()
        self.next_beacon = 0.0
        self.stats = {"mic_fail": 0, "replay": 0, "4way_done": 0, "msg2_bad": 0}

    def reset(self):
        for b in self.bsses:
            b.stas.clear()
            b.leases.clear()
            b.next_aid = 1

    def dbg(self, text):
        if self.debug:
            self.log(text)

    def bss_by_bssid(self, mac):
        for b in self.bsses:
            if b.bssid == mac:
                return b
        return None

    # ── What goes out ──

    def out(self, frame, droppable=False):
        if self.debug:
            self.log("tx %s" % frame.hex())
        self.send(frame, droppable)

    def ies(self, b, beacon):
        ie = bytes([0, len(b.ssid)]) + b.ssid + RATES_IE + DS_IE
        if beacon:
            ie += bytes([5, 4, 0, 1, 0, 0])            # TIM: DTIM 0 of 1, nothing buffered
        if b.secure:
            ie += RSN_IE
        return ie

    def capability(self, b):
        return 0x0001 | (0x0010 if b.secure else 0)

    def beacon_body(self, b, beacon):
        ts = int((time.monotonic() - self.t0) * 1e6)
        return struct.pack("<QHH", ts, 200, self.capability(b)) + self.ies(b, beacon)

    def tick(self, now):
        if now >= self.next_beacon:
            self.next_beacon = now + self.beacon_s
            for b in self.bsses:
                self.out(mgmt_hdr(8, BCAST, b.bssid, b.bssid, b.next_seq()) + self.beacon_body(b, True),
                         droppable=True)
        # The 4-way handshake's messages again, when no answer came
        for b in self.bsses:
            for s in list(b.stas.values()):
                if s.state in ("4way1", "4way3") and now - s.last_tx > 1.0:
                    if s.tries >= 4:
                        self.log("4way timeout %s" % mac_s(s.mac))
                        self.deauth(b, s, 15)
                        continue
                    if s.state == "4way1":
                        self.send_msg1(b, s, now)
                    else:
                        self.send_msg3(b, s, now)

    def deauth(self, b, s, reason):
        self.log("deauth %s reason %d" % (mac_s(s.mac), reason))
        self.out(mgmt_hdr(12, s.mac, b.bssid, b.bssid, b.next_seq()) + struct.pack("<H", reason))
        b.stas.pop(s.mac, None)

    def send_data(self, b, dst, src, ethertype, payload, sta=None):
        """A frame into the BSS: unicast to `sta` (its TK once the handshake
        is done), or group-addressed (the GTK)"""
        llc = SNAP + struct.pack(">H", ethertype) + payload
        group = dst[0] & 1
        protect = b.secure and (group or (sta is not None and sta.state == "done"))
        hdr = data_hdr_fromds(dst, b.bssid, src, b.next_seq(), protect)
        if not protect:
            self.out(hdr + llc)
            return
        if group:
            b.gtk_pn += 1
            body = ccmp_encrypt(b.gtk, hdr, b.gtk_pn, b.gtk_id, llc)
        else:
            sta.tx_pn += 1
            body = ccmp_encrypt(sta.tk, hdr, sta.tx_pn, 0, llc)
        self.out(hdr + body)

    def send_eapol(self, b, s, fr):
        self.send_data(b, s.mac, b.bssid, ET_EAPOL, fr, s)

    def send_msg1(self, b, s, now):
        s.replay += 1
        s.sent_replays.add(s.replay)
        s.tries += 1
        s.last_tx = now
        fr = eapol_key(KI_VER2 | KI_PAIRWISE | KI_ACK, s.replay, nonce=s.anonce)
        self.log("4way msg1 %s replay %d" % (mac_s(s.mac), s.replay))
        self.send_eapol(b, s, fr)

    def send_msg3(self, b, s, now):
        s.replay += 1
        s.sent_replays.add(s.replay)
        s.tries += 1
        s.last_tx = now
        kde = bytes([0xDD, 22]) + b"\x00\x0f\xac\x01" + bytes([b.gtk_id & 3, 0]) + b.gtk
        kd = aes_key_wrap(s.kek, kd_pad(RSN_IE + kde))
        rsc = b.gtk_pn.to_bytes(6, "little") + b"\x00\x00"
        info = KI_VER2 | KI_PAIRWISE | KI_INSTALL | KI_ACK | KI_MIC | KI_SECURE | KI_ENC
        fr = with_mic(eapol_key(info, s.replay, nonce=s.anonce, rsc=rsc, key_data=kd), s.kck)
        self.log("4way msg3 %s replay %d" % (mac_s(s.mac), s.replay))
        self.send_eapol(b, s, fr)

    # ── What comes in ──

    def handle(self, frame, now=None):
        if now is None:
            now = time.monotonic()
        if self.debug:
            self.log("rx %s" % frame.hex())
        if len(frame) < 10:
            return
        fc0, fc1 = frame[0], frame[1]
        if fc0 & 3:
            self.log("bad frame: protocol version %d" % (fc0 & 3))
            return
        ftype, sub = (fc0 >> 2) & 3, fc0 >> 4
        if ftype == 1:
            return                                   # control frames: nothing to do
        if len(frame) < 24:
            self.log("short frame (%d bytes)" % len(frame))
            return
        a1, a2, a3 = frame[4:10], frame[10:16], frame[16:22]
        if ftype == 0:
            self.handle_mgmt(sub, fc1, a1, a2, a3, frame, now)
        elif ftype == 2:
            self.handle_data(sub, fc0, fc1, a1, a2, a3, frame, now)

    def handle_mgmt(self, sub, fc1, a1, a2, a3, frame, now):
        body = frame[24:]
        if sub == 4:                                # probe request
            ies, _ = ies_of(body)
            want = ies.get(0, [b""])[0]
            self.log("probe from %s%s" % (mac_s(a2), (" for " + want.decode(errors="replace")) if want else ""))
            for b in self.bsses:
                if a1 not in (BCAST, b.bssid) or a3 not in (BCAST, b.bssid):
                    continue
                if want and want != b.ssid:
                    continue
                self.out(mgmt_hdr(5, a2, b.bssid, b.bssid, b.next_seq()) + self.beacon_body(b, False))
            return
        b = self.bss_by_bssid(a1)
        if b is None or a3 != b.bssid:
            return
        name = b.ssid.decode()
        if sub == 11:                               # authentication
            if len(body) < 6:
                return
            alg, seq, _ = struct.unpack_from("<HHH", body, 0)
            if seq != 1:
                return
            status = 0 if alg == 0 else 13
            self.log("auth %s %s%s" % (mac_s(a2), name, "" if status == 0 else " refused: algorithm %d" % alg))
            if status == 0:
                s = Sta(a2)
                s.state = "auth"
                b.stas[a2] = s
            self.out(mgmt_hdr(11, a2, b.bssid, b.bssid, b.next_seq()) + struct.pack("<HHH", alg, 2, status))
            return
        if sub in (0, 2):                           # (re)association request
            s = b.stas.get(a2)
            if s is None:
                self.log("assoc %s %s refused: not authenticated" % (mac_s(a2), name))
                self.out(mgmt_hdr(12, a2, b.bssid, b.bssid, b.next_seq()) + struct.pack("<H", 6))
                return
            off = 4 if sub == 0 else 10
            ies, _ = ies_of(body[off:])
            status = 0
            why = ""
            ssid = ies.get(0, [b""])[0]
            if ssid != b.ssid:
                status, why = 1, "SSID %r" % ssid
            rsn = ies.get(48, [None])[0]
            if status == 0 and b.secure:
                if rsn is None:
                    status, why = 40, "no RSN element"
                else:
                    bad = rsn_ok(rsn)
                    if bad:
                        status = {"pairwise cipher": 42, "akm": 43, "group cipher": 41}.get(bad, 40)
                        why = "RSN: " + bad
            if status != 0:
                self.log("assoc %s %s refused (%d): %s" % (mac_s(a2), name, status, why))
                self.out(mgmt_hdr(1 if sub == 0 else 3, a2, b.bssid, b.bssid, b.next_seq()) +
                         struct.pack("<HHH", self.capability(b), status, 0) + RATES_IE)
                return
            if s.aid == 0:
                s.aid = b.next_aid
                b.next_aid += 1
            s.rsn = bytes([48, len(rsn)]) + rsn if rsn is not None else None
            self.log("assoc %s %s aid %d" % (mac_s(a2), name, s.aid))
            self.out(mgmt_hdr(1 if sub == 0 else 3, a2, b.bssid, b.bssid, b.next_seq()) +
                     struct.pack("<HHH", self.capability(b), 0, 0xC000 | s.aid) + RATES_IE)
            s.ptk = None
            s.rx_pn = {}
            s.tx_pn = 0
            if b.secure:
                s.state = "4way1"
                s.anonce = os.urandom(32)
                s.sent_replays = set()
                s.tries = 0
                self.send_msg1(b, s, now)
            else:
                s.state = "done"
            return
        if sub in (10, 12):                         # disassociation, deauthentication
            reason = struct.unpack_from("<H", body, 0)[0] if len(body) >= 2 else 0
            self.log("%s %s %s reason %d" % ("disassoc" if sub == 10 else "deauth from", mac_s(a2), name, reason))
            b.stas.pop(a2, None)
            return
        if sub == 13:
            self.dbg("action frame from %s ignored" % mac_s(a2))
            return
        self.dbg("management subtype %d from %s ignored" % (sub, mac_s(a2)))

    def handle_data(self, sub, fc0, fc1, a1, a2, a3, frame, now):
        if (fc1 & 3) != 1:                          # from a station: ToDS only
            self.dbg("data frame with DS bits %d ignored" % (fc1 & 3))
            return
        b = self.bss_by_bssid(a1)
        if b is None:
            return
        s = b.stas.get(a2)
        if sub & 4:                                 # null data: nothing in it
            return
        hl = hdr_len(frame)
        hdr, body = frame[:hl], frame[hl:]
        if s is None or s.state in ("none", "auth"):
            self.log("data from %s, not associated: deauth" % mac_s(a2))
            self.out(mgmt_hdr(12, a2, b.bssid, b.bssid, b.next_seq()) + struct.pack("<H", 7))
            return
        if fc1 & 0x40:
            if s.ptk is None or s.state not in ("4way3", "done"):
                self.log("protected frame from %s before its keys" % mac_s(a2))
                return
            r = ccmp_decrypt(s.tk, hdr, body)
            if r is None:
                self.stats["mic_fail"] += 1
                self.log("ccmp mic FAILED from %s (pn %d)" % (mac_s(a2), ccmp_pn(body) if len(body) >= 8 else -1))
                return
            pt, pn, keyid = r
            tid = (hdr[30 if (fc1 & 3) == 3 else 24] & 0x0F) if (fc0 & 0x80) else 16
            last = s.rx_pn.get(tid, 0)
            if pn <= last:
                self.stats["replay"] += 1
                self.log("ccmp replay from %s: pn %d after %d" % (mac_s(a2), pn, last))
                return
            s.rx_pn[tid] = pn
            body = pt
        elif b.secure and s.state == "done":
            # Only EAPOL may come in the clear (and not even that, once keys are in)
            if body[:8] != SNAP + struct.pack(">H", ET_EAPOL):
                self.log("unprotected data from %s dropped" % mac_s(a2))
                return
        if body[:6] != SNAP or len(body) < 8:
            self.log("data from %s without LLC/SNAP (%s)" % (mac_s(a2), body[:8].hex()))
            return
        et = struct.unpack_from(">H", body, 6)[0]
        payload = body[8:]
        if et == ET_EAPOL:
            self.handle_eapol(b, s, payload, now)
            return
        if b.secure and s.state != "done":
            self.log("data from %s before the 4-way handshake ended: dropped" % mac_s(a2))
            return
        if et == ET_ARP:
            self.handle_arp(b, s, a3, payload)
        elif et == ET_IP:
            self.handle_ip(b, s, a3, payload)
        else:
            self.dbg("ethertype 0x%04x from %s ignored" % (et, mac_s(a2)))

    def handle_eapol(self, b, s, fr, now):
        if not b.secure:
            return
        k = eapol_parse(fr)
        if k is None:
            if len(fr) >= 2 and fr[1] == 1:
                self.log("eapol start from %s" % mac_s(s.mac))
            else:
                self.log("eapol from %s not understood (%s)" % (mac_s(s.mac), fr[:8].hex()))
            return
        info = k["info"]
        if k["desc"] != 2 or (info & 7) != 2:
            self.log("eapol-key from %s: descriptor %d, version %d refused" % (mac_s(s.mac), k["desc"], info & 7))
            return
        if not (info & KI_MIC):
            self.log("eapol-key from %s without MIC" % mac_s(s.mac))
            return
        if not (info & KI_PAIRWISE):
            self.log("eapol-key from %s: group handshake not supported" % mac_s(s.mac))
            return
        if s.state == "4way1" or (s.state == "4way3" and not (info & KI_SECURE)):
            # Message 2
            if s.state == "4way3":
                self.log("4way msg2 from %s again: ignored" % mac_s(s.mac))
                return
            if k["replay"] not in s.sent_replays:
                self.log("4way msg2 from %s: replay counter %d not one of ours" % (mac_s(s.mac), k["replay"]))
                return
            snonce = k["nonce"]
            ptk = ptk_of(b.pmk, b.bssid, s.mac, s.anonce, snonce)
            if self.debug:
                self.log("keys %s pmk=%s anonce=%s snonce=%s ptk=%s" % (
                    mac_s(s.mac), b.pmk.hex(), s.anonce.hex(), snonce.hex(), ptk.hex()))
            want = eapol_mic(ptk[:16], mic_zeroed(k["frame"]))
            if not hmac.compare_digest(want, k["mic"]):
                self.stats["msg2_bad"] += 1
                self.log("4way msg2 mic FAILED from %s (wrong passphrase?)" % mac_s(s.mac))
                if self.debug:
                    self.log("  mic came %s, wanted %s" % (k["mic"].hex(), want.hex()))
                self.deauth(b, s, 15)
                return
            self.log("4way msg2 mic ok")
            ies, _ = ies_of(k["kd"])
            rsn = ies.get(48, [None])[0]
            rsn = bytes([48, len(rsn)]) + rsn if rsn is not None else None
            if rsn != s.rsn:
                self.log("4way msg2 from %s: RSN element %s differs from the association's %s" % (
                    mac_s(s.mac), rsn.hex() if rsn else "none", s.rsn.hex() if s.rsn else "none"))
                self.deauth(b, s, 17)
                return
            s.ptk = ptk
            s.state = "4way3"
            s.sent_replays = set()
            s.tries = 0
            self.send_msg3(b, s, now)
            return
        if s.state == "4way3":
            # Message 4
            if k["replay"] not in s.sent_replays:
                self.log("4way msg4 from %s: replay counter %d not one of ours" % (mac_s(s.mac), k["replay"]))
                return
            want = eapol_mic(s.kck, mic_zeroed(k["frame"]))
            if not hmac.compare_digest(want, k["mic"]):
                self.log("4way msg4 mic FAILED from %s" % mac_s(s.mac))
                return
            self.log("4way msg4 mic ok")
            s.state = "done"
            s.rx_pn = {}
            self.stats["4way_done"] += 1
            self.log("4way done %s" % mac_s(s.mac))
            return
        self.log("eapol-key from %s in state %s ignored" % (mac_s(s.mac), s.state))

    # ── The network behind the AP ──

    def handle_arp(self, b, s, src_mac, p):
        if len(p) < 28:
            return
        htype, ptype, hl, pl, op = struct.unpack_from("!HHBBH", p, 0)
        sha, spa, tpa = p[8:14], p[14:18], p[24:28]
        if op != 1 or tpa != AP_IP:
            self.dbg("arp op %d for %s ignored" % (op, ip_s(tpa)))
            return
        self.log("arp reply %s is-at %s to %s" % (ip_s(AP_IP), mac_s(b.bssid), ip_s(spa)))
        rep = struct.pack("!HHBBH", 1, 0x0800, 6, 4, 2) + b.bssid + AP_IP + sha + spa
        self.send_data(b, s.mac, b.bssid, ET_ARP, rep, s)

    def handle_ip(self, b, s, src_mac, p):
        if len(p) < 20 or (p[0] >> 4) != 4:
            return
        ihl = (p[0] & 15) * 4
        total = struct.unpack_from("!H", p, 2)[0]
        if ihl < 20 or total < ihl or total > len(p):
            self.log("bad IPv4 header from %s" % mac_s(s.mac))
            return
        p = p[:total]
        proto, src, dst = p[9], p[12:16], p[16:20]
        data = p[ihl:]
        if proto == 17 and len(data) >= 8:
            sport, dport, ulen = struct.unpack_from("!HHH", data, 0)
            udata = data[8:ulen]
            if dport == 67:
                self.handle_dhcp(b, s, udata)
            elif dst == AP_IP and dport == 7:
                self.log("udp echo %d bytes" % len(udata))
                self.send_ip(b, s, udp_packet(AP_IP, src, 7, sport, udata))
            elif dst == AP_IP and dport == 53:
                self.handle_dns(b, s, src, sport, udata)
            else:
                self.dbg("udp to %s:%d ignored" % (ip_s(dst), dport))
        elif proto == 1 and dst == AP_IP and len(data) >= 8 and data[0] == 8:
            ident, seq = struct.unpack_from("!HH", data, 4)
            self.log("ping reply seq=%d" % seq)
            icmp = b"\x00\x00\x00\x00" + data[4:]
            icmp = icmp[:2] + struct.pack("!H", csum(icmp)) + icmp[4:]
            self.send_ip(b, s, ip_packet(AP_IP, src, 1, icmp))
        else:
            self.dbg("ip proto %d to %s ignored" % (proto, ip_s(dst)))

    def send_ip(self, b, s, pkt):
        self.send_data(b, s.mac, b.bssid, ET_IP, pkt, s)

    def handle_dhcp(self, b, s, d):
        if len(d) < 240 or d[0] != 1 or d[236:240] != b"\x63\x82\x53\x63":
            return
        xid, flags = d[4:8], struct.unpack_from("!H", d, 10)[0]
        chaddr = d[28:34]
        opts = dhcp_options(d[240:])
        mt = opts.get(53, b"\x00")[0]
        ip = b.lease_for(chaddr)
        if mt == 1:
            self.log("dhcp discover from %s" % mac_s(chaddr))
            reply = 2
        elif mt == 3:
            req = opts.get(50) or d[12:16]
            self.log("dhcp request from %s for %s" % (mac_s(chaddr), ip_s(req)))
            reply = 5 if req in (ip, b"\x00\x00\x00\x00") else 6
        elif mt == 7:
            self.log("dhcp release from %s" % mac_s(chaddr))
            return
        else:
            self.dbg("dhcp message %d ignored" % mt)
            return
        o = bytes([53, 1, reply, 54, 4]) + AP_IP
        if reply != 6:
            o += (bytes([51, 4]) + struct.pack("!I", LEASE_S) + bytes([1, 4]) + NETMASK +
                  bytes([3, 4]) + AP_IP + bytes([6, 4]) + AP_IP)
        o += b"\xff"
        yi = ip if reply != 6 else b"\x00" * 4
        bootp = (bytes([2, 1, 6, 0]) + xid + b"\x00\x00" + struct.pack("!H", flags) + d[12:16] +
                 yi + AP_IP + b"\x00" * 4 + d[28:44] + b"\x00" * 192 + b"\x63\x82\x53\x63" + o)
        bootp += b"\x00" * max(0, 300 - len(bootp))
        name = {2: "offer", 5: "ack", 6: "nak"}[reply]
        if reply == 5:
            s.ip = ip
        if (flags & 0x8000) or reply == 6:
            self.log("dhcp %s %s (broadcast)" % (name, ip_s(yi)))
            pkt = udp_packet(AP_IP, b"\xff" * 4, 67, 68, bootp)
            self.send_data(b, BCAST, b.bssid, ET_IP, pkt)
        else:
            self.log("dhcp %s %s" % (name, ip_s(yi)))
            self.send_ip(b, s, udp_packet(AP_IP, yi, 67, 68, bootp))

    def handle_dns(self, b, s, src, sport, q):
        if len(q) < 12:
            return
        qid, flags, qd = struct.unpack_from("!HHH", q, 0)
        i, labels = 12, []
        while i < len(q) and q[i] != 0:
            n = q[i]
            labels.append(q[i + 1:i + 1 + n].decode(errors="replace"))
            i += 1 + n
        i += 1
        if qd < 1 or i + 4 > len(q):
            return
        qtype = struct.unpack_from("!H", q, i)[0]
        question = q[12:i + 4]
        name = ".".join(labels)
        ans = b""
        if qtype == 1:
            ans = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + AP_IP
        self.log("dns %s type %d -> %s" % (name, qtype, ip_s(AP_IP) if ans else "nothing"))
        r = struct.pack("!HHHHHH", qid, 0x8180, 1, 1 if ans else 0, 0, 0) + question + ans
        self.send_ip(b, s, udp_packet(AP_IP, src, 53, sport, r))


# ─── The radio: a socket and the framing ──────────────────────────────────

class Deframer:
    """"WF", u16 length (little-endian), an MPDU; garbage skipped"""

    def __init__(self, log):
        self.buf = bytearray()
        self.log = log

    def feed(self, data):
        self.buf += data
        out, skipped = [], 0
        while True:
            i = self.buf.find(MAGIC)
            if i < 0:
                keep = 1 if self.buf[-1:] == MAGIC[:1] else 0
                skipped += len(self.buf) - keep
                del self.buf[:len(self.buf) - keep]
                break
            if i:
                skipped += i
                del self.buf[:i]
            if len(self.buf) < 5:
                break
            n = self.buf[2] | self.buf[3] << 8
            if n < 10 or n > MAX_MPDU or (self.buf[4] & 3) != 0:
                skipped += 1
                del self.buf[:1]
                continue
            if len(self.buf) < 4 + n:
                break
            out.append(bytes(self.buf[4:4 + n]))
            del self.buf[:4 + n]
        if skipped:
            self.log("resync: %d bytes skipped" % skipped)
        return out


def frame_bytes(mpdu):
    return MAGIC + struct.pack("<H", len(mpdu)) + mpdu


class Link:
    """One connection: frames out are queued and written as the socket takes
    them; beacons are dropped when the guest does not read (as a radio
    would lose them)"""

    QUEUE_LIMIT = 16384

    def __init__(self, sock, log):
        self.sock = sock
        self.sock.setblocking(False)
        self.outbuf = bytearray()
        self.deframer = Deframer(log)
        self.log = log
        self.dropped = 0

    def send(self, mpdu, droppable=False):
        if droppable and len(self.outbuf) > self.QUEUE_LIMIT:
            self.dropped += 1
            return
        self.outbuf += frame_bytes(mpdu)

    def pump(self, timeout):
        """Reads and writes for up to `timeout` s: the frames read, or None
        when the connection is gone"""
        w = [self.sock] if self.outbuf else []
        try:
            r, w, _ = select.select([self.sock], w, [], timeout)
        except (OSError, ValueError):
            return None
        frames = []
        if w and self.outbuf:
            try:
                n = self.sock.send(self.outbuf)
                del self.outbuf[:n]
            except (BlockingIOError, InterruptedError):
                pass
            except OSError:
                return None
        if r:
            try:
                data = self.sock.recv(65536)
            except (BlockingIOError, InterruptedError):
                return frames
            except OSError:
                return None
            if not data:
                return None
            frames = self.deframer.feed(data)
        return frames


def run_link(sock, ap, stop=None):
    """Serves one connection until it ends (or `stop` is set)"""
    link = Link(sock, ap.log)
    ap.send = link.send
    ap.reset()
    while stop is None or not stop.is_set():
        now = time.monotonic()
        ap.tick(now)
        frames = link.pump(0.05)
        if frames is None:
            break
        for f in frames:
            try:
                ap.handle(f, time.monotonic())
            except Exception as e:                      # a frame must not end the simulator
                ap.log("frame not handled: %s: %s" % (type(e).__name__, e))
    try:
        sock.close()
    except OSError:
        pass
    if link.dropped:
        ap.log("%d beacons dropped (the guest was not reading)" % link.dropped)


def log_line(text):
    sys.stdout.write("wifisim: %s\n" % text)
    sys.stdout.flush()


def serve(args):
    ap = AccessPoints(None, log_line, debug=args.debug, beacon_s=args.beacon_ms / 1000.0)
    lsock = None
    if args.listen:
        lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        lsock.bind((args.host, args.port))
        lsock.listen(1)
        log_line("listening on %s:%d" % (args.host, args.port))
    while True:
        sock = None
        if lsock is not None:
            lsock.settimeout(args.wait if args.wait > 0 else None)
            try:
                sock, peer = lsock.accept()
            except socket.timeout:
                log_line("nobody connected in %d s" % args.wait)
                return 1
            log_line("connected from %s:%d" % peer)
        else:
            deadline = time.monotonic() + args.wait
            said = False
            while sock is None:
                try:
                    sock = socket.create_connection((args.host, args.port), timeout=2)
                except OSError:
                    if not said:
                        log_line("waiting for QEMU on %s:%d" % (args.host, args.port))
                        said = True
                    if args.wait > 0 and time.monotonic() > deadline:
                        log_line("QEMU did not listen in %d s" % args.wait)
                        return 1
                    time.sleep(0.2)
            log_line("connected to %s:%d" % (args.host, args.port))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        run_link(sock, ap)
        log_line("connection ended")
        if not args.forever:
            return 0


# ─── The self-test ────────────────────────────────────────────────────────

class TestStation:
    """A supplicant, enough of one to join both networks and talk to the AP"""

    def __init__(self, mac, send, passphrase, log):
        self.mac = mac
        self.send = send
        self.passphrase = passphrase
        self.log = log
        self.reset()
        self.seen = {}           # bssid -> (ssid, rsn element or None, privacy)

    def reset(self):
        self.bssid = None
        self.ssid = None
        self.state = "none"
        self.ptk = None
        self.gtk = None
        self.gtk_id = None
        self.snonce = None
        self.tx_pn = 0
        self.rx_pn = 0
        self.grx_pn = 0
        self.seq = 0
        self.replay = -1
        self.inbox = deque()     # (ethertype, payload, a1) of data taken
        self.deauthed = None
        self.status = None
        self.group_seen = 0

    def nseq(self):
        self.seq = (self.seq + 1) & 0xFFF
        return self.seq

    def mgmt(self, sub, a1, a3, body):
        self.send(mgmt_hdr(sub, a1, self.mac, a3, self.nseq()) + body)

    def probe(self, ssid=b""):
        self.mgmt(4, BCAST, BCAST, bytes([0, len(ssid)]) + ssid + RATES_IE)

    def join(self, bssid):
        self.bssid = bssid
        self.ssid = self.seen[bssid][0]
        self.mgmt(11, bssid, bssid, struct.pack("<HHH", 0, 1, 0))

    def send_data(self, ethertype, payload, da=None, tamper=False, pn=None):
        """QoS data, TID 3, ToDS; under the TK once there is one"""
        da = da or self.bssid
        prot = self.ptk is not None and self.state == "done"
        fc1 = 0x01 | (0x40 if prot else 0)
        hdr = bytes([0x88, fc1]) + b"\x00\x00" + self.bssid + self.mac + da + \
            struct.pack("<H", self.nseq() << 4) + bytes([3, 0])
        llc = SNAP + struct.pack(">H", ethertype) + payload
        if prot:
            if pn is None:
                self.tx_pn += 1
                pn = self.tx_pn
            body = bytearray(ccmp_encrypt(self.ptk[32:48], hdr, pn, 0, llc))
            if tamper:
                body[12] ^= 0x01
            llc = bytes(body)
        self.send(hdr + llc)

    def handle(self, f):
        fc0, fc1 = f[0], f[1]
        ftype, sub = (fc0 >> 2) & 3, fc0 >> 4
        a1, a2, a3 = f[4:10], f[10:16], f[16:22]
        if a1 not in (self.mac, BCAST):
            return
        if ftype == 0:
            body = f[24:]
            if sub in (5, 8):
                cap = struct.unpack_from("<H", body, 10)[0]
                ies, _ = ies_of(body[12:])
                rsn = ies.get(48, [None])[0]
                self.seen[a3] = (ies.get(0, [b""])[0], bytes([48, len(rsn)]) + rsn if rsn else None,
                                 bool(cap & 0x10), sub)
            elif sub == 11 and a2 == self.bssid:
                alg, seq, status = struct.unpack_from("<HHH", body, 0)
                self.status = status
                if status == 0 and seq == 2:
                    self.state = "auth"
                    ie = bytes([0, len(self.ssid)]) + self.ssid + RATES_IE
                    rsn = self.seen[self.bssid][1]
                    if rsn:
                        ie += rsn
                    self.mgmt(0, self.bssid, self.bssid, struct.pack("<HH", 0x0001 | (0x10 if rsn else 0), 10) + ie)
            elif sub == 1 and a2 == self.bssid:
                cap, status, aid = struct.unpack_from("<HHH", body, 0)
                self.status = status
                if status == 0:
                    self.aid = aid & 0x3FFF
                    self.state = "assoc" if self.seen[self.bssid][1] else "done"
            elif sub in (10, 12):
                self.deauthed = struct.unpack_from("<H", body, 0)[0]
                self.state = "none"
            return
        if ftype != 2 or (fc1 & 3) != 2:
            return
        hl = hdr_len(f)
        hdr, body = f[:hl], f[hl:]
        if fc1 & 0x40:
            group = a1[0] & 1
            if group:
                if self.gtk is None:
                    return
                r = ccmp_decrypt(self.gtk, hdr, body)
                if r is None or r[2] != self.gtk_id or r[1] <= self.grx_pn:
                    self.log("selftest station: group frame refused")
                    return
                self.grx_pn = r[1]
                self.group_seen += 1
            else:
                r = ccmp_decrypt(self.ptk[32:48], hdr, body)
                if r is None or r[1] <= self.rx_pn:
                    self.log("selftest station: unicast frame refused")
                    return
                self.rx_pn = r[1]
            body = r[0]
        if body[:6] != SNAP:
            return
        et = struct.unpack_from(">H", body, 6)[0]
        if et == ET_EAPOL:
            self.eapol(body[8:])
            return
        if a3 == self.mac:
            return                                    # our own broadcast, back
        self.inbox.append((et, body[8:], a1))

    def eapol(self, fr):
        k = eapol_parse(fr)
        if k is None:
            return
        info = k["info"]
        if k["replay"] <= self.replay:
            self.log("selftest station: eapol replay %d refused" % k["replay"])
            return
        if (info & KI_ACK) and not (info & KI_MIC):
            # Message 1
            self.replay = k["replay"]
            self.anonce = k["nonce"]
            self.snonce = os.urandom(32)
            pmk = pmk_of(self.passphrase, self.ssid)
            self.ptk = ptk_of(pmk, self.bssid, self.mac, self.anonce, self.snonce)
            rsn = self.seen[self.bssid][1]
            fr2 = with_mic(eapol_key(KI_VER2 | KI_PAIRWISE | KI_MIC, k["replay"], nonce=self.snonce,
                                     key_data=rsn, key_len=0, version=1), self.ptk[:16])
            self.state = "4way2"
            self.send_data(ET_EAPOL, fr2)
            return
        if (info & KI_ACK) and (info & KI_MIC) and (info & KI_INSTALL):
            # Message 3
            if eapol_mic(self.ptk[:16], mic_zeroed(k["frame"])) != k["mic"]:
                self.log("selftest station: msg3 mic FAILED")
                return
            if k["nonce"] != self.anonce:
                self.log("selftest station: msg3 ANonce differs")
                return
            self.replay = k["replay"]
            try:
                kd = aes_key_unwrap(self.ptk[16:32], k["kd"])
            except InvalidUnwrap:
                self.log("selftest station: msg3 key data unwrap FAILED")
                return
            _, lst = ies_of(kd)
            rsn = None
            for eid, p in lst:
                if eid == 48:
                    rsn = bytes([48, len(p)]) + p
                if eid == 0xDD and p[:4] == b"\x00\x0f\xac\x01":
                    self.gtk_id = p[4] & 3
                    self.gtk = p[6:22]
            if rsn != self.seen[self.bssid][1] or self.gtk is None:
                self.log("selftest station: msg3 RSN element or GTK wrong")
                return
            self.grx_pn = int.from_bytes(k["rsc"][:6], "little")
            fr4 = with_mic(eapol_key(KI_VER2 | KI_PAIRWISE | KI_MIC | KI_SECURE, k["replay"], key_len=0,
                                     version=1), self.ptk[:16])
            self.send_data(ET_EAPOL, fr4)
            self.state = "done"

    # IP, from the station's side
    def dhcp(self, mt, broadcast, ip_req=None):
        o = bytes([53, 1, mt])
        if ip_req:
            o += bytes([50, 4]) + ip_req + bytes([54, 4]) + AP_IP
        o += bytes([55, 3, 1, 3, 6, 255])
        bootp = (bytes([1, 1, 6, 0]) + b"\x12\x34\x56\x78" + b"\x00\x00" +
                 struct.pack("!H", 0x8000 if broadcast else 0) + b"\x00" * 16 + self.mac + b"\x00" * 10 +
                 b"\x00" * 192 + b"\x63\x82\x53\x63" + o)
        self.send_data(ET_IP, udp_packet(b"\x00" * 4, b"\xff" * 4, 68, 67, bootp), da=BCAST)


class Checks:
    def __init__(self):
        self.ok = 0
        self.failed = []

    def __call__(self, name, cond):
        print("wifisim: selftest %s: %s" % (name, "ok" if cond else "FAILED"), flush=True)
        if cond:
            self.ok += 1
        else:
            self.failed.append(name)
        return cond


def check_vectors(check):
    h = bytes.fromhex
    check("vector pmk password/IEEE (802.11 J.4.2)",
          pmk_of("password", "IEEE").hex() == "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e")
    check("vector pmk ThisIsAPassword/ThisIsASSID (802.11 J.4.2)",
          pmk_of("ThisIsAPassword", "ThisIsASSID").hex() ==
          "0dc0d6eb90555ed6419756b9a15ec3e3209b63df707dd508d14581f8982721af")
    check("vector prf-192 (802.11 J.3.2)",
          prf(b"\x0b" * 20, b"prefix", b"Hi There", 24).hex() ==
          "bcd4c650b30b9684951829e0d75f9d54b862175ed9f00606")
    kek, kd = h("000102030405060708090A0B0C0D0E0F"), h("00112233445566778899AABBCCDDEEFF")
    w = aes_key_wrap(kek, kd)
    bad = bytearray(w)
    bad[13] ^= 1
    try:
        aes_key_unwrap(kek, bytes(bad))
        tamper = False
    except InvalidUnwrap:
        tamper = True
    check("vector aes key wrap (RFC 3394 4.1)",
          w.hex() == "1fa68b0a8112b447aef34bd8fb5a7b829d3e862371d2cfe5" and aes_key_unwrap(kek, w) == kd and tamper)
    tk = h("c97c1f67ce371185514a8a19f2bdd52f")
    hdr = h("0848c32c0fd2e128a57c5030f1844408abaea5b8fcba8033")
    pt = h("f8ba1a55d02f85ae967bb62fb6cda8eb7e78a050")
    body = ccmp_encrypt(tk, hdr, 0xB5039776E70C, 0, pt)
    r = ccmp_decrypt(tk, hdr, body)
    flipped = bytearray(body)
    flipped[10] ^= 4
    check("vector ccmp (802.11 J.6.4)",
          body.hex() == "0ce70020769703b5" "f3d0a2fe9a3dbf2342a643e43246e80c3c04d019" "7845ce0b16f97623"
          and r is not None and r[0] == pt and r[1] == 0xB5039776E70C
          and ccmp_decrypt(tk, hdr, bytes(flipped)) is None)
    # The host-computed vectors of wpa.fd's `wpa test`
    pmk = pmk_of("fides-lab-pass", "FidesLab")
    ptk = ptk_of(pmk, h("02fd00000001"), h("00163e112233"), bytes(range(0xA0, 0xC0)), bytes(range(0x10, 0x30)))
    check("vector ptk (as wpa.fd)", ptk.hex() ==
          "d7eb2925d36f98985321a45f440a7f14b172e340fd48c1d17fb4298dad8a7292dba1b414c811582a3ebbfc2f8c1acb82")
    fr = eapol_key(KI_VER2 | KI_PAIRWISE | KI_MIC, 1, nonce=bytes(range(0x10, 0x30)), key_data=RSN_IE,
                   key_len=0, version=1)
    check("vector eapol mic (as wpa.fd)", eapol_mic(ptk[:16], fr).hex() == "9a205e29df2ba7f8505b47442364da25")
    qh = h("88793a0102fd0000000100163e11223302fd000000015a13a500")
    qp = h("aaaa030000000800") + bytes(range(40))
    check("vector ccmp qos (as wpa.fd)", ccmp_encrypt(ptk[32:48], qh, 0x107FF, 0, qp).hex() ==
          "ff070020010000005400359f12639de266482d9d3bbbbb3993998f801b7e0d0eb7f1bc34c7ec6ea3c3b9f50eb6a03eb73f"
          "346ffb00af905d8da7d61ebb52e5bb")


def ip_exchange(check, sta, ap_pump, tag, secure):
    """DHCP (a broadcast offer, a unicast ack), ARP, ping, UDP echo"""
    sta.dhcp(1, broadcast=True)
    ap_pump()
    offer = [p for et, p, a1 in sta.inbox if et == ET_IP and p[9] == 17 and p[28] == 2]
    ok = bool(offer) and offer[0][28 + 16:28 + 20] == bytes([192, 168, 77, 50])
    if secure:
        ok = ok and sta.group_seen > 0
    check("%s dhcp offer 192.168.77.50%s" % (tag, " (under the GTK)" if secure else ""), ok)
    sta.inbox.clear()
    sta.dhcp(3, broadcast=False, ip_req=bytes([192, 168, 77, 50]))
    ap_pump()
    ack = [p for et, p, a1 in sta.inbox if et == ET_IP and p[9] == 17 and p[28] == 2]
    ok = bool(ack) and ack[0][16:20] == bytes([192, 168, 77, 50]) and ack[0][28 + 16:28 + 20] == bytes([192, 168, 77, 50])
    if ok:
        o = dhcp_options(ack[0][28 + 240:])
        ok = (o.get(53) == b"\x05" and o.get(1) == NETMASK and o.get(3) == AP_IP and o.get(6) == AP_IP
              and o.get(51) == struct.pack("!I", 3600) and ack[0] and sta.inbox[0][2] == sta.mac)
    check("%s dhcp ack 192.168.77.50 (unicast)" % tag, ok)
    me = bytes([192, 168, 77, 50])
    sta.inbox.clear()
    sta.send_data(ET_ARP, struct.pack("!HHBBH", 1, 0x0800, 6, 4, 1) + sta.mac + me + b"\x00" * 6 + AP_IP)
    ap_pump()
    arp = [p for et, p, a1 in sta.inbox if et == ET_ARP]
    check("%s arp reply" % tag, bool(arp) and arp[0][8:14] == sta.bssid and arp[0][14:18] == AP_IP)
    sta.inbox.clear()
    for seq in (1, 2, 3):
        icmp = struct.pack("!BBHHH", 8, 0, 0, 0x4242, seq) + b"fides-ping"
        icmp = icmp[:2] + struct.pack("!H", csum(icmp)) + icmp[4:]
        sta.send_data(ET_IP, ip_packet(me, AP_IP, 1, icmp))
    ap_pump()
    rep = [p for et, p, a1 in sta.inbox if et == ET_IP and p[9] == 1 and p[20] == 0]
    check("%s ping .1 three times" % tag, len(rep) == 3 and [struct.unpack_from("!H", p, 26)[0] for p in rep] == [1, 2, 3]
          and all(csum(p[20:]) == 0 for p in rep) and all(csum(p[:20]) == 0 for p in rep))
    sta.inbox.clear()
    msg = b"echo me, " + bytes(range(200))
    sta.send_data(ET_IP, udp_packet(me, AP_IP, 4000, 7, msg))
    ap_pump()
    ech = [p for et, p, a1 in sta.inbox if et == ET_IP and p[9] == 17]
    check("%s udp echo" % tag, bool(ech) and ech[0][28:] == msg and struct.unpack_from("!H", ech[0], 22)[0] == 4000)
    sta.inbox.clear()


def in_process(check):
    logs = []

    def log(text):
        logs.append(text)
        print("wifisim: %s" % text, flush=True)

    to_sta = deque()
    to_ap = deque()
    ap = AccessPoints(lambda f, d=False: to_sta.append(f), log)
    sta = TestStation(mac_b("00:16:3e:11:22:33"), to_ap.append, "fides-lab-pass", log)
    clock = [1000.0]

    def pump():
        n = 0
        while (to_sta or to_ap) and n < 1000:
            while to_ap:
                ap.handle(to_ap.popleft(), clock[0])
            while to_sta:
                sta.handle(to_sta.popleft())
            n += 1

    ap.tick(clock[0])
    pump()
    lab, opn = mac_b("02:fd:00:00:00:01"), mac_b("02:fd:00:00:00:02")
    check("beacons of both", lab in sta.seen and opn in sta.seen and sta.seen[lab][0] == b"FidesLab"
          and sta.seen[lab][1] == RSN_IE and sta.seen[lab][2] and not sta.seen[opn][2] and sta.seen[opn][1] is None)
    sta.seen.clear()
    sta.probe()
    pump()
    check("probe (wildcard): both answer", set(sta.seen) == {lab, opn} and all(v[3] == 5 for v in sta.seen.values()))
    sta.seen.clear()
    sta.probe(b"FidesLab")
    pump()
    check("probe FidesLab: it alone answers", set(sta.seen) == {lab})

    # FidesLab: authentication, association, the 4-way handshake
    sta.join(lab)
    pump()
    check("FidesLab auth, assoc, 4-way handshake", sta.state == "done" and ap.bsses[0].stas[sta.mac].state == "done"
          and any(t.startswith("4way done") for t in logs))
    s = ap.bsses[0].stas[sta.mac]
    check("FidesLab keys agree (PTK, GTK)", s.ptk == sta.ptk and sta.gtk == ap.bsses[0].gtk and sta.gtk_id == 1)
    ip_exchange(check, sta, pump, "FidesLab", True)

    # A frame changed on the way, and one sent again
    before = ap.stats["mic_fail"]
    sta.send_data(ET_IP, b"\x45" + b"\x00" * 30, tamper=True)
    pump()
    check("FidesLab ccmp frame changed: refused", ap.stats["mic_fail"] == before + 1)
    before = ap.stats["replay"]
    me = bytes([192, 168, 77, 50])
    sta.send_data(ET_IP, udp_packet(me, AP_IP, 4000, 9, b"once"))
    sta.send_data(ET_IP, udp_packet(me, AP_IP, 4000, 9, b"twice"), pn=sta.tx_pn)
    pump()
    check("FidesLab ccmp replay: refused", ap.stats["replay"] == before + 1)
    sta.mgmt(12, lab, lab, struct.pack("<H", 3))
    pump()
    check("FidesLab deauth: station forgotten", sta.mac not in ap.bsses[0].stas)

    # A wrong passphrase
    bad = TestStation(mac_b("00:16:3e:44:55:66"), to_ap.append, "not-the-pass", log)
    ap.send = lambda f, d=False: to_sta.append(f)

    def pump_bad():
        n = 0
        while (to_sta or to_ap) and n < 1000:
            while to_ap:
                ap.handle(to_ap.popleft(), clock[0])
            while to_sta:
                bad.handle(to_sta.popleft())
            n += 1
    ap.tick(clock[0] + 1)
    pump_bad()
    bad.join(lab)
    pump_bad()
    check("FidesLab wrong passphrase: msg2 refused, deauth 15", bad.deauthed == 15 and ap.stats["msg2_bad"] == 1
          and bad.mac not in ap.bsses[0].stas)

    # FidesOpen
    sta.reset()
    sta.seen.clear()
    ap.tick(clock[0] + 2)
    pump()
    sta.join(opn)
    pump()
    check("FidesOpen auth, assoc (no handshake)", sta.state == "done" and sta.ptk is None
          and ap.bsses[1].stas[sta.mac].state == "done")
    ip_exchange(check, sta, pump, "FidesOpen", False)

    # The handshake's messages again when nobody answers, then a deauth: a
    # station that hears the management frames and none of the data
    mute = TestStation(mac_b("00:16:3e:aa:bb:cc"), to_ap.append, "fides-lab-pass", log)
    hear = mute.handle
    mute.handle = lambda f: None if ((f[0] >> 2) & 3) == 2 else hear(f)
    t = clock[0] + 4
    ap.tick(t)
    while to_sta or to_ap:
        while to_ap:
            ap.handle(to_ap.popleft(), t)
        while to_sta:
            mute.handle(to_sta.popleft())
    mute.join(lab)
    while to_sta or to_ap:
        while to_ap:
            ap.handle(to_ap.popleft(), t)
        while to_sta:
            mute.handle(to_sta.popleft())
    for i in range(6):
        t += 1.1
        ap.tick(t)
    to_sta.clear()
    msg1s = sum(1 for x in logs if x.startswith("4way msg1 00:16:3e:aa:bb:cc"))
    check("FidesLab msg1 sent again (4 in all), then deauth 15", mute.mac not in ap.bsses[0].stas
          and any(x.startswith("4way timeout 00:16:3e:aa:bb:cc") for x in logs) and msg1s == 4)


def over_socket(check):
    """The real serving loop, a station over TCP with the framing, garbage in between"""
    lines = []
    lock = threading.Lock()

    def log(text):
        with lock:
            lines.append(text)
        print("wifisim: %s" % text, flush=True)

    lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lsock.bind(("127.0.0.1", 0))
    lsock.listen(1)
    port = lsock.getsockname()[1]
    ap = AccessPoints(None, log, beacon_s=0.2)
    stop = threading.Event()

    def server():
        c, _ = lsock.accept()
        run_link(c, ap, stop)

    th = threading.Thread(target=server, daemon=True)
    th.start()
    c = socket.create_connection(("127.0.0.1", port))
    c.settimeout(0.1)
    sta = TestStation(mac_b("00:16:3e:77:88:99"), None, "fides-lab-pass", log)
    garbage = [0]

    def send(f):
        # Every third frame after some garbage, a "W" and a false magic among it
        garbage[0] += 1
        junk = b"" if garbage[0] % 3 else b"\x00W\x13WF\xff\xff\x99"
        c.sendall(junk + frame_bytes(f))

    sta.send = send
    deframer = Deframer(log)

    def run_for(seconds, until=None):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                data = c.recv(65536)
            except socket.timeout:
                data = b""
            if data:
                for f in deframer.feed(data):
                    sta.handle(f)
            if until and until():
                return True
        return until() if until else True

    run_for(5, lambda: len(sta.seen) == 2)
    check("socket: beacons of both", len(sta.seen) == 2)
    sta.join(mac_b("02:fd:00:00:00:01"))
    check("socket: FidesLab 4-way handshake", run_for(10, lambda: sta.state == "done" and any(
        x.startswith("4way done 00:16:3e:77:88:99") for x in lines)))

    def pump():
        run_for(1.0)

    ip_exchange(check, sta, pump, "socket FidesLab", True)
    check("socket: garbage skipped", any(x.startswith("resync") for x in lines))
    stop.set()
    c.close()
    th.join(3)
    lsock.close()


def selftest():
    check = Checks()
    check_vectors(check)
    in_process(check)
    over_socket(check)
    if check.failed:
        print("wifisim: selftest %d passed, %d FAILED: %s" % (check.ok, len(check.failed), ", ".join(check.failed)),
              flush=True)
        return 1
    print("wifisim: selftest all %d checks passed" % check.ok, flush=True)
    return 0


def main():
    ap = argparse.ArgumentParser(description="802.11 access points on QEMU's COM2 (see the head of the file)")
    ap.add_argument("--port", type=int, default=19500)
    ap.add_argument("--host", default="127.0.0.1")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--connect", action="store_true", help="connect to QEMU's chardev server (the default)")
    g.add_argument("--listen", action="store_true", help="listen; QEMU connects (reconnect=1)")
    ap.add_argument("--forever", action="store_true", help="serve one connection after another")
    ap.add_argument("--wait", type=int, default=120, help="seconds to wait for QEMU (0: for ever)")
    ap.add_argument("--beacon-ms", type=int, default=200)
    ap.add_argument("--debug", action="store_true", help="log the keys and every frame in hex")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    try:
        return serve(args)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
