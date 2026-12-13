# QEMU multiplier, Linux

`make run` opens a BusyBox shell with `GUEST=linux` and `QEMU_PROFILE=muldev`.

On the host, run these commands from this directory. The decoded device tree
lists PL011. The multiplier has no device tree node. The QEMU monitor shows
the `mul-dev` instance and its MMIO range at `0x090c0000-0x090c0fff`.

```sh
make dtb
dump=../../work/arm-virt/07_linux_muldev/dtb-muldev-128M
rg -F -A5 'pl011@9000000 {' "$dump/virt.dts"
rg -F 'mul-dev' "$dump/monitor.log"
make run
```

In the guest shell, write 6 to A and 7 to B. The writes produce no output.

```sh
devmem 0x090c0000 32 6
devmem 0x090c0004 32 7
devmem 0x090c0008 32    # C prints 0x0000002A
devmem 0x090c0000 32    # A prints 0x00000006
devmem 0x090c0004 32    # B prints 0x00000007
exit
```

`make smoke` checks the guest and reads the PL011 peripheral ID. A successful
run prints `PL011_PID0=0x00000011` and `INFRA_LINUX_OK`.

[ARM virt build and guest guide](../../docs/arm-virt.md), [mul-dev register contract](../../common/qemu/muldev/README.md)
