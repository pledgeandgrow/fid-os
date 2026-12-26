#!/bin/sh
# wire-up.sh — the other end of the guest's cable is this Linux (QEMU calls it
# with the name of the interface: `-netdev tap,script=`). The suite's case
# `wire` runs it in a network of its own (scripts/netns.sh).
ip addr add 10.0.2.2/24 dev "$1" &&
ip addr add fe80::2/64 dev "$1" nodad &&
ip link set "$1" up
