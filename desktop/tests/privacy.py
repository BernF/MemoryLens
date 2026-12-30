"""Synthetic privacy checks for the portable build."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
from privacy import markers, inspect_file

private = markers([r"C:\Users\Builder"])
with TemporaryDirectory() as folder:
    for name, data in [
        ("base_library.zip", "C:/Users/Builder".encode("utf-16le")),
        ("theme.css", b'@import "https://example.org/fonts";'),
        ("theme.css", b'body {background:url(//example.org/image)}'),
        ("document.html", b'<script src="https://example.org/ui"></script>'),
        ("config", b"-----BEGIN PRIVATE KEY-----")
    ]:
        path = Path(folder) / name
        if name.endswith(".zip"):
            with ZipFile(path, "w", ZIP_DEFLATED) as archive:
                archive.writestr("module.pyc", data)
        else:
            path.write_bytes(data)
        try:
            inspect_file(path, private)
        except ValueError:
            continue
        raise AssertionError(name)
    page = Path(folder) / "about.html"
    page.write_bytes(b'<a href="https://example.org">Credits</a>')
    inspect_file(page, private)

for root in (Path(__file__).resolve().parents[2] / "frontend",
             Path(__file__).resolve().parents[1] / "ui"):
    for path in root.rglob("*"):
        if path.suffix in {".css", ".html"}:
            inspect_file(path, private)
