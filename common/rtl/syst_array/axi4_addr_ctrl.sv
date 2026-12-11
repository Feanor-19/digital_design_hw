module axi4_addr_ctrl #(
  parameter ARR_DATA_W            = 16,
  parameter ARR_SIZE              = 4,
  parameter ADDR_W                = 32,
  parameter NUM_ROWS_W            = 8,
  parameter AXI_ID_W              = 6,
  parameter LOG2_MAX_BURST_LEN    = 4,

  localparam AXI_DATA_W = ARR_DATA_W * ARR_SIZE,

  localparam AX_FIRE_CNTR_W = ((NUM_ROWS_W <= LOG2_MAX_BURST_LEN) ? 1 : (NUM_ROWS_W - LOG2_MAX_BURST_LEN + 1))
) (
  input  logic clk,
  input  logic rst_n,

  input  logic                      i_ctrl_cmd_start,
  input  logic [ADDR_W-1:0]         i_ctrl_cmd_addr,
  input  logic [NUM_ROWS_W-1:0]     i_ctrl_cmd_num_rows,
  output logic                      o_all_ax_issued,

  input  logic                      i_axready,
  output logic                      o_axvalid,
  output logic [ADDR_W-1:0]         o_axaddr,
  output logic [AXI_ID_W-1:0]       o_axid,
  output logic [1:0]                o_axburst,
  output logic [2:0]                o_axsize,
  output logic [3:0]                o_axlen,

  output logic [NUM_ROWS_W-1:0]     o_promised_x_beats,
  input  logic [NUM_ROWS_W-1:0]     i_guaranteed_new_x_beats, //NOTE: "new" means "not yet promised"

  output logic [AX_FIRE_CNTR_W-1:0] o_ax_fire_cntr
);

localparam MAX_BURST_LEN = 2 ** LOG2_MAX_BURST_LEN;
localparam NEXT_BURST_LEN_W = LOG2_MAX_BURST_LEN + 1;

logic ax_fire;

logic [AX_FIRE_CNTR_W-1:0] ax_fire_cntr;

logic                  reg_ctrl_cmd_vaild;
logic [ADDR_W-1:0]     reg_ctrl_cmd_addr;
logic [NUM_ROWS_W-1:0] reg_ctrl_cmd_num_rows;

logic [NUM_ROWS_W-1:0]       promised_x_beats;
logic [NEXT_BURST_LEN_W-1:0] next_burst_len;

logic is_next_ax_fire_last;
logic reg_all_ax_issued;

assign ax_fire = o_axvalid && i_axready;

always_ff @(posedge clk) begin
  if (!rst_n || i_ctrl_cmd_start) begin
    ax_fire_cntr <= '0;
  end else begin
    if (ax_fire) ax_fire_cntr <= ax_fire_cntr + 'd1;
  end
end

assign o_ax_fire_cntr = ax_fire_cntr;

always_ff @(posedge clk) begin
  if (!rst_n || i_ctrl_cmd_start) begin
    reg_all_ax_issued <= 1'b0;
  end else begin
    if (is_next_ax_fire_last && ax_fire) 
      reg_all_ax_issued <= 1'b1;
  end
end

assign o_all_ax_issued = reg_all_ax_issued;

always_ff @(posedge clk) begin
  if (!rst_n || (reg_ctrl_cmd_vaild && reg_all_ax_issued)) begin
    reg_ctrl_cmd_vaild    <= '0;
  end else if (i_ctrl_cmd_start) begin
    reg_ctrl_cmd_vaild    <= 1'b1;
    reg_ctrl_cmd_addr     <= i_ctrl_cmd_addr;
    reg_ctrl_cmd_num_rows <= i_ctrl_cmd_num_rows;
  end
end

assign promised_x_beats = (reg_all_ax_issued ? reg_ctrl_cmd_num_rows : NUM_ROWS_W'(ax_fire_cntr) << LOG2_MAX_BURST_LEN);

assign is_next_ax_fire_last = ((reg_ctrl_cmd_num_rows - promised_x_beats) <= MAX_BURST_LEN);

assign next_burst_len = (is_next_ax_fire_last ? NEXT_BURST_LEN_W'(reg_ctrl_cmd_num_rows - promised_x_beats) : MAX_BURST_LEN);

assign o_axvalid = reg_ctrl_cmd_vaild && ~reg_all_ax_issued && (i_guaranteed_new_x_beats >= NUM_ROWS_W'(next_burst_len));

assign o_axaddr  = reg_ctrl_cmd_addr + ADDR_W'(promised_x_beats << $clog2(AXI_DATA_W/8));
assign o_axid    = AXI_ID_W'(0);
assign o_axburst = 2'd1; // INCR
assign o_axsize  = 3'($clog2(AXI_DATA_W/8));
assign o_axlen   = 4'(next_burst_len - 'd1);

assign o_promised_x_beats = promised_x_beats;

endmodule
