# Makefile — Fides OS kernel build with incremental caching
#
# Build pipeline:
#   .fd source → kernel.bin (fid emit --boot: a Multiboot 1 + 2 kernel, the
#   compiler's boot code switches to long mode) → patched ISO
#   QEMU boots kernel.bin directly: `make run-kernel`, `make boot-test`
#
# Caching strategy (like Rust's incremental compilation):
#   - Base ISO is built once with grub-mkrescue and cached as fides-os-base.iso
#   - Kernel is only recompiled if any .fd source file changed
#   - On each rebuild, the kernel is patched into the cached base ISO
#   - Full ISO rebuild only needed when GRUB config changes or kernel grows
#
# Requirements:
#   - Fides compiler: fid (../p-lang/release/fid, or FID=<path>)
#   - Node.js (for ISO patching only — no gcc/ld needed)
#   - qemu-system-x86_64 (for testing; on Windows it can live in WSL)
#   - grub-mkrescue + xorriso (only for `base-iso` and `iso` targets)
#
# Usage:
#   make            # build kernel + patch into cached ISO (fast, default)
#   make patch      # same as above, explicit
#   make base-iso   # build base ISO with grub-mkrescue (run once first time)
#   make iso        # full rebuild with grub-mkrescue (slow, no caching)
#   make run        # build + run in QEMU (from the ISO)
#   make run-kernel # build + run in QEMU with -kernel (no GRUB, no ISO)
#   make boot-test  # build minimal + shell, boot each, check COM1 output
#   make minimal    # build minimal kernel (serial output only)
#   make check      # type-check every .fd file that is not in the kernel build
#   make check-caps # check the compiler for the hardware capabilities the
#                   # kernel's `use` lines declare (compiler-patch/README.md)
#   make clean      # remove kernel + patched ISO (keeps base ISO cache)
#   make distclean  # remove everything including base ISO cache

# ─── Tools ────────────────────────────────────────────────────────────────
# The self-hosted compiler (fid). The kernel goes at 16 MB: the kernel's
# own tables live below 0x900000 (kernel/layout.fd is the memory map).
FID   ?= $(shell for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do if [ -x "$$f" ]; then echo "$$f"; exit; fi; done; command -v fid)
FIDES  = $(FID)
# What the compiler is told for the kernel: scripts/fid-env.sh says why
# (the range-set analysis off, until the compiler of November 30 is rebuilt)
FID_IROPT_OFF ?= rangeset
export FID_IROPT_OFF
LOAD  ?= 0x1000000
QEMU      = qemu-system-x86_64
GRUB_MKRESCUE = grub-mkrescue
NODE      = node
SCRIPTS   = scripts
# Python, for the scripts of the build (on a Windows host the Store's python3
# is a stub that only opens the shop: `python` is the one that was installed)
UNAME_S := $(shell uname -s)
PYTHON  ?= $(if $(findstring MINGW,$(UNAME_S))$(findstring MSYS,$(UNAME_S))$(findstring CYGWIN,$(UNAME_S)),python,python3)

# ─── Paths ────────────────────────────────────────────────────────────────
# (No inline comments after a value: the spaces before `#` stay in it.)
KERNEL_DIR   = kernel
BUILD_DIR    = build
# the tracked iso/ directory holds only the grub.cfg template
ISO_DIR      = iso

KERNEL       = $(BUILD_DIR)/kernel.bin
MINIMAL      = $(BUILD_DIR)/minimal.bin
BASE_ISO     = $(BUILD_DIR)/fides-os-base.iso
ISO          = $(BUILD_DIR)/fides-os.iso
# staged ISO tree (under the git-ignored build/)
ISO_TREE     = $(BUILD_DIR)/iso
GRUB_CFG     = $(ISO_DIR)/boot/grub/grub.cfg

# ─── Source dependencies (all .fd files) ──────────────────────────────────
# Any .fd file change triggers a kernel recompile — like Rust tracking deps
KERNEL_SRCS = $(wildcard $(KERNEL_DIR)/*.fd)

# ─── QEMU flags ───────────────────────────────────────────────────────────
QEMU_FLAGS = -cdrom $(ISO) -m 256 -serial stdio -no-reboot

.PHONY: all patch base-iso iso run run-kernel boot-test minimal check check-caps clean distclean

all: patch

# ─── Fast build: compile + patch into cached base ISO ─────────────────────
# This is the default. Only recompiles if .fd files changed.
# Requires a base ISO — run `make base-iso` first if missing.

patch: $(ISO)

$(ISO): $(BASE_ISO) $(KERNEL)
	@echo "[patch] Patching kernel into base ISO..."
	@$(NODE) $(SCRIPTS)/swap-kernel.js $(BASE_ISO) $(KERNEL) $(ISO) || \
		(echo "[patch] Kernel too large for base ISO. Run: make base-iso" && exit 1)
	@echo "[patch] ISO ready: $(ISO) ($$(wc -c < $(ISO)) bytes)"

# ─── Compile kernel (only if .fd sources changed) ────────────────────────

# GRUB's multiboot2 and QEMU's -kernel load it as it is (its Multiboot
# headers give the load address)
$(KERNEL): $(KERNEL_SRCS) $(SCRIPTS)/physmem-grants.txt | $(BUILD_DIR)
	@# The hole only shrinks: no module gains the memory grant (scripts/physmem-grants.txt)
	@$(PYTHON) $(SCRIPTS)/capability-audit.py --check || { echo "[build] stopped: a module holds the memory grant that the kept list does not name, or a name in it is to be struck"; exit 1; }
	@$(PYTHON) $(SCRIPTS)/gen-service-program.py --check || { echo "[build] stopped: a program in the kernel is not of its sources"; exit 1; }
	@echo "[build] Compiling kernel (fid emit --boot)..."
	@$(FIDES) emit $(KERNEL_DIR)/shell.fd --boot --load $(LOAD) -o $(KERNEL)
	@# The image fits where it goes: between its load address and the screen's back buffer
	@bash $(SCRIPTS)/kernel-size.sh $(KERNEL)
	@echo "[build] Kernel: $(KERNEL) ($$(wc -c < $(KERNEL)) bytes)"

# ─── Base ISO: built once with grub-mkrescue, then cached ─────────────────
# Only needs grub-mkrescue. Uses the current kernel so the ISO is large
# enough. Rebuild when: first time, GRUB config changes, or kernel outgrows
# the ISO.
#
# The ISO tree is staged in build/iso from the kernel and the tracked
# grub.cfg; the tracked iso/ directory is never written to.

$(ISO_TREE)/boot/kernel.bin: $(KERNEL) $(GRUB_CFG)
	@rm -rf $(ISO_TREE)
	@mkdir -p $(ISO_TREE)/boot/grub
	@cp $(GRUB_CFG) $(ISO_TREE)/boot/grub/grub.cfg
	@cp $(KERNEL) $(ISO_TREE)/boot/kernel.bin

$(BASE_ISO): $(ISO_TREE)/boot/kernel.bin
	@echo "[base-iso] Building base ISO with grub-mkrescue..."
	$(GRUB_MKRESCUE) -o $(BASE_ISO) $(ISO_TREE) 2>/dev/null || \
		(echo "[base-iso] grub-mkrescue failed. Install grub-common + xorriso." && exit 1)
	@echo "[base-iso] Base ISO cached: $(BASE_ISO) ($$(wc -c < $(BASE_ISO)) bytes)"
	@echo "[base-iso] Future builds will patch into this — run: make"

base-iso: $(BASE_ISO)

# ─── Full ISO rebuild (grub-mkrescue, no caching) ─────────────────────────
# Use when GRUB config changes or base ISO is stale.

iso: $(ISO_TREE)/boot/kernel.bin
	@echo "[iso] Full rebuild with grub-mkrescue..."
	$(GRUB_MKRESCUE) -o $(ISO) $(ISO_TREE) 2>/dev/null || \
		(echo "[iso] grub-mkrescue failed. Install grub-common + xorriso." && exit 1)
	@echo "[iso] ISO: $(ISO) ($$(wc -c < $(ISO)) bytes)"

# ─── Run in QEMU ───────────────────────────────────────────────────────────

run: patch
	@echo "[qemu] Launching Fides OS..."
	$(QEMU) $(QEMU_FLAGS)

run-kernel: $(KERNEL)
	$(QEMU) -kernel $(KERNEL) -m 256 -serial stdio -no-reboot

# Build both kernels, boot each, and check that COM1 ends with the shell
# prompt (minimal: its hello line). `bash scripts/qemu-boot-test.sh
# shell-input` also types at the shell.
boot-test:
	FID=$(FIDES) LOAD=$(LOAD) bash $(SCRIPTS)/qemu-boot-test.sh

# ─── Minimal kernel (serial output only) ──────────────────────────────────

$(MINIMAL): $(KERNEL_DIR)/minimal.fd | $(BUILD_DIR)
	@echo "[build] Compiling minimal kernel..."
	@$(FIDES) emit $(KERNEL_DIR)/minimal.fd --boot --load $(LOAD) -o $(MINIMAL)
	@echo "[build] Minimal kernel: $(MINIMAL) ($$(wc -c < $(MINIMAL)) bytes)"

minimal: $(MINIMAL)

# ─── Type-check the sources outside the kernel build (extras/) ───────────
# They import kernel modules by name, and the compiler looks for a module
# next to the file that imports it, so they are checked from a staging
# directory that also holds the kernel's sources.

EXTRA_SRCS = $(wildcard extras/*.fd)
CHECK_DIR  = $(BUILD_DIR)/check
check:
	@rm -rf $(CHECK_DIR)
	@mkdir -p $(CHECK_DIR)
	@cp $(KERNEL_DIR)/*.fd $(EXTRA_SRCS) $(CHECK_DIR)/
	@for f in $(notdir $(EXTRA_SRCS)); do \
		$(FIDES) check "$(CHECK_DIR)/$$f" > /dev/null || { echo "[check] FAIL extras/$$f"; exit 1; }; \
	done
	@echo "[check] $(words $(EXTRA_SRCS)) files in extras/ type-check against the kernel"

# ─── The compiler's hardware capabilities (compiler-patch/) ──────────────
# Fails with a compiler that lacks the patch: the five programs that must
# be refused all compile.

check-caps:
	@bash compiler-patch/tests/run.sh $(FIDES)

# ─── Build directory ───────────────────────────────────────────────────────

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

# ─── Clean (keep base ISO cache for fast rebuilds) ────────────────────────

clean:
	@rm -f $(KERNEL) $(MINIMAL) $(ISO)
	@rm -rf $(ISO_TREE) $(CHECK_DIR)
	@echo "[clean] Build artifacts removed (base ISO cache kept)"

# ─── Distclean (remove everything including cache) ────────────────────────

distclean:
	@rm -rf $(BUILD_DIR)
	@echo "[distclean] All build artifacts removed (including base ISO cache)"
