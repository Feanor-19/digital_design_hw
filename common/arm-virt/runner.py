"""QEMU invocation, serial smoke checks and per-boot evidence."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import selectors
import shlex
import subprocess
import tempfile
import time

from build import KCONFIG, RELEASE, ZIMAGE
from buildlib import CPU, Error, environment, output, run, sha


def machine(qemu, ram, model="virt"):
    return [qemu, "-M", model, "-cpu", CPU, "-smp", "1", "-m", ram, "-nic", "none"]


def record(folder, cmd, filename="command.txt"):
    (folder / filename).write_text(shlex.join(map(str, cmd)) + "\n")


def dump_dtb(qemu, args, out):
    folder = out / f"dtb-{args.profile}-{args.ram}"
    folder.mkdir(exist_ok=True)
    (folder / "qemu-version.txt").write_text(output([qemu, "--version"]) + "\n")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        dtb = Path(tmp) / "virt.dtb"
        cmd = machine(qemu, args.ram, "virt,dumpdtb=" + str(dtb)) + ["-display", "none"]
        record(folder, cmd)
        run(cmd)
        run(["dtc", "-I", "dtb", "-O", "dts", "-o", Path(tmp) / "virt.dts", dtb])
        cmd = machine(qemu, args.ram) + ["-S", "-display", "none", "-serial", "null",
                                         "-monitor", "stdio"]
        record(folder, cmd, "monitor-command.txt")
        with (Path(tmp) / "monitor.log").open("w") as log:
            run(cmd, input="info mtree\ninfo qtree\nquit\n", text=True, stdout=log, timeout=30)
        for name in ("virt.dtb", "virt.dts", "monitor.log"):
            (Path(tmp) / name).replace(folder / name)
    print(f"DTB, DTS and monitor map: {folder}")


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def serial_smoke(cmd, log, timeout, bare):
    deadline = time.monotonic() + timeout
    with log.open("wb") as stream, subprocess.Popen(
            cmd, env=environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        try:
            partial = b""
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0 or not selector.select(left):
                        event = "INFRA_UART_OK" if bare else "guest shutdown"
                        raise Error(f"Guest timed out after {timeout:g}s waiting for {event}; see {log}")
                    block = os.read(child.stdout.fileno(), 65536)
                    if not block:
                        break
                    stream.write(block)
                    stream.flush()
                    if bare:
                        lines = (partial + block).split(b"\n")
                        partial = lines.pop()
                        if any(line.rstrip(b"\r") == b"INFRA_UART_OK" for line in lines):
                            if child.poll() not in (0, None):
                                raise Error(f"QEMU exited with {child.returncode}; see {log}")
                            return
            status = child.wait(timeout=max(0.01, deadline - time.monotonic()))
            if status:
                raise Error(f"QEMU exited with {status}; serial log: {log}")
        finally:
            stop(child)


def guest_records(folder, lines):
    for section in ("CMDLINE", "MEMINFO", "BUDDYINFO"):
        start, end = section + "_BEGIN", section + "_END"
        if start in lines and end in lines:
            rows = lines[lines.index(start) + 1:lines.index(end)]
            (folder / section.lower()).write_text("\n".join(rows) + "\n")
    for line in lines:
        match = re.fullmatch(r"KREL=(\S+) ARCH=(\S+)", line)
        if match:
            (folder / "uname-r").write_text(match[1] + "\n")
            break


def launch(qemu, image, args, out):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    folder = out / "runs" / f"{stamp}-{args.goal}-{args.profile}-{args.ram}"
    folder.mkdir(parents=True)
    log = folder / "serial.log"
    bare = args.guest == "baremetal"
    smoke = args.goal == "smoke"
    cmd = machine(qemu, args.ram)
    expected = ["INFRA_UART_OK"] if bare else ["INFRA_LINUX_OK", "PL011_PID0=0x00000011"]
    if bare:
        cmd += ["-kernel", image]
    else:
        append = "console=ttyAMA0 rdinit=/init panic=1" + (" lab.smoke=1" if smoke else "")
        cmd += ["-kernel", ZIMAGE, "-initrd", image, "-append", append, "-no-reboot"]
        expected += ["KREL=" + RELEASE.read_text().strip() + " ARCH=armv7l"]
        if args.user_src:
            expected.append("INFRA_USER_OK")
        if args.module_dir:
            expected.append("INFRA_MODULE_OK")
        (folder / "config.sha256").write_text(sha(KCONFIG) + "\n")
    if smoke:
        cmd += ["-display", "none", "-monitor", "none", "-serial", "stdio"]
    else:
        cmd += ["-nographic", "-chardev", f"stdio,id=term,mux=on,signal=off,logfile={log}",
                "-serial", "chardev:term", "-mon", "chardev=term,mode=readline"]
    record(folder, cmd)
    (folder / "qemu-version.txt").write_text(output([qemu, "--version"]) + "\n")
    print(f"Serial log: {log}", flush=True)
    try:
        if smoke:
            serial_smoke(cmd, log, args.timeout, bare)
        else:
            run(cmd)
    finally:
        lines = log.read_bytes().decode(errors="replace").splitlines() if log.exists() else []
        if not bare:
            guest_records(folder, lines)
    if smoke:
        for line in lines:
            if re.search(r"^INFRA_FAIL$|Kernel panic|\bOops\b|\bBUG:|Internal error:|insmod:|rmmod:", line):
                raise Error(f"Guest error: {line}; see {log}")
        missing = [line for line in expected if line not in lines]
        if missing:
            raise Error(f"Missing guest marker(s) {', '.join(missing)}; see {log}")
        if args.module_dir:
            for name in ("cmdline", "uname-r", "meminfo", "buddyinfo"):
                if not (folder / name).is_file() or not (folder / name).stat().st_size:
                    raise Error(f"Missing guest diagnostic {name}; see {log}")
        print("\n".join(line for line in lines if line in expected))
