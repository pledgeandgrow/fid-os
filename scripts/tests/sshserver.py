#!/usr/bin/env python3
# sshserver.py — an SSH-2.0 server (curve25519-sha256, rsa-sha2-256,
# chacha20-poly1305@openssh.com, password auth, exec, a shell with a
# terminal, SFTP v3) to test kernel/ssh2.fd against.
#
# Usage: sshserver.py [port]   (default 2222, bound to 127.0.0.1)
#
# The host key is sshhostkey.pem next to this file (made for these tests
# only), so that the KNOWN_HOSTS line printed at the start stays good from
# one run to the next; without the file a key is made for the run.
# What there is to fetch: hello.txt, info.txt and big.bin (12000 bytes,
# the same every time; its SHA-256 is printed at the start). What is put is
# kept in memory, and its length and SHA-256 are logged when it is closed.
# The shell runs: echo <words>, whoami, uname, exit; anything else is
# "not found". It echoes each line as a terminal does.
import hashlib, os, socket, struct, sys, threading, time
from cryptography.hazmat.primitives.asymmetric import rsa, x25519, padding
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.hazmat.primitives.poly1305 import Poly1305

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2222
SERVER_IDENT = b"SSH-2.0-FidesTestSSH_1.0"

# The host key: sshhostkey.pem next to this file, or one made for this run
KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sshhostkey.pem")
try:
    with open(KEY_FILE, "rb") as f:
        HOST_KEY = serialization.load_pem_private_key(f.read(), password=None)
except (OSError, ValueError):
    HOST_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    print("sshserver: no sshhostkey.pem: the host key was made for this run only", flush=True)

BIG = bytes((i * 7 + 3) & 255 for i in range(12000))
SFTP_FILES = {
    "hello.txt": b"Hello from Fides SFTP server!\n",
    "info.txt": b"SSH-2.0 curve25519-sha256 + chacha20-poly1305@openssh.com\n",
    "big.bin": BIG,
}

def log(name, *parts):
    print(time.strftime("%H:%M:%S"), name, *parts, flush=True)

def ssh_str(b: bytes) -> bytes:
    return struct.pack(">I", len(b)) + b

def ssh_mpint(b: bytes) -> bytes:
    b = b.lstrip(b"\x00")
    if not b:
        return struct.pack(">I", 0)
    if b[0] & 0x80:
        b = b"\x00" + b
    return struct.pack(">I", len(b)) + b

def read_str(buf: bytes, off: int):
    n = struct.unpack(">I", buf[off:off+4])[0]
    return buf[off+4:off+4+n], off + 4 + n

def host_key_blob() -> bytes:
    pub = HOST_KEY.public_key().public_numbers()
    e_bytes = pub.e.to_bytes((pub.e.bit_length() + 7) // 8, "big")
    n_bytes = pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")
    return ssh_str(b"ssh-rsa") + ssh_mpint(e_bytes) + ssh_mpint(n_bytes)

def chacha_xor(key32: bytes, counter: int, seqno: int, data: bytes) -> bytes:
    # OpenSSH chacha20-poly1305@openssh.com uses 64-bit LE counter + 64-bit BE seqno
    # In cryptography's ChaCha20, nonce is 16 bytes: 4-byte LE counter + 12-byte nonce
    # where the 12-byte nonce is 4 zero bytes + 8-byte BE seqno.
    nonce16 = struct.pack("<I", counter) + b"\x00\x00\x00\x00" + struct.pack(">Q", seqno)
    cipher = Cipher(algorithms.ChaCha20(key32, nonce16), mode=None)
    enc = cipher.encryptor()
    return enc.update(data)

def poly1305_mac(key32: bytes, data: bytes) -> bytes:
    p = Poly1305(key32)
    p.update(data)
    return p.finalize()

def derive_key(K_mpint: bytes, H: bytes, letter: bytes, session_id: bytes, need: int) -> bytes:
    k1 = hashlib.sha256(K_mpint + H + letter + session_id).digest()
    out = k1
    while len(out) < need:
        out += hashlib.sha256(K_mpint + H + out).digest()
    return out[:need]

def recv_exact(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("short read")
        buf += chunk
    return bytes(buf)

class SSHConn:
    def __init__(self, sock, name):
        self.sock = sock
        self.name = name
        self.tx_seq = 0
        self.rx_seq = 0
        self.encrypted = False
        self.tx_main = b""
        self.tx_hdr = b""
        self.rx_main = b""
        self.rx_hdr = b""

    def send_packet(self, payload: bytes):
        block = 8
        pad_len = block - ((len(payload) + 1) % block)
        if pad_len < 4:
            pad_len += block
        pkt_len = 1 + len(payload) + pad_len
        body = bytes([pad_len]) + payload + os.urandom(pad_len)
        len_bytes = struct.pack(">I", pkt_len)
        if not self.encrypted:
            self.sock.sendall(len_bytes + body)
        else:
            enc_len = chacha_xor(self.tx_hdr, 0, self.tx_seq, len_bytes)
            poly_key = chacha_xor(self.tx_main, 0, self.tx_seq, b"\x00" * 32)
            enc_body = chacha_xor(self.tx_main, 1, self.tx_seq, body)
            mac = poly1305_mac(poly_key, enc_len + enc_body)
            self.sock.sendall(enc_len + enc_body + mac)
        self.tx_seq += 1

    def recv_packet(self) -> bytes:
        if not self.encrypted:
            len_bytes = recv_exact(self.sock, 4)
            pkt_len = struct.unpack(">I", len_bytes)[0]
            body = recv_exact(self.sock, pkt_len)
        else:
            enc_len = recv_exact(self.sock, 4)
            len_bytes = chacha_xor(self.rx_hdr, 0, self.rx_seq, enc_len)
            pkt_len = struct.unpack(">I", len_bytes)[0]
            if pkt_len < 2 or pkt_len > 65536:
                raise ValueError(f"bad pkt_len {pkt_len}")
            enc_body = recv_exact(self.sock, pkt_len)
            mac = recv_exact(self.sock, 16)
            poly_key = chacha_xor(self.rx_main, 0, self.rx_seq, b"\x00" * 32)
            exp_mac = poly1305_mac(poly_key, enc_len + enc_body)
            if mac != exp_mac:
                raise ValueError("Poly1305 MAC mismatch")
            body = chacha_xor(self.rx_main, 1, self.rx_seq, enc_body)
        self.rx_seq += 1
        pad_len = body[0]
        return body[1:len(body) - pad_len]

def make_kexinit() -> bytes:
    def nl(s): return ssh_str(s.encode())
    return (
        b"\x14" + os.urandom(16)
        + nl("curve25519-sha256")
        + nl("rsa-sha2-256")
        + nl("chacha20-poly1305@openssh.com")
        + nl("chacha20-poly1305@openssh.com")
        + nl("none")
        + nl("none")
        + nl("none")
        + nl("none")
        + nl("") + nl("")
        + b"\x00" + struct.pack(">I", 0)
    )

def handle_sftp(conn: SSHConn, chan_id: int, data: bytes, state: dict):
    buf = state.setdefault("sftp_buf", bytearray())
    buf += data
    while len(buf) >= 4:
        plen = struct.unpack(">I", buf[:4])[0]
        if len(buf) < 4 + plen:
            break
        pkt = bytes(buf[4:4+plen])
        del buf[:4+plen]
        ptype = pkt[0]
        if ptype == 1:  # SSH_FXP_INIT
            resp = struct.pack(">BI", 2, 3)  # SSH_FXP_VERSION 3
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 11:  # SSH_FXP_OPENDIR
            req_id = struct.unpack(">I", pkt[1:5])[0]
            h = b"dir0"
            state["dir_done"] = False
            resp = struct.pack(">BI", 102, req_id) + ssh_str(h)  # SSH_FXP_HANDLE
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 12:  # SSH_FXP_READDIR
            req_id = struct.unpack(">I", pkt[1:5])[0]
            if not state.get("dir_done"):
                state["dir_done"] = True
                body = struct.pack(">BII", 104, req_id, len(SFTP_FILES))
                for fn, content in SFTP_FILES.items():
                    body += ssh_str(fn.encode()) + ssh_str(f"-rw-r--r-- 1 fides fides {len(content)} {fn}".encode()) + struct.pack(">IQ", 1, len(content))
                resp = body
            else:
                resp = struct.pack(">BII", 101, req_id, 1) + ssh_str(b"EOF") + ssh_str(b"")
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 3:  # SSH_FXP_OPEN
            req_id = struct.unpack(">I", pkt[1:5])[0]
            fname, off = read_str(pkt, 5)
            pflags = struct.unpack(">I", pkt[off:off+4])[0]
            fn = fname.decode(errors="replace").lstrip("/")
            if pflags & 0x02:  # WRITE
                SFTP_FILES[fn] = b""
                state["open_" + fn] = fn
                resp = struct.pack(">BI", 102, req_id) + ssh_str(fn.encode())
            elif fn in SFTP_FILES:
                resp = struct.pack(">BI", 102, req_id) + ssh_str(fn.encode())
            else:
                resp = struct.pack(">BII", 101, req_id, 2) + ssh_str(b"No such file") + ssh_str(b"")
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 5:  # SSH_FXP_READ
            req_id = struct.unpack(">I", pkt[1:5])[0]
            h, off = read_str(pkt, 5)
            offset, rlen = struct.unpack(">QI", pkt[off:off+12])
            fn = h.decode(errors="replace")
            content = SFTP_FILES.get(fn, b"")
            chunk = content[offset:offset+rlen] if offset < len(content) else b""
            if chunk:
                resp = struct.pack(">BI", 103, req_id) + ssh_str(chunk)  # SSH_FXP_DATA
            else:
                resp = struct.pack(">BII", 101, req_id, 1) + ssh_str(b"EOF") + ssh_str(b"")
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 6:  # SSH_FXP_WRITE
            req_id = struct.unpack(">I", pkt[1:5])[0]
            h, off = read_str(pkt, 5)
            offset = struct.unpack(">Q", pkt[off:off+8])[0]
            wdata, _ = read_str(pkt, off+8)
            fn = h.decode(errors="replace")
            cur = bytearray(SFTP_FILES.get(fn, b""))
            if offset + len(wdata) > len(cur):
                cur.extend(b"\x00" * (offset + len(wdata) - len(cur)))
            cur[offset:offset+len(wdata)] = wdata
            SFTP_FILES[fn] = bytes(cur)
            log(conn.name, f"SFTP WRITE {fn} {len(wdata)}B")
            resp = struct.pack(">BII", 101, req_id, 0) + ssh_str(b"OK") + ssh_str(b"")
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))
        elif ptype == 4:  # SSH_FXP_CLOSE
            req_id = struct.unpack(">I", pkt[1:5])[0]
            closed, _ = read_str(pkt, 5)
            kept = SFTP_FILES.get(closed.decode(errors="replace"))
            if kept is not None:
                log(conn.name, f"SFTP CLOSE {closed.decode(errors='replace')}: {len(kept)} bytes"
                                f" sha256={hashlib.sha256(kept).hexdigest()}")
            resp = struct.pack(">BII", 101, req_id, 0) + ssh_str(b"OK") + ssh_str(b"")
            conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(struct.pack(">I", len(resp)) + resp))

def shell_line(user: bytes, line: bytes):
    """What the shell says for a line (bytes); None when the session ends"""
    words = line.decode(errors="replace").split()
    if not words:
        return b""
    if words[0] == "exit":
        return None
    if words[0] == "echo":
        return (" ".join(words[1:]) + "\n").encode()
    if words[0] == "whoami":
        return user + b"\n"
    if words[0] == "uname":
        return b"FidesTestSSH pyserver x86_64\n"
    return f"sh: {words[0]}: not found\n".encode()


def channel_data(conn: SSHConn, chan_id: int, data: bytes):
    """What the shell says, in packets of at most 16000 bytes"""
    at = 0
    while at < len(data):
        conn.send_packet(b"\x5e" + struct.pack(">I", chan_id) + ssh_str(data[at:at + 16000]))
        at += 16000


def serve(sock, n):
    name = f"ssh[{n}]"
    sock.settimeout(60)
    conn = SSHConn(sock, name)
    try:
        # 1. Version exchange
        sock.sendall(SERVER_IDENT + b"\r\n")
        c_ident = b""
        while not c_ident.endswith(b"\n"):
            b = sock.recv(1)
            if not b:
                return
            c_ident += b
        c_ident = c_ident.rstrip(b"\r\n")
        log(name, "client:", c_ident.decode(errors="replace"))

        # 2. KEXINIT
        s_kexinit = make_kexinit()
        conn.send_packet(s_kexinit)
        c_kexinit = conn.recv_packet()
        if c_kexinit[0] != 20:
            raise ValueError("expected KEXINIT")

        # 3. curve25519-sha256
        kex_ecdh = conn.recv_packet()
        if kex_ecdh[0] != 30:
            raise ValueError("expected KEX_ECDH_INIT")
        c_pub_bytes, _ = read_str(kex_ecdh, 1)
        s_priv = x25519.X25519PrivateKey.generate()
        s_pub_bytes = s_priv.public_key().public_bytes_raw()
        shared = s_priv.exchange(x25519.X25519PublicKey.from_public_bytes(c_pub_bytes))
        K_mpint = ssh_mpint(shared)
        hk_blob = host_key_blob()

        # Exchange hash H
        h = hashlib.sha256()
        h.update(ssh_str(c_ident))
        h.update(ssh_str(SERVER_IDENT))
        h.update(ssh_str(c_kexinit))
        h.update(ssh_str(s_kexinit))
        h.update(ssh_str(hk_blob))
        h.update(ssh_str(c_pub_bytes))
        h.update(ssh_str(s_pub_bytes))
        h.update(K_mpint)
        H = h.digest()
        sig_raw = HOST_KEY.sign(H, padding.PKCS1v15(), hashes.SHA256())
        sig_blob = ssh_str(b"rsa-sha2-256") + ssh_str(sig_raw)

        conn.send_packet(b"\x1f" + ssh_str(hk_blob) + ssh_str(s_pub_bytes) + ssh_str(sig_blob))
        conn.send_packet(b"\x15")  # NEWKEYS
        nk = conn.recv_packet()
        if nk[0] != 21:
            raise ValueError("expected NEWKEYS")

        # Derive keys (C->S is 'C', S->C is 'D')
        k_c2s = derive_key(K_mpint, H, b"C", H, 64)
        k_s2c = derive_key(K_mpint, H, b"D", H, 64)
        conn.rx_main, conn.rx_hdr = k_c2s[:32], k_c2s[32:64]
        conn.tx_main, conn.tx_hdr = k_s2c[:32], k_s2c[32:64]
        conn.encrypted = True
        log(name, "encrypted transport up (curve25519-sha256 + chacha20-poly1305)")

        # 4. Service & Auth & Channels
        sftp_mode = False
        sftp_state = {}
        shell_mode = False
        shell_buf = b""
        user = b"nobody"
        peer_chan = 0
        while True:
            pkt = conn.recv_packet()
            mtype = pkt[0]
            if mtype == 5:  # SERVICE_REQUEST
                svc, _ = read_str(pkt, 1)
                log(name, "service:", svc.decode())
                conn.send_packet(b"\x06" + ssh_str(svc))
            elif mtype == 50:  # USERAUTH_REQUEST
                user, off = read_str(pkt, 1)
                svc, off = read_str(pkt, off)
                meth, off = read_str(pkt, off)
                log(name, f"auth user={user.decode()} meth={meth.decode()}")
                conn.send_packet(b"\x34")  # USERAUTH_SUCCESS
            elif mtype == 90:  # CHANNEL_OPEN
                ctype, off = read_str(pkt, 1)
                sender_chan, win, maxp = struct.unpack(">III", pkt[off:off+12])
                peer_chan = sender_chan
                log(name, "channel open:", ctype.decode())
                conn.send_packet(b"\x5b" + struct.pack(">IIII", sender_chan, 0, 1048576, 32768))
            elif mtype == 98:  # CHANNEL_REQUEST
                rc, off = struct.unpack(">I", pkt[1:5])[0], 5
                rtype, off = read_str(pkt, off)
                want_reply = pkt[off]; off += 1
                rt = rtype.decode()
                log(name, "channel req:", rt)
                if want_reply:
                    conn.send_packet(b"\x63" + struct.pack(">I", peer_chan))  # CHANNEL_SUCCESS
                if rt == "pty-req":
                    # A terminal of the size asked for is granted (the modes are not looked at)
                    term, off2 = read_str(pkt, off)
                    cols, rows = struct.unpack(">II", pkt[off2:off2+8])
                    log(name, f"pty-req: {term.decode(errors='replace')} {cols}x{rows}")
                elif rt == "shell":
                    shell_mode = True
                    log(name, "shell opened")
                    conn.send_packet(b"\x5e" + struct.pack(">I", peer_chan) + ssh_str(b"fides-test-sh$ "))
                elif rt == "exec":
                    cmd, _ = read_str(pkt, off)
                    cmd_s = cmd.decode(errors="replace")
                    log(name, "exec:", cmd_s)
                    out = f"fides-ssh-exec-ok: {cmd_s}\n".encode()
                    conn.send_packet(b"\x5e" + struct.pack(">I", peer_chan) + ssh_str(out))
                    conn.send_packet(b"\x60" + struct.pack(">I", peer_chan))  # EOF
                    conn.send_packet(b"\x61" + struct.pack(">I", peer_chan))  # CLOSE
                    break
                elif rt == "subsystem":
                    sub, _ = read_str(pkt, off)
                    if sub == b"sftp":
                        sftp_mode = True
            elif mtype == 94:  # CHANNEL_DATA
                rc = struct.unpack(">I", pkt[1:5])[0]
                cdata, _ = read_str(pkt, 5)
                if sftp_mode:
                    handle_sftp(conn, peer_chan, cdata, sftp_state)
                elif shell_mode:
                    # A terminal: the line is echoed, then what it says
                    shell_buf += cdata
                    while b"\r" in shell_buf or b"\n" in shell_buf:
                        cut = min(i for i in (shell_buf.find(b"\r"), shell_buf.find(b"\n")) if i >= 0)
                        line, shell_buf = shell_buf[:cut], shell_buf[cut + 1:]
                        log(name, "shell:", line.decode(errors="replace"))
                        conn.send_packet(b"\x5e" + struct.pack(">I", peer_chan) + ssh_str(line + b"\n"))
                        said = shell_line(user, line)
                        if said is None:
                            log(name, "shell: exit")
                            conn.send_packet(b"\x62" + struct.pack(">I", peer_chan)
                                             + ssh_str(b"exit-status") + b"\x00" + struct.pack(">I", 0))
                            conn.send_packet(b"\x60" + struct.pack(">I", peer_chan))  # EOF
                            conn.send_packet(b"\x61" + struct.pack(">I", peer_chan))  # CLOSE
                            shell_mode = False
                            break
                        channel_data(conn, peer_chan, said + b"fides-test-sh$ ")
            elif mtype == 97 or mtype == 1:  # CHANNEL_CLOSE or DISCONNECT
                break
    except Exception as e:
        log(name, "ended:", type(e).__name__, e)
    finally:
        try: sock.close()
        except OSError: pass

def main():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", PORT))
    s.listen(8)
    log("sshserver", "listening on", PORT)
    log("sshserver", "known-hosts line:", "10.0.2.2 " + hashlib.sha256(host_key_blob()).hexdigest())
    log("sshserver", "big.bin", len(BIG), "bytes sha256", hashlib.sha256(BIG).hexdigest())
    n = 0
    while True:
        c, addr = s.accept()
        n += 1
        threading.Thread(target=serve, args=(c, n), daemon=True).start()

if __name__ == "__main__":
    main()
