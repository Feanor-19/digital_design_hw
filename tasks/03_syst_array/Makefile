TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common
TASK_COCOTB_DIR := $(TASK_DIR)/cocotb

COMMON_RTL_SYST_DIR := $(COMMON_DIR)/rtl/syst_array
COMMON_RTL_MISC_DIR := $(COMMON_DIR)/rtl/misc

TOP_MODULE_NAME := syst_array_core_rv
RTL_SRCS := $(COMMON_RTL_SYST_DIR)/syst_array_core_rv.sv \
            $(COMMON_RTL_SYST_DIR)/syst_array_core.sv \
            $(COMMON_RTL_SYST_DIR)/pe.sv \
            $(COMMON_RTL_MISC_DIR)/fifo.sv \
            $(COMMON_RTL_MISC_DIR)/up_dn_cntr.sv \
            $(COMMON_RTL_MISC_DIR)/delay_ff.sv
COCOTB_TEST_MODULES := test_syst_array_rv

export DATA_W   ?= 16
export ARR_SIZE ?= 4
EXTRA_VERILATOR_COMPILE_ARGS := -GDATA_W=$(DATA_W) -GARR_SIZE=$(ARR_SIZE)

include $(COMMON_DIR)/mk/cocotb.mk
