module axil2reg #(
    parameter ADDR_W = 32,
    parameter DATA_W = 32,
    
    localparam STRB_W = DATA_W/8
) (
  input  logic clk,
  input  logic rst_n,

  input  logic [ADDR_W-1:0] s_axil_araddr,
  input  logic [2:0]        s_axil_arprot,
  input  logic              s_axil_arvalid,
  output logic              s_axil_arready,

  output logic [DATA_W-1:0] s_axil_rdata,
  output logic [1:0]        s_axil_rresp,
  output logic              s_axil_rvalid,
  input  logic              s_axil_rready,

  input  logic [ADDR_W-1:0] s_axil_awaddr,
  input  logic [2:0]        s_axil_awprot,
  input  logic              s_axil_awvalid,
  output logic              s_axil_awready,

  input  logic [DATA_W-1:0] s_axil_wdata,
  input  logic [STRB_W-1:0] s_axil_wstrb,
  input  logic              s_axil_wvalid,
  output logic              s_axil_wready,

  output logic [1:0]        s_axil_bresp,
  output logic              s_axil_bvalid,
  input  logic              s_axil_bready,
  
  output logic [ADDR_W-1:0] o_csr_rd_addr,
  output logic              o_csr_rd_en,
  input  logic [DATA_W-1:0] i_csr_rd_data,
  input  logic              i_csr_rd_okay,
  
  output logic [ADDR_W-1:0] o_csr_wr_addr,
  output logic [DATA_W-1:0] o_csr_wr_data,
  output logic [STRB_W-1:0] o_csr_wr_strb,
  output logic              o_csr_wr_en,
  input  logic              i_csr_wr_okay
);

axil2reg_rd #(
  .DATA_W(DATA_W),
  .ADDR_W(ADDR_W)
) rd (.*);

axil2reg_wr #(
  .DATA_W(DATA_W),
  .STRB_W(STRB_W),
  .ADDR_W(ADDR_W)
) wr (.*);

endmodule
