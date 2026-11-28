# extras/

Sources that are **not part of the kernel build**. `kernel/shell.fd` imports
none of them, so nothing here runs in Fides OS. They all type-check against
the kernel's current modules (`make check`), and nothing more than that has
been verified: none of them has been run since the kernel moved to
`fid emit --boot`.

Several of them still place their state at fixed physical addresses that
the kernel now uses for something else (`kernel/layout.fd` is the map).
Before one of them is imported by the kernel, its addresses must be rebased
through `layout.fd`.

| File | What it is | Why it is here |
|------|------------|----------------|
| `timer.fd` | PIT, HPET and RTC helpers | A copy of the standard library's `timer.fd`; the kernel keeps its own tick count and reads the CMOS directly |
| `rtc.fd` | CMOS clock and calendar formatting | Same; the shell's `time` and `date` read the CMOS directly |
| `uefi.fd` | UEFI boot-services bindings | The calls pass values where UEFI expects pointers (`&buffer`), so they cannot work as written |
| `elf_loader.fd` | ELF loader built on `Vec` and `string` | Needs the standard library; `kernel/elf.fd` is the bare-metal one |
| `graphics.fd` | Back buffer, blits, lines and circles | Needs a framebuffer, which no boot path provides; its init zeroes 2 MB from `0x200000`, which is the kernel's heap and scheduler state |
| `gameloop.fd` | Busy-waited game loop and a snake game | Built on `graphics.fd` and `gamepad.fd` |
| `gamepad.fd` | Keyboard-as-gamepad; a "PS/2 gamepad" | No such device exists on a PC |
| `gpio.fd` | GPIO, I2C and SPI for STM32, Raspberry Pi and nRF52 | No such hardware on a PC |
| `button.fd` | D-pad input through `gpio.fd` or the keyboard | Depends on `gpio.fd` |
| `arm_boot.fd` | Cortex-M vector table builder | Another architecture |
| `vga_helper.fd`, `vga_test.fd` | A minimal VGA helper and a stand-alone test kernel for it | Superseded by `kernel/vga.fd`; `vga_test.fd` has its own `main` |

`kernel/minimal.fd` is not here: it is a second, tiny kernel that the build
does make (`make minimal`).
