TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common
TASK_COCOTB_DIR := $(TASK_DIR)/cocotb

TOP_MODULE_NAME := cntr
RTL_SRCS := $(COMMON_DIR)/rtl/misc/cntr.sv
COCOTB_TEST_MODULES := tb

EXTRA_VERILATOR_COMPILE_ARGS := -GWIDTH=3

include $(COMMON_DIR)/mk/cocotb.mk
