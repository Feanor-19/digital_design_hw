# mul-dev register contract

The device has three 32-bit registers. Reading `MUL_DEV_C` returns the
product of the values stored in `MUL_DEV_A` and `MUL_DEV_B`, modulo 2^32.
For example, operands `0x80000001` and `2` give `0x00000002`.

## Register map

The ARM `virt` MMIO assignment is a 4 KiB window (`0x1000` bytes) at
physical base address `0x090c0000`. The offsets below are in bytes.
Accesses are 32-bit little-endian words aligned to four bytes.

| Offset | Register | Access | Meaning |
| --- | --- | --- | --- |
| `0x00` | `MUL_DEV_A` | RW | Write or read back operand A. |
| `0x04` | `MUL_DEV_B` | RW | Write or read back operand B. |
| `0x08` | `MUL_DEV_C` | RO | Read the low 32 bits of A * B. |
