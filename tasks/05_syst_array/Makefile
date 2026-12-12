TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common
TASK_COCOTB_DIR := $(TASK_DIR)/cocotb

COMMON_RTL_SYST_DIR := $(COMMON_DIR)/rtl/syst_array
COMMON_RTL_MISC_DIR := $(COMMON_DIR)/rtl/misc

TOP_MODULE_NAME := axi4_master_top_tb
RTL_SRCS := $(TASK_COCOTB_DIR)/axi4_master_top_tb.sv \
            $(COMMON_RTL_SYST_DIR)/syst_array_pkg.sv \
            $(COMMON_RTL_SYST_DIR)/axi4_master_top.sv \
            $(COMMON_RTL_SYST_DIR)/axi4_master_rd.sv \
            $(COMMON_RTL_SYST_DIR)/axi4_master_wr.sv \
            $(COMMON_RTL_SYST_DIR)/axi4_addr_ctrl.sv \
            $(COMMON_RTL_SYST_DIR)/syst_array_core_rv.sv \
            $(COMMON_RTL_SYST_DIR)/syst_array_core.sv \
            $(COMMON_RTL_SYST_DIR)/pe.sv \
            $(COMMON_RTL_MISC_DIR)/fifo.sv \
            $(COMMON_RTL_MISC_DIR)/up_dn_cntr.sv \
            $(COMMON_RTL_MISC_DIR)/delay_ff.sv
RTL_INCS := $(COMMON_RTL_SYST_DIR)
COCOTB_TEST_MODULES := test_axi4_master_top

ARR_SIZE                 ?= 4
ARR_DATA_W               ?= 16
ADDR_W                   ?= 32
NUM_ROWS_W               ?= 8
AXI_ID_W                 ?= 6
LOG2_MAX_BURST_LEN       ?= 4
LOG2_EXTRA_RD_FIFO_DEPTH ?= 0
LOG2_EXTRA_WR_FIFO_DEPTH ?= 0

EXTRA_VERILATOR_COMPILE_ARGS := -Wno-fatal \
    -GARR_SIZE=$(ARR_SIZE) -GARR_DATA_W=$(ARR_DATA_W) \
    -GADDR_W=$(ADDR_W) -GNUM_ROWS_W=$(NUM_ROWS_W) -GAXI_ID_W=$(AXI_ID_W) \
    -GLOG2_MAX_BURST_LEN=$(LOG2_MAX_BURST_LEN) \
    -GLOG2_EXTRA_RD_FIFO_DEPTH=$(LOG2_EXTRA_RD_FIFO_DEPTH) \
    -GLOG2_EXTRA_WR_FIFO_DEPTH=$(LOG2_EXTRA_WR_FIFO_DEPTH)

# cocotb's build dependencies do not track changes to -G options.
CONFIG := $(ARR_SIZE)x$(ARR_DATA_W)-a$(ADDR_W)-r$(NUM_ROWS_W)-id$(AXI_ID_W)
CONFIG := $(CONFIG)-b$(LOG2_MAX_BURST_LEN)-fifo$(LOG2_EXTRA_RD_FIFO_DEPTH)x$(LOG2_EXTRA_WR_FIFO_DEPTH)
ifneq ($(CONFIG),4x16-a32-r8-id1-b4-fifo0x0)
TASK_NAME := $(TASK_NAME)_$(CONFIG)
endif

include $(COMMON_DIR)/mk/cocotb.mk
