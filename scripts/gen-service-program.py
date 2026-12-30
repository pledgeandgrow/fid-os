# gen-service-program.py — the programs of Fid in ring 3 that are in the
# kernel's own image: built (scripts/mkfidprog.py) and written as Fid source
# files, six bits a letter (kernel/vm.fd, vm_unpack, reads them).
#
#   python scripts/gen-service-program.py [name]    builds them, or the one named
#                                                   (pictures, secure, answers,
#                                                   pages, packets), and writes
#                                                   kernel/<name>_program.fd
#   python scripts/gen-service-program.py --check   whether those files are of the
#                                                   sources as they are (each says the
#                                                   sum of them): every kernel build
#                                                   asks it, and needs nothing else
#
# The compiler is FID, or ../p-lang/release/fid.exe.
import hashlib, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PIECE = 4096        # bytes of a program in a literal: a page of it
os.environ.setdefault('FID_IROPT_OFF', 'rangeset')    # as scripts/fid-env.sh, which says why
SVC = ['engine/fides/os_svc.fd', 'engine/fides/svc.fd']


def of(folder, names):
    return ['%s/%s.fd' % (folder, n) for n in names.split()]


# name: what it is, who starts it, its main, its other modules
PROGRAMS = {
    'pictures': ('the picture reader (services/pictures/)',
                 'keeps it in pages and starts it for a picture (kernel/pictures.fd).',
                 'services/pictures/main.fd',
                 of('services/pictures', 'room jpeg png') + SVC),
    # (Its arithmetic, its ciphers and its reading of one certificate are the
    # kernel's own files, built a second time for ring 3)
    'secure': ('a secure connection (services/secure/)',
               'keeps it in pages and starts it for each (kernel/tlsclient.fd).',
               'services/secure/main.fd',
               of('services/secure', 'layout gate console tcpstream vm fs rng timesync ecdsa tlsvec chain tlsproto region')
               + of('kernel', 'crypt sha384 aesgcm bignum rsa curve x509')
               + ['services/pictures/room.fd'] + SVC),
    'answers': ('the answer of a web server (services/answers/)',
                'keeps it in pages and starts it for each (kernel/answers.fd).',
                'services/answers/main.fd',
                of('services/answers', 'body head') + ['services/secure/gate.fd', 'services/pictures/room.fd'] + SVC),
    # (The reading of a font is the kernel's own file, as in 'secure')
    'pages': ('the program that reads pages (services/pages/)',
              'keeps it in pages and starts it for each (kernel/pages.fd).',
              'services/pages/main.fd',
              of('services/pages', 'vm bigstack pagefont rng ask webdoc js')
              + ['kernel/truetype.fd', 'services/secure/gate.fd', 'services/pictures/room.fd'] + SVC),
    'packets': ('the packets of the network (services/packets/)',
                'calls it for each (kernel/packets.fd, kernel/cell.fd).',
                'services/packets/main.fd', of('services/packets', 'room ether conns six parts crash')),
    # Moved out of ring 0 (Batch 8): hostile-input readers, each a program in
    # ring 3, started for its input and ended after it.
    'websocket': ('WebSocket framing (services/websocket/)',
                  'keeps it in pages and starts it for a connection (kernel/websocket.fd).',
                  'services/websocket/main.fd',
                  of('services/websocket', '') + SVC),
    'wireguard': ('WireGuard datagrams (services/wireguard/)',
                  'keeps it in pages and starts it for a datagram (kernel/wireguard.fd).',
                  'services/wireguard/main.fd',
                  of('services/wireguard', '') + SVC),
    'wifi': ('Wi-Fi frames (services/wifi/)',
             'keeps it in pages and starts it for a frame (kernel/wifi.fd).',
             'services/wifi/main.fd',
             of('services/wifi', '') + SVC),
    'wpa': ('WPA frames (services/wpa/)',
            'keeps it in pages and starts it for a frame (kernel/wpa.fd).',
            'services/wpa/main.fd',
            of('services/wpa', '') + SVC),
    'zip': ('ZIP archives (services/zip/)',
            'keeps it in pages and starts it for an archive (kernel/zip.fd).',
            'services/zip/main.fd',
            of('services/zip', '') + SVC),
    'mp3': ('MP3 audio frames (services/mp3/)',
            'keeps it in pages and starts it for a file (kernel/mp3.fd).',
            'services/mp3/main.fd',
            of('services/mp3', '') + SVC),
    'wav': ('WAV audio (services/wav/)',
            'keeps it in pages and starts it for a file (kernel/wav.fd).',
            'services/wav/main.fd',
            of('services/wav', '') + SVC),
    'ssh': ('SSH lines (services/ssh/)',
            'keeps it in pages and starts it for a connection (kernel/ssh2.fd).',
            'services/ssh/main.fd',
            of('services/ssh', '') + SVC),
    'mail': ('mail lines (services/mail/)',
             'keeps it in pages and starts it for a connection (kernel/mailclient.fd/kernel/smtp.fd).',
             'services/mail/main.fd',
             of('services/mail', '') + SVC),
    'chat': ('chat lines (services/chat/)',
             'keeps it in pages and starts it for a connection (kernel/matrixclient.fd).',
             'services/chat/main.fd',
             of('services/chat', '') + SVC),
    'torrent': ('BitTorrent messages (services/torrent/)',
                'keeps it in pages and starts it for a connection (kernel/torrent.fd).',
                'services/torrent/main.fd',
                of('services/torrent', '') + SVC),
    'jq': ('JSON values (services/jq/)',
           'keeps it in pages and starts it for a document (kernel/jq.fd/kernel/jsonval.fd).',
           'services/jq/main.fd',
           of('services/jq', '') + SVC),
    'rss': ('feed documents (services/rss/)',
            'keeps it in pages and starts it for a feed (kernel/netapps.fd).',
            'services/rss/main.fd',
            of('services/rss', '') + SVC),
    'avi': ('AVI video chunks (services/avi/)',
            'keeps it in pages and starts it for a file (kernel/mediaplay.fd).',
            'services/avi/main.fd',
            of('services/avi', '') + SVC),
}
# A program that is called, not started, runs at a place of its own (kernel/cell.fd: CELL_AT)
RUN_AT = {'packets': '0x7E0010000000'}


def sources_sum(name):
    _, _, main_fd, others = PROGRAMS[name]
    h = hashlib.sha256()
    for p in [main_fd] + others + ['scripts/mkfidprog.py']:
        with open(os.path.join(ROOT, p), 'rb') as f:
            h.update(f.read().replace(b'\r\n', b'\n'))
    return '// sources: ' + h.hexdigest()


def check():
    bad = 0
    for name in PROGRAMS:
        out = 'kernel/%s_program.fd' % name
        try:
            with open(os.path.join(ROOT, out), encoding='utf-8') as f:
                said = [ln.strip() for ln in f if ln.startswith('// sources: ')]
        except OSError:
            said = []
        if said != [sources_sum(name)]:
            print('%s is not of the sources as they are: run python scripts/gen-service-program.py' % out)
            bad = 1
        else:
            print('%s is of its sources' % out)
    return bad


def letters(data):
    """Six bits a letter, the first the highest: '0' and those after it, 'p' for the backslash"""
    data += bytes(-len(data) % 3)
    out = []
    for i in range(0, len(data), 3):
        v = data[i] << 16 | data[i + 1] << 8 | data[i + 2]
        out += [(v >> 18) & 63, (v >> 12) & 63, (v >> 6) & 63, v & 63]
    return ''.join('p' if s == 44 else chr(48 + s) for s in out)


def build(name):
    what, who, main_fd, others = PROGRAMS[name]
    out = 'kernel/%s_program.fd' % name
    big = name.upper()
    work = os.path.join(ROOT, 'build', 'services')
    os.makedirs(work, exist_ok=True)
    elf = os.path.join(work, big + '.ELF')
    want = sources_sum(name)
    cmd = [sys.executable, '-B', os.path.join(HERE, 'mkfidprog.py'), 'build', elf, '--heap', '4096',
           '--main', os.path.join(ROOT, main_fd)]
    if name in RUN_AT:
        cmd += ['--at', RUN_AT[name]]
    for p in others:
        cmd += ['--with', os.path.join(ROOT, p)]
    if subprocess.run(cmd).returncode != 0:
        return 1
    with open(elf, 'rb') as f:
        data = f.read()
    pieces = [data[i:i + PIECE] for i in range(0, len(data), PIECE)]
    w = []
    w.append('// %s — %s, as bytes.' % (out, what))
    w.append('//')
    w.append('// Generated by scripts/gen-service-program.py: do not edit here. An ELF program')
    w.append('// of Fid for ring 3, a page of it in each literal, six bits a letter:')
    w.append('// vm_unpack in kernel/vm.fd makes bytes of them. The kernel')
    w.append('// ' + who)
    w.append(want)
    w.append('')
    w.append('module %s_program;' % name)
    w.append('')
    w.append('pub const %s_BYTES: i64 = %d;' % (big, len(data)))
    w.append('')
    for i, p in enumerate(pieces):
        w.append('const %s_%d: str = "%s";' % (big, i, letters(p)))
    w.append('')
    w.append('// The letters of page `n` of it')
    w.append('pub fn %s_page(n: i64) -> i64 {' % name)
    for i in range(len(pieces)):
        w.append('    if n == %d { return %s_%d as i64; }' % (i, big, i))
    w.append('    return 0;')
    w.append('}')
    with open(os.path.join(ROOT, out), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(w) + '\n')
    print('%s: %d bytes in %d pages' % (out, len(data), len(pieces)))
    return 0


def main():
    args = sys.argv[1:]
    if args == ['--check']:
        return check()
    if len(args) > 1 or (args and args[0] not in PROGRAMS):
        print('gen-service-program.py [--check | %s]' % ' | '.join(PROGRAMS))
        return 2
    for name in args or PROGRAMS:
        if build(name) != 0:
            return 1
    return 0


sys.exit(main())
