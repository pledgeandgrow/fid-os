#!/usr/bin/env python3
# pngforms.py — the disk of the case `pictures` (scripts/qemu-regress.sh): PNG
# files of every form the picture reader takes (services/pictures/png.fd),
# written here from the specification (every colour type and bit depth, the
# five filters, one IDAT chunk and many, fixed, dynamic and stored blocks, a
# row wider than the reader's block), one that is no PNG by one byte, a JPEG,
# and the containers of seeds for `fuzzread`. Usage: pngforms.py <image>; on
# the standard output, a line a picture: its path and the SHA-256 of its
# pixels, three bytes each, over black, as `view` prints it.
import hashlib, os, random, struct, sys, zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fat32 import Fat32Volume  # noqa: E402

JPEGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jpeg')

random.seed(5)
def chunk(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
def paeth(a,b,c):
    p=a+b-c; pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
    return a if pa<=pb and pa<=pc else (b if pb<=pc else c)
def make(w,h,ct,bd,level=9,split=0,extra=b'',filt=None,stored=False,strategy=0):
    ch={0:1,2:3,3:1,4:2,6:4}[ct]; bits=ch*bd; bpp=max(1,bits//8); stride=(w*bits+7)//8
    pal=[(random.randrange(256),random.randrange(256),random.randrange(256)) for _ in range(1<<min(bd,8))] if ct==3 else None
    trns=[random.randrange(256) for _ in range(len(pal)//2)] if ct==3 else None
    rows=[];px=bytearray();al=bytearray()
    for y in range(h):
        bitsv=0;n=0;row=bytearray()
        for x in range(w):
            s=[]
            for c in range(ch):
                m=(1<<bd)-1
                v=((x*3+y*5+c*40)*(m if bd<8 else (1<<(bd-8)))//(1 if bd<8 else 1)+random.randrange(3))&m
                s.append(v)
            for v in s:
                bitsv=(bitsv<<bd)|v;n+=bd
                while n>=8: row.append((bitsv>>(n-8))&255);n-=8;bitsv&=(1<<n)-1
            def b8(v): return v>>8 if bd==16 else v*255//((1<<bd)-1)
            if ct==0: r=g=b=b8(s[0]);a=255
            elif ct==2: r,g,b=map(b8,s);a=255
            elif ct==3: r,g,b=pal[s[0]];a=trns[s[0]] if s[0]<len(trns) else 255
            elif ct==4: r=g=b=b8(s[0]);a=b8(s[1])
            else: r,g,b,a=map(b8,s)
            px+=bytes((r*a//255,g*a//255,b*a//255));al.append(a)
        if n: row.append((bitsv<<(8-n))&255)
        rows.append(bytes(row))
    raw=bytearray();prev=bytes(stride)
    for y,row in enumerate(rows):
        f=y%5 if filt is None else filt
        raw.append(f)
        for i in range(stride):
            a=row[i-bpp] if i>=bpp else 0;b=prev[i];c=prev[i-bpp] if i>=bpp else 0
            raw.append((row[i]-(0,a,b,(a+b)//2,paeth(a,b,c))[f])&255)
        prev=row
    z=zlib.compressobj(0 if stored else level,8,15,9,strategy); d=z.compress(bytes(raw))+z.flush()
    out=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,bd,ct,0,0,0))
    if pal: out+=chunk(b'PLTE',b''.join(bytes(p) for p in pal))+chunk(b'tRNS',bytes(trns))
    k=len(d) if not split else split
    for i in range(0,len(d),k): out+=chunk(b'IDAT',d[i:i+k])
    out+=chunk(b'IEND',b'')
    return out, hashlib.sha256(bytes(px)).hexdigest()

def container(files): return b''.join(struct.pack('>I', len(f)) + f for f in files)
def jpeg(name): return open(os.path.join(JPEGS, name + '.jpg'), 'rb').read()


pngs, i = [], 0
for ct, bds in ((0, (1, 2, 4, 8, 16)), (2, (8, 16)), (3, (1, 2, 4, 8)), (4, (8, 16)), (6, (8, 16))):
    for bd in bds:
        pngs.append(make(67, 41, ct, bd, split=(0 if i % 2 else 97), strategy=(4 if i % 3 == 0 else 0)))
        i += 1
pngs.append(make(300, 200, 6, 8, stored=True))
pngs.append(make(70000, 3, 0, 8))
volume = Fat32Volume(131072, sectors_per_cluster=1)
folders = [volume.mkdir(volume.root, 'A'), volume.mkdir(volume.root, 'B')]
for k, (data, digest) in enumerate(pngs):
    volume.add_file(folders[k // 9], 'P%02d.PNG' % k, data)
    print('%s/p%02d.png %s' % ('ab'[k // 9], k, digest))
bad = bytearray(pngs[8][0])
bad[5] ^= 1
volume.add_file(volume.root, 'BAD.PNG', bytes(bad))
volume.add_file(volume.root, 'TINY.JPG', jpeg('tiny'))
volume.add_file(volume.root, 'JPEG.BIN', container([jpeg(n) for n in ('a420', 'a444', 'odd', 'tiny', 'mand', 'cut')]))
volume.add_file(volume.root, 'PNG.BIN', container([pngs[k][0] for k in (0, 5, 6, 8, 10, 12, 13)]))
with open(sys.argv[1], 'wb') as f:
    f.write(volume.finish())
