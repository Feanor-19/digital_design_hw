# Systolic array core with ready/valid flow control

`syst_array_core_rv` wraps `syst_array_core`. For the row layout, the order
of rows in B and the computation of C, see
[Row and matrix semantics](syst_array_core.md#row-and-matrix-semantics).

## Row transfers

| Channel | Row | Valid | Ready |
| --- | --- | --- | --- |
| A input | `i_a_row` | `i_a_row_vld` | `o_a_row_rdy` |
| B input | `i_b_row` | `i_b_row_vld` | `o_b_row_rdy` |
| C output | `o_c_row` | `o_c_row_vld` | `i_c_row_rdy` |

A channel transfers one row on a rising edge of `clk` exactly when `rst_n=1`
and both valid and ready are high. The source asserts valid independently
of ready. Once it presents a row, it holds valid high and the data stable
until transfer or reset. The sender is the source on A and B. The wrapper
is the source on C.

Assert at most one of `i_a_row_vld` and `i_b_row_vld` per cycle, regardless
of ready. The sender may offer A immediately after a B transfer or B
immediately after an A transfer, even with C rows outstanding. The wrapper
signals any required wait through `o_a_row_rdy` and `o_b_row_rdy`.

## Results

The wrapper returns exactly one C row per accepted A, in input order.
The result uses the last `N` B rows accepted before that A transfer.
An A accepted before the `N`th B transfer since reset produces a C row
with unspecified data.

For example, with `N=2` and transfers `b0, b1, A0, b2, A1`, `A0` uses
`[b1, b0]` and `A1` uses `[b2, b1]`, even if the consumer stalls C.

## Reset and progress

A rising edge with `rst_n=0` discards all outstanding C rows and restarts
the count of accepted B rows at zero.

While `rst_n=1` and the consumer holds `i_c_row_rdy=1`, the wrapper
eventually accepts each A or B row held valid and delivers a C row for
each accepted A. Both waits may take an arbitrary finite number of cycles.
