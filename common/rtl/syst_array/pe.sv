module pe #(
  parameter DATA_W = 16
) (
  input  logic clk,

  input  logic [DATA_W-1:0] i_a,
  input  logic              i_a_vld,

  input  logic [DATA_W-1:0] i_up,
  input  logic              i_up_vld,

  input  logic              i_shift_vld,
  output logic              o_shift_vld,

  output logic [DATA_W-1:0] o_a,
  output logic              o_a_vld,

  output logic [DATA_W-1:0] o_dn,
  output logic              o_dn_vld
);

logic [DATA_W-1:0] reg_a;
logic              reg_a_vld;
logic [DATA_W-1:0] reg_psum;
logic              reg_psum_vld;
logic              reg_shift_vld;
logic [DATA_W-1:0] reg_b;

always_ff @(posedge clk) begin
  reg_a         <= i_a;
  reg_a_vld     <= i_a_vld;

  reg_shift_vld <= i_shift_vld; 
end

always_ff @(posedge clk) begin
  if (reg_shift_vld) begin
    reg_b <= i_up;
  end
end

always_ff @(posedge clk) begin
  reg_psum_vld <= i_a_vld && i_up_vld;
end

always_ff @(posedge clk) begin
  reg_psum <= i_a * reg_b + i_up;
end

assign o_a     = reg_a;
assign o_a_vld = reg_a_vld;

assign o_shift_vld = reg_shift_vld;
assign o_dn_vld    = reg_psum_vld;

assign o_dn = (reg_shift_vld ? reg_b : reg_psum);

endmodule
