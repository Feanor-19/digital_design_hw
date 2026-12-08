TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common
TASK_COCOTB_DIR := $(TASK_DIR)/cocotb

TOP_MODULE_NAME := axis_fifo
RTL_SRCS := $(TASK_DIR)/rtl/axis_fifo.sv \
			$(COMMON_DIR)/rtl/misc/fifo.sv
COCOTB_TEST_MODULES := test_axis_fifo

export LOG2_FIFO_DEPTH ?= 4

EXTRA_VERILATOR_COMPILE_ARGS := -GLOG2_FIFO_DEPTH=$(LOG2_FIFO_DEPTH)

include $(COMMON_DIR)/mk/cocotb.mk
