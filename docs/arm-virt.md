# ARM virt build and guest guide

Each ARM task Makefile selects a guest with `GUEST` and an emulator with
`QEMU_PROFILE`. The shared Make rules call a Python driver that builds
`qemu-system-arm` for the host, cross-compiles the guest and launches QEMU.
The machine uses TCG, one Cortex-A15 CPU, a PL011 serial console and no NIC.
[Make rules](../common/mk/arm-virt.mk), [Build driver](../common/arm-virt/arm_virt.py)

## Running a guest

Run `make` from an ARM task directory to use its Makefile settings. You can
override them for one invocation. Both examples below use the stock emulator.

```sh
# Boot the shared UART firmware
make run GUEST=baremetal QEMU_PROFILE=base FIRMWARE=../../common/arm-virt/smoke/uart.c

# Boot Linux into a BusyBox shell
make run GUEST=linux QEMU_PROFILE=base
```

Press Ctrl+A, release the keys, then press `x` to quit QEMU. In the Linux
shell, `exit` also powers down the guest.

### Bare metal

`FIRMWARE` names a freestanding C file that defines `main`. The cross-compiler
links it with `start.S` using `virt.ld` to produce `firmware.elf`. Then
`objcopy` produces the raw `firmware.bin` passed to QEMU with `-kernel`.
The firmware starts at `0x40010000`, sets up a stack, clears BSS and calls
`main`. The shared UART probe writes a complete line `INFRA_UART_OK` through
PL011 at `0x09000000`. The bare-metal smoke check waits for that line.
[Startup and linker script](../common/arm-virt/baremetal), [UART probe](../common/arm-virt/smoke/uart.c)

### Linux

`GUEST=linux` builds the ARM kernel with `allnoconfig` and the shared
`linux.config`. It applies `busybox.config` to BusyBox's `defconfig` and
links BusyBox statically. QEMU boots the kernel's `zImage` with a task-local
`initramfs.cpio`. The guest's `/init` mounts the filesystems and starts
either a shell or the smoke checks. A task's optional `rootfs/` directory
adds files to the image at their corresponding guest paths.
[Kernel configuration](../common/arm-virt/linux.config), [BusyBox configuration](../common/arm-virt/busybox.config), [Guest init](../common/arm-virt/rootfs/init)

| Optional Make variables | Guest payload |
| --- | --- |
| `MODULE_DIR`, `MODULE_NAME` | External Kbuild directory and module name without `.ko`. The module is built against the guest kernel. |
| `USER_SRC`, `USER_NAME` | C source and executable name for a statically linked ARM program. |

The image packs these payloads under `/opt/`. The Linux smoke check verifies
the kernel release and architecture, reads PL011's peripheral ID and prints
`INFRA_LINUX_OK` before shutdown. With a user program, the runner expects
`INFRA_USER_OK` from that program. With a module, the guest checks insertion
and removal, looks for `INFRA_PROBE_LOAD` and `INFRA_PROBE_UNLOAD` in the
kernel log and prints `INFRA_MODULE_OK`.
[Linux smoke script](../common/arm-virt/smoke/linux.sh)

## Make commands

Run these in the ARM task directory, or use Make's `-C` option to specify it.

| Command | Effect |
| --- | --- |
| `make doctor` | Check the selected profile, host tools and libraries, cross-compiler and guest ABI offline. |
| `make build` | Build or reuse the selected emulator and guest boot files. |
| `make` or `make run` | Build as needed and boot with the serial console attached to the terminal. |
| `make smoke` | Boot unattended, capture serial output and check the expected lines. A guest error, a missing line or a timeout fails the run. |
| `make dtb` | Build or reuse the emulator, dump its binary device tree (DTB), decode it to text (DTS) and record the monitor's memory map and device hierarchy. |
| `make clean` | Delete the current task's output directory, including its guest images, run logs and device-tree dumps. |

| Make variable | Default | Effect |
| --- | --- | --- |
| `HOSTCC`, `HOSTCXX` | `gcc`, `g++` | Host compilers for the emulator and native build tools. |
| `CROSS_COMPILE` | `arm-linux-gnueabi-` | Prefix for guest GCC and binutils, including the final hyphen. |
| `JOBS` | `4` | Parallel jobs within a build. |
| `RAM` | `128M` | Guest RAM for `run`, `smoke` and `dtb`. |
| `TIMEOUT` | `45` | Seconds allowed for a smoke run, measured from QEMU launch. |

## QEMU profiles

`QEMU_PROFILE=base` builds the unmodified QEMU release. A custom profile
uses its own source tree and host executable. For a profile named `name`,
the build reads two inputs from `common/qemu/name/`.

| Input | Contents |
| --- | --- |
| `integrate.patch` | Changes to existing upstream files. The build checks and applies the patch with `patch -p1 --fuzz=0`. |
| `files/` | New files at paths relative to the upstream QEMU root. The build copies them into the profile's source tree. |

Select the profile in the task Makefile or run `make dtb QEMU_PROFILE=name`
to inspect its machine. Names start with a letter or digit and use letters,
digits, underscores or hyphens. Changing the patch or the list of new files
recreates that profile's source and build trees. Editing a file under
`files/` copies the edit into the source tree and lets Ninja rebuild the
affected targets.
[Profile preparation](../common/arm-virt/sources.py)

## Build outputs

Release URLs and SHA-256 checksums are pinned in the lock file. The build
verifies the required archives on download and on reuse. File locks under
`work/arm-virt/locks/` coordinate concurrent builds.
[Source lock file](../common/arm-virt/sources.lock)

| Directory under `work/arm-virt/` | Contents |
| --- | --- |
| `shared/` | Release archives in `downloads/`, extracted sources in `src/`, the executable in `build/qemu-<profile>/qemu-system-arm` and shared Linux, BusyBox and root filesystem builds in `build/`. |
| `<task>/` | `firmware.elf` and `firmware.bin` for bare metal, or `initramfs.cpio` and optional `mod/` and `user/` products for Linux. |
| `<task>/runs/<timestamp>-<goal>-<profile>-<RAM>/` | The exact QEMU command, QEMU version and `serial.log`. Linux records the kernel configuration hash. Module runs also save guest memory and buddy allocator statistics. |
| `<task>/dtb-<profile>-<RAM>/` | `virt.dtb`, `virt.dts` and `monitor.log` containing `info mtree` (mapped address ranges) and `info qtree` (device instances and buses). |

## Host setup

The reference host is x86-64 Linux. The guest toolchain targets 32-bit ARM
soft-float EABI. On Ubuntu 24.04 these packages cover both guest types and
custom emulator profiles. Run `make doctor` in the build environment.
It uses the `python3` on your `PATH` and checks for `venv`, `pip` and `distlib`.

```sh
sudo apt install build-essential python3-venv python3-pip python3-distlib \
  ninja-build pkg-config libglib2.0-dev zlib1g-dev libfdt-dev curl tar \
  xz-utils patch device-tree-compiler gcc-arm-linux-gnueabi \
  binutils-arm-linux-gnueabi libc6-dev-armel-cross bash findutils coreutils \
  cpio bzip2 bc flex bison perl libelf-dev libssl-dev
```
