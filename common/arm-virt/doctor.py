"""Offline dependency checks for the selected guest."""
from pathlib import Path
import platform
import shlex
import shutil
import sys
import subprocess
import tempfile

from buildlib import Error, check_elf, compiler_id, output, run
from sources import profile_files


def cross_compiler(prefix):
    info = compiler_id(prefix + "gcc")
    if not info[-1].startswith("arm") or "gnueabi" not in info[-1] or "hf" in info[-1]:
        raise Error(f"Expected an ARM Linux soft-float EABI compiler, got {info[-1]}")
    return info


def doctor(args):
    profile_files(args.profile)
    linux = args.guest == "linux"
    print(f"Host: {platform.platform()}\nPython: {sys.executable} ({platform.python_version()})")
    tools = ["make", "ninja", "pkg-config", "tar", "xz", "curl", "dtc"]
    binutils = ["as", "ld", "readelf", "objcopy"]
    if args.profile != "base":
        tools.append("patch")
    if linux:
        tools += ["bash", "bzip2", "bc", "flex", "bison", "perl", "cpio", "find", "sort"]
        binutils += ["ar", "nm", "objdump", "strip"]
    tools += [args.cross + name for name in binutils]
    for name in tools:
        exe = shutil.which(name)
        if not exe:
            raise Error(f"Missing tool: {name}")
        switch = "-v" if name == "dtc" else "--version"
        version = output([exe, switch], stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).strip().splitlines()[0]
        if name == "cpio" and "GNU" not in version:
            raise Error(f"Expected GNU cpio, found {version}")
        print(f"{exe}: {version}")

    for cc in (args.hostcc, args.hostcxx):
        info = compiler_id(cc)
        print(f"{info[1]}: {info[2].splitlines()[0]} ({info[3]})")
    cross = cross_compiler(args.cross)
    print(f"{cross[1]}: {cross[2].splitlines()[0]} ({cross[3]})")
    print(output([sys.executable, "-c", "import distlib, pip, venv; "
                  "print('distlib', distlib.__version__, 'pip', pip.__version__)"]))
    packages = ["glib-2.0", "zlib"]
    headers = "#include <glib.h>\n#include <zlib.h>\n#include <libfdt.h>\n"
    checks = ["fdt_strerror(0)", "g_quark_from_static_string(\"arm-virt\")", "zlibVersion()"]
    if linux:
        packages += ["libelf", "openssl"]
        headers += "#include <libelf.h>\n#include <openssl/ssl.h>\n"
        checks += ["elf_version(EV_CURRENT)", "OPENSSL_init_ssl(0, NULL)"]
    libs = shlex.split(output(["pkg-config", "--cflags", "--libs", *packages]))
    for pkg in packages:
        print(pkg, output(["pkg-config", "--modversion", pkg]))
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        run([sys.executable, "-m", "venv", dest / "venv"])
        run([dest / "venv/bin/python", "-m", "pip", "--version"])
        host = dest / "host"
        run([*shlex.split(args.hostcc), "-x", "c", "-", "-o", host, *libs, "-lfdt"],
            input=headers + "int main(void) { return !(" + " && ".join(checks) + "); }\n", text=True)
        run([host])
        run([*shlex.split(args.hostcxx), "-x", "c++", "-", "-o", host],
            input="int main() { return 0; }\n", text=True)
        run([host])
        arm = dest / "arm"
        flags = ["-static"] if linux else ["-ffreestanding", "-c"]
        code = "#include <stdio.h>\nint main(void) {return puts(\"arm\") < 0;}" if linux else "int probe;"
        run([args.cross + "gcc", "-x", "c", "-", *flags, "-o", arm], input=code, text=True)
        check_elf(arm, args.cross, static=linux)
        if linux:
            print("ARM libc:", output([args.cross + "gcc", "-print-file-name=libc.a"]))
    print("Dependency checks passed.")
