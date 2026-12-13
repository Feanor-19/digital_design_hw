"""Host QEMU, guest kernel, BusyBox and task-local products."""
import os
from pathlib import Path
import re
import shutil
import subprocess

from buildlib import (ASSETS, BUILD, CPU, SHARED, Error, Product, c_inputs, check_elf, compiler_id,
                      component, output, read_state, reset_dir, run, sha, signature, write_state)
from sources import archive, profile_files, source_tree

KERNEL = BUILD / "linux"
ZIMAGE = KERNEL / "arch/arm/boot/zImage"
KCONFIG = KERNEL / ".config"
RELEASE = KERNEL / "include/config/kernel.release"
SYMVERS = KERNEL / "Module.symvers"
BASE = BUILD / "rootfs"


def qemu(args, locks):
    patch, new = profile_files(args.profile)
    tarball, release = archive("qemu")
    name = "qemu-" + args.profile
    dest = BUILD / name
    binary = dest / "qemu-system-arm"
    layout = [release, sha(patch) if patch else None, sorted(new)]
    src = SHARED / "src" / name
    flags = ["--target-list=arm-softmmu", "--without-default-features", "--enable-tcg",
             "--enable-fdt=system", "--disable-debug-info", "--disable-werror",
             "--cc=" + args.hostcc, "--cxx=" + args.hostcxx]
    config = [layout, compiler_id(args.hostcc), compiler_id(args.hostcxx), flags]
    key = [config, {rel: signature(p) for rel, p in new.items()}]
    receipt = Product(dest / ".arm-virt.json", key, [binary])
    configured = dest / ".configure.json"

    def ready():
        return read_state(src / ".arm-virt-source.json") == layout and receipt.ready()

    def build():
        fresh_tree = read_state(src / ".arm-virt-source.json") != layout
        source_tree(name, tarball, layout, patch, new)
        if fresh_tree or read_state(configured) != config:
            reset_dir(dest)
            run([src / "configure", *flags], cwd=dest)
            write_state(configured, config)
        run(["ninja", "-j", str(args.jobs), "qemu-system-arm"], cwd=dest)
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise Error(f"QEMU profile {args.profile!r} did not produce an executable at {binary}")

    locks.enter_context(component(name, ready, lambda: receipt.build(build)))
    return binary


def fragment(path):
    return path.read_text().splitlines()


def check_config(config, lines):
    missing = set(lines) - set(config.read_text().splitlines())
    if missing:
        raise Error(f"{config} did not retain: {', '.join(sorted(missing))}")


def target_make(args):
    return ["ARCH=arm", "CROSS_COMPILE=" + args.cross, "HOSTCC=" + args.hostcc,
            "HOSTCXX=" + args.hostcxx]


def kernel(args, locks, tool):
    tarball, release = archive("linux")
    seed = ASSETS / "linux.config"
    args_make = target_make(args)
    make = ["make", "-C", SHARED / "src/linux", f"O={KERNEL}", *args_make]
    key = [release, sha(seed), tool, compiler_id(args.hostcc), args_make,
           "allnoconfig", "zImage", "modules"]
    kflags = {k: os.environ[k] for k in ("KCFLAGS", "KAFLAGS", "KCPPFLAGS", "LDFLAGS_vmlinux",
                                         "KBUILD_BUILD_TIMESTAMP", "LOCALVERSION") if k in os.environ}
    if kflags:
        key.append(kflags)
    products = [KCONFIG, RELEASE, SYMVERS, ZIMAGE, KERNEL / "vmlinux"]
    receipt = Product(KERNEL / ".arm-virt.json", key, products)

    def build():
        source_tree("linux", tarball, release)
        reset_dir(KERNEL)
        run([*make, f"KCONFIG_ALLCONFIG={seed}", "allnoconfig"], stdin=subprocess.DEVNULL)
        check_config(KCONFIG, fragment(seed))
        run([*make, "-j", str(args.jobs), "zImage", "modules"])

    def ready():
        return read_state(SHARED / "src/linux/.arm-virt-source.json") == release and receipt.ready()

    locks.enter_context(component("linux", ready, lambda: receipt.build(build)))
    return read_state(receipt.stamp)


APPLETS = "sh mount devmem insmod rmmod lsmod dmesg poweroff setsid cttyhack cat grep tr uname"


def busybox(args, locks, tool):
    tarball, release = archive("busybox")
    seed = ASSETS / "busybox.config"
    dest = BUILD / "busybox"
    config = dest / ".config"
    args_make = target_make(args)
    key = [release, sha(seed), tool, compiler_id(args.hostcc), args_make, "defconfig", APPLETS]
    receipt = Product(dest / ".arm-virt.json", key, [config, BASE])
    make = ["make", "-C", SHARED / "src/busybox", f"O={dest}", *args_make]

    def build():
        source_tree("busybox", tarball, release)
        reset_dir(dest)
        run([*make, "defconfig"], stdin=subprocess.DEVNULL)
        lines = fragment(seed)
        settings = {re.search(r"CONFIG_\w+", s).group(): s for s in lines}
        result = []
        for line in fragment(config):
            match = re.match(r"(?:# )?(CONFIG_\w+)(?:=| is not set$)", line)
            if match and match[1] in settings:
                line = settings.pop(match[1])
            result.append(line)
        if settings:
            raise Error(f"Unknown BusyBox settings: {', '.join(settings)}")
        config.write_text("\n".join(result) + "\n")
        run([*make, "oldconfig"], stdin=subprocess.DEVNULL)
        check_config(config, lines)
        reset_dir(BASE)
        run([*make, "-j", str(args.jobs), f"CONFIG_PREFIX={BASE}", "install"])
        check_elf(BASE / "bin/busybox", args.cross, static=True)
        for app in APPLETS.split():
            if not any((BASE / d / app).is_file() for d in ("bin", "sbin", "usr/bin", "usr/sbin")):
                raise Error(f"BusyBox installation lacks {app}")

    def ready():
        return read_state(SHARED / "src/busybox/.arm-virt-source.json") == release and receipt.ready()

    locks.enter_context(component("busybox", ready, lambda: receipt.build(build)))


def firmware(args, out, tool):
    src = Path(args.firmware)
    bare = ASSETS / "baremetal"
    flags = [f"-mcpu={CPU}", "-marm", "-mfloat-abi=soft", "-ffreestanding", "-fno-pie",
             "-no-pie", "-nostdlib", "-static", "-fno-stack-protector", "-Wl,--build-id=none",
             "-O2", "-I", str(bare), "-T", str(bare / "virt.ld")]
    elf, raw = out / "firmware.elf", out / "firmware.bin"
    key = [tool, flags, c_inputs(args.cross + "gcc", src, ["-ffreestanding", "-I", str(bare)]),
           signature(bare)]
    receipt = Product(out / ".firmware.json", key, [elf, raw])

    def build():
        run([args.cross + "gcc", *flags, bare / "start.S", src, "-o", elf])
        check_elf(elf, args.cross, entry="0x40010000")
        run([args.cross + "objcopy", "-O", "binary", elf, raw])

    receipt.ensure(build)
    return raw


def module(args, out, kernel_state, tool):
    src = Path(args.module_dir)
    dest = out / "mod"
    ko = dest / (args.module_name + ".ko")
    args_make = target_make(args)
    receipt = Product(out / ".module.json", [kernel_state, tool, str(src), signature(src), args_make],
                      [ko, dest / "vermagic", dest / "kernel.release", dest / "config.sha256"])

    def build():
        reset_dir(dest)
        run(["make", "-C", KERNEL, *args_make, f"M={src}", f"MO={dest}", "modules"])
        check_elf(ko, args.cross)
        info = output([args.cross + "readelf", "-p", ".modinfo", ko])
        match = re.search(r"vermagic=([^\n]+)", info)
        if not match or match[1].split()[0] != RELEASE.read_text().strip():
            raise Error(f"Kernel release and vermagic differ in {ko}")
        (dest / "vermagic").write_text(match[1].strip() + "\n")
        shutil.copyfile(RELEASE, dest / "kernel.release")
        (dest / "config.sha256").write_text(sha(KCONFIG) + "\n")

    receipt.ensure(build)
    return ko


def user_program(args, out, tool):
    src = Path(args.user_src)
    program = out / "user" / args.user_name
    flags = ["-O2", "-static"]
    receipt = Product(out / ".user.json", [tool, c_inputs(args.cross + "gcc", src), flags], [program])

    def build():
        program.parent.mkdir(exist_ok=True)
        run([args.cross + "gcc", *flags, src, "-o", program])
        check_elf(program, args.cross, static=True)

    receipt.ensure(build)
    return program
