package syst_array_pkg;

  // CMD_RESP definitions

  localparam CMD_RESP_W = 3; 

  localparam CMD_RESP_OKAY     = CMD_RESP_W'('b000);
  localparam CMD_RESP_ERR_RD_A = CMD_RESP_W'('b001);
  localparam CMD_RESP_ERR_RD_B = CMD_RESP_W'('b010);
  localparam CMD_RESP_ERR_WR_C = CMD_RESP_W'('b100);

  // Register offsets (byte addressing)

  localparam REG_ADDR_W = 5;
  localparam REG_DATA_W = 32;
  localparam REG_STRB_W = REG_DATA_W / 8;

  localparam CTRL_OFFSET      = REG_ADDR_W'('h00);
  localparam STATUS_OFFSET    = REG_ADDR_W'('h04);
  localparam HW_CONFIG_OFFSET = REG_ADDR_W'('h08);
  localparam ADDR_A_OFFSET    = REG_ADDR_W'('h0C);
  localparam ADDR_B_OFFSET    = REG_ADDR_W'('h10);
  localparam ADDR_C_OFFSET    = REG_ADDR_W'('h14);
  localparam NUM_ROWS_OFFSET  = REG_ADDR_W'('h18);

  // CTRL fields (events)

  localparam int unsigned CTRL_START_BITPOS = 0;

  // STATUS fields

  localparam int unsigned STATUS_RESP_LSB = 0;
  localparam int unsigned STATUS_RESP_W   = 3;

  localparam int unsigned STATUS_BUSY_LSB = 8;
  localparam int unsigned STATUS_BUSY_W   = 1;

  localparam int unsigned STATUS_DONE_LSB = 9;
  localparam int unsigned STATUS_DONE_W   = 1;

  // HW_CONFIG fields

  localparam int unsigned HW_CONFIG_ARR_SIZE_LSB = 0;
  localparam int unsigned HW_CONFIG_ARR_SIZE_W   = 8;

  localparam int unsigned HW_CONFIG_MAX_NUM_ROWS_LSB = 16;
  localparam int unsigned HW_CONFIG_MAX_NUM_ROWS_W   = 16;

  // ADDR_A fields

  localparam int unsigned ADDR_A_VALUE_LSB = 0;
  localparam int unsigned ADDR_A_VALUE_W   = 32;

  // ADDR_B fields

  localparam int unsigned ADDR_B_VALUE_LSB = 0;
  localparam int unsigned ADDR_B_VALUE_W   = 32;

  // ADDR_C fields

  localparam int unsigned ADDR_C_VALUE_LSB = 0;
  localparam int unsigned ADDR_C_VALUE_W   = 32;

  // NUM_ROWS fields

  localparam int unsigned NUM_ROWS_VALUE_LSB = 0;
  localparam int unsigned NUM_ROWS_VALUE_W   = 16;

  // Software write masks

  localparam ADDR_A_SW_MASK   = 32'hFFFF_FFFF;
  localparam ADDR_B_SW_MASK   = 32'hFFFF_FFFF;
  localparam ADDR_C_SW_MASK   = 32'hFFFF_FFFF;
  localparam NUM_ROWS_SW_MASK = 32'h0000_FFFF;

endpackage
