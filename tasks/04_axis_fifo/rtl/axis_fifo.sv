module axis_fifo #(
    parameter DATA_WIDTH      = 16,
    parameter LOG2_FIFO_DEPTH = 3
) (
  input  logic clk,
  input  logic rst_n,

  input  logic                  s_axis_tvalid,
  output logic                  s_axis_tready,
  input  logic [DATA_WIDTH-1:0] s_axis_tdata,

  output logic                  m_axis_tvalid,
  input  logic                  m_axis_tready,
  output logic [DATA_WIDTH-1:0] m_axis_tdata
);

logic wr_en, rd_en;
logic wr_full, rd_empty;

fifo #(
  .DATA_WIDTH (DATA_WIDTH),
  .LOG2_DEPTH (LOG2_FIFO_DEPTH)
) fifo_inst (
  .clk        (clk),
  .rst_n      (rst_n),

  .i_wr_en    (wr_en),
  .i_wr_data  (s_axis_tdata),
  .o_wr_full  (wr_full),
  
  .i_rd_en    (rd_en),
  .o_rd_data  (m_axis_tdata),
  .o_rd_empty (rd_empty)
);

assign wr_en = s_axis_tvalid && s_axis_tready;
assign rd_en = m_axis_tvalid && m_axis_tready;

assign s_axis_tready = ~wr_full;
assign m_axis_tvalid = ~rd_empty;

endmodule
