# Systolic array AXI4 master

`axi4_master_top` reads A and B from memory over AXI4 and, on success, writes
`C = A × B` back to memory. It computes the product with
[syst_array_core_rv](syst_array_core_rv.md). For supported array sizes
and element arithmetic, use `DATA_W = ARR_DATA_W` in the core's
[Row and matrix semantics](syst_array_core.md#row-and-matrix-semantics).

## Command interface

The contract assumes an active-low reset `rst_n` only at startup. After
reset the module is idle. On a rising edge of `clk` with `rst_n=1` and
`i_cmd_start=1`, it samples `i_cmd_addr_a`, `i_cmd_addr_b`,
`i_cmd_addr_c` and `i_cmd_num_rows`. The caller may change these fields
after that edge.

`i_cmd_start` and `o_cmd_done` are single-cycle pulses. Issue one command
at a time. After sampling `o_cmd_done=1` on a rising edge, the caller may
issue the next `i_cmd_start` on the following rising edge or any later one.

With finite stalls and response delays, the module pulses `o_cmd_done`
exactly once per command. The completion delay may be any finite
number of cycles.

`o_cmd_resp` is valid only while `o_cmd_done` is high. Sample both on
the same rising edge. Each flag records whether the corresponding
operation received at least one `SLVERR` or `DECERR` on the R or B
channel during this command. Several flags can be set together.
`EXOKAY` is outside this contract. For the mask definitions, see
[syst_array_inc.svh](../../common/rtl/syst_array/syst_array_inc.svh).

A zero mask means success. C contains the matrix product, and
`o_cmd_done` follows the rising edge on which the master accepts the
last write response for C (`m_axi_bvalid && m_axi_bready`). If any flag
is set, both the contents of C and whether any particular address in C
was written are unspecified. This includes the case of no writes to C.
The set of A and B rows read on error is also unspecified.

## Matrix layout

Let `N = ARR_SIZE` and `M = i_cmd_num_rows`. The caller may use any row
count from 1 through `2**NUM_ROWS_W - 1` inclusive.

| Matrix | Byte address of row 0 | Rows × columns | Access |
| --- | --- | --- | --- |
| B | `i_cmd_addr_b` | `N × N` | Read |
| A | `i_cmd_addr_a` | `M × N` | Read |
| C | `i_cmd_addr_c` | `M × N` | Write |

`ARR_DATA_W` must be a positive multiple of 8 bits. The target is 16 bits.
The interface requires `AXI_DATA_W = ARR_SIZE × ARR_DATA_W`. The product
must be a supported AXI4 data bus width, a power of two from 8 through
1024 bits. [AMBA AXI protocol, section A1.2.1](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf#page=28)

A row therefore occupies one full AXI beat of `S = AXI_DATA_W / 8` bytes.
All three matrices use contiguous row-major storage. Row `r` starts at
`base + r*S`. Column 0 occupies the least significant `ARR_DATA_W` bits
of the row word, followed by the other columns in order of increasing
significance. Byte order within a multibyte element is an environment
convention.

## Address ranges

Let `L = MAX_BURST_LEN = 2 ** LOG2_MAX_BURST_LEN`. Supported values of
`LOG2_MAX_BURST_LEN` are 1 through 4 inclusive. A value of 0 is
unsupported. Each burst has at most `L` beats. Configurations with
`L > N` are supported.

For a matrix with `rows` rows, the allocated byte range is
`[base, base + rows*S)`. Each matrix must independently satisfy at least
one of the following conditions.

- `base` is a multiple of `L*S`. The matrix may span multiple 4 KiB pages.
- `base` is a multiple of `S`, and its first byte `base` and last byte
  `base + rows*S - 1` are in the same 4 KiB page.

For example, with `S=8` and `L=4`, one row at `0x0FF8` ends at
`0x0FFF`. Extending that matrix to two rows violates the alignment rule.
Five rows starting at `0x0FE0` span two pages and satisfy the 32-byte
alignment requirement.

Every read of A or B stays within that matrix's range, and every write
stays within C, including the final burst. The ranges may overlap. The
caller is responsible for choosing overlaps that preserve the inputs
needed for the intended result.

## AXI transfers

For each command, both `m_axi_awvalid` and `m_axi_wvalid` must stay low
until after the rising edge on which `m_axi_rvalid && m_axi_rready`
completes receipt of all `N` rows of B. This holds regardless of
`m_axi_awready` and `m_axi_wready`.

The master chooses when to issue reads of A, how to divide matrices into
bursts, which IDs to use and how many transactions to keep outstanding,
subject to the bounds above and the AXI4 protocol. Each individual burst
must stay within a single 4 KiB page. [AMBA AXI protocol, section A3.4.1](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf#page=48)
