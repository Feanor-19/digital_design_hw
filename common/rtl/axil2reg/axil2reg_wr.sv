module axil2reg_wr #(
  parameter ADDR_W = 32,
  parameter DATA_W = 32,
  parameter STRB_W = DATA_W/8
) (
  input  logic clk,
  input  logic rst_n,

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
  
  output logic [ADDR_W-1:0] o_csr_wr_addr,
  output logic [DATA_W-1:0] o_csr_wr_data,
  output logic [STRB_W-1:0] o_csr_wr_strb,
  output logic              o_csr_wr_en,
  input  logic              i_csr_wr_okay
);

localparam AXI_OKAY   = 2'b00;
localparam AXI_SLVERR = 2'b10;

logic reg_idle;
logic reg_okay;
logic reg_en;

assign s_axil_awready = reg_idle && s_axil_wvalid;
assign s_axil_wready  = reg_idle && s_axil_awvalid;

assign s_axil_bresp = (reg_en ? i_csr_wr_okay : reg_okay) ? AXI_OKAY : AXI_SLVERR;

assign s_axil_bvalid = ~reg_idle;
assign o_csr_wr_addr = s_axil_awaddr;
assign o_csr_wr_data = s_axil_wdata;
assign o_csr_wr_strb = s_axil_wstrb;

assign o_csr_wr_en = reg_idle && s_axil_awvalid && s_axil_wvalid;

always_ff @(posedge clk) begin
  if (~rst_n) begin
    reg_idle <= 1'b1;
    reg_en   <= 1'b0;
  end else begin
    reg_idle <= reg_idle ? ~(s_axil_awvalid && s_axil_wvalid) : s_axil_bready;
    reg_en   <= o_csr_wr_en;
  end
end

always_ff @(posedge clk) begin
  if (reg_en) begin
    reg_okay <= i_csr_wr_okay;
  end  
end

endmodule
