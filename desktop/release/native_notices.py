"""Collect pinned native license texts from the private build inputs."""
from pathlib import Path
import hashlib


def entries(target):
    for line in Path(__file__).with_name("native-notices.lock").read_text().splitlines():
        platform, digest, relative = line.split()
        if target.startswith(platform + "-"):
            yield digest, relative


def files(root, target):
    for digest, relative in entries(target):
        path = root / relative
        if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root.resolve()):
            raise ValueError("Unsafe native notice")
        data = path.read_bytes()
        if relative.endswith("absdiff.cpp"):
            # Carotene carries the BSD terms in the source header.
            data = data[:data.index(b"*/") + 2] + b"\n"
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Review native license change for {relative}")
        yield path.name + ".txt", data


def write(root, target, output):
    output.mkdir()
    for name, data in files(root, target):
        (output / name).write_bytes(data)
    if not any(output.iterdir()):
        raise ValueError("Missing native notices")


def verify(bundle, target):
    expected = {"MemoryLens/Licenses/native/" + Path(path).name + ".txt": sha
                for sha, path in entries(target)}
    actual = {name: hashlib.sha256(bundle.read(name)).hexdigest() for name in bundle.namelist()
              if name.startswith("MemoryLens/Licenses/native/") and not name.endswith("/")}
    if not expected or actual != expected:
        raise ValueError("Missing or changed native notices")
