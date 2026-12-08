.DEFAULT_GOAL := run
.PHONY: build run waves clean

BUILD_DIR := $(PROJECT_ROOT)/work/cocotb/$(TASK_NAME)
WAVES_FILE := $(BUILD_DIR)/waves.fst

export TOPLEVEL_LANG := verilog
export COCOTB_TOPLEVEL := $(TOP_MODULE_NAME)
export COCOTB_TEST_MODULES
export COCOTB_PLUSARGS := $(EXTRA_SIM_PLUSARGS)
export VERILOG_SOURCES := $(RTL_SRCS)
export VERILOG_INCLUDE_DIRS := $(RTL_INCS)
export CUSTOM_COMPILE_DEPS := $(TASK_MAKEFILE) $(abspath $(lastword $(MAKEFILE_LIST)))
export PYTHONPATH := $(TASK_COCOTB_DIR):$(COMMON_DIR)/tb/cocotb$(if $(PYTHONPATH),:$(PYTHONPATH))
export PYTHONDONTWRITEBYTECODE := 1
export COMPILE_ARGS := --trace-fst --trace-structs $(EXTRA_VERILATOR_COMPILE_ARGS)
export SIM_ARGS := --trace --trace-file waves.fst

COCOTB_MAKEFILES = $(or $(shell cocotb-config --makefiles 2>/dev/null),$(error cocotb-config not found. Activate .venv and install requirements.txt))
COCOTB_MAKE = $(MAKE) -C "$(BUILD_DIR)" -f "$(COCOTB_MAKEFILES)/Makefile.sim" \
	SIM=verilator SIM_BUILD=sim_build COCOTB_RESULTS_FILE=results.xml

build:
	@mkdir -p "$(BUILD_DIR)"
	+$(COCOTB_MAKE) sim_build/Vtop

run: build
	+$(COCOTB_MAKE) sim

waves:
	gtkwave "$(WAVES_FILE)"

clean:
	$(RM) -r -- "$(BUILD_DIR)"
