module delay_ff #(
  parameter DELAY_CYCLES = 1,
  parameter WIDTH        = 1
) (
  input  logic clk,
  
  input  logic [WIDTH-1:0] i_d,
  output logic [WIDTH-1:0] o_q
);

if (DELAY_CYCLES == 0) begin: g_zero_delay
  logic unused;
  assign unused = clk;

  assign o_q = i_d;
end else begin: g_delay
  logic [WIDTH-1:0] q [DELAY_CYCLES+1];

  assign q[0] = i_d;

  for (genvar i = 0; i < DELAY_CYCLES; i++) begin: g_ff

    always_ff @(posedge clk) begin
      q[i+1] <= q[i];
    end

  end

  assign o_q = q[DELAY_CYCLES];
end

endmodule
