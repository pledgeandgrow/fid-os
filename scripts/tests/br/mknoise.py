#!/usr/bin/env python3
"""mknoise.py <out.jpg> -- a photograph-like test image, made here (no file is
downloaded): grey noise of 1400 by 1050 pixels out of a fixed seed, so that the
file is the same every time on one version of Pillow. About 1.2 MB as a JPEG:
more than the least room the browser has for a picture being fetched (1 MB on
a machine with little memory), which is what scripts/tests/brsrv.py's /x/imgN
is for.

  python3 -I mknoise.py scripts/tests/br/pages/photo-noise.jpg   (Pillow needed)
"""
import random
import sys

from PIL import Image

W, H = 1400, 1050


def main():
    out = sys.argv[1]
    img = Image.frombytes('L', (W, H), random.Random(20261216).randbytes(W * H))
    img.save(out, 'JPEG', quality=88)
    print(out, W, 'x', H)


if __name__ == '__main__':
    main()
