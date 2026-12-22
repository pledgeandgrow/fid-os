# Drafts

Kernel modules set aside on December 21, 2026: written by another tool,
unfinished, and not part of the build. Nothing here has been run.

- Sixteen new modules: `ath10k`, `battery`, `cpufreq`, `fan`, `fingerprint`,
  `gamepad`, `gpu`, `hdacodec`, `iommu`, `iwlwifi`, `mt76`, `rtw89`,
  `touchscreen`, `tpm2`, `usbpd`, `uvc`.
- Its versions of six files the kernel has: `devtab`, `layout`, `rtl`,
  `sdhci`, `shell`, `virtio`. The kernel uses the tested ones in `kernel/`.
- `print.fd` (set aside on December 22, 2026): its rewrite of the printer
  module, which had replaced the tested one in `kernel/` and lacked
  `cmd_printer` and the one-argument `cmd_print` the shell calls. The
  committed `kernel/print.fd` is back in its place.
- Left in `kernel/` on December 21 without a `use` line, so built into
  nothing: `backlight`, `bt_audio`, `capability_enforce`, `hda_mic`,
  `intel_gfx`, `pkg`, `wifi_fw`. The start-up calls that would have reached
  them were taken out of `shell.fd` on December 22, 2026, when they kept
  the kernel from building.

Known faults, to cure before any of it goes back:

- `virtio.fd`: a disk read or write is reported done without the device's
  answer being looked at, and virtio's settings are written into the PCI
  configuration space, over the device's address registers.
- `layout.fd`: the webcam's frame (0x2C9000, 16 KB) lies over the processor
  frequency tables (0x2CA000, 0x2CC000).
- `devtab.fd`: Intel Wi-Fi is said to have a driver; `DVT_GPU` is 20 where
  `DVT_DRIVERS` is 20 too.

A module goes back into `kernel/` when it works and has a case of its own
in `scripts/qemu-regress.sh`.
