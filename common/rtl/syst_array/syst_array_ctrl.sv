module syst_array_ctrl
  import syst_array_pkg::*;
#(
  parameter AXI_ADDR_W = 32,
  parameter NUM_ROWS_W = 8,
  parameter ARR_SIZE   = 4
) (
  input  logic clk,
  input  logic rst_n,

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
  input  logic                  s_axil_bready,

  output logic                  o_cmd_start,
  output logic [AXI_ADDR_W-1:0] o_cmd_addr_a,
  output logic [AXI_ADDR_W-1:0] o_cmd_addr_b,
  output logic [AXI_ADDR_W-1:0] o_cmd_addr_c,
  output logic [NUM_ROWS_W-1:0] o_cmd_num_rows,
  input  logic                  i_cmd_done,
  input  logic [CMD_RESP_W-1:0] i_cmd_resp
);

logic [AXI_ADDR_W-1:0] csr_rd_addr;
logic                  csr_rd_en;
logic [REG_DATA_W-1:0] csr_rd_data;
logic                  csr_rd_okay;
logic [AXI_ADDR_W-1:0] csr_wr_addr;
logic [REG_DATA_W-1:0] csr_wr_data;
logic [REG_STRB_W-1:0] csr_wr_strb;
logic                  csr_wr_en;
logic                  csr_wr_okay;

logic [AXI_ADDR_W-1:0] csr_reg_addr_a;
logic [AXI_ADDR_W-1:0] csr_reg_addr_b;
logic [AXI_ADDR_W-1:0] csr_reg_addr_c;
logic [NUM_ROWS_W-1:0] csr_reg_num_rows;
logic                  csr_event_start;

logic                  reg_state_busy;
logic                  reg_state_done;
logic [CMD_RESP_W-1:0] reg_state_resp;

axil2reg #(
  .ADDR_W (AXI_ADDR_W),
  .DATA_W (REG_DATA_W)
) u_axil2reg (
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

  .o_csr_rd_addr  (csr_rd_addr),
  .o_csr_rd_en    (csr_rd_en),
  .i_csr_rd_data  (csr_rd_data),
  .i_csr_rd_okay  (csr_rd_okay),
  .o_csr_wr_addr  (csr_wr_addr),
  .o_csr_wr_data  (csr_wr_data),
  .o_csr_wr_strb  (csr_wr_strb),
  .o_csr_wr_en    (csr_wr_en),
  .i_csr_wr_okay  (csr_wr_okay)
);

csr_regblock #(
  .AXI_ADDR_W (AXI_ADDR_W),
  .NUM_ROWS_W (NUM_ROWS_W),
  .ARR_SIZE   (ARR_SIZE)
) u_csr_regblock (
  .clk   (clk),
  .rst_n (rst_n),

  .i_csr_rd_addr (csr_rd_addr),
  .i_csr_rd_en   (csr_rd_en),
  .o_csr_rd_data (csr_rd_data),
  .o_csr_rd_okay (csr_rd_okay),
  .i_csr_wr_addr (csr_wr_addr),
  .i_csr_wr_data (csr_wr_data),
  .i_csr_wr_strb (csr_wr_strb),
  .i_csr_wr_en   (csr_wr_en),
  .o_csr_wr_okay (csr_wr_okay),

  .o_addr_a      (csr_reg_addr_a),
  .o_addr_b      (csr_reg_addr_b),
  .o_addr_c      (csr_reg_addr_c),
  .o_num_rows    (csr_reg_num_rows),
  .o_event_start (csr_event_start),
  .i_state_busy  (reg_state_busy),
  .i_state_done  (reg_state_done),
  .i_state_resp  (reg_state_resp)
);

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_state_busy <= 1'b0;
    reg_state_done <= 1'b0;
    reg_state_resp <= '0;
  end else begin
    if (csr_event_start) begin
      reg_state_busy <= 1'b1;
      reg_state_done <= 1'b0;
      reg_state_resp <= '0;
    end else if (i_cmd_done) begin
      reg_state_busy <= 1'b0;
      reg_state_done <= 1'b1;
      reg_state_resp <= i_cmd_resp;
    end
  end
end

assign o_cmd_start    = csr_event_start & ~reg_state_busy;
assign o_cmd_addr_a   = csr_reg_addr_a;
assign o_cmd_addr_b   = csr_reg_addr_b;
assign o_cmd_addr_c   = csr_reg_addr_c;
assign o_cmd_num_rows = csr_reg_num_rows;

endmodule
