TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common

GUEST := baremetal
QEMU_PROFILE := muldev
FIRMWARE := $(TASK_DIR)/firmware.c

include $(COMMON_DIR)/mk/arm-virt.mk
