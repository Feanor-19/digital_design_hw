module tb;

logic clk;
logic rst_n;

`include "common_tb.svh"

initial begin
  $info("hello");

  rst_n = 1;

  @(negedge clk);

  rst_n = 0;

  repeat (5) @(negedge clk);

  rst_n = 1;

  repeat (100) @(negedge clk);

  $info("goodbye");

  $finish;
end

localparam W = 5;
logic [W-1:0] val;

cntr #(
  .WIDTH(W)
) cntr_inst (
  .clk    (clk),
  .rst_n  (rst_n),

  .en     (1'b1),
  .val    (val)
);

endmodule