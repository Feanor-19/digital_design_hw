module syst_array_core #(
  parameter DATA_W   = 16,
  parameter ARR_SIZE = 4
) (
  input  logic clk,
  input  logic rst_n,

  input  logic [ARR_SIZE-1:0][DATA_W-1:0] i_a_row,
  input  logic                            i_a_row_vld,

  input  logic [ARR_SIZE-1:0][DATA_W-1:0] i_b_row,
  input  logic                            i_b_row_vld,
  output logic                            o_load_b_busy,

  output logic [ARR_SIZE-1:0][DATA_W-1:0] o_c_row,
  output logic                            o_c_row_vld
);

logic [ARR_SIZE-1:0][ARR_SIZE-1:0] [DATA_W-1:0] pe_i_a;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_i_a_vld;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0] [DATA_W-1:0] pe_i_up;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_i_up_vld;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_i_shift_vld;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_o_shift_vld;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0] [DATA_W-1:0] pe_o_a;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_o_a_vld;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0] [DATA_W-1:0] pe_o_dn;
logic [ARR_SIZE-1:0][ARR_SIZE-1:0]              pe_o_dn_vld;

logic [ARR_SIZE-1:0] [DATA_W-1:0] reg_a_row;
logic                             reg_a_row_vld;

logic [ARR_SIZE-1:0] [DATA_W-1:0] reg_b_row;
logic [ARR_SIZE-1:0] [DATA_W-1:0] pe_in_b_row;
logic [ARR_SIZE-1:0]              reg_shift_vld;

logic [ARR_SIZE-1:0] reg_c_row_vld_by_elem;

localparam LOAD_B_BUSY_CNTR_MAX   = ARR_SIZE + 1;
localparam LOAD_B_BUSY_CNTR_WIDTH = $clog2(LOAD_B_BUSY_CNTR_MAX);
logic [LOAD_B_BUSY_CNTR_WIDTH-1:0] load_b_busy_cntr;

localparam RST_CYCLES_CNTR_MAX   = 2*ARR_SIZE-1;
localparam RST_CYCLES_CNTR_WIDTH = $clog2(RST_CYCLES_CNTR_MAX+1);

logic [RST_CYCLES_CNTR_WIDTH-1:0] rst_cycles_cntr;
logic reset_done;

always_ff @(posedge clk) begin
  if (!rst_n) begin
    rst_cycles_cntr <= '0;
  end else if (rst_cycles_cntr < RST_CYCLES_CNTR_WIDTH'(RST_CYCLES_CNTR_MAX)) begin
    rst_cycles_cntr <= rst_cycles_cntr + 1'b1;
  end
end

assign reset_done = (rst_cycles_cntr == RST_CYCLES_CNTR_WIDTH'(RST_CYCLES_CNTR_MAX));

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_a_row_vld <= 1'b0;
  end else begin
    reg_a_row_vld <= i_a_row_vld;
  end
end

for (genvar idx = 0; idx < ARR_SIZE; idx++) begin: g_left_col

  always_ff @(posedge clk) begin
    reg_a_row[idx] <= i_a_row[idx];
  end

  delay_ff #(.WIDTH(DATA_W+1), .DELAY_CYCLES(idx)) u_delay_ff (
    .clk (clk),

    .i_d ({reg_a_row[idx], reg_a_row_vld     }),
    .o_q ({pe_i_a[idx][0], pe_i_a_vld[idx][0]})
  );

  assign pe_i_shift_vld[idx][0] = i_b_row_vld;
end

for (genvar idx = 0; idx < ARR_SIZE; idx++) begin: g_down_row

  delay_ff #(.WIDTH(DATA_W+1), .DELAY_CYCLES(ARR_SIZE-idx-1)) u_delay_ff (
    .clk (clk),

    .i_d ({pe_o_dn[ARR_SIZE-1][idx], pe_o_dn_vld[ARR_SIZE-1][idx]}),
    .o_q ({o_c_row[idx],             reg_c_row_vld_by_elem[idx]  })
  );

end

assign o_c_row_vld = &reg_c_row_vld_by_elem && reset_done;

for (genvar idx = 0; idx < ARR_SIZE; idx++) begin: g_top_row

  always_ff @(posedge clk) begin
    // NOTE: if needed gating by `i_b_row_vld` can be added here
    reg_b_row[idx] <= i_b_row[idx];
  end

  delay_ff #(.WIDTH(DATA_W), .DELAY_CYCLES(idx)) u_delay_ff (
    .clk (clk),

    .i_d (reg_b_row  [idx]),
    .o_q (pe_in_b_row[idx])
  );

  if (idx != 0) begin: g_non_left_reg_shift_vld
    always_ff @(posedge clk) begin
      reg_shift_vld[idx] <= reg_shift_vld[idx-1];
    end
  end else begin: g_left_reg_shift_vld
    always_ff @(posedge clk) begin
      reg_shift_vld[0] <= i_b_row_vld;
    end
  end

  assign pe_i_up[0][idx] = (reg_shift_vld[idx] ? pe_in_b_row[idx] : '0);

  assign pe_i_up_vld[0][idx] = ~reg_shift_vld[idx];

end

up_dn_cntr #(.MAX(LOAD_B_BUSY_CNTR_MAX)) u_load_b_busy_cntr (
  .clk   (clk),
  .rst_n (rst_n),

  .i_up  (i_b_row_vld),
  .i_dn  (pe_o_shift_vld[0][ARR_SIZE-1]),
  .o_val (load_b_busy_cntr)
);

assign o_load_b_busy = (load_b_busy_cntr != '0);

for (genvar row = 0; row < ARR_SIZE; row++) begin: g_pe_row
  for (genvar col = 0; col < ARR_SIZE; col++) begin: g_pe_col

    pe #(.DATA_W(DATA_W)) u_pe (
      .clk         (clk),

      .i_a         (pe_i_a        [row][col]),
      .i_a_vld     (pe_i_a_vld    [row][col]),
      .i_up        (pe_i_up       [row][col]),
      .i_up_vld    (pe_i_up_vld   [row][col]),
      .i_shift_vld (pe_i_shift_vld[row][col]),
      .o_shift_vld (pe_o_shift_vld[row][col]),
      .o_a         (pe_o_a        [row][col]),
      .o_a_vld     (pe_o_a_vld    [row][col]),
      .o_dn        (pe_o_dn       [row][col]),
      .o_dn_vld    (pe_o_dn_vld   [row][col])
    );

    localparam bit IS_TOP  = (row == 0);
    localparam bit IS_LEFT = (col == 0);

    if (!IS_LEFT) begin: g_non_left
      assign pe_i_a        [row][col] = pe_o_a        [row][col-1];
      assign pe_i_a_vld    [row][col] = pe_o_a_vld    [row][col-1];
      assign pe_i_shift_vld[row][col] = pe_o_shift_vld[row][col-1];
    end

    if (!IS_TOP) begin: g_non_top
      assign pe_i_up    [row][col] = pe_o_dn    [row-1][col];
      assign pe_i_up_vld[row][col] = pe_o_dn_vld[row-1][col];
    end
  end
end

endmodule
