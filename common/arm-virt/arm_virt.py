"""CLI used by common/mk/arm-virt.mk."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import math
import re
import shutil
import subprocess
import sys

from buildlib import PROJECT, WORK, Error, lock
from build import busybox, firmware, kernel, module, qemu, user_program
from doctor import cross_compiler, doctor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("goal", choices=["doctor", "build", "run", "smoke", "dtb", "clean"])
    parser.add_argument("--task", type=Path, required=True)
    parser.add_argument("--guest", choices=["baremetal", "linux"])
    parser.add_argument("--profile", default="base")
    parser.add_argument("--cross")
    parser.add_argument("--hostcc", default="gcc")
    parser.add_argument("--hostcxx", default="g++")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--ram", default="128M")
    parser.add_argument("--timeout", type=float, default=45)
    for name in ("firmware", "module-dir", "module-name", "user-src", "user-name"):
        parser.add_argument("--" + name, default="")
    args = parser.parse_args()
    task = args.task.resolve()
    out = WORK / task.name
    if (task.parent != PROJECT / "tasks" or not (task / "Makefile").is_file()
            or task.name in ("shared", "locks") or out.resolve() != out
            or (args.goal == "clean" and task != Path.cwd().resolve())):
        raise Error(f"Invalid task output path: {out}")
    print(f"{task.name}: ARM virt infrastructure only ({args.goal})", flush=True)
    if args.goal == "doctor":
        return doctor(args)
    with lock("task-" + task.name), ExitStack() as locks:
        if args.goal == "clean":
            if out.exists():
                shutil.rmtree(out)
            return
        if args.jobs < 1:
            raise Error("JOBS must be positive")
        if not re.fullmatch(r"[1-9][0-9]*[MG]?", args.ram):
            raise Error("RAM must be a positive QEMU size, e.g. 128M")
        if args.timeout <= 0 or not math.isfinite(args.timeout):
            raise Error("TIMEOUT must be a positive number of seconds")
        for src, name, pattern in ((args.module_dir, args.module_name, r"[\w][\w-]*"),
                                   (args.user_src, args.user_name, r"[\w][\w.-]*")):
            if bool(src) != bool(name) or (name and not re.fullmatch(pattern, name, re.ASCII)):
                raise Error("Each module or program requires a source and a simple output name")
        tool = None if args.goal == "dtb" else cross_compiler(args.cross)
        binary = qemu(args, locks)
        out.mkdir(parents=True, exist_ok=True)
        if args.goal == "dtb":
            from runner import dump_dtb
            return dump_dtb(binary, args, out)
        if args.guest == "baremetal":
            image = firmware(args, out, tool)
        else:
            from rootfs import initramfs
            kernel_state = kernel(args, locks, tool)
            busybox(args, locks, tool)
            ko = module(args, out, kernel_state, tool) if args.module_dir else None
            program = user_program(args, out, tool) if args.user_src else None
            image = initramfs(task, out, kernel_state, ko, program)
        if args.goal != "build":
            from runner import launch
            launch(binary, image, args, out)


if __name__ == "__main__":
    try:
        main()
    except (Error, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"ARM virt: {exc}")
