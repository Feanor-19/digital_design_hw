package syst_array_pkg;

localparam CMD_RESP_W = 3; 

localparam CMD_RESP_OKAY     = CMD_RESP_W'('b000);
localparam CMD_RESP_ERR_RD_A = CMD_RESP_W'('b001);
localparam CMD_RESP_ERR_RD_B = CMD_RESP_W'('b010);
localparam CMD_RESP_ERR_WR_C = CMD_RESP_W'('b100);

endpackage
