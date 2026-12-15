module syst_array_top_tb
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
  output logic [1:0]            m_axi_arburst,
  output logic [2:0]            m_axi_arsize,
  output logic [7:0]            m_axi_arlen,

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
  output logic [7:0]            m_axi_awlen,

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

// cocotbext-axi expects standard 8-bit AxLEN on both address channels.
logic [3:0] dut_arlen, dut_awlen;
assign m_axi_arlen = {4'b0, dut_arlen};
assign m_axi_awlen = {4'b0, dut_awlen};

syst_array_top #(
  .ARR_DATA_W               (ARR_DATA_W),
  .ARR_SIZE                 (ARR_SIZE),
  .ADDR_W                   (ADDR_W),
  .NUM_ROWS_W               (NUM_ROWS_W),
  .AXI_ID_W                 (AXI_ID_W),
  .LOG2_MAX_BURST_LEN       (LOG2_MAX_BURST_LEN),
  .LOG2_EXTRA_RD_FIFO_DEPTH (LOG2_EXTRA_RD_FIFO_DEPTH),
  .LOG2_EXTRA_WR_FIFO_DEPTH (LOG2_EXTRA_WR_FIFO_DEPTH)
) u_top (
  .m_axi_arlen (dut_arlen),
  .m_axi_awlen (dut_awlen),
  .*
);

endmodule
