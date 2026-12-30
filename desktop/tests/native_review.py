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
from native_review import prune_trial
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
        prune_trial(internal)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected rejection of a private NumPy alias")
    assert (internal / "msvcp140.dll").exists()
    (internal / "msvcp140-hash.dll").unlink()
    prune_trial(internal)
    assert [p.name for p in internal.rglob("*") if p.is_file()] == ["python313.dll"]

from io import BytesIO
from zipfile import ZipFile
import native_notices

for target in ("windows-arm64", "windows-x64", "macos-arm64"):
    assert list(native_notices.entries(target))
    with ZipFile(BytesIO(), "w") as archive:
        if target in native_notices.RUNTIMES:
            name = native_notices.RUNTIMES[target][0]
            archive.writestr("MemoryLens/personal/_internal/ctranslate2/" + name, b"changed")
        try:
            native_notices.verify(archive, target)
        except ValueError:
            continue
        raise AssertionError("Expected rejection of missing notices or changed runtime")
