module up_dn_cntr #(
  parameter MAX     = 15,
  parameter RST_VAL = 0,

  localparam WIDTH = $clog2(MAX+1)
) (
  input  logic clk,
  input  logic rst_n,

  input  logic             i_up,
  input  logic             i_dn,
  output logic [WIDTH-1:0] o_val
);

logic [WIDTH-1:0] new_val;

always_comb begin
  if (i_up && ~i_dn && o_val != WIDTH'(MAX)) begin
    new_val = o_val + 1;
  end else if (i_dn && ~i_up && o_val != '0) begin
    new_val = o_val - 1;
  end else begin
    new_val = o_val;
  end

end

always_ff @(posedge clk) begin
  if (!rst_n) begin
    o_val <= WIDTH'(RST_VAL);
  end else begin
    o_val <= new_val;
  end
end

endmodule
