#!/bin/bash
# boot-check.sh — boot the kernels already in build/ and check what they
# print on COM1, without rebuilding. The checks are scripts/qemu-boot-test.sh's
# (BUILD=0); build first with `make` or `make boot-test`.
#
# Usage:
#   bash scripts/boot-check.sh                    # minimal + shell
#   bash scripts/boot-check.sh shell-input        # also type at the shell
#   wsl -d <distro> bash scripts/boot-check.sh    # from Windows, QEMU in WSL
# Environment: QEMU, WSL_DISTRO, TIMEOUT, LOAD (see qemu-boot-test.sh)
BUILD=0 exec bash "$(dirname "$0")/qemu-boot-test.sh" "$@"
