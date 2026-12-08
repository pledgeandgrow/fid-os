#!/usr/bin/env python3
# wgref.py — the WireGuard handshake and transport written from the protocol
# page (wireguard.com/protocol) and the reference source (src/noise.c of the
# WireGuard project), for scripts/tests/wgpeer.py and its self-test.
#
# Keys are raw 32-byte strings. The pre-shared key is 32 zero bytes, as it
# is when none is configured.
import hashlib, hmac, struct
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

CONSTRUCTION = b"Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s"      # 37 bytes
IDENTIFIER = b"WireGuard v1 zx2c4 Jason@zx2c4.com"           # 34 bytes
LABEL_MAC1 = b"mac1----"
NO_PSK = bytes(32)


def HASH(m):
    return hashlib.blake2s(m).digest()


def HMAC(key, inp):
    return hmac.new(key, inp, hashlib.blake2s).digest()


def MAC(key, m):
    return hashlib.blake2s(m, key=key, digest_size=16).digest()


def KDF1(ck, inp):
    """temp = HMAC(ck, inp); the new chaining key is HMAC(temp, 0x1)"""
    temp = HMAC(ck, inp)
    return HMAC(temp, b"\x01")


def KDF2(ck, inp):
    """(new chaining key, key): HMAC(temp, 0x1), HMAC(temp, that || 0x2)"""
    temp = HMAC(ck, inp)
    c = HMAC(temp, b"\x01")
    return c, HMAC(temp, c + b"\x02")


def KDF3(ck, inp):
    """(new chaining key, temp2, key): the third is HMAC(temp, temp2 || 0x3)"""
    temp = HMAC(ck, inp)
    c = HMAC(temp, b"\x01")
    t2 = HMAC(temp, c + b"\x02")
    return c, t2, HMAC(temp, t2 + b"\x03")


def DH(priv, pub):
    return x25519.X25519PrivateKey.from_private_bytes(priv).exchange(
        x25519.X25519PublicKey.from_public_bytes(pub))


def PUB(priv):
    return x25519.X25519PrivateKey.from_private_bytes(priv).public_key().public_bytes_raw()


def AEAD(key, counter, plain, auth):
    """ChaCha20-Poly1305 with the nonce 32 zero bits and the little-endian counter"""
    return ChaCha20Poly1305(key).encrypt(b"\x00\x00\x00\x00" + struct.pack("<Q", counter), plain, auth)


def AEAD_OPEN(key, counter, sealed, auth):
    """The plain text, or None when the tag is not the right one"""
    try:
        return ChaCha20Poly1305(key).decrypt(b"\x00\x00\x00\x00" + struct.pack("<Q", counter), sealed, auth)
    except Exception:
        return None


def start(remote_static):
    """chaining_key = HASH(CONSTRUCTION); hash = HASH(HASH(chaining_key ||
    IDENTIFIER) || remote_static)"""
    ck = HASH(CONSTRUCTION)
    return ck, HASH(HASH(ck + IDENTIFIER) + remote_static)


class Initiator:
    """The initiator's side: one initiation, then the response to it"""

    def __init__(self, static_private, responder_static, psk=NO_PSK):
        self.s_priv, self.s_pub = static_private, PUB(static_private)
        self.r_pub, self.psk = responder_static, psk

    def initiate(self, ephemeral_private, sender_index, tai64n):
        self.sender_index = sender_index
        self.ck, self.h = start(self.r_pub)
        self.e_priv = ephemeral_private
        e_pub = PUB(ephemeral_private)
        msg = struct.pack("<B3sI", 1, bytes(3), sender_index) + e_pub
        self.h = HASH(self.h + e_pub)
        self.ck = KDF1(self.ck, e_pub)
        self.ck, key = KDF2(self.ck, DH(ephemeral_private, self.r_pub))
        encrypted_static = AEAD(key, 0, self.s_pub, self.h)
        self.h = HASH(self.h + encrypted_static)
        self.ck, key = KDF2(self.ck, DH(self.s_priv, self.r_pub))
        encrypted_timestamp = AEAD(key, 0, tai64n, self.h)
        self.h = HASH(self.h + encrypted_timestamp)
        msg += encrypted_static + encrypted_timestamp
        msg += MAC(HASH(LABEL_MAC1 + self.r_pub), msg) + bytes(16)
        return msg

    def consume_response(self, msg):
        """0, or a string saying what was wrong"""
        if len(msg) != 92 or msg[0] != 2:
            return "not a response"
        if struct.unpack("<I", msg[8:12])[0] != self.sender_index:
            return "the receiver index is not ours"
        # (the response's header is 12 bytes: encrypted_nothing is 44..60,
        # mac1 60..76, mac2 76..92)
        if MAC(HASH(LABEL_MAC1 + self.s_pub), msg[:60]) != msg[60:76]:
            return "mac1"
        e_pub = msg[12:44]
        self.h = HASH(self.h + e_pub)
        self.ck = KDF1(self.ck, e_pub)
        self.ck = KDF1(self.ck, DH(self.e_priv, e_pub))
        self.ck = KDF1(self.ck, DH(self.s_priv, e_pub))
        self.ck, temp2, key = KDF3(self.ck, self.psk)
        self.h = HASH(self.h + temp2)
        if AEAD_OPEN(key, 0, msg[44:60], self.h) != b"":
            return "the tag of encrypted_nothing"
        self.peer_index = struct.unpack("<I", msg[4:8])[0]
        temp1 = HMAC(self.ck, b"")
        self.sending_key = HMAC(temp1, b"\x01")
        self.receiving_key = HMAC(temp1, self.sending_key + b"\x02")
        return 0


def consume_initiation(msg, responder_private, peers=None, psk=NO_PSK):
    """The responder's side. `peers` is the set of the static public keys
    taken (a real peer has one per peer it is configured for), or None to
    take any initiator, as the test peer does: only the initiator's public
    key is needed, and it is the one inside the packet.
    None, or the state the response is made from."""
    if len(msg) != 148 or msg[0] != 1:
        return None
    r_pub = PUB(responder_private)
    if MAC(HASH(LABEL_MAC1 + r_pub), msg[:116]) != msg[116:132]:
        return None
    ck, h = start(r_pub)
    e_pub = msg[8:40]
    h = HASH(h + e_pub)
    ck = KDF1(ck, e_pub)
    ck, key = KDF2(ck, DH(responder_private, e_pub))
    initiator_static = AEAD_OPEN(key, 0, msg[40:88], h)
    if initiator_static is None:
        return None
    h = HASH(h + msg[40:88])
    if peers is not None and initiator_static not in peers:
        return None
    ck, key = KDF2(ck, DH(responder_private, initiator_static))
    timestamp = AEAD_OPEN(key, 0, msg[88:116], h)
    if timestamp is None:
        return None
    h = HASH(h + msg[88:116])
    return {"ck": ck, "h": h, "e_pub": e_pub, "static": initiator_static,
            "sender_index": struct.unpack("<I", msg[4:8])[0], "timestamp": timestamp}


def make_response(state, responder_private, responder_ephemeral, sender_index, psk=NO_PSK):
    """(the 92-byte response, sending key, receiving key)"""
    e_pub = PUB(responder_ephemeral)
    msg = struct.pack("<B3sII", 2, bytes(3), sender_index, state["sender_index"]) + e_pub
    h = HASH(state["h"] + e_pub)
    ck = KDF1(state["ck"], e_pub)
    ck = KDF1(ck, DH(responder_ephemeral, state["e_pub"]))
    ck = KDF1(ck, DH(responder_ephemeral, state["static"]))
    ck, temp2, key = KDF3(ck, psk)
    h = HASH(h + temp2)
    msg += AEAD(key, 0, b"", h)
    msg += MAC(HASH(LABEL_MAC1 + state["static"]), msg) + bytes(16)
    temp1 = HMAC(ck, b"")
    receiving_key = HMAC(temp1, b"\x01")
    sending_key = HMAC(temp1, receiving_key + b"\x02")
    return msg, sending_key, receiving_key


def data_packet(receiver_index, counter, key, payload):
    """packet_data: the payload sealed with the sending key and the counter"""
    return struct.pack("<B3sIQ", 4, bytes(3), receiver_index, counter) + AEAD(key, counter, payload, b"")


def open_data_packet(pkt, key):
    """(receiver_index, counter, payload), or None when the tag is not right"""
    if len(pkt) < 32 or pkt[0] != 4:
        return None
    receiver_index, counter = struct.unpack("<IQ", pkt[4:16])
    plain = AEAD_OPEN(key, counter, pkt[16:], b"")
    if plain is None:
        return None
    return receiver_index, counter, plain
