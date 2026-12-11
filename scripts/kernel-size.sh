#!/bin/bash
# kernel-size.sh <kernel image> — whether the image fits where it is loaded.
#
# The kernel is loaded at LM_KERNEL_LOAD and its image runs up to the
# screen's back buffer, LM_GFX_BACKBUF (kernel/layout.fd). An image that
# reaches the back buffer is copied over the screen's memory at the start,
# and nothing else would say so. Every make of the kernel asks this before it
# goes on, and the loader asks again before it starts the kernel
# (boot/efi/loader.c, with the same two addresses from kernel-map.py).
#
# Prints one line; ends with 1 when the image is too large, with 2 when
# nothing can be said (no image, or the two addresses are not plain numbers
# in kernel/layout.fd).
set -u
cd "$(dirname "$0")/.." || exit 2

image="${1:?usage: kernel-size.sh <kernel image>}"

# The value of a constant of kernel/layout.fd: a plain number, as bash reads one
layout_const() {
  local v
  v=$(grep -m1 -E "^pub const $1:" kernel/layout.fd | sed -E 's/.*= *([^;]*);.*/\1/' | tr -d ' \r')
  if ! [[ "$v" =~ ^(0[xX][0-9A-Fa-f]+|[0-9]+)$ ]]; then
    echo "kernel-size: $1 is not a plain number in kernel/layout.fd (found: '$v')" >&2
    exit 2
  fi
  printf '%d\n' "$(( v ))"
}

load=$(layout_const LM_KERNEL_LOAD)
end=$(layout_const LM_GFX_BACKBUF)
[ -f "$image" ] || { echo "kernel-size: no image at $image" >&2; exit 2; }
size=$(wc -c < "$image" | tr -d ' ')
room=$(( end - load ))

printf 'kernel-size: %s bytes of %s (%d%%, %d bytes free) between %#x and %#x\n' \
  "$size" "$room" $(( size * 100 / room )) $(( room - size )) "$load" "$end"

if [ "$size" -gt "$room" ]; then
  echo "kernel-size: the image is $(( size - room )) bytes larger than its place: it would run into" >&2
  echo "             the screen's back buffer at $(printf '%#x' "$end"). The kernel is not made." >&2
  echo "             Take modules out of kernel/shell.fd, or move the back buffer" >&2
  echo "             (LM_GFX_BACKBUF in kernel/layout.fd) higher after looking at what is there." >&2
  exit 1
fi
