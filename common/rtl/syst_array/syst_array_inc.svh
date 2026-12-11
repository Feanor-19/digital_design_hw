`ifndef SYST_ARRAY_INC_SVH
`define SYST_ARRAY_INC_SVH

`define CMD_RESP_W 3

`define CMD_RESP_OKAY     `CMD_RESP_W'('b000)
`define CMD_RESP_ERR_RD_A `CMD_RESP_W'('b001)
`define CMD_RESP_ERR_RD_B `CMD_RESP_W'('b010)
`define CMD_RESP_ERR_WR_C `CMD_RESP_W'('b100)

`endif
