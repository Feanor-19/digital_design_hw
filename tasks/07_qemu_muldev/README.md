# QEMU multiplier, bare metal

`make run` builds `firmware.c` and boots its image with `QEMU_PROFILE=muldev`.
The firmware uses PL011 for serial output. `FIRMWARE` selects the guest source.
`make dtb` records the multiplier's address range and device instance in `monitor.log`.

To run the shared UART smoke check from this directory, use
`make smoke 'FIRMWARE=$(COMMON_DIR)/arm-virt/smoke/uart.c'`.

[ARM virt build and guest guide](../../docs/arm-virt.md)

[mul-dev register contract](../../common/qemu/muldev/README.md)

