.DEFAULT_GOAL := run
.PHONY: build run waves clean

VERILATOR ?= verilator
VERILATOR_FLAGS := --timescale 1ns/1ps --trace-fst --trace-structs
VERILATOR_FLAGS += $(EXTRA_VERILATOR_COMPILE_ARGS)

BUILD_DIR := $(PROJECT_ROOT)/work/verilator/$(TASK_NAME)
WAVES_FILE := $(BUILD_DIR)/waves.fst
INCS := $(addprefix -I,$(RTL_INCS) $(TB_INCS))

build:
	@mkdir -p "$(BUILD_DIR)"
	$(VERILATOR) --binary -j 0 $(VERILATOR_FLAGS) \
		--top-module $(TOP_MODULE_NAME) --Mdir "$(BUILD_DIR)/obj" \
		-o "$(BUILD_DIR)/sim" $(RTL_SRCS) $(TB_SRCS) $(INCS)

run: build
	cd "$(BUILD_DIR)" && ./sim "+WAVES_FILE=$(WAVES_FILE)" $(EXTRA_SIM_PLUSARGS)

waves:
	gtkwave "$(WAVES_FILE)"

clean:
	$(RM) -r -- "$(BUILD_DIR)"
