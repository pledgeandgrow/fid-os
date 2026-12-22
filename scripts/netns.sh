#!/bin/sh
# netns.sh — run a command in a network of its own (Linux, or WSL).
#
# The servers of the network cases (scripts/netlab.sh) listen on fixed ports.
# Two runs of the suite at the same time shared them: one run's guest asked
# the other's servers, and lost them when that run ended. Here the command
# has a loopback of its own, and the machine's address on an interface that
# leads nowhere: nothing outside is reached, and no port is shared.
#
# Usage: sh scripts/netns.sh COMMAND [ARGUMENT...]
# (scripts/qemu-try.sh does it for the network cases with PRIVNET=1; the cases
# that ask a name or time server outside, rtl8139 and brpriv, stay out of it)
ip=$(hostname -I 2>/dev/null | cut -d' ' -f1)
exec unshare -rn sh -c '
  ip link set lo up || exit 1
  if [ -n "$1" ]; then
    ip link add d0 type dummy && ip addr add "$1/24" dev d0 && ip link set d0 up || exit 1
  fi
  shift
  exec "$@"' sh "$ip" "$@"
