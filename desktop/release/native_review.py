"""Identify native Windows binaries in a private preview without executing them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile


def runtime(filename):
    # Include wheel-specific hashed names and the OpenMP runtime.
    return filename.lower().endswith(".dll") and filename.lower().startswith((
        "msvcp", "msvcr", "vcruntime", "vcomp", "concrt", "ucrtbase",
        "api-ms-win-crt-", "vcamp", "vccorlib", "mfc", "atl1"))


def prune_windows(internal):
    """Only prune the fresh PyInstaller output, never the environment."""
    if internal.name != "_internal" or internal.is_symlink() or not internal.is_dir():
        raise ValueError("Expected a fresh service bundle")
    files = list(internal.rglob("*"))
    if any(p.is_symlink() for p in files):
        raise ValueError("Unexpected link in Windows build")
    if (internal / "numpy.libs").exists() or any(
            runtime(p.name) and "-" in p.name and not p.name.lower().startswith("api-ms-win-crt-")
            for p in files):
        raise ValueError("Unexpected bundled Windows analysis dependencies")
    for path in files:
        if path.is_file() and (runtime(path.name) or (
                path.parent == internal / "ctranslate2" and path.match("cudnn64_*.dll"))):
            path.unlink()


def compatible(target, fmt):
    if target == "windows-x64":
        return fmt == "COFF-x86-64"
    if target != "windows-arm64":
        raise ValueError("Unsupported Windows target")
    return fmt in {"COFF-ARM64", "COFF-ARM64X"}


def inspect(bundle, target):
    for item in bundle.infolist():
        if not item.filename.lower().endswith((".exe", ".pyd", ".dll")):
            continue
        data = bundle.read(item)
        # Reading only the PE Machine field misses ARM64EC files marked AMD64.
        result = subprocess.run(["llvm-readobj", "--file-headers", "-"], input=data,
                                stdout=subprocess.PIPE, check=True, timeout=30)
        formats = re.findall(rb"^Format: (\S+)", result.stdout, re.MULTILINE)
        if len(formats) != 1:
            raise ValueError(f"Cannot identify {item.filename}")
        fmt = formats[0].decode("ascii")
        yield dict(path=item.filename, sha256=hashlib.sha256(data).hexdigest(), format=fmt,
                   compatible=compatible(target, fmt),
                   excluded_runtime=runtime(re.split(r"[/\\]", item.filename)[-1]))


def check_payload(paths):
    for path in paths:
        parts = path.lower().replace(chr(92), "/").split("/")
        if any(part in {"numpy", "numpy.libs", "ctranslate2", "libiomp5md.dll", "openblas.dll"}
               or part.startswith(("numpy-", "ctranslate2-", "cudnn", "scipy_openblas"))
               or part.endswith(".whl") for part in parts):
            raise ValueError("Optional Windows dependency inside preview")


def check(bundle, target):
    check_payload(bundle.namelist())
    rows = list(inspect(bundle, target))
    wrong = [r["path"] for r in rows if not r["compatible"] or r["excluded_runtime"]]
    if not rows or wrong:
        raise ValueError(f"Check native binaries for {target}: {wrong}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("windows-x64", "windows-arm64"))
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with ZipFile(args.archive) as archive:
        rows = list(inspect(archive, args.target))
    print(json.dumps(rows, indent=2))
    if not rows or not all(row["compatible"] and not row["excluded_runtime"] for row in rows):
        raise SystemExit(1)
