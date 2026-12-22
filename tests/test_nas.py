import io
from unittest.mock import Mock

import numpy as np
import pytest

from minidv_archiver import face_refine, faces, media_library as ml
from minidv_archiver.config import Config
from minidv_archiver.store import JobStore


def test_partial_share_preserves_ids_and_discovers_new_items(tmp_path):
    root = tmp_path / "nas"
    root.mkdir()
    cfg = Config(storage=tmp_path / "st", media_dirs=str(root), media_remove_missing=False)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    first = root / "first.mp4"
    first.write_bytes(b"video")
    import os
    os.utime(first, (1000, 1000))
    assert ml.scan(cfg, store)["added"] == 1
    mid = store.media_paths()[0]["id"]
    thumb = ml.derived(cfg, "thumbs", mid, ".jpg")
    thumb.parent.mkdir(parents=True, exist_ok=True)
    thumb.write_bytes(b"preview")
    hidden = first.rename(tmp_path / first.name)
    second = root / "second.mp4"
    second.write_bytes(b"video")
    os.utime(second, (1000, 1000))
    assert ml.scan(cfg, store) == {"seen": 1, "added": 1, "removed": []}
    hidden.rename(first)
    assert ml.scan(cfg, store)["added"] == 0
    assert store.media_get(mid)["path"] == str(first)
    assert thumb.read_bytes() == b"preview"


@pytest.mark.parametrize("payload,code", [(b"", 0), (bytes(12), 1), (bytes(13), 0)])
def test_decode_failures(monkeypatch, payload, code):
    monkeypatch.setattr(faces, "_probe", lambda path: (2, 2, 25, 1))
    proc = Mock(stdout=io.BytesIO(payload))
    proc.wait.return_value = code
    monkeypatch.setattr(faces.subprocess, "Popen", lambda *a, **kw: proc)
    analyzer = Mock(np=np)
    analyzer.sharpness.return_value = 0
    with pytest.raises(OSError):
        list(faces.sharp_frames("test", analyzer, 10, nice=False))


def test_failed_scene_retries_and_valid_empty_result_is_saved(tmp_path, monkeypatch):
    cfg = Config(storage=tmp_path)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    store.put_build = Mock()
    monkeypatch.setattr(faces, "_lower_thread_priority", lambda: None)
    monkeypatch.setattr(faces, "ensure_models", Mock())
    monkeypatch.setattr(faces, "FaceAnalyzer", Mock())
    monkeypatch.setattr(face_refine, "run_refine", Mock(return_value=0))
    monkeypatch.setattr(face_refine, "import_rules", Mock())
    monkeypatch.setattr(faces, "pending_scenes", lambda *a: [
        dict(tape_id="@media", scene_id=s, mp4=tmp_path / s) for s in ("1", "2")
        if ("@media", s) not in store.face_scanned_keys(faces.MODEL_TAG)])
    monkeypatch.setattr(faces, "scan_scene", Mock(side_effect=[OSError("offline"), [], []]))
    assert faces.run_scan(cfg, store, {})["scenes"] == 1
    assert store.face_scanned_keys(faces.MODEL_TAG) == {("@media", "2")}
    assert faces.run_scan(cfg, store, {})["scenes"] == 1
    assert len(store.face_scanned_keys(faces.MODEL_TAG)) == 2


def test_missing_refinement_stays_pending(tmp_path, monkeypatch):
    cfg = Config(storage=tmp_path)
    store = Mock()
    store.face_scenes_to_refine.return_value = [("test", "1")]
    store.face_scene_tracks.return_value = [{"id": 1}]
    monkeypatch.setattr(face_refine.face_models, "fetch", Mock(return_value={"arcface": ""}))
    monkeypatch.setattr(face_refine, "ArcFace", Mock())
    assert face_refine.run_refine(cfg, store, Mock(), Mock(), Mock(), Mock()) == 0
    store.face_save_refined.assert_not_called()


def test_thumbnail_queue_resumes_across_pages_without_rescanning(tmp_path, monkeypatch):
    from minidv_archiver.engine import Engine

    cfg = Config(storage=tmp_path / "st", media_dirs=str(tmp_path), media_remove_missing=False,
                 media_split_min_s=0)
    app = Engine(cfg, role="api")
    store = app.store
    for i in range(1003):
        store.media_seen(str(tmp_path / f"{i}.jpg"), album="test", name=f"{i}.jpg", kind="photo",
                         size=1, mtime=1, workspace="default")
    calls = []

    def thumbnail(config, row):
        calls.append(row["name"])
        return {"status": "ready"}

    monkeypatch.setattr(ml, "_process_photo", thumbnail)
    assert ml.process_pending(cfg, store, budget_s=0) == 0
    assert not calls
    # Simulate one completed record before a restart.
    store.media_update(store.media_pending(limit=1)[0]["id"], status="ready")
    progress = []
    monkeypatch.setattr(app, "_media_report", lambda stage, done, total, name: progress.append((done, total)))

    discover = Mock(return_value={"removed": []})
    monkeypatch.setattr(ml, "scan", discover)
    app._media_pass(first_pass=True)
    discover.assert_not_called()
    app._media_pass()
    discover.assert_called_once_with(cfg, store)
    assert calls == [f"{i}.jpg" for i in range(1, 1003)]
    assert progress == [(i, 1002) for i in range(1002)]
    assert store.media_counts()["ready"] == 1003
    store.close()


def test_unavailable_items_do_not_block_later_pages(tmp_path, monkeypatch):
    cfg = Config(storage=tmp_path / "st", media_dirs=str(tmp_path), media_remove_missing=False)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    for i in range(501):
        store.media_seen(str(tmp_path / f"{i}.jpg"), album="test", name=f"{i}.jpg", kind="photo",
                         size=1, mtime=1, workspace="default")

    def thumbnail(config, row):
        if row["name"] != "500.jpg":
            raise FileNotFoundError
        return {"status": "ready"}

    monkeypatch.setattr(ml, "_process_photo", thumbnail)
    assert ml.process_pending(cfg, store) == 1
    assert store.media_counts()["new"] == 500
    assert store.media_counts()["error"] == 0
    store.close()
