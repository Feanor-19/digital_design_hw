module axil2reg_rd #(
  parameter ADDR_W = 32,
  parameter DATA_W = 32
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

  output logic [ADDR_W-1:0] o_csr_rd_addr,
  output logic              o_csr_rd_en,
  input  logic [DATA_W-1:0] i_csr_rd_data,
  input  logic              i_csr_rd_okay
);

localparam AXI_OKAY   = 2'b00;
localparam AXI_SLVERR = 2'b10;

logic reg_idle;
logic reg_okay;
logic reg_en;

logic [DATA_W-1:0] reg_data;

assign s_axil_arready = reg_idle;

assign s_axil_rvalid = ~reg_idle;
assign s_axil_rdata = (reg_en ? i_csr_rd_data : reg_data);
assign s_axil_rresp = (reg_en ? i_csr_rd_okay : reg_okay) ? AXI_OKAY : AXI_SLVERR;

assign o_csr_rd_addr = s_axil_araddr;
assign o_csr_rd_en   = s_axil_arready && s_axil_arvalid;

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_idle <= 1'b1;
    reg_en   <= 1'b0;
  end else begin
    reg_idle <= reg_idle ? ~s_axil_arvalid : s_axil_rready;
    reg_en   <= o_csr_rd_en;
  end
end

always_ff @(posedge clk) begin
  if (reg_en) begin
    reg_data <= i_csr_rd_data;
    reg_okay <= i_csr_rd_okay;
  end
end

endmodule
