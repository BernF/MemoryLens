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

from tempfile import TemporaryDirectory
from native_review import prune_windows
from privacy import check_name

for name in ("direct_url.json", "cudnn64_9.dll"):
    try:
        check_name(name)
    except ValueError:
        continue
    raise AssertionError(name)

with TemporaryDirectory() as tmp:
    internal = Path(tmp) / "_internal"
    (internal / "ctranslate2").mkdir(parents=True)
    for name in ("msvcp140.dll", "python313.dll", "ctranslate2/cudnn64_9.dll", "msvcp140-hash.dll"):
        (internal / name).touch()
    try:
        prune_windows(internal)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected rejection of a private NumPy alias")
    assert (internal / "msvcp140.dll").exists()
    (internal / "msvcp140-hash.dll").unlink()
    prune_windows(internal)
    assert [p.name for p in internal.rglob("*") if p.is_file()] == ["python313.dll"]

from io import BytesIO
from zipfile import ZipFile
import native_notices

for target in ("windows-arm64", "windows-x64", "macos-arm64"):
    assert list(native_notices.entries(target))
    with ZipFile(BytesIO(), "w") as archive:
        try:
            native_notices.verify(archive, target)
        except ValueError:
            continue
        raise AssertionError("Expected rejection of missing notices or changed runtime")

from native_review import check_payload

check_payload(["MemoryLens/personal/personal.exe", "internal/component_pins.py"])
for member in ("numpy/_core/example.pyd", "ctranslate2/extension.pyd", "bad.whl",
               "OpenBLAS.DLL", "LibIOMP5md.dll", "numpy.libs/bad.dll"):
    try:
        check_payload(["MemoryLens/personal/" + member])
    except ValueError:
        continue
    raise AssertionError(member)
