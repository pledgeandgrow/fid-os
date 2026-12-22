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
- Left in `kernel/` without a `use` line, so built into nothing: `backlight`,
  `bt_audio`, `pkg` (since December 21, 2026), and, since the evening of
  December 22, 2026, when `kernel/` was made to build again with everything
  that works in it: `capability_enforce`, `cellular`, `gpu`, `hda_mic`,
  `hdacodec`, `intel_gfx`, `iwlwifi`, `uvc`, `wifi_fw`. Their start-up calls
  were taken out of `shell.fd`, and `modem` out of `filecmds.fd`. The files
  there are newer than those of the same name here.

What each of those nine needs first (read from its code; none was run):

- `capability_enforce`: it looks for a program in `LM_PROC_TABLE`, where the
  programs beside the shell are not, so it refuses all of them every call.
  What it is for exists: `grant`, a `.CAP` file, and the label (`abilities`).
- `wifi_fw`: it takes every device of Intel or Realtek for a Wi-Fi card and
  says firmware is loaded when none is; its `wifi scan` and `wifi connect`
  only print, and stood in the place of those of `wlan.fd`, which work.
- `iwlwifi`: its registers are not where Linux's driver has them, and the
  firmware is written over the DMA registers instead of being loaded.
- `intel_gfx`: at the start it writes entry 0 of the GPU's address table,
  which the firmware's own picture may be using, before it knows more.
- `gpu`: a second reading of the screen `framebuffer.fd` already drives.
- `hda_mic`: it sends the sample format with the verb that sets the stream's
  number, which would end `record` (`hda.fd`), which works; its recording
  writes past the page it took.
- `hdacodec`: the volume verb is sent without saying which side it is for.
- `uvc`: its frame lies over other tables (below), and the size it gives is
  the buffer's, not the picture's.
- `cellular`: any USB device of several functions is taken for a modem, and
  its 16 KB receive buffer is in a 4 KB place (`LM_CELLULAR`).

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
