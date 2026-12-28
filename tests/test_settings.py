from datetime import datetime, timezone

import pytest

from minidv_archiver import settings
from minidv_archiver.config import Config
from minidv_archiver.engine import Engine
from minidv_archiver.store import JobStore


def edit(config, store, **changes):
    page = settings.describe(config, store)
    return settings.update(config, store, {"revision": page["revision"], "values": dict(page["values"], **changes)})


def test_preferences_are_shared_and_restorable(tmp_path):
    cfg = Config(storage=tmp_path, media_dirs="/photos,/videos", media_interval=86400,
                 faces_protect_named=True, faces_enabled=True)
    app = Engine(cfg, role="api")
    worker = JobStore(cfg.state / "jobs.db", protect_named=True)
    initial = settings.describe(cfg, app.store)
    assert initial["libraries"] == ["/photos", "/videos"]
    page = edit(cfg, app.store, media_interval=300, faces_enabled=False, faces_protect_named=False)
    assert not worker.protect_named
    assert settings.effective(cfg, worker).media_interval == 300
    with pytest.raises(RuntimeError, match="disabled"):
        app.start_face_scan()
    with pytest.raises(RuntimeError, match="elsewhere"):
        settings.update(cfg, worker, {"revision": 0, "values": initial["values"]})
    worker.close()
    worker = JobStore(cfg.state / "jobs.db", protect_named=True)
    assert not worker.protect_named
    settings.update(cfg, worker, {"revision": page["revision"], "values": page["defaults"]})
    assert app.store.protect_named
    assert worker.preferences()["overrides"] == {}
    worker.close()
    app.store.close()


@pytest.mark.parametrize("key,value", [("media_dirs", "/"), ("faces_enabled", 1),
                                       ("media_interval", True), ("media_interval", 0),
                                       ("faces_scan_at", "25:00"), ("faces_scan_at", "12:60")])
def test_reject_invalid_updates(tmp_path, key, value):
    store = JobStore(tmp_path / "jobs.db")
    with pytest.raises(ValueError):
        edit(Config(), store, **{key: value})
    assert store.preferences()["revision"] == 0
    store.close()


def test_queued_scan_keeps_its_protection(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    cfg = Config(faces_protect_named=False)
    store.enqueue_face_scan("manual")
    with pytest.raises(RuntimeError, match="finish"):
        edit(cfg, store, faces_protect_named=True)
    edit(cfg, store, media_auto=False)
    store.close()


def test_schedule_respects_saved_deadline():
    cfg = Config(media_auto=True, media_interval=86400)
    last = datetime.now(timezone.utc)
    assert not settings.scan_due(cfg, last.isoformat(), last.timestamp() + 86399)
    assert settings.scan_due(cfg, last.isoformat(), last.timestamp() + 86400)
    assert not settings.scan_due(Config(media_auto=False), None, last.timestamp())


def test_local_settings_gate():
    cfg = Config(local_settings=True)
    headers = {"Host": "localhost:8088", "Origin": "http://localhost:8088"}
    assert settings.local_access(cfg, headers)
    assert not settings.local_access(Config(local_settings=False), headers)
    assert not settings.local_access(cfg, {"Host": "untrusted.example"})
    assert not settings.local_access(cfg, dict(headers, Origin="https://untrusted.example"))
    assert not settings.local_access(cfg, {**headers, "X-Forwarded-For": "192.0.2.1"})
