from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from minidv_archiver import faces, speech, vision


def test_personal_models_only_load_on_request(tmp_path, monkeypatch):
    config = SimpleNamespace(runtime="standalone", state=tmp_path, faces_models="", vision_models="")
    monkeypatch.setattr(faces.face_models, "fetch", lambda *a: pytest.fail("automatic face download"))
    monkeypatch.setattr(vision, "fetch_models", lambda *a, **kw: pytest.fail("automatic visual download"))
    with pytest.raises(RuntimeError, match="Install"):
        faces.ensure_models(config)
    service = vision.VisionService(config, None)
    with pytest.raises(RuntimeError, match="Install"):
        service.encoder()
    assert not (tmp_path / "models").exists()


def test_personal_face_selection_omits_refinement(tmp_path, monkeypatch):
    config = SimpleNamespace(runtime="standalone", state=tmp_path, faces_models=str(tmp_path))
    for role in ("detector", "recognizer"):
        name, _, digest = faces.face_models.MODELS[role]
        (tmp_path / name).write_text(digest)
    monkeypatch.setattr(faces.face_models, "_sha256", Path.read_text)
    assert set(faces.ensure_models(config)) == {"detector", "recognizer"}


@pytest.mark.parametrize("runtime,available,expected", [
    ("server", {"float32"}, "int8"), ("standalone", {"float32"}, "float32"),
    ("standalone", {"float32", "int8"}, "int8")])
def test_personal_precision(tmp_path, monkeypatch, runtime, available, expected):
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=lambda *a, **kw: kw))
    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(get_supported_compute_types=lambda _: available))
    settings = speech.load_model(SimpleNamespace(runtime=runtime, state=tmp_path))
    assert settings["compute_type"] == expected and settings["local_files_only"]
