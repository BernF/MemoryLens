"""Collect pinned native license texts from the private build inputs."""
from pathlib import Path
import hashlib
import notices
from zipfile import ZipFile

# Dependencies of the CPU-only CTranslate2 wheel, reviewed per target.
RUNTIMES = {
    "windows-arm64": ("openblas.dll", "76baac1d993900095bd051fd6c970e328d59ede6eccef361aafd87de3e345b16"),
    "windows-x64": ("libiomp5md.dll", "982233366b0afcda1e0f55a0b134097e35b779613f54ddb69e685e6cd06b755f")
}
SUPPLEMENTS = {
    "windows-arm64": {"OpenBLAS-0.3.34.txt": "190b5a9c8d9723fe958ad33916bd7346d96fab3c5ea90832bb02d854f620fcff"},
    "windows-x64": {
        "Intel-OpenMP-2025.3.0.txt": "febfb69a5b058f55892dc7f341108a9ca29d50e9fe85723a57eebbb826436958",
        "Intel-third-party.txt": "f8ce918fe7311ce279e68380a2e233f8a42b1cd3dda8f4c48d6de97a0255c1d7"
    }
}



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


def write(root, target, output, cache):
    output.mkdir()
    for name, data in files(root, target):
        (output / name).write_bytes(data)
    if target == "windows-arm64":
        (output / "OpenBLAS-0.3.34.txt").write_bytes(notices.supplement(cache, "openblas"))
    if target == "windows-x64":
        notices.supplement(cache, "intel-openmp")
        with ZipFile(cache / "intel-openmp") as wheel:
            prefix = "intel_openmp-2025.3.0.data/data/"
            dll = wheel.read(prefix + "Library/bin/libiomp5md.dll")
            if hashlib.sha256(dll).hexdigest() != RUNTIMES[target][1]:
                raise ValueError("Unrecognized Intel runtime")
            (output / "Intel-OpenMP-2025.3.0.txt").write_bytes(wheel.read("intel_openmp-2025.3.0.dist-info/LICENSE.txt"))
            (output / "Intel-third-party.txt").write_bytes(
                wheel.read(prefix + "share/doc/compiler/licensing/openmp/third-party-programs.txt"))
    if not any(output.iterdir()):
        raise ValueError("Missing native notices")


def verify(bundle, target):
    expected = {"MemoryLens/Licenses/native/" + Path(path).name + ".txt": sha
                for sha, path in entries(target)}
    if target in RUNTIMES:
        name, digest = RUNTIMES[target]
        path = "MemoryLens/personal/_internal/ctranslate2/" + name
        if hashlib.sha256(bundle.read(path)).hexdigest() != digest:
            raise ValueError("Review the CTranslate2 runtime")
        for name, sha in SUPPLEMENTS[target].items():
            expected["MemoryLens/Licenses/native/" + name] = sha
    actual = {name: hashlib.sha256(bundle.read(name)).hexdigest() for name in bundle.namelist()
              if name.startswith("MemoryLens/Licenses/native/") and not name.endswith("/")}
    if not expected or actual != expected:
        raise ValueError("Missing or changed native notices")
