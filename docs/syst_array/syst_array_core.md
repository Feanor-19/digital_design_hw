# Systolic array core

## Row and matrix semantics

`syst_array_core` multiplies each input row of A by the current `N × N`
matrix B, where `N = ARR_SIZE`. Supported sizes are powers of two starting
at 2. Each row port carries `N` unsigned
`DATA_W`-bit elements. Lane `j` is column `j`. Output lane `j` contains the
low `DATA_W` bits of the dot product of the input row with column `j` of B.

The last `N` accepted B rows, from newest to oldest, form `B[0]` through
`B[N-1]`. To load a given matrix, send its rows from `B[N-1]` down to
`B[0]`. For example, with `N=4`, five transfers `r0, r1, r2, r3, r4` leave
`B = [r4, r3, r2, r1]`. Idle cycles preserve B.

## Valid-only interface

With reset released (`rst_n=1`), a high valid transfers one row on the
rising edge of `clk`. Assert at most one of `i_a_row_vld` and `i_b_row_vld`
per edge. Both may be low for any number of idle cycles.

### Loading B

Every rising edge with `i_b_row_vld=1` accepts `i_b_row` at either level of
`o_load_b_busy`. Valid may stay high for any number of consecutive edges.

### Transferring A and C

After active-low reset (`rst_n`), transfer at least `N` B rows before the
first A row. Once B transfers stop, `o_load_b_busy` must eventually clear.
An A row on `i_a_row` may transfer on the first rising edge with both
`i_b_row_vld=0` and `o_load_b_busy=0`. Keep `i_a_row_vld` low while busy
is high. Successive A rows may use the same B.

Each accepted A row produces one C row in input order. Accept `o_c_row`
on every rising edge with `o_c_row_vld=1`. After sending A, wait for all
outstanding C rows before updating B. The next B row may transfer on the
rising edge immediately after the final C row.

## Processing Element (PE)

![Systolic array processing element](pe.png)
