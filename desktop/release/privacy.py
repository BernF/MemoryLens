"""Inspect trusted local builds without importing their application modules."""
import re
from zipfile import ZipFile


def markers(profiles):
    return {value.lower().encode(encoding)
            for profile in profiles if profile
            for value in (profile, profile.replace("\\", "/"), profile.replace("/", "\\"))
            for encoding in ("utf8", "utf-16le")}


def check(data, name, private):
    data = data.lower()
    if b"private key-----" in data or any(marker in data for marker in private):
        raise ValueError(f"Private material in {name}")
    if name.endswith(".css") and re.search(rb'(?:@import\s+|url\(\s*)["\x27]?(?:https?:)?//', data):
        raise ValueError(f"External CSS request in {name}")
    if name.endswith(".html") and re.search(
            rb'<(?:script|img|link|iframe)\b[^>]*\s(?:src|href)\s*=\s*["\x27]?(?:https?:)?//', data):
        raise ValueError(f"External page resource in {name}")


def inspect_file(path, private):
    name = path.name.lower()
    check(path.read_bytes(), name, private)
    if name == "base_library.zip":
        with ZipFile(path) as library:
            for entry in library.infolist():
                check(library.read(entry), entry.filename, private)
    if name in ("personal", "personal.exe"):
        from PyInstaller.archive.readers import CArchiveReader
        executable = CArchiveReader(str(path))
        for entry in executable.toc:
            if entry != "PYZ.pyz":
                check(executable.extract(entry), entry, private)
        modules = executable.open_embedded_archive("PYZ.pyz")
        for entry in modules.toc:
            if name == "personal.exe" and entry.partition(".")[0] in ("numpy", "ctranslate2"):
                raise ValueError("Optional component embedded in Windows executable")
            payload = modules.extract(entry, raw=True)
            if payload:
                check(payload, entry, private)


def check_name(name):
    if (name.startswith((".env", "cudnn", "opencv_videoio_ffmpeg", "libavcodec", "libx264"))
            or name.endswith((".db", ".sqlite", ".sqlite3", ".pfx", ".p12", ".db-wal", ".db-shm",
                              ".log", ".onnx", ".safetensors", "model.bin", ".key"))
            or name in ("av", "av.libs", "direct_url.json", "personal.id", ".ds_store")):
        raise ValueError(f"Unexpected payload {name}")
