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
#   - qemu-system-x86_64 (for testing)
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
#   make clean      # remove kernel + patched ISO (keeps base ISO cache)
#   make distclean  # remove everything including base ISO cache

# ─── Tools ────────────────────────────────────────────────────────────────
# The self-hosted compiler (fid). The kernel goes at 16 MB: the kernel's
# own tables use 0x150000-0x36FFFF and 0x810000-0x8FFFFF.
FID   ?= $(shell for f in ../p-lang/release/fid ../p-lang/release/fid.exe; do if [ -x "$$f" ]; then echo "$$f"; exit; fi; done; command -v fid)
FIDES  = $(FID)
LOAD  ?= 0x1000000
QEMU      = qemu-system-x86_64
GRUB_MKRESCUE = grub-mkrescue
NODE      = node
SCRIPTS   = scripts

# ─── Paths ────────────────────────────────────────────────────────────────
KERNEL_DIR   = kernel
BUILD_DIR    = build
ISO_DIR      = iso

KERNEL       = $(BUILD_DIR)/kernel.bin
MINIMAL      = $(BUILD_DIR)/minimal.bin
BASE_ISO     = $(BUILD_DIR)/fides-os-base.iso
ISO          = $(BUILD_DIR)/fides-os.iso

# ─── Source dependencies (all .fd files) ──────────────────────────────────
# Any .fd file change triggers a kernel recompile — like Rust tracking deps
KERNEL_SRCS = $(wildcard $(KERNEL_DIR)/*.fd)

# ─── QEMU flags ───────────────────────────────────────────────────────────
QEMU_FLAGS = -cdrom $(ISO) -m 256 -serial stdio -no-reboot

.PHONY: all patch base-iso iso run run-kernel boot-test minimal clean distclean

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
# headers give the load address): no ELF wrapping (scripts/make-elf.js is
# no longer needed)
$(KERNEL): $(KERNEL_SRCS) | $(BUILD_DIR)
	@echo "[build] Compiling kernel (fid emit --boot)..."
	@$(FIDES) emit $(KERNEL_DIR)/shell.fd --boot --load $(LOAD) -o $(KERNEL)
	@echo "[build] Kernel: $(KERNEL) ($$(wc -c < $(KERNEL)) bytes)"

# ─── Base ISO: built once with grub-mkrescue, then cached ─────────────────
# Only needs grub-mkrescue. Uses current kernel so ISO is large enough.
# Rebuild when: first time, GRUB config changes, or kernel outgrows ISO.

# Order-only prereq: kernel must EXIST to build base ISO, but kernel
# changes do NOT trigger a base ISO rebuild (that's the caching).
$(BASE_ISO): | $(KERNEL) $(BUILD_DIR)
	@echo "[base-iso] Building base ISO with grub-mkrescue..."
	@rm -rf $(ISO_DIR)
	@mkdir -p $(ISO_DIR)/boot/grub
	@echo 'set timeout=0' > $(ISO_DIR)/boot/grub/grub.cfg
	@echo 'set default=0' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo 'menuentry "Fides OS" {' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '    multiboot2 /boot/kernel.bin' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '    boot' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '}' >> $(ISO_DIR)/boot/grub/grub.cfg
	@cp $(KERNEL) $(ISO_DIR)/boot/kernel.bin
	$(GRUB_MKRESCUE) -o $(BASE_ISO) $(ISO_DIR) 2>/dev/null || \
		(echo "[base-iso] grub-mkrescue failed. Install grub-common + xorriso." && exit 1)
	@echo "[base-iso] Base ISO cached: $(BASE_ISO) ($$(wc -c < $(BASE_ISO)) bytes)"
	@echo "[base-iso] Future builds will patch into this — run: make"

base-iso: $(BASE_ISO)

# ─── Full ISO rebuild (grub-mkrescue, no caching) ─────────────────────────
# Use when GRUB config changes or base ISO is stale.

iso: $(KERNEL) | $(BUILD_DIR)
	@echo "[iso] Full ISO rebuild with grub-mkrescue..."
	@rm -rf $(ISO_DIR)
	@mkdir -p $(ISO_DIR)/boot/grub
	@echo 'set timeout=0' > $(ISO_DIR)/boot/grub/grub.cfg
	@echo 'set default=0' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo 'menuentry "Fides OS" {' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '    multiboot2 /boot/kernel.bin' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '    boot' >> $(ISO_DIR)/boot/grub/grub.cfg
	@echo '}' >> $(ISO_DIR)/boot/grub/grub.cfg
	@cp $(KERNEL) $(ISO_DIR)/boot/kernel.bin
	$(GRUB_MKRESCUE) -o $(ISO) $(ISO_DIR) 2>/dev/null || \
		(echo "[iso] grub-mkrescue failed. Install grub-common + xorriso." && exit 1)
	@echo "[iso] ISO: $(ISO) ($$(wc -c < $(ISO)) bytes)"

# ─── Run in QEMU ───────────────────────────────────────────────────────────

run: patch
	@echo "[qemu] Launching Fides OS..."
	$(QEMU) $(QEMU_FLAGS)

run-kernel: $(KERNEL)
	$(QEMU) -kernel $(KERNEL) -m 256 -serial stdio -no-reboot

boot-test:
	FID=$(FIDES) LOAD=$(LOAD) bash $(SCRIPTS)/qemu-boot-test.sh

# ─── Minimal kernel (serial output only) ──────────────────────────────────

$(MINIMAL): $(KERNEL_DIR)/minimal.fd | $(BUILD_DIR)
	@echo "[build] Compiling minimal kernel..."
	@$(FIDES) emit $(KERNEL_DIR)/minimal.fd --boot --load $(LOAD) -o $(MINIMAL)
	@echo "[build] Minimal kernel: $(MINIMAL) ($$(wc -c < $(MINIMAL)) bytes)"

minimal: $(MINIMAL)

# ─── Build directory ───────────────────────────────────────────────────────

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

# ─── Clean (keep base ISO cache for fast rebuilds) ───────────────────────

clean:
	@rm -f $(KERNEL) $(MINIMAL) $(ISO)
	@rm -rf $(ISO_DIR)
	@echo "[clean] Build artifacts removed (base ISO cache kept)"

# ─── Distclean (remove everything including cache) ───────────────────────

distclean:
	@rm -rf $(BUILD_DIR) $(ISO_DIR)
	@echo "[distclean] All build artifacts removed (including base ISO cache)"
