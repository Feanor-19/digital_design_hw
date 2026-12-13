"""Verify release archives and prepare a separate source tree per QEMU profile."""
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit

from buildlib import ASSETS, SHARED, Error, entries, lock, read_state, run, sha, signature, write_state


def archive(component):
    for line in (ASSETS / "sources.lock").read_text().splitlines():
        checksum, url = line.split()
        name = Path(urlsplit(url).path).name
        if name.startswith(component + "-"):
            break
    else:
        raise Error(f"Missing {component} in sources.lock")
    if not re.fullmatch(r"[a-f0-9]{64}", checksum) or not url.startswith("https://"):
        raise Error(f"Invalid sources.lock entry for {component}")
    dest = SHARED / "downloads" / name
    with lock("download-" + component):
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if sha(dest) != checksum:
                raise Error(f"SHA-256 mismatch in cached archive {dest}; remove it to download again")
        else:
            print(f"Downloading {url}", flush=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
                tmp = Path(directory) / name
                run(["curl", "--fail", "--location", "--silent", "--show-error",
                     "--retry", "2", "--output", tmp, url])
                if sha(tmp) != checksum:
                    raise Error(f"SHA-256 mismatch for {url}")
                os.replace(tmp, dest)
    return dest, [url, checksum]


def profile_files(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
        raise Error(f"Invalid QEMU profile name: {name!r}")
    if name == "base":
        return None, {}
    profile = ASSETS.parent / "qemu" / name
    patch, files = profile / "integrate.patch", profile / "files"
    if not patch.is_file() or not files.is_dir():
        raise Error(f"Unknown or incomplete QEMU profile {name!r}: expected {patch} and {files}")
    new = {}
    for p in entries(files):
        if p.is_symlink():
            raise Error(f"Expected a regular profile file: {p}")
        if p.is_file():
            new[str(p.relative_to(files))] = p
    if re.search(r"^(---|\+\+\+) /dev/null", patch.read_text(), re.M):
        raise Error(f"{patch} may only modify existing QEMU files")
    return patch, new


def source_tree(name, tarball, key, patch=None, new_files=None):
    """Called under the component write lock. Extract and patch only on layout changes."""
    src = SHARED / "src" / name
    src.parent.mkdir(parents=True, exist_ok=True)
    stamp = ".arm-virt-source.json"
    if read_state(src / stamp) != key:
        with tempfile.TemporaryDirectory(dir=src.parent) as temporary:
            tree = Path(temporary) / "tree"
            tree.mkdir()
            run(["tar", "-xf", tarball, "--strip-components=1", "-C", tree])
            if patch:
                upstream_paths = set(entries(tree))
                cmd = ["patch", "-p1", "--batch", "--forward", "--fuzz=0",
                       "--no-backup-if-mismatch", "-i", patch]
                run([*cmd, "--dry-run"], cwd=tree)
                run(cmd, cwd=tree)
                changed_paths = upstream_paths.symmetric_difference(entries(tree))
                if changed_paths:
                    rel = min(changed_paths).relative_to(tree)
                    raise Error(f"Integration patch added or removed {rel}; put new files in files/")
            for rel in new_files or {}:
                dest = tree / rel
                if dest.exists() or dest.is_symlink() or dest.resolve() != dest:
                    raise Error(f"Profile file collides with an upstream path: {rel}")
            write_state(tree / stamp, key)
            if src.exists():
                shutil.rmtree(src)
            tree.rename(src)
    for rel, origin in (new_files or {}).items():
        target = src / rel
        if signature(target) != signature(origin):
            target.parent.mkdir(parents=True, exist_ok=True)
            # Do not preserve an older mtime: Ninja must see the edit.
            shutil.copy(origin, target)
    return src
