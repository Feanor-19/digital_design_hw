module csr_regblock
  import syst_array_pkg::*;
#(
  parameter AXI_ADDR_W = 32,
  parameter NUM_ROWS_W = 8,
  parameter ARR_SIZE   = 4
) (
  input  logic clk,
  input  logic rst_n,

  input  logic [AXI_ADDR_W-1:0] i_csr_rd_addr,
  input  logic                  i_csr_rd_en,
  output logic [REG_DATA_W-1:0] o_csr_rd_data,
  output logic                  o_csr_rd_okay,

  input  logic [AXI_ADDR_W-1:0] i_csr_wr_addr,
  input  logic [REG_DATA_W-1:0] i_csr_wr_data,
  input  logic [REG_STRB_W-1:0] i_csr_wr_strb,
  input  logic                  i_csr_wr_en,
  output logic                  o_csr_wr_okay,

  output logic [AXI_ADDR_W-1:0] o_addr_a,
  output logic [AXI_ADDR_W-1:0] o_addr_b,
  output logic [AXI_ADDR_W-1:0] o_addr_c,
  output logic [NUM_ROWS_W-1:0] o_num_rows,

  output logic                  o_event_start,

  input  logic                  i_state_busy,
  input  logic                  i_state_done,
  input  logic [CMD_RESP_W-1:0] i_state_resp
);

typedef logic [REG_DATA_W-1:0] reg_data_t;

logic [REG_ADDR_W-1:0] local_reg_addr_rd;
logic [REG_ADDR_W-1:0] local_reg_addr_wr;

reg_data_t csr_rd_data;
logic      csr_rd_okay;
logic      csr_wr_okay;

reg_data_t reg_csr_rd_data;
logic      reg_csr_rd_okay;
logic      reg_csr_wr_okay;

reg_data_t reg_addr_a;
reg_data_t reg_addr_b;
reg_data_t reg_addr_c;
reg_data_t reg_num_rows;

logic reg_event_start;

reg_data_t state_status;
reg_data_t hw_config;

reg_data_t wr_mask;

for (genvar b = 0; b < REG_STRB_W; b++) begin : gen_wr_mask
  assign wr_mask[b*8 +: 8] = {8{i_csr_wr_strb[b]}};
end

assign o_addr_a = reg_addr_a[ADDR_A_VALUE_LSB +: ADDR_A_VALUE_W];
assign o_addr_b = reg_addr_b[ADDR_B_VALUE_LSB +: ADDR_B_VALUE_W];
assign o_addr_c = reg_addr_c[ADDR_C_VALUE_LSB +: ADDR_C_VALUE_W];

assign o_num_rows = NUM_ROWS_W'(reg_num_rows[NUM_ROWS_VALUE_LSB +: NUM_ROWS_VALUE_W]);

assign local_reg_addr_rd = REG_ADDR_W'(i_csr_rd_addr);
assign local_reg_addr_wr = REG_ADDR_W'(i_csr_wr_addr);

always_comb begin
  state_status = '0;
  
  state_status[STATUS_RESP_LSB +: STATUS_RESP_W] = i_state_resp;
  state_status[STATUS_BUSY_LSB +: STATUS_BUSY_W] = i_state_busy;
  state_status[STATUS_DONE_LSB +: STATUS_DONE_W] = i_state_done;
end

always_comb begin
  hw_config = '0;

  hw_config[HW_CONFIG_ARR_SIZE_LSB +: HW_CONFIG_ARR_SIZE_W] = HW_CONFIG_ARR_SIZE_W'(ARR_SIZE);
  hw_config[HW_CONFIG_MAX_NUM_ROWS_LSB +: HW_CONFIG_MAX_NUM_ROWS_W] = HW_CONFIG_MAX_NUM_ROWS_W'(2 ** NUM_ROWS_W - 1);
end

always_comb begin
  csr_rd_data = '0;
  csr_rd_okay = 1'b0;

  if (i_csr_rd_en) begin
    csr_rd_okay = 1'b1;

    case (local_reg_addr_rd)
      REG_ADDR_W'(STATUS_OFFSET):
        csr_rd_data = state_status;

      REG_ADDR_W'(HW_CONFIG_OFFSET):
        csr_rd_data = hw_config;

      REG_ADDR_W'(ADDR_A_OFFSET):
        csr_rd_data = reg_addr_a;

      REG_ADDR_W'(ADDR_B_OFFSET):
        csr_rd_data = reg_addr_b;

      REG_ADDR_W'(ADDR_C_OFFSET):
        csr_rd_data = reg_addr_c;

      REG_ADDR_W'(NUM_ROWS_OFFSET):
        csr_rd_data = reg_num_rows;

      default:
        csr_rd_okay = 1'b0;

    endcase
  end
end

always_ff @(posedge clk) begin
  reg_csr_rd_data <= csr_rd_data;
  reg_csr_rd_okay <= csr_rd_okay;  
  reg_csr_wr_okay <= csr_wr_okay;
end

assign o_csr_rd_data = reg_csr_rd_data;
assign o_csr_rd_okay = reg_csr_rd_okay;
assign o_csr_wr_okay = reg_csr_wr_okay;

always_comb begin
  csr_wr_okay = 1'b0;

  if (i_csr_wr_en) begin
    case (local_reg_addr_wr)
      REG_ADDR_W'(CTRL_OFFSET),
      REG_ADDR_W'(ADDR_A_OFFSET),
      REG_ADDR_W'(ADDR_B_OFFSET),
      REG_ADDR_W'(ADDR_C_OFFSET),
      REG_ADDR_W'(NUM_ROWS_OFFSET):
        csr_wr_okay = 1'b1;

      default:
        csr_wr_okay = 1'b0;
    endcase
  end
end

function automatic reg_data_t masked_write(
  input reg_data_t old_data,
  input reg_data_t new_data,
  input reg_data_t strb_mask,
  input reg_data_t sw_mask
);
  reg_data_t mask;

  mask = strb_mask & sw_mask;

  return (old_data & ~mask) | (new_data & mask);
endfunction

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_addr_a   <= '0;
    reg_addr_b   <= '0;
    reg_addr_c   <= '0;
    reg_num_rows <= '0;
  end else if (i_csr_wr_en && csr_wr_okay) begin
    case (local_reg_addr_wr)
      REG_ADDR_W'(ADDR_A_OFFSET):
        reg_addr_a   <= masked_write(reg_addr_a,   i_csr_wr_data, wr_mask, ADDR_A_SW_MASK);

      REG_ADDR_W'(ADDR_B_OFFSET):
        reg_addr_b   <= masked_write(reg_addr_b,   i_csr_wr_data, wr_mask, ADDR_B_SW_MASK);

      REG_ADDR_W'(ADDR_C_OFFSET):
        reg_addr_c   <= masked_write(reg_addr_c,   i_csr_wr_data, wr_mask, ADDR_C_SW_MASK);

      REG_ADDR_W'(NUM_ROWS_OFFSET):
        reg_num_rows <= masked_write(reg_num_rows, i_csr_wr_data, wr_mask, NUM_ROWS_SW_MASK);
      
      default: begin end
    endcase
  end
end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    reg_event_start <= 1'b0;
  end else begin
    if (i_csr_wr_en && (local_reg_addr_wr == REG_ADDR_W'(CTRL_OFFSET)))
      reg_event_start <= i_csr_wr_data[CTRL_START_BITPOS] & wr_mask[CTRL_START_BITPOS];
    else
      reg_event_start <= 1'b0;
  end
end

assign o_event_start = reg_event_start;

endmodule
