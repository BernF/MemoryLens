"""Optional Windows analysis packages. Only setup() may contact PyPI."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import ssl
import sys
import sysconfig
import tempfile
import urllib.request
from zipfile import ZipFile

import certifi
from component_pins import WHEELS

REQUIRED = {"faces": ("numpy",), "visual": ("numpy",), "speech": ("numpy", "ctranslate2")}
LABELS = {"numpy": "NumPy 2.6.0", "ctranslate2": "CTranslate2 4.9.5"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected package redirect")


def verified(data, spec):
    if len(data) != spec[2] or hashlib.sha256(data).hexdigest() != spec[1]:
        raise ValueError("Unexpected package contents")
    return data


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.is_junction() or not path.is_dir():
        raise ValueError("Invalid component directory")


class Components:
    def __init__(self, root, specs):
        self.root = root
        self.specs = specs
        self.ready = set()
        self.loaded = set()

    def missing(self, kind):
        return [dict(name=LABELS[key], size=self.specs[key][2])
                for key in REQUIRED[kind] if key in self.specs and key not in self.ready]

    def cached(self, spec):
        path = self.root / (spec[1] + ".whl")
        if not path.is_file() or path.is_symlink():
            raise ValueError("Component unavailable")
        with path.open("rb") as source:
            return verified(source.read(spec[2] + 1), spec)

    def recheck(self):
        for name in self.ready.copy():
            try:
                self.cached(self.specs[name])
            except (OSError, ValueError):
                self.ready.discard(name)

    def restore(self, worker=None):
        for name in REQUIRED[worker] if worker else self.specs:
            if name not in self.specs:
                continue
            spec = self.specs[name]
            try:
                data = self.cached(spec)
                # Only the speech worker needs the speech DLLs.
                if name == "numpy" or worker == "speech":
                    self.activate(name, data)
                self.ready.add(name)
            except (OSError, ValueError):
                # Allow browsing and offer setup again for a missing or damaged cache.
                continue

    def activate(self, name, data):
        if name in self.loaded:
            return
        # The catalog owner and analysis worker each hold their own exclusive
        # lifetime lock. Never import code from a previous extraction.
        private_dir(self.root)
        slot = self.root / (name + ("-worker" if "--analyze" in sys.argv else "-service"))
        private_dir(slot)
        # Windows keeps loaded DLLs locked until exit. Reclaim only our previous
        # process directories on the next launch under the same ownership lock.
        for old in slot.glob("run-*"):
            if old.is_dir() and not old.is_symlink() and not old.is_junction():
                shutil.rmtree(old, ignore_errors=True)
        folder = Path(tempfile.mkdtemp(prefix="run-", dir=slot))
        with ZipFile(io.BytesIO(data)) as archive:
            for member in archive.infolist():
                if not (folder / member.filename).resolve().is_relative_to(folder):
                    raise ValueError("Invalid component path")
            archive.extractall(folder)
        sys.dont_write_bytecode = True
        sys.path.append(str(folder))
        self.loaded.add(name)

    def setup(self, kind, progress, stopping):
        private_dir(self.root)
        client = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(
            context=ssl.create_default_context(cafile=certifi.where())))
        total = 0
        for name in REQUIRED[kind]:
            if name in self.ready:
                continue
            spec = self.specs[name]
            url, digest, size = spec
            if not url.startswith("https://files.pythonhosted.org/packages/"):
                raise ValueError("Invalid component source")
            if shutil.disk_usage(self.root).free < size + 200_000_000:
                raise OSError("Insufficient space")
            data = bytearray()
            with client.open(url, timeout=45) as response:
                while len(data) <= size:
                    if stopping.is_set():
                        return
                    block = response.read(256 * 1024)
                    if not block:
                        break
                    data.extend(block)
                    progress(total + len(data))
            verified(data, spec)
            with tempfile.TemporaryDirectory(dir=self.root) as staging:
                path = Path(staging) / "component.whl"
                path.write_bytes(data)
                os.replace(path, self.root / (digest + ".whl"))
            if name == "numpy":
                self.activate(name, data)
            self.ready.add(name)
            total += size


def local_components(root, worker=None):
    specs = {}
    if os.name == "nt" and getattr(sys, "frozen", False):
        specs = WHEELS[sysconfig.get_platform().split("-")[-1]]
    components = Components(root / "analysis-components", specs)
    components.restore(worker)
    return components
