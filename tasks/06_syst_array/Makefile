TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common
TASK_COCOTB_DIR := $(TASK_DIR)/cocotb

SYST_DIR := $(COMMON_DIR)/rtl/syst_array
AXIL_DIR := $(COMMON_DIR)/rtl/axil2reg
TOP_MODULE_NAME := syst_array_ctrl
RTL_SRCS := $(SYST_DIR)/syst_array_pkg.sv \
            $(AXIL_DIR)/axil2reg_rd.sv \
            $(AXIL_DIR)/axil2reg_wr.sv \
            $(AXIL_DIR)/axil2reg.sv \
            $(SYST_DIR)/csr_regblock.sv \
            $(SYST_DIR)/syst_array_ctrl.sv
COCOTB_TEST_MODULES := test_syst_array_ctrl

AXI_ADDR_W ?= 32
NUM_ROWS_W ?= 8
ARR_SIZE   ?= 4
EXTRA_VERILATOR_COMPILE_ARGS := -GAXI_ADDR_W=$(AXI_ADDR_W) \
                                -GNUM_ROWS_W=$(NUM_ROWS_W) -GARR_SIZE=$(ARR_SIZE)

# cocotb's build dependencies do not track changes to -G options.
CONFIG := $(ARR_SIZE)-r$(NUM_ROWS_W)-a$(AXI_ADDR_W)
ifneq ($(CONFIG),4-r8-a32)
TASK_NAME := $(TASK_NAME)_$(CONFIG)
endif

include $(COMMON_DIR)/mk/cocotb.mk
