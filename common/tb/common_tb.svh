`ifndef COMMON_TB_SVH
`define COMMON_TB_SVH

initial begin
  clk = 0;
  forever #1ns clk = ~clk;
end

initial begin
  rst_n = 1;

  @(negedge clk);

  rst_n = 0;

  repeat (5) @(negedge clk);

  rst_n = 1;
end

initial begin
  string waves_file;
  $value$plusargs("WAVES_FILE=%s", waves_file);
  
  if (waves_file == "") 
    waves_file = "dump.fst";
  
  $dumpfile(waves_file);
  $dumpvars(0);
end


`endif
