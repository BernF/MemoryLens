"""Stage source archives and SDK notices outside the executable app."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

SOURCES = json.loads(Path(__file__).with_name("covered-sources.json").read_text())
SDK = "microsoft.web.webview2.1.0.3800.47.nupkg"
DOWNLOADS = {**SOURCES, SDK: {
    "url": "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3800.47/" + SDK,
    "sha256": "56c9f26bdd07916a2d1949fb58a5c7e434dfa1173577dca879206050c4e718db",
}}
TEXTS = {
    "LICENSE.txt": "0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
    "NOTICE.txt": "106423785c5b7eba0a8e61d1837f2132e9c828e20ad530f565d981c1df60dd90",
}
GUIDE = """Source files for dependencies covered by Mozilla Public License 2.0

The .crate and .tar.gz files are gzip-compressed source archives. Use
tar -xzf with each filename. Keep the notices in each project. This
collection includes build dependencies. See https://mozilla.org/MPL/2.0/

ONNX Runtime 1.32.0 uses Eigen 5.0.1. Extract eigen-5.0.1.zip and apply
both patches from the extracted project root in this order, replacing
SOURCES with the absolute path to this folder.

patch -p1 < SOURCES/s390x-build-werror.patch
patch -p1 < SOURCES/sse2-pcmp-lt-int64-sign.patch

Upstream recipe
https://github.com/microsoft/onnxruntime/blob/v1.32.0/cmake/external/eigen.cmake

Source files and SHA-256 digests
""" + json.dumps(SOURCES, indent=2, sort_keys=True) + "\n"


def expected(target):
    files = {name: spec["sha256"] for name, spec in SOURCES.items()}
    files["README.txt"] = hashlib.sha256(GUIDE.encode()).hexdigest()
    if target.startswith("windows-"):
        files.update({"WebView2-" + name: sha for name, sha in TEXTS.items()})
    return files


def write(folder, target, cache, read_verified):
    folder.mkdir()
    for name in SOURCES:
        (folder / name).write_bytes(read_verified(cache, name))
    (folder / "README.txt").write_bytes(GUIDE.encode())
    if target.startswith("windows-"):
        from io import BytesIO
        with ZipFile(BytesIO(read_verified(cache, SDK))) as package:
            for name, digest in TEXTS.items():
                data = package.read(name)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("Unexpected WebView2 notice")
                (folder / ("WebView2-" + name)).write_bytes(data)


def verify(bundle, target):
    prefix = "MemoryLens/Dependency-Sources/"
    actual = {name[len(prefix):]: hashlib.sha256(bundle.read(name)).hexdigest()
              for name in bundle.namelist() if name.startswith(prefix) and not name.endswith("/")}
    if actual != expected(target):
        raise ValueError("Missing or changed dependency source or SDK notice")
