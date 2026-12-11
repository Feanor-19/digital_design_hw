`include "syst_array_inc.svh"

module axi4_master_wr #(
  parameter ARR_DATA_W            = 16,
  parameter ARR_SIZE              = 4,
  parameter ADDR_W                = 32,
  parameter NUM_ROWS_W            = 8,
  parameter AXI_ID_W              = 6,
  parameter LOG2_MAX_BURST_LEN    = 4,
  parameter LOG2_EXTRA_FIFO_DEPTH = 0,

  localparam AXI_DATA_W = ARR_DATA_W * ARR_SIZE,
  localparam AXI_STRB_W = AXI_DATA_W / 8
) (
  input  logic clk,
  input  logic rst_n,

  input  logic                   i_cmd_start,
  input  logic [ADDR_W-1:0]      i_cmd_addr,
  input  logic [NUM_ROWS_W-1:0]  i_cmd_num_rows,
  output logic                   o_cmd_done,
  output logic [`CMD_RESP_W-1:0] o_cmd_resp,

  input  logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] i_core_c_row,
  input  logic                                 i_core_c_row_vld,
  output logic                                 o_core_c_row_rdy,

  input  logic                  m_axi_awready,
  output logic                  m_axi_awvalid,
  output logic [ADDR_W-1:0]     m_axi_awaddr,
  output logic [AXI_ID_W-1:0]   m_axi_awid,
  output logic [1:0]            m_axi_awburst,
  output logic [2:0]            m_axi_awsize,
  output logic [3:0]            m_axi_awlen,

  input  logic                  m_axi_wready,
  output logic                  m_axi_wvalid,
  output logic [AXI_DATA_W-1:0] m_axi_wdata,
  output logic [AXI_STRB_W-1:0] m_axi_wstrb,
  output logic                  m_axi_wlast,

  output logic                  m_axi_bready,
  input  logic                  m_axi_bvalid,
  input  logic [AXI_ID_W-1:0]   m_axi_bid,
  input  logic [1:0]            m_axi_bresp
);

localparam LOG2_FIFO_DEPTH = LOG2_MAX_BURST_LEN + LOG2_EXTRA_FIFO_DEPTH;
localparam MAX_BURST_LEN = 2 ** LOG2_MAX_BURST_LEN;

localparam AW_FIRE_CNTR_W = ((NUM_ROWS_W <= LOG2_MAX_BURST_LEN) ? 1 : (NUM_ROWS_W - LOG2_MAX_BURST_LEN + 1));
localparam B_FIRE_CNTR_W  = AW_FIRE_CNTR_W;

localparam AXI_BRESP_OKAY = 2'b00;

logic fifo_wr_en;
logic fifo_wr_full;
logic fifo_rd_en;
logic fifo_rd_empty;

logic                  reg_cmd_valid;
logic [NUM_ROWS_W-1:0] reg_cmd_num_rows;

logic core_fire;
logic w_fire;
logic b_fire;

logic                      ctrl_o_all_aw_issued;
logic [NUM_ROWS_W-1:0]     ctrl_o_promised_w_beats;
logic [NUM_ROWS_W-1:0]     ctrl_i_guaranteed_new_w_beats;
logic [AW_FIRE_CNTR_W-1:0] ctrl_o_aw_fire_cntr;

logic [NUM_ROWS_W-1:0]    core_fire_cntr;
logic [NUM_ROWS_W-1:0]    w_fire_cntr;
logic [B_FIRE_CNTR_W-1:0] b_fire_cntr;

logic reg_bresp_err;

assign core_fire = i_core_c_row_vld && o_core_c_row_rdy;
assign w_fire    = m_axi_wvalid     && m_axi_wready;
assign b_fire    = m_axi_bvalid     && m_axi_bready;

// NOTE: condition for `o_core_c_row_rdy` can be weakend if needed && if the upper module is strict enough
assign o_core_c_row_rdy = ~fifo_wr_full  && reg_cmd_valid;
assign m_axi_wvalid     = ~fifo_rd_empty && reg_cmd_valid;

assign fifo_wr_en = core_fire;
assign fifo_rd_en = w_fire;

fifo #(
  .DATA_WIDTH (AXI_DATA_W),
  .LOG2_DEPTH (LOG2_FIFO_DEPTH)
) u_fifo (
  .clk   (clk),
  .rst_n (rst_n),

  .i_wr_en    (fifo_wr_en),
  .i_wr_data  (i_core_c_row),
  .o_wr_full  (fifo_wr_full),
  .i_rd_en    (fifo_rd_en),
  .o_rd_data  (m_axi_wdata),
  .o_rd_empty (fifo_rd_empty)
);

axi4_addr_ctrl #(
  .ARR_DATA_W            (ARR_DATA_W),
  .ARR_SIZE              (ARR_SIZE),
  .ADDR_W                (ADDR_W),
  .NUM_ROWS_W            (NUM_ROWS_W),
  .AXI_ID_W              (AXI_ID_W),
  .LOG2_MAX_BURST_LEN    (LOG2_MAX_BURST_LEN)
) u_axi4_addr_ctrl (
  .clk   (clk),
  .rst_n (rst_n),

  .i_ctrl_cmd_start         (i_cmd_start),
  .i_ctrl_cmd_addr          (i_cmd_addr),
  .i_ctrl_cmd_num_rows      (i_cmd_num_rows),
  .o_all_ax_issued          (ctrl_o_all_aw_issued),

  .i_axready                (m_axi_awready),
  .o_axvalid                (m_axi_awvalid),
  .o_axaddr                 (m_axi_awaddr),
  .o_axid                   (m_axi_awid),
  .o_axburst                (m_axi_awburst),
  .o_axsize                 (m_axi_awsize),
  .o_axlen                  (m_axi_awlen),

  .o_promised_x_beats       (ctrl_o_promised_w_beats),
  .i_guaranteed_new_x_beats (ctrl_i_guaranteed_new_w_beats),
  .o_ax_fire_cntr           (ctrl_o_aw_fire_cntr)
);

assign ctrl_i_guaranteed_new_w_beats = core_fire_cntr - ctrl_o_promised_w_beats;

always_ff @(posedge clk) begin
  if (!rst_n || o_cmd_done) begin
    reg_cmd_valid    <= 1'b0;
  end else if (i_cmd_start) begin
    reg_cmd_valid    <= 1'b1;
    reg_cmd_num_rows <= i_cmd_num_rows;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n || i_cmd_start) begin
    core_fire_cntr <= '0;
    w_fire_cntr    <= '0;
    b_fire_cntr    <= '0;
  end else begin
    if (core_fire) core_fire_cntr <= core_fire_cntr + 'd1;
    if (w_fire)    w_fire_cntr    <= w_fire_cntr    + 'd1;
    if (b_fire)    b_fire_cntr    <= b_fire_cntr    + 'd1;
  end
end

assign m_axi_wstrb = {AXI_STRB_W{1'b1}};
assign m_axi_wlast = (w_fire_cntr == (reg_cmd_num_rows - 'd1)) 
                  || &(w_fire_cntr[LOG2_MAX_BURST_LEN-1:0]);

assign m_axi_bready = 1'b1;

assign o_cmd_done = reg_cmd_valid && ctrl_o_all_aw_issued && (b_fire_cntr == ctrl_o_aw_fire_cntr);

always_ff @(posedge clk) begin
  if (!rst_n || i_cmd_start) begin
    reg_bresp_err <= 1'b0;
  end else begin
    reg_bresp_err <= reg_bresp_err || (b_fire && m_axi_bresp != AXI_BRESP_OKAY);
  end
end

assign o_cmd_resp = (reg_bresp_err ? `CMD_RESP_ERR_WR_C : {`CMD_RESP_W{1'b0}});

endmodule
