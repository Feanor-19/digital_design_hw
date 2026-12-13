"""Assemble a task overlay and atomically publish its newc initramfs."""
from pathlib import Path
import shutil
import tempfile

from build import BASE, RELEASE
from buildlib import ASSETS, Error, Product, run, sha, signature


def overlay(src, dest):
    for path in sorted(src.iterdir()):
        target = dest / path.name
        if path.is_dir() and not path.is_symlink():
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                raise Error(f"Overlay directory collides with {target}")
            target.mkdir(exist_ok=True)
            overlay(path, target)
            shutil.copystat(path, target)
        else:
            if target.exists() or target.is_symlink():
                raise Error(f"Overlay file would replace {target}")
            shutil.copy2(path, target, follow_symlinks=False)


def initramfs(task, out, kernel_state, ko, user):
    common = ASSETS / "rootfs"
    extra = task / "rootfs"
    smoke = ASSETS / "smoke/linux.sh"
    inputs = [sha(Path(__file__)), *(signature(p) for p in (BASE, common, extra, smoke, RELEASE))]
    for binary in (ko, user):
        if binary:
            inputs.append([binary.name, signature(binary)])
    if ko:
        inputs.append(kernel_state)
    image = out / "initramfs.cpio"
    receipt = Product(out / ".initramfs.json", inputs, [image])

    def build():
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            tree = Path(tmp) / "root"
            shutil.copytree(BASE, tree, symlinks=True)
            overlay(common, tree)
            if ((tree / "init").stat().st_mode & 0o7777) != 0o755:
                raise Error("The common /init must have mode 0755")
            for name in ("dev", "proc", "sys", "tmp", "opt"):
                (tree / name).mkdir(exist_ok=True)
            (tree / "tmp").chmod(0o1777)
            opt = tree / "opt"
            shutil.copy2(smoke, opt / "linux.sh")
            shutil.copyfile(RELEASE, opt / "kernel.release")
            for binary, manifest in ((ko, "module.name"), (user, "user.name")):
                if binary:
                    target = opt / binary.name
                    if target.exists() or target.name in ("module.name", "user.name"):
                        raise Error(f"Duplicate /opt name: {binary.name}")
                    shutil.copy2(binary, target)
                    name = binary.stem if binary == ko else binary.name
                    (opt / manifest).write_text(name + "\n")
            if extra.is_symlink() or (extra.exists() and not extra.is_dir()):
                raise Error(f"Expected a task overlay directory: {extra}")
            if extra.exists():
                for manifest in ("module.name", "user.name"):
                    path = extra / "opt" / manifest
                    if path.is_symlink() or path.exists():
                        raise Error(f"Reserved overlay path: /opt/{manifest}")
                overlay(extra, tree)
            packed = Path(tmp) / "initramfs.cpio"
            with packed.open("wb") as stream:
                run(["bash", "-o", "pipefail", "-c",
                     "find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0"],
                    cwd=tree, stdout=stream)
            packed.replace(image)

    receipt.ensure(build)
    return image
