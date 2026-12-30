"""User-initiated downloads and local indexing for personal libraries."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import ssl
import subprocess
import sys
import threading
from urllib.request import urlopen
from uuid import uuid4

from minidv_archiver import face_models, media_library, speech, vision
from minidv_archiver.store import FACES_KEY

SPEECH = "https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/"
PACKS = {
    "faces": [(*face_models.MODELS[role], size)
              for role, size in (("detector", 232589), ("recognizer", 38696353))],
    "visual": [(f"vision/{name}", vision._HF + path, digest, size)
               for name, (path, digest) in vision.MODEL_FILES.items()
               for size in [{"visual.onnx": 371674292, "textual.onnx": 1129435819,
                             "tokenizer.json": 34362885}[name]]],
    "speech": [(f"speech/{name}", SPEECH + name, digest, size) for digest, size, name in [
        ("b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e", 2263, "config.json"),
        ("7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711", 340, "preprocessor_config.json"),
        ("297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd", 2710337, "tokenizer.json"),
        ("c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1", 1068114, "vocabulary.json"),
        ("e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da", 1617884929, "model.bin"),
    ]],
}


def installed(root, kind, verify=False):
    try:
        return all((root / name).stat().st_size == size and
                   (not verify or vision._sha256(root / name) == digest)
                   for name, _, digest, size in PACKS[kind])
    except OSError:
        return False


def download(root, kind, progress):
    import certifi
    context = ssl.create_default_context(cafile=certifi.where())
    done = 0
    for name, url, digest, size in PACKS[kind]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and vision._sha256(path) == digest:
            done += size
            progress(done)
            continue
        if shutil.disk_usage(root).free < size + 100000000:
            raise OSError("Insufficient local storage")
        temp = path.with_suffix("." + uuid4().hex + ".part")
        try:
            checksum = hashlib.sha256()
            count = 0
            with urlopen(url, timeout=90, context=context) as response, temp.open("xb") as output:
                if not response.geturl().startswith("https://"):
                    raise ValueError("Invalid model source")
                while chunk := response.read(1024 * 1024):
                    count += len(chunk)
                    if count > size:
                        raise ValueError("Unexpected model size")
                    checksum.update(chunk)
                    output.write(chunk)
                    progress(done + count)
            if count != size or checksum.hexdigest() != digest:
                raise ValueError("Model verification failed")
            temp.replace(path)
            done += size
        finally:
            temp.unlink(missing_ok=True)


def scan(kind, engine):
    config, store = engine.config, engine.store
    if not installed(config.state / "models", kind, verify=True):
        raise ValueError("Missing or invalid model")
    if store.get_meta("personal_pause") == "1":
        return
    if kind == "visual":
        service = vision.VisionService(config, store, worker=True)
        service.index_once()
        if store.get_build(vision.VISION_KEY)["status"] != "READY":
            raise RuntimeError("Visual analysis incomplete")
    elif kind == "faces":
        store.enqueue_face_scan("manual")
        build = store.claim_face_scan()
        if not build:
            raise RuntimeError("Face scan already running")
        engine._run_face_scan(build)
        if store.get_build(FACES_KEY)["status"] != "READY":
            raise RuntimeError("Face scan incomplete")
    else:
        with closing(sqlite3.connect(config.state / "speech.db")) as db:
            speech.initialize(db)
            known = dict(db.execute("SELECT id,sig FROM clips"))
            model = None
            for mid, row in speech.catalog(config).items():
                if store.get_meta("personal_pause") == "1":
                    return
                sig = speech.signature(row)
                if known.get(mid) == sig:
                    continue
                media_library.require_original(row)
                model = model or speech.load_model(config)
                words = speech.transcribe(model, media_library.video_path(config, row))
                media_library.require_original(row)
                speech.save(db, mid, sig, words)


class Analysis:
    def __init__(self, config, store, components):
        self.components = components
        self.total = 0
        self.root = config.state / "models"
        self.store = store
        self.kind = self.store.get_meta("personal_analysis") or None
        self.paused = bool(self.kind)
        self.stopping = threading.Event()
        self.received = 0
        self.task = None
        self.message = "Paused. Resume to continue unfinished work." if self.paused else ""
        self.process = None

    def request(self, action, kind):
        if action == "pause":
            if self.task != "analyze":
                raise ValueError("There is no analysis to pause.")
            self.stopping.set()
            self.message = "Pausing after the current item…"
            self.store.set_meta("personal_pause", "1")
            if self.kind == "visual":
                self.store.set_meta("vision_paused", "1")
            if self.kind == "faces":
                self.store.request_build_cancel(FACES_KEY)
        elif action != "models":
            if self.task or kind not in PACKS or action not in ("components", "install", "analyze"):
                raise ValueError("Select an available analysis feature.")
            missing = self.components.missing(kind)
            if action == "components":
                if not missing:
                    raise ValueError("No components required.")
                self.total = sum(item["size"] for item in missing)
            elif missing:
                raise ValueError("Download the required components first.")
            if action == "analyze":
                from lifecycle import recover
                recover(self.store, analysis_only=True)
                self.store.set_meta("personal_analysis", kind)
                self.store.set_meta("personal_pause", "0")
                self.store.set_meta("vision_paused", "0")
            self.stopping.clear()
            self.paused = False
            self.kind, self.task, self.received, self.message = kind, action, 0, ""
            threading.Thread(target=self.run, daemon=True).start()
        return dict(kind=self.kind, paused=self.paused, task=self.task, received=self.received, message=self.message,
                    componentSize=self.total,
                    options={name: dict(components=self.components.missing(name),
                                        size=sum(item[-1] for item in pack),
                                        installed=installed(self.root, name)) for name, pack in PACKS.items()})

    def run(self):
        try:
            if self.task == "components":
                self.components.setup(self.kind, lambda n: setattr(self, "received", n), self.stopping)
                self.message = "Components verified. Choose Download or Run analysis to continue."
            elif self.task == "install":
                download(self.root, self.kind, lambda n: setattr(self, "received", n))
                self.message = "Download verified. Run analysis when ready."
            else:
                self.process = subprocess.Popen([sys.executable, "--analyze", self.kind],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    env=dict(os.environ, HF_HUB_OFFLINE="1", PYINSTALLER_RESET_ENVIRONMENT="1"))
                self.process.stdin.write(b"personal-worker\n")
                self.process.stdin.flush()
                code = self.process.wait()
                self.process.stdin.close()
                if code or self.stopping.is_set():
                    raise RuntimeError("Worker stopped")
                self.store.set_meta("personal_analysis", "")
                self.message = "Analysis complete."
        except Exception:
            self.components.recheck()
            self.message = ("Download failed. Check the connection and free space."
                            if self.task in ("components", "install") else "Analysis interrupted. Check sources and retry.")
        finally:
            if self.task == "analyze" and self.stopping.is_set():
                self.message = "Paused. Resume to continue unfinished work."
                self.paused = True
            self.process = self.task = None

    def close(self):
        self.stopping.set()
        proc = self.process
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
