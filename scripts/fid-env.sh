# fid-env.sh — what the compiler is told when it builds the kernel, sourced
# by every script that builds kernel/shell.fd (qemu-try.sh, qemu-regress.sh,
# mkusb.sh, qemu-boot-test.sh; the Makefile says the same).
#
# FID_IROPT_OFF=rangeset (December 20, 2026): the compiler of November 30
# (../p-lang/release/fid.exe, commit 187310fe) crashes in its range-set
# analysis on this kernel — "Invalid memory access ... Vec_push <-
# peir_xs_save <- peir_range_scan" — at an address that ends in 89FF8, the
# 70,655th word of a buffer that is no longer its own: a use after free in
# the compiler, which strikes or not by where its heap lies (the same source
# built in another folder crashed; a function of 3 KB taken out cured it).
# With the analysis off the kernel keeps some more bounds checks (about 5 KB
# more code) and nothing of its behaviour changes. Set FID_IROPT_OFF to
# anything (even empty) to build as before; drop this once the compiler is
# rebuilt with the fault cured.
export FID_IROPT_OFF="${FID_IROPT_OFF-rangeset}"
