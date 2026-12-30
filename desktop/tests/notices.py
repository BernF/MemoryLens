"""Offline negative cases for desktop notice staging."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import hashlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
import notices
import covered


class Notices(unittest.TestCase):
    def test_dependency_sources(self):
        from io import BytesIO
        from zipfile import ZipFile

        def sample(files):
            stream = BytesIO()
            with ZipFile(stream, "w") as archive:
                for name, data in files.items():
                    archive.writestr("MemoryLens/Dependency-Sources/" + name, data)
            return ZipFile(stream)

        digest = hashlib.sha256(b"original").hexdigest()
        with patch.object(covered, "SOURCES", {"file.crate": {"sha256": digest}}), \
                patch.object(covered, "TEXTS", {"LICENSE.txt": digest}):
            files = {"file.crate": b"original", "README.txt": covered.GUIDE.encode()}
            with sample(files) as archive:
                covered.verify(archive, "macos-arm64")
                with self.assertRaises(ValueError):
                    covered.verify(archive, "windows-arm64")
            files["WebView2-LICENSE.txt"] = b"original"
            with sample(files) as archive:
                covered.verify(archive, "windows-x64")
            files["file.crate"] = b"changed"
            with sample(files) as archive, self.assertRaises(ValueError):
                covered.verify(archive, "windows-x64")

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as folder:
            audit = Path(folder)
            service = audit / "service"
            service.mkdir()
            exe = service / "personal"
            exe.write_bytes(b"synthetic")
            report = dict(target="aarch64-apple-darwin", files={"personal": notices.digest(exe)})
            (audit / "inventory.json").write_text(json.dumps(report))
            self.assertEqual(report, notices.load_report(audit, "macos-arm64", service))
            with self.assertRaises(ValueError):
                notices.load_report(audit, "windows-x64", service)
            exe.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                notices.load_report(audit, "macos-arm64", service)

    def test_lock(self):
        with self.assertRaisesRegex(ValueError, "unknown-1"):
            notices.verify({"python/unknown-1": {"abc": b"text"}}, "macos-arm64")

    def test_final_notices(self):
        prefix = "MemoryLens/THIRD-PARTY-NOTICES/"
        data = b"sample"
        sha = hashlib.sha256(data).hexdigest()
        packages = {"python/example-1": {sha}}
        files = {prefix + "INDEX.txt": notices.render(packages).encode(), prefix + sha + ".txt": data}
        class Archive:
            read = staticmethod(files.__getitem__)
        with patch.object(notices, "verify") as verify:
            notices.verify_archive(Archive, "windows-x64")
            verify.assert_called_once_with(packages, "windows-x64")
            files[prefix + sha + ".txt"] = b"changed"
            with self.assertRaisesRegex(ValueError, "Damaged"):
                notices.verify_archive(Archive, "windows-x64")

    def test_missing_or_unsafe(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            item = {"package": "unknown-1"}
            report = {"python_environment": [item], "cargo_graph": [], "python": "3.13.11"}
            with self.assertRaisesRegex(ValueError, "Missing"):
                notices.collect(report, root, root)
            item["notices"] = ["../escape"]
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                notices.collect(report, root, root)
            (root / "tokenizers").write_text("corrupt")
            with self.assertRaisesRegex(ValueError, "checksum"):
                notices.supplement(root, "tokenizers")


if __name__ == "__main__":
    unittest.main()
