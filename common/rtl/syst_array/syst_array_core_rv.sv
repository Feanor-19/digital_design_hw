module syst_array_core_rv #(
  parameter DATA_W   = 16,
  parameter ARR_SIZE = 4
) (
  input  logic clk,
  input  logic rst_n,

  input  logic [ARR_SIZE-1:0] [DATA_W-1:0] i_a_row,
  input  logic                             i_a_row_vld,
  output logic                             o_a_row_rdy,

  input  logic [ARR_SIZE-1:0] [DATA_W-1:0] i_b_row,
  input  logic                             i_b_row_vld,
  output logic                             o_b_row_rdy,

  output logic [ARR_SIZE-1:0] [DATA_W-1:0] o_c_row,
  output logic                             o_c_row_vld,
  input  logic                             i_c_row_rdy
);

localparam CREDIT_CNTR_MAX   = 2*ARR_SIZE + 1;
localparam CREDIT_CNTR_WIDTH = $clog2(CREDIT_CNTR_MAX+1);
localparam FIFO_DEPTH        = CREDIT_CNTR_MAX;

logic a_row_handshake;
logic b_row_handshake;
logic c_row_handshake;

logic [CREDIT_CNTR_WIDTH-1:0] credit_cntr;
logic                         credit_cntr_up;
logic                         credit_cntr_dn;

logic [ARR_SIZE-1:0] [DATA_W-1:0] sys_arr_a_row;
logic                             sys_arr_a_row_vld;
logic [ARR_SIZE-1:0] [DATA_W-1:0] sys_arr_b_row;
logic                             sys_arr_b_row_vld;
logic                             sys_arr_load_b_busy;
logic                             sys_arr_c_row_vld;
logic [ARR_SIZE-1:0] [DATA_W-1:0] sys_arr_c_row;

logic [CREDIT_CNTR_WIDTH-1:0] inflight_rows_cntr;
logic                         inflight_rows_cntr_up;
logic                         inflight_rows_cntr_dn;

logic fifo_o_rd_empty;
logic fifo_i_rd_en;

assign a_row_handshake = i_a_row_vld && o_a_row_rdy;
assign b_row_handshake = i_b_row_vld && o_b_row_rdy;
assign c_row_handshake = o_c_row_vld && i_c_row_rdy;

up_dn_cntr #(
  .MAX     (CREDIT_CNTR_MAX),
  .RST_VAL (CREDIT_CNTR_MAX)
) u_credit_cntr (
  .clk   (clk),
  .rst_n (rst_n),

  .i_up  (credit_cntr_up),
  .i_dn  (credit_cntr_dn),
  .o_val (credit_cntr)
);

assign credit_cntr_up = fifo_i_rd_en;
assign credit_cntr_dn = a_row_handshake;

assign o_a_row_rdy = ((credit_cntr != 0) || ((credit_cntr == 0) && credit_cntr_up))
                   && ~sys_arr_load_b_busy;

up_dn_cntr #(
  .MAX     (CREDIT_CNTR_MAX),
  .RST_VAL (0)
) u_inside_rows_cntr (
  .clk   (clk),
  .rst_n (rst_n),

  .i_up  (inflight_rows_cntr_up),
  .i_dn  (inflight_rows_cntr_dn),
  .o_val (inflight_rows_cntr)
);

assign inflight_rows_cntr_up = a_row_handshake;
assign inflight_rows_cntr_dn = sys_arr_c_row_vld;

assign o_b_row_rdy = (inflight_rows_cntr == 0)
                   || ((inflight_rows_cntr == 1) && inflight_rows_cntr_dn);

assign sys_arr_a_row     = i_a_row;
assign sys_arr_a_row_vld = a_row_handshake;
assign sys_arr_b_row     = i_b_row;
assign sys_arr_b_row_vld = b_row_handshake;

syst_array_core #(
  .DATA_W   (DATA_W),
  .ARR_SIZE (ARR_SIZE)
) u_syst_array_core (
  .clk           (clk),
  .rst_n         (rst_n),

  .i_a_row       (sys_arr_a_row),
  .i_a_row_vld   (sys_arr_a_row_vld),
  .i_b_row       (sys_arr_b_row),
  .i_b_row_vld   (sys_arr_b_row_vld),
  .o_load_b_busy (sys_arr_load_b_busy),
  .o_c_row       (sys_arr_c_row),
  .o_c_row_vld   (sys_arr_c_row_vld)
);

fifo #(
  .DATA_WIDTH (ARR_SIZE*DATA_W),
  .LOG2_DEPTH ($clog2(FIFO_DEPTH))
) u_fifo (
  .clk        (clk),
  .rst_n      (rst_n),

  .i_wr_en    (sys_arr_c_row_vld),
  .i_wr_data  (sys_arr_c_row),
  .o_wr_full  (), // unused
  .i_rd_en    (fifo_i_rd_en),
  .o_rd_data  (o_c_row),
  .o_rd_empty (fifo_o_rd_empty)
);

assign o_c_row_vld  = ~fifo_o_rd_empty;
assign fifo_i_rd_en = c_row_handshake;

endmodule
