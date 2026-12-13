# Digital Design Homework

See the [systolic array module contracts](docs/syst_array/README.md).

## Setup

Install GNU Make, a C++ compiler, and Verilator 5.036 or newer. Install GTKWave
if you want to view waveforms.

For cocotb tasks, install Python 3 and set up a virtual environment from the
repository root. Activate it before running a cocotb task.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run an RTL task

From the task's directory under `tasks/`, use the following commands.

| Command | Action |
| --- | --- |
| `make` or `make run` | Build and run the test |
| `make build` | Build the simulator only |
| `make waves` | Open the waveform from the last run |
| `make clean` | Remove the task's build artifacts |

Build artifacts are stored under `work/`.

## ARM virt tasks

From an ARM task directory, use `make doctor` to check the toolchain and
`make run` to boot the guest on the serial console. Each task README lists
its guest inputs and smoke command. [ARM virt build and guest guide](docs/arm-virt.md)

## Misc notes

- Synchronous reset is used for control logic in accordance with AMD/Xilinx recommendations for Zynq-7000 SoCs (UG949, “Synchronous Reset vs. Asynchronous Reset”).
