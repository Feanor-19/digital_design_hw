`include "syst_array_inc.svh"

module axi4_master_rd #(
  parameter ARR_DATA_W            = 16,
  parameter ARR_SIZE              = 4,
  parameter ADDR_W                = 32,
  parameter NUM_ROWS_W            = 8,
  parameter AXI_ID_W              = 6,
  parameter LOG2_MAX_BURST_LEN    = 4,
  parameter LOG2_EXTRA_FIFO_DEPTH = 0,

  localparam AXI_DATA_W = ARR_DATA_W * ARR_SIZE
) (
  input  logic clk,
  input  logic rst_n,

  input  logic                   i_cmd_start,
  input  logic [ADDR_W-1:0]      i_cmd_addr_a,
  input  logic [ADDR_W-1:0]      i_cmd_addr_b,
  input  logic [NUM_ROWS_W-1:0]  i_cmd_num_rows,
  output logic                   o_cmd_done,
  output logic [`CMD_RESP_W-1:0] o_cmd_resp,

  output logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] o_core_a_row,
  output logic                                 o_core_a_row_vld,
  input  logic                                 i_core_a_row_rdy,

  output logic [ARR_SIZE-1:0] [ARR_DATA_W-1:0] o_core_b_row,
  output logic                                 o_core_b_row_vld,
  input  logic                                 i_core_b_row_rdy,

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
  input  logic [1:0]            m_axi_rresp
);

localparam LOG2_FIFO_DEPTH = LOG2_MAX_BURST_LEN + LOG2_EXTRA_FIFO_DEPTH;
localparam FIFO_DEPTH      = 2 ** LOG2_FIFO_DEPTH;

localparam AR_FIRE_CNTR_W = ((NUM_ROWS_W <= LOG2_MAX_BURST_LEN) ? 1 : (NUM_ROWS_W - LOG2_MAX_BURST_LEN + 1));

localparam CUR_ROW_IDX_W = $clog2(ARR_SIZE);

localparam AXI_RRESP_OKAY = 2'b00;

logic fifo_wr_en;
logic fifo_wr_full;
logic fifo_rd_en;
logic fifo_rd_empty;

logic core_a_fire;
logic core_b_fire;
logic r_fire;

logic                  reg_cmd_valid;
logic [ADDR_W-1:0]     reg_cmd_addr_a;
logic [ADDR_W-1:0]     reg_cmd_addr_b;
logic [NUM_ROWS_W-1:0] reg_cmd_num_rows;

logic reg_reading_a_not_b;
logic reg_start_not_work;
logic reg_load_b_active;

logic [CUR_ROW_IDX_W-1:0] reg_cur_b_row_idx;

logic reading_last_b_row;
logic loading_last_b_row;

logic                      ctrl_i_cmd_start;
logic [ADDR_W-1:0]         ctrl_i_cmd_addr;
logic [NUM_ROWS_W-1:0]     ctrl_i_cmd_num_rows;
logic                      ctrl_o_all_ar_issued;
logic [NUM_ROWS_W-1:0]     ctrl_o_promised_r_beats;
logic [NUM_ROWS_W-1:0]     ctrl_i_guaranteed_new_r_beats;
logic [AR_FIRE_CNTR_W-1:0] ctrl_o_ar_fire_cntr;

logic [NUM_ROWS_W-1:0] core_a_fire_cntr;

logic [ARR_SIZE-1:0] [ARR_SIZE-1:0] [ARR_DATA_W-1:0] buffer_b_matrix;

logic reg_rresp_err_a;
logic reg_rresp_err_b;

assign core_a_fire = o_core_a_row_vld && i_core_a_row_rdy;
assign core_b_fire = o_core_b_row_vld && i_core_b_row_rdy;
assign r_fire      = m_axi_rvalid     && m_axi_rready;

assign fifo_wr_en = r_fire && reg_reading_a_not_b;
assign fifo_rd_en = core_a_fire;

assign m_axi_rready = reg_cmd_valid && (reg_reading_a_not_b ? ~fifo_wr_full : ~reg_start_not_work);

assign o_core_a_row_vld = reg_reading_a_not_b && reg_cmd_valid && ~fifo_rd_empty && ~reg_load_b_active;

fifo #(
  .DATA_WIDTH (AXI_DATA_W),
  .LOG2_DEPTH (LOG2_FIFO_DEPTH)
) u_fifo (
  .clk   (clk),
  .rst_n (rst_n),

  .i_wr_en    (fifo_wr_en),
  .i_wr_data  (m_axi_rdata),
  .o_wr_full  (fifo_wr_full),
  .i_rd_en    (fifo_rd_en),
  .o_rd_data  (o_core_a_row),
  .o_rd_empty (fifo_rd_empty)
);

assign ctrl_i_cmd_start    = reg_start_not_work;
assign ctrl_i_cmd_addr     = (reg_reading_a_not_b ? reg_cmd_addr_a   : reg_cmd_addr_b);
assign ctrl_i_cmd_num_rows = (reg_reading_a_not_b ? reg_cmd_num_rows : ARR_SIZE      );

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

  .i_ctrl_cmd_start         (ctrl_i_cmd_start),
  .i_ctrl_cmd_addr          (ctrl_i_cmd_addr),
  .i_ctrl_cmd_num_rows      (ctrl_i_cmd_num_rows),
  .o_all_ax_issued          (ctrl_o_all_ar_issued),

  .i_axready                (m_axi_arready),
  .o_axvalid                (m_axi_arvalid),
  .o_axaddr                 (m_axi_araddr),
  .o_axid                   (m_axi_arid),
  .o_axburst                (m_axi_arburst),
  .o_axsize                 (m_axi_arsize),
  .o_axlen                  (m_axi_arlen),

  .o_promised_x_beats       (ctrl_o_promised_r_beats),
  .i_guaranteed_new_x_beats (ctrl_i_guaranteed_new_r_beats),
  .o_ax_fire_cntr           (ctrl_o_ar_fire_cntr)
);

always_ff @(posedge clk) begin
  if (!rst_n || o_cmd_done) begin
    reg_cmd_valid    <= 1'b0;
  end else if (i_cmd_start) begin
    reg_cmd_valid    <= 1'b1;
    reg_cmd_addr_a   <= i_cmd_addr_a;
    reg_cmd_addr_b   <= i_cmd_addr_b;
    reg_cmd_num_rows <= i_cmd_num_rows;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n || i_cmd_start) begin
    reg_reading_a_not_b <= 1'b0;
  end else if (reading_last_b_row) begin
    reg_reading_a_not_b <= 1'b1;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_start_not_work <= 1'b0;
  end else begin
    if (i_cmd_start || reading_last_b_row)
      reg_start_not_work <= 1'b1;
    else if (reg_start_not_work)
      reg_start_not_work <= 1'b0;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_load_b_active <= 1'b0;
  end else if (reg_cmd_valid) begin
    if (reading_last_b_row)
      reg_load_b_active <= 1'b1;
    else if (loading_last_b_row)
      reg_load_b_active <= 1'b0;
  end
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_cur_b_row_idx <= '0;
  end else if (~reg_reading_a_not_b) begin
    if (reg_start_not_work)
      reg_cur_b_row_idx <= '0;
    else if (r_fire) begin
      reg_cur_b_row_idx <= reg_cur_b_row_idx + 'd1;
    end
  end else if (reg_load_b_active) begin
    if (reg_start_not_work)
      reg_cur_b_row_idx <= CUR_ROW_IDX_W'(ARR_SIZE-'d1);
    else if (core_b_fire)
      reg_cur_b_row_idx <= reg_cur_b_row_idx - 'd1;
  end
end

assign reading_last_b_row = ~reg_reading_a_not_b && (reg_cur_b_row_idx == CUR_ROW_IDX_W'(ARR_SIZE-1)) && r_fire;
assign loading_last_b_row =  reg_load_b_active   && (reg_cur_b_row_idx == '0)                         && core_b_fire;

assign o_core_b_row_vld = reg_cmd_valid && reg_load_b_active && ~reg_start_not_work;

always_ff @(posedge clk) begin
  if (~reg_reading_a_not_b && r_fire)
    buffer_b_matrix[reg_cur_b_row_idx] <= m_axi_rdata;
end

assign o_core_b_row = buffer_b_matrix[reg_cur_b_row_idx];

always_ff @(posedge clk) begin
  if (!rst_n || i_cmd_start) begin
    core_a_fire_cntr <= '0;
  end else begin
    if (core_a_fire)
      core_a_fire_cntr <= core_a_fire_cntr + 'd1;
  end
end

assign ctrl_i_guaranteed_new_r_beats = (reg_reading_a_not_b ? (FIFO_DEPTH + core_a_fire_cntr) : ARR_SIZE) - ctrl_o_promised_r_beats;

assign o_cmd_done = reg_cmd_valid && ctrl_o_all_ar_issued && (core_a_fire_cntr == reg_cmd_num_rows);

always_ff @(posedge clk) begin
  if (!rst_n || i_cmd_start) begin
    reg_rresp_err_a <= 1'b0;
    reg_rresp_err_b <= 1'b0;
  end else begin
    reg_rresp_err_a <= reg_rresp_err_a || (r_fire && (m_axi_rresp != AXI_RRESP_OKAY) &&  reg_reading_a_not_b);
    reg_rresp_err_b <= reg_rresp_err_b || (r_fire && (m_axi_rresp != AXI_RRESP_OKAY) && ~reg_reading_a_not_b);
  end
end

assign o_cmd_resp = ({`CMD_RESP_W{reg_rresp_err_a}} & `CMD_RESP_ERR_RD_A)
                  | ({`CMD_RESP_W{reg_rresp_err_b}} & `CMD_RESP_ERR_RD_B);

endmodule
