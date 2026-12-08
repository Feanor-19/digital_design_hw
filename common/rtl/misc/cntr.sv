module cntr #(
  parameter WIDTH = 1
) (
  input logic clk,
  input logic rst_n,
  input logic en,

  output logic [WIDTH-1:0] val
);

always_ff @(posedge clk or negedge rst_n) begin
  if (!rst_n) begin
    val <= '0;
  end else if (en) begin
    val <= val + 1'b1;
  end
end

endmodule
