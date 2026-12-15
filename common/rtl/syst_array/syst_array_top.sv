module syst_array_top
  import syst_array_pkg::*;
#(
  parameter ARR_DATA_W               = 16,
  parameter ARR_SIZE                 = 4,
  parameter ADDR_W                   = 32,
  parameter NUM_ROWS_W               = 8,
  parameter AXI_ID_W                 = 6,
  parameter LOG2_MAX_BURST_LEN       = 4,
  parameter LOG2_EXTRA_RD_FIFO_DEPTH = 0,
  parameter LOG2_EXTRA_WR_FIFO_DEPTH = 0,

  localparam AXI_ADDR_W = ADDR_W,
  localparam AXI_DATA_W = ARR_DATA_W * ARR_SIZE,
  localparam AXI_STRB_W = AXI_DATA_W / 8
) (
  input  logic clk,
  input  logic rst_n,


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
  input  logic [1:0]            m_axi_bresp,


  input  logic [AXI_ADDR_W-1:0] s_axil_araddr,
  input  logic [2:0]            s_axil_arprot,
  input  logic                  s_axil_arvalid,
  output logic                  s_axil_arready,

  output logic [REG_DATA_W-1:0] s_axil_rdata,
  output logic [1:0]            s_axil_rresp,
  output logic                  s_axil_rvalid,
  input  logic                  s_axil_rready,

  input  logic [AXI_ADDR_W-1:0] s_axil_awaddr,
  input  logic [2:0]            s_axil_awprot,
  input  logic                  s_axil_awvalid,
  output logic                  s_axil_awready,

  input  logic [REG_DATA_W-1:0] s_axil_wdata,
  input  logic [REG_STRB_W-1:0] s_axil_wstrb,
  input  logic                  s_axil_wvalid,
  output logic                  s_axil_wready,

  output logic [1:0]            s_axil_bresp,
  output logic                  s_axil_bvalid,
  input  logic                  s_axil_bready
);

logic                  cmd_start;
logic [AXI_ADDR_W-1:0] cmd_addr_a;
logic [AXI_ADDR_W-1:0] cmd_addr_b;
logic [AXI_ADDR_W-1:0] cmd_addr_c;
logic [NUM_ROWS_W-1:0] cmd_num_rows;
logic                  cmd_done;
logic [CMD_RESP_W-1:0] cmd_resp;

syst_array_ctrl #(
  .AXI_ADDR_W (ADDR_W),
  .NUM_ROWS_W (NUM_ROWS_W),
  .ARR_SIZE   (ARR_SIZE)
) u_syst_array_ctrl (
  .clk   (clk),
  .rst_n (rst_n),

  .s_axil_araddr  (s_axil_araddr),
  .s_axil_arprot  (s_axil_arprot),
  .s_axil_arvalid (s_axil_arvalid),
  .s_axil_arready (s_axil_arready),
  .s_axil_rdata   (s_axil_rdata),
  .s_axil_rresp   (s_axil_rresp),
  .s_axil_rvalid  (s_axil_rvalid),
  .s_axil_rready  (s_axil_rready),
  .s_axil_awaddr  (s_axil_awaddr),
  .s_axil_awprot  (s_axil_awprot),
  .s_axil_awvalid (s_axil_awvalid),
  .s_axil_awready (s_axil_awready),
  .s_axil_wdata   (s_axil_wdata),
  .s_axil_wstrb   (s_axil_wstrb),
  .s_axil_wvalid  (s_axil_wvalid),
  .s_axil_wready  (s_axil_wready),
  .s_axil_bresp   (s_axil_bresp),
  .s_axil_bvalid  (s_axil_bvalid),
  .s_axil_bready  (s_axil_bready),

  .o_cmd_start    (cmd_start),
  .o_cmd_addr_a   (cmd_addr_a),
  .o_cmd_addr_b   (cmd_addr_b),
  .o_cmd_addr_c   (cmd_addr_c),
  .o_cmd_num_rows (cmd_num_rows),
  .i_cmd_done     (cmd_done),
  .i_cmd_resp     (cmd_resp)
);

axi4_master_top #(
  .ARR_DATA_W               (ARR_DATA_W),
  .ARR_SIZE                 (ARR_SIZE),
  .ADDR_W                   (ADDR_W),
  .NUM_ROWS_W               (NUM_ROWS_W),
  .AXI_ID_W                 (AXI_ID_W),
  .LOG2_MAX_BURST_LEN       (LOG2_MAX_BURST_LEN),
  .LOG2_EXTRA_RD_FIFO_DEPTH (LOG2_EXTRA_RD_FIFO_DEPTH),
  .LOG2_EXTRA_WR_FIFO_DEPTH (LOG2_EXTRA_WR_FIFO_DEPTH)
) u_axi4_master_top (
  .clk   (clk),
  .rst_n (rst_n),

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
  .m_axi_rresp      (m_axi_rresp),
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
  .m_axi_bresp      (m_axi_bresp),

  .i_cmd_start      (cmd_start),
  .i_cmd_addr_a     (cmd_addr_a),
  .i_cmd_addr_b     (cmd_addr_b),
  .i_cmd_addr_c     (cmd_addr_c),
  .i_cmd_num_rows   (cmd_num_rows),
  .o_cmd_done       (cmd_done),
  .o_cmd_resp       (cmd_resp)
);

endmodule
