"""Run with python desktop/tests/native_review.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
from native_review import compatible, runtime

for name in ("msvcp140-a4c2229b.dll", "MSVCP140_1.dll", "VCOMP140.DLL",
             "vcruntime140_1.dll", "api-ms-win-crt-time-l1-1-0.dll"):
    assert runtime(name)
assert not runtime("python313.dll")
for fmt in ("COFF-ARM64EC", "COFF-ARM64X", "COFF-ARM64"):
    assert not compatible("windows-x64", fmt)
assert compatible("windows-x64", "COFF-x86-64")
assert compatible("windows-arm64", "COFF-ARM64")
