# Systolic array control and status registers

`syst_array_ctrl` exposes a 32-bit AXI4-Lite slave interface for starting
matrix operations on `axi4_master_top` and reading their completion status.

## Register map

The byte offsets, field positions and software write masks are defined in
[syst_array_pkg.sv](../../common/rtl/syst_array/syst_array_pkg.sv).

| Byte offset | Register | Access | Fields |
| --- | --- | --- | --- |
| `0x00` | `CTRL` | Write only | With byte 0 enabled, writing one to `START[0]` launches a command. |
| `0x04` | `STATUS` | Read only | `BUSY[8]` is set during execution. When `DONE[9]` is set, `RESP[2:0]` holds the completion mask. |
| `0x08` | `HW_CONFIG` | Read only | Both fields are static. `ARR_SIZE[7:0]` is the side length of the square array. `MAX_NUM_ROWS[31:16]` is `2**NUM_ROWS_W - 1`. |
| `0x0C` | `ADDR_A` | Read/write | `VALUE[31:0]` is the byte address of row 0 of A. |
| `0x10` | `ADDR_B` | Read/write | `VALUE[31:0]` is the byte address of row 0 of B. |
| `0x14` | `ADDR_C` | Read/write | `VALUE[31:0]` is the byte address of row 0 of C. |
| `0x18` | `NUM_ROWS` | Read/write | `VALUE[15:0]` is the number of rows in A and C. |

## AXI4-Lite accesses

The low `REG_ADDR_W` bits of `s_axil_araddr` and `s_axil_awaddr` select
the byte offset. With `REG_ADDR_W=5`, a read at `0x24` returns `STATUS`,
just like a read at `0x04`.

Accesses must be aligned to four bytes. A permitted access returns `OKAY`
on `s_axil_rresp` for a read or `s_axil_bresp` for a write. An unaligned
address, an unmapped offset such as `0x1C`, a read of `CTRL` or a write to
`STATUS` or `HW_CONFIG` returns `SLVERR`.

On writes, `s_axil_wstrb[i]` enables byte `i` of `s_axil_wdata`. An
argument register updates only the enabled bytes and reads back the stored
value. For example, if `ADDR_A=0x12345600`, writing `0x0000AB00` with
`s_axil_wstrb=4'b0010` gives `0x1234AB00` on readback. Reserved bits
read as zero in readable registers. Writes to writable registers ignore
reserved bits.

## Command interface

After the active-low startup reset (`rst_n`), `STATUS.BUSY=0` and
`STATUS.DONE=0`. Each launch sets `BUSY`, clears `DONE` and pulses
`o_cmd_start` for one cycle. On the rising edge of `clk` with
`rst_n=1` and `o_cmd_start=1`, the master samples `o_cmd_addr_a`,
`o_cmd_addr_b`, `o_cmd_addr_c` and `o_cmd_num_rows`.

The master returns a single-cycle `i_cmd_done` pulse. On the rising edge
with `i_cmd_done=1`, the controller captures `i_cmd_resp` in `STATUS.RESP`,
clears `BUSY` and sets `DONE`. `DONE` stays high until the next launch.
`RESP` holds the captured value and is valid only while `DONE=1`.

A zero response mask means success. Bits 0, 1 and 2 flag errors reading A,
reading B and writing C, respectively. Several flags can be set for one
command. The master defines the error conditions and completion timing in
its [command interface](axi4_master_top.md#command-interface).

## Driver sequence

1. Program `ADDR_A`, `ADDR_B`, `ADDR_C` and `NUM_ROWS`. Use a row count
   from 1 through `HW_CONFIG.MAX_NUM_ROWS` inclusive. The buffers must
   satisfy the master's [matrix layout](axi4_master_top.md#matrix-layout)
   and [address ranges](axi4_master_top.md#address-ranges).
2. Write `CTRL.START=1` with `s_axil_wstrb[0]=1` only when
   `STATUS.BUSY=0`. While `BUSY=1`, the driver may write the argument
   registers to prepare the next command.
3. After receiving the `OKAY` write response for `START`, begin polling
   `STATUS` until `DONE=1`. Take `RESP` from that same read. If the first
   poll already returns `DONE=1`, this command has completed, even if the
   driver never observed `BUSY=1`.
