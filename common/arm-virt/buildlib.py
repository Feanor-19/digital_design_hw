"""File signatures, process execution and locks for ARM virt builds."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager


ASSETS = Path(__file__).resolve().parent
PROJECT = ASSETS.parent.parent
WORK = PROJECT / "work" / "arm-virt"
SHARED = WORK / "shared"
BUILD = SHARED / "build"
CPU = "cortex-a15"


class Error(Exception):
    pass


def environment():
    # Recursive host and target builds must not inherit Make's CLI assignments.
    env = os.environ.copy()
    for key in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKELEVEL", "ARCH",
                "CROSS_COMPILE", "O", "M", "MO", "KCONFIG_ALLCONFIG", "CC", "CXX",
                "CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS", "HOSTCC", "HOSTCXX",
                "QEMU_PROFILE", "JOBS", "RAM", "TIMEOUT", "GUEST", "FIRMWARE",
                "MODULE_DIR", "MODULE_NAME", "USER_SRC", "USER_NAME"):
        env.pop(key, None)
    env["LC_ALL"] = "C"
    return env


def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, env=environment(), **kwargs)


def output(cmd, **kwargs):
    return run(cmd, stdout=subprocess.PIPE, text=True, **kwargs).stdout.strip()


def compiler_id(command):
    argv = shlex.split(command)
    if not argv:
        raise Error("Empty compiler command")
    binary = shutil.which(argv[0])
    if not binary:
        raise Error(f"Missing compiler: {argv[0]}")
    return [command, binary, output([*argv, "--version"]), output([*argv, "-dumpmachine"])]


def c_inputs(gcc, src, flags=()):
    # Ask GCC to resolve quoted project headers using the same include path.
    deps = output([gcc, *flags, "-MM", "-MT", "inputs", src])
    filenames = shlex.split(deps.replace("\\\n", " ").removeprefix("inputs:"))
    return [[name, sha(Path(name))] for name in filenames]


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def entries(root):
    """Walk in path order, including directory modes and links to directories."""
    for path in sorted(root.iterdir()):
        yield path
        if not path.is_symlink() and path.is_dir():
            yield from entries(path)


def signature(path):
    if path.is_symlink():
        return ["link", os.readlink(path)]
    if not path.exists():
        return None
    mode = stat.S_IMODE(path.stat().st_mode)
    if path.is_dir():
        return ["dir", mode, [[p.name, signature(p)] for p in sorted(path.iterdir())]]
    if path.is_file():
        return ["file", mode, sha(path)]
    raise Error(f"Unsupported file type: {path}")


def read_state(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


def write_state(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, sort_keys=True)
    os.replace(f.name, path)


def reset_dir(path):
    if path.is_symlink():
        raise Error(f"Unexpected symlink at build directory: {path}")
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


@contextmanager
def lock(name, mode=fcntl.LOCK_EX):
    folder = WORK / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / (name + ".lock")).open("a") as f:
        fcntl.flock(f, mode)
        yield f


@contextmanager
def component(name, ready, build):
    """Allow concurrent readers and retain the lock while consumers use outputs."""
    with lock(name, fcntl.LOCK_SH) as f:
        while not ready():
            fcntl.flock(f, fcntl.LOCK_UN)
            fcntl.flock(f, fcntl.LOCK_EX)
            if not ready():
                print(f"Building {name}", flush=True)
                build()
            fcntl.flock(f, fcntl.LOCK_SH)
        yield


class Product:
    """Publish a receipt only after an action produces every declared output."""
    def __init__(self, stamp, inputs, outputs):
        self.stamp = stamp
        self.inputs = inputs
        self.outputs = outputs

    def state(self):
        return {"inputs": self.inputs, "outputs": [signature(p) for p in self.outputs]}

    def ready(self):
        saved = read_state(self.stamp)
        return bool(saved and saved.get("inputs") == self.inputs and
                    all(p.exists() for p in self.outputs) and saved == self.state())

    def build(self, action):
        self.stamp.unlink(missing_ok=True)
        action()
        for path in self.outputs:
            if not path.exists() or (path.is_file() and not path.stat().st_size):
                raise Error(f"Build did not produce {path}")
        write_state(self.stamp, self.state())

    def ensure(self, action):
        if not self.ready():
            self.build(action)


def check_elf(path, prefix, static=False, entry=None):
    info = output([prefix + "readelf", "-Whl", path])
    if not any(line.split() == ["Machine:", "ARM"] for line in info.splitlines()):
        raise Error(f"Expected an ARM ELF: {path}")
    if static and ("INTERP " in info or "DYNAMIC " in info):
        raise Error(f"Expected a static ARM executable: {path}")
    if entry and not re.search(rf"Entry point address:\s+{entry}\b", info):
        raise Error(f"Unexpected ELF entry point in {path}, expected {entry}")
