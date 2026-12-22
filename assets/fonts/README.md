# The font pages are shown in

`Roboto-Regular.ttf` is the font the browser lays its pages out and draws
them in (`kernel/pagefont.fd`, which reads it as `FONT.TTF` of the volume
the system started from). It goes on every stick `scripts/mkusb.sh` makes,
as `FONT.TTF`. Until December 22, 2026 the file was not in the tree: the
kernel's own font of 8 by 16 pixels was shown, or a font of the machine's
put on the volume by hand.

## What it is

Roboto, Regular, by Google: version 2.137 (2017) as its own tables say,
1,294 glyphs, Latin, Greek and Cyrillic, TrueType outlines. The file is an
unmodified copy of the one installed on the machine it was taken from
(December 22, 2026).

    sha256  9e79eaebefe9cb1188defba9413ad6d383cff1f0b4334f0b878634648fb70322

## License

    Copyright 2011 Google Inc. All Rights Reserved.

Apache License 2.0, as the font's own tables say; the text is beside this
file (`LICENSE-Apache-2.0.txt`). The font is redistributed as it is.

## What the kernel does not do with a font

No kerning, no shaping (Arabic and the Indic scripts come out letter by
letter), no hinting, no bold face of its own, no right-to-left order; no
font of a page's own (web fonts are not loaded). A file of one's own may
take the place of this one on a stick:
`bash scripts/mkusb.sh <file>=FONT.TTF`.
