# Fides OS — Reproducible builds

> State on December 7, 2026. Shown on one machine only (the sums of two
> builds of one tree are the same); never yet compared between two machines.

A reproducible build is one where the same sources, built again, give the
same bytes. It lets anyone answer the question a release must survive: *is
the image you published really what the source in the repository builds
to?* Until December 7, 2026, nothing here could answer it: the boot loader
carried the time of day it was linked, and nothing compared two builds.

## How it is shown

```sh
scripts/repro-build.sh                 # HEAD, built twice and compared
scripts/repro-build.sh v1.0            # any revision
scripts/repro-build.sh WORKTREE        # the tree as it is, before a commit
EFISIGN="<key> <cert>" scripts/repro-build.sh v1.0    # the signed stick
```

The script copies the revision twice, exactly as the repository keeps it
(`git archive`, no conversion of line ends), into two directories of a
temporary place, and builds each copy on its own with `scripts/mkusb.sh`:
the kernel (`fid`), the boot loader (gcc), and the stick image. It then
prints the SHA-256 of the three files from each build and says whether they
are the same. Nothing built before is reused, and nothing in the working
tree that is not committed can enter.

`WORKTREE` builds the files of the working tree as they are on the disk, to
see that a tree is the same twice before it is committed. Only a revision
can be compared with another machine (see "Line ends" below).

## What was shown on December 7, 2026

With `fid 0.8.8-unstable` (its build line: `exe:82914297a3c37a29, commit
187310fe+changes, built 2026-11-30T19:30:56Z`), MinGW-w64 gcc 15.2.0 and
Python 3.14.0:

| What | Bytes | SHA-256 |
|---|---|---|
| `9c72872` (the last commit), `kernel.bin` | 4783680 | `a99500034b5327a9b3446302fff26ee79f6320cba6a4aa81bfdd38e5aaac1b0c` |
| `9c72872`, `BOOTX64.EFI` | 10240 | `5c9509b62494cdac50223d289c4735963db51d2173a53202d969134888bbba32` |
| `9c72872`, the stick image | 68157440 | `1c641c99789b88ef1b845ad3db034110199b02db149fe1f0b2d7311864529354` |
| the working tree of that evening (not committed), `kernel.bin` | 5849984 | `6eb2d1fef9783d78636c48b123a717d1c654e1580abcf66a36a3dd3540ada58e` |
| the same tree, `BOOTX64.EFI` | 39424 | `188a275eb0e7c08014e9cf9f87a3f3b73fd5defe3f5cd54c794d748798e9a698` |
| the same tree, the stick image | 68157440 | `a5fa88e4c97432ff5f49a507b26bf8113ec2eab6fa3253a419106570b849f973` |
| the same tree, a stick signed with a test key | 68157440 | `5514a63252fc6b3d1408d41bbad6de7a6632b2455592ef87d3402fcd003fb44b` |

Each was the same in both builds. The kernel was also built three times by
hand, once from a copy in another directory: the same sum each time.

## Why it comes out the same

- **The kernel**: `fid` puts no time, path or counter into the image.
- **The boot loader**: the linker used to write the time of day into the
  image's header, so two builds seconds apart differed in seven bytes.
  `scripts/build-efi.sh` links with `--no-insert-timestamp` since December
  7: the header's time is zero and the image depends on nothing else.
- **The stick**: `scripts/mkusb.py` and `scripts/fat32.py` write fixed
  stamps (January 1, 2026), a fixed label, and nothing taken from the clock.
- **A signed stick**: `scripts/sign-efi.py` takes the time in the platform
  key from `SOURCE_DATE_EPOCH` (the script sets it to the revision's commit
  time unless it is set), and its signature (RSA PKCS #1 v1.5 with
  SHA-256) has no random part.

## Line ends

The kernel's bytes depend on whether its sources have CRLF or LF at the end
of their lines: the same sources with every line ending changed gave
5849920 bytes where the tree as it was gave 5849984. So the thing to make
the same is what the repository *keeps*, not what a working copy happens to
hold. A working copy on Windows with `core.autocrlf=true` holds other line
ends than a commit in some files. Build a release with the script, from the
revision, and never compare a working copy's build with another machine's.

## What it does not show

- **That another machine gives the same bytes.** That needs the same build
  of the compiler and the same gcc, and is shown only by running the script
  there and comparing the sums. It has not been done.
- **That the compiler is built the same way.** Its build line says
  `187310fe+changes`: the `fid` that builds the kernel was itself built
  from a tree with changes that are not committed, so nobody can rebuild
  that exact compiler from a revision. For a release, the compiler is one
  more binary whose sum must be published: the `fid.exe` used here is
  18513920 bytes, SHA-256
  `9917d4809fa6906c591f15932fab7ded3b540cd390ec6757974883a1e24c5100`.
- **That a sum can be trusted.** The script prints sums; they are worth
  what the channel that publishes them is worth. A release should sign its
  list of sums with a key that is known separately (not yet done).
- **That the sources are what was reviewed.** A reproducible build ties an
  image to a revision; whether that revision is what it says is a question
  for the repository and its history.

## For a release

1. Tag the revision.
2. `scripts/release.sh <tag>` builds the revision twice on this machine,
   compares the two builds, and, when they are the same, gathers into
   `build/release/<tag>/` the kernel, the loader, `ENROLL.EFI`, the stick
   image, `SHA256SUMS` and `RELEASE.txt` (what was built, from what, with
   which compiler and its digest, and what is not shown). With
   `EFISIGN="<key> <cert>"` the stick is signed and the certificate goes
   along; the key never does. Run on December 18, 2026 on `58c2bb5`: the two
   builds the same, an unsigned stick.
3. Run `scripts/repro-build.sh <tag>` on a second machine with the same
   `fid.exe` and gcc; its sums must agree with `SHA256SUMS`. Not done yet:
   no second machine has built any revision.
4. Write into `RELEASE.txt` the result of the two whole runs of the
   regression on that source (the line is there, empty).
5. Publish the sums, the compiler's build line and digest, and the gcc
   version, in a list that is itself signed (not yet done).
6. Anyone can then rebuild from the tag and compare.

## A switch of the compiler for the kernel (December 20, 2026)

The kernel is built with `FID_IROPT_OFF=rangeset` (`scripts/fid-env.sh`,
which the build scripts source; the Makefile says the same). The compiler of
November 30 (`release/fid.exe`, commit `187310fe`) crashes in its range-set
analysis on this kernel (`Invalid memory access` in `Vec_push`, called by
`peir_xs_save`, at an address that always ends in `89FF8`), or not,
depending on where its heap lies: the same source crashed in one folder and
built in another. With the analysis off the kernel has some more bounds
checks (8,625,664 bytes against 8,620,608) and behaves the same. The
switch belongs to the build line, so a reproduced build must set it too;
drop it once the compiler is rebuilt with the fault cured.

