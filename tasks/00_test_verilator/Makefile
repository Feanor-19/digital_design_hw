TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common

TOP_MODULE_NAME := tb
RTL_SRCS := $(COMMON_DIR)/rtl/misc/cntr.sv
TB_SRCS := $(TASK_DIR)/tb/tb.sv
TB_INCS := $(COMMON_DIR)/tb

EXTRA_VERILATOR_COMPILE_ARGS := 

include $(COMMON_DIR)/mk/verilator.mk
