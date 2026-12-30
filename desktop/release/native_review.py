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


def check(bundle, target):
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
