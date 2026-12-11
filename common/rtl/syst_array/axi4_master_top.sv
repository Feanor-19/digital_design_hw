`include "syst_array_inc.svh"

module axi4_master_top #(
  parameter ARR_DATA_W               = 16,
  parameter ARR_SIZE                 = 4,
  parameter ADDR_W                   = 32,
  parameter NUM_ROWS_W               = 8,
  parameter AXI_ID_W                 = 6,
  parameter LOG2_MAX_BURST_LEN       = 4,
  parameter LOG2_EXTRA_RD_FIFO_DEPTH = 0,
  parameter LOG2_EXTRA_WR_FIFO_DEPTH = 0,

  localparam AXI_DATA_W = ARR_DATA_W * ARR_SIZE,
  localparam AXI_STRB_W = AXI_DATA_W / 8
) (
  input  logic clk,
  input  logic rst_n,

  input  logic                   i_cmd_start,
  input  logic [ADDR_W-1:0]      i_cmd_addr_a,
  input  logic [ADDR_W-1:0]      i_cmd_addr_b,
  input  logic [ADDR_W-1:0]      i_cmd_addr_c,
  input  logic [NUM_ROWS_W-1:0]  i_cmd_num_rows,
  output logic                   o_cmd_done,
  output logic [`CMD_RESP_W-1:0] o_cmd_resp,

  input  logic                  m_axi_arready,
  output logic                  m_axi_arvalid,
  output logic [ADDR_W-1:0]     m_axi_araddr,
  output logic [AXI_ID_W-1:0]   m_axi_arid,
  output logic [2-1:0]          m_axi_arburst,
  output logic [3-1:0]          m_axi_arsize,
  output logic [4-1:0]          m_axi_arlen,

  output logic                  m_axi_rready,
  input  logic                  m_axi_rvalid,
  input  logic [AXI_DATA_W-1:0] m_axi_rdata,
  input  logic [AXI_ID_W-1:0]   m_axi_rid,
  input  logic                  m_axi_rlast,
  input  logic [1:0]            m_axi_rresp,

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

logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] core_i_a_row;
logic                                 core_i_a_row_vld;
logic                                 core_o_a_row_rdy;
logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] core_i_b_row;
logic                                 core_i_b_row_vld;
logic                                 core_o_b_row_rdy;
logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] core_o_c_row;
logic                                 core_o_c_row_vld;
logic                                 core_i_c_row_rdy;

logic                   cmd_done_rd;
logic [`CMD_RESP_W-1:0] cmd_resp_rd;
logic                   cmd_done_wr;
logic [`CMD_RESP_W-1:0] cmd_resp_wr;

logic                   reg_cmd_done_rd;
logic                   reg_cmd_done_wr;
logic [`CMD_RESP_W-1:0] reg_cmd_resp;

syst_array_core_rv #(
  .DATA_W   (ARR_DATA_W),
  .ARR_SIZE (ARR_SIZE)
) u_syst_array_core_rv (
  .clk   (clk),
  .rst_n (rst_n),

  .i_a_row     (core_i_a_row),
  .i_a_row_vld (core_i_a_row_vld),
  .o_a_row_rdy (core_o_a_row_rdy),
  .i_b_row     (core_i_b_row),
  .i_b_row_vld (core_i_b_row_vld),
  .o_b_row_rdy (core_o_b_row_rdy),
  .o_c_row     (core_o_c_row),
  .o_c_row_vld (core_o_c_row_vld),
  .i_c_row_rdy (core_i_c_row_rdy)
);

axi4_master_rd #(
  .ARR_DATA_W            (ARR_DATA_W),
  .ARR_SIZE              (ARR_SIZE),
  .ADDR_W                (ADDR_W),
  .NUM_ROWS_W            (NUM_ROWS_W),
  .AXI_ID_W              (AXI_ID_W),
  .LOG2_MAX_BURST_LEN    (LOG2_MAX_BURST_LEN),
  .LOG2_EXTRA_FIFO_DEPTH (LOG2_EXTRA_RD_FIFO_DEPTH)
) u_axi4_master_rd (
  .clk   (clk),
  .rst_n (rst_n),

  .i_cmd_start      (i_cmd_start),
  .i_cmd_addr_a     (i_cmd_addr_a),
  .i_cmd_addr_b     (i_cmd_addr_b),
  .i_cmd_num_rows   (i_cmd_num_rows),
  .o_cmd_done       (cmd_done_rd),
  .o_cmd_resp       (cmd_resp_rd),

  .o_core_a_row     (core_i_a_row),
  .o_core_a_row_vld (core_i_a_row_vld),
  .i_core_a_row_rdy (core_o_a_row_rdy),
  .o_core_b_row     (core_i_b_row),
  .o_core_b_row_vld (core_i_b_row_vld),
  .i_core_b_row_rdy (core_o_b_row_rdy),

  .m_axi_arready    (m_axi_arready),
  .m_axi_arvalid    (m_axi_arvalid),
  .m_axi_araddr     (m_axi_araddr),
  .m_axi_arid       (m_axi_arid),
  .m_axi_arburst    (m_axi_arburst),
  .m_axi_arsize     (m_axi_arsize),
  .m_axi_arlen      (m_axi_arlen),
  .m_axi_rready     (m_axi_rready),
  .m_axi_rvalid     (m_axi_rvalid),
  .m_axi_rdata      (m_axi_rdata),
  .m_axi_rid        (m_axi_rid),
  .m_axi_rlast      (m_axi_rlast),
  .m_axi_rresp      (m_axi_rresp)
);

axi4_master_wr #(
  .ARR_DATA_W            (ARR_DATA_W),
  .ARR_SIZE              (ARR_SIZE),
  .ADDR_W                (ADDR_W),
  .NUM_ROWS_W            (NUM_ROWS_W),
  .AXI_ID_W              (AXI_ID_W),
  .LOG2_MAX_BURST_LEN    (LOG2_MAX_BURST_LEN),
  .LOG2_EXTRA_FIFO_DEPTH (LOG2_EXTRA_WR_FIFO_DEPTH)
) u_axi4_master_wr (
  .clk   (clk),
  .rst_n (rst_n),

  .i_cmd_start      (i_cmd_start),
  .i_cmd_addr       (i_cmd_addr_c),
  .i_cmd_num_rows   (i_cmd_num_rows),
  .o_cmd_done       (cmd_done_wr),
  .o_cmd_resp       (cmd_resp_wr),
 
  .i_core_c_row     (core_o_c_row),
  .i_core_c_row_vld (core_o_c_row_vld),
  .o_core_c_row_rdy (core_i_c_row_rdy),

  .m_axi_awready    (m_axi_awready),
  .m_axi_awvalid    (m_axi_awvalid),
  .m_axi_awaddr     (m_axi_awaddr),
  .m_axi_awid       (m_axi_awid),
  .m_axi_awburst    (m_axi_awburst),
  .m_axi_awsize     (m_axi_awsize),
  .m_axi_awlen      (m_axi_awlen),
 
  .m_axi_wready     (m_axi_wready),
  .m_axi_wvalid     (m_axi_wvalid),
  .m_axi_wdata      (m_axi_wdata),
  .m_axi_wstrb      (m_axi_wstrb),
  .m_axi_wlast      (m_axi_wlast),
 
  .m_axi_bready     (m_axi_bready),
  .m_axi_bvalid     (m_axi_bvalid),
  .m_axi_bid        (m_axi_bid),
  .m_axi_bresp      (m_axi_bresp)
);

always_ff @(posedge clk) begin
  if (!rst_n || o_cmd_done) begin
    reg_cmd_done_rd <= 1'b0;
    reg_cmd_done_wr <= 1'b0;
  end else begin 
    reg_cmd_done_rd <= reg_cmd_done_rd || cmd_done_rd;
    reg_cmd_done_wr <= reg_cmd_done_wr || cmd_done_wr;
  end
end

assign o_cmd_done = reg_cmd_done_rd && reg_cmd_done_wr;

always_ff @(posedge clk) begin
  if (!rst_n || o_cmd_done) begin
    reg_cmd_resp <= '0;
  end else begin
    reg_cmd_resp <= reg_cmd_resp 
                  | {`CMD_RESP_W{cmd_done_rd}} & cmd_resp_rd 
                  | {`CMD_RESP_W{cmd_done_wr}} & cmd_resp_wr;
  end
end

assign o_cmd_resp = reg_cmd_resp;

endmodule
