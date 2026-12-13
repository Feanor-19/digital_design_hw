.DEFAULT_GOAL := run
.PHONY: doctor build run smoke dtb clean

CROSS_COMPILE ?= arm-linux-gnueabi-
RAM ?= 128M
JOBS ?= 4
TIMEOUT ?= 45
HOSTCC ?= gcc
HOSTCXX ?= g++

# Derive the task identity from the including Makefile, even with CLI overrides.
override arm_task := $(abspath $(dir $(firstword $(MAKEFILE_LIST))))
override arm_driver := $(arm_task)/../../common/arm-virt/arm_virt.py
arm_args = --profile "$(QEMU_PROFILE)" --hostcc "$(HOSTCC)" --hostcxx "$(HOSTCXX)"
guest_args = --guest "$(GUEST)" --cross "$(CROSS_COMPILE)"
inputs = --firmware "$(FIRMWARE)" --module-dir "$(MODULE_DIR)" --module-name "$(MODULE_NAME)" \
         --user-src "$(USER_SRC)" --user-name "$(USER_NAME)"

doctor:
	@python3 -B "$(arm_driver)" doctor --task "$(arm_task)" $(arm_args) $(guest_args)

run smoke: memory_arg = --ram "$(RAM)"
smoke: timeout_arg = --timeout "$(TIMEOUT)"
build run smoke:
	@python3 -B "$(arm_driver)" "$@" --task "$(arm_task)" $(arm_args) $(guest_args) \
		$(inputs) --jobs "$(JOBS)" $(memory_arg) $(timeout_arg)

dtb:
	@python3 -B "$(arm_driver)" dtb --task "$(arm_task)" $(arm_args) --jobs "$(JOBS)" --ram "$(RAM)"

clean:
	@python3 -B "$(arm_driver)" clean --task "$(arm_task)"
