# assets

What a stick of Fides OS works on its own with, since December 22, 2026.
`scripts/mkusb.sh` puts both on the stick; `install` copies both onto the
disk it makes.

| Folder | On the stick | What it is | License |
|---|---|---|---|
| `roots/ROOTS.PEM` | `ROOTS.PEM` | the root certificates trusted for https: Mozilla's store, 146 of them | MPL 2.0 (the store) |
| `fonts/Roboto-Regular.ttf` | `FONT.TTF` | the font pages are shown in | Apache 2.0 |

Each folder says more in its own `README.md`. Nothing here was downloaded:
both files were already on the machine the first stick with them was built
on (Node's own certificates, the font folder of Windows), and each can be
made again from there (`scripts/mkroots.py` for the certificates).
