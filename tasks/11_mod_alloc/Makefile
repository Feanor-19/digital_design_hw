TASK_MAKEFILE := $(abspath $(lastword $(MAKEFILE_LIST)))
TASK_DIR := $(abspath $(dir $(TASK_MAKEFILE)))
TASK_NAME := $(notdir $(TASK_DIR))
PROJECT_ROOT := $(abspath $(TASK_DIR)/../..)
COMMON_DIR := $(PROJECT_ROOT)/common

GUEST := linux
QEMU_PROFILE := base
MODULE_DIR := $(TASK_DIR)/module
MODULE_NAME := mod_alloc
USER_SRC := $(TASK_DIR)/allocctl.c
USER_NAME := allocctl

include $(COMMON_DIR)/mk/arm-virt.mk
