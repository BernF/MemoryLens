import os
import time

import pytest

from minidv_archiver import libraries as libs, media_library as ml
from minidv_archiver.config import Config
from minidv_archiver.store import JobStore


def media(path):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(b"content")
    os.utime(path, (100, 100))


@pytest.fixture
def archive(tmp_path):
    a, b = tmp_path / "first", tmp_path / "second"
    cfg = Config(storage=tmp_path / "storage", media_dirs=f"{a},{b}", media_remove_missing=True)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    media(a / "one/year/image.jpg")
    media(a / "one/year/film.mp4")
    media(a / "two/skip.jpg")
    media(b / "image.jpg")
    return cfg, store, a, b


def test_preview_matches_targeted_scan(archive):
    cfg, store, a, b = archive
    rule = dict(libs.defaults(a), include=["one/year"], exclude=["one/year/film.mp4"])
    body = dict(root=str(a), rule=rule, revision=0)
    token = libs.request(cfg, store, dict(body, action="preview"))
    for _ in range(100):
        job = libs.request(cfg, store, dict(token, action="progress"))
        if not job["running"]:
            break
        time.sleep(.01)
    assert job["result"]["new"] == job["result"]["photo"] == 1
    assert job["result"]["video"] == 0
    assert not store.media_paths() and libs.state(store)["revision"] == 0
    libs.request(cfg, store, dict(body, action="save"))
    with pytest.raises(RuntimeError):
        store.save_library(str(b), 0, libs.defaults(b))
    libs.request(cfg, store, dict(action="scan", root=str(a), revision=1))
    assert store.get_meta("media_library_rescan") == str(a)
    assert ml.scan(cfg, store, only=str(a))["added"] == 1
    assert libs.preview(libs.Scope(a, rule), store, lambda n: None)["unchanged"] == 1


def test_preserve_catalog(archive):
    cfg, store, a, b = archive
    assert ml.scan(cfg, store)["added"] == 4
    store.save_library(str(a), 0, dict(libs.defaults(a), exclude=["two"], kinds=["photo"]))
    store.save_library(str(b), 1, dict(libs.defaults(b), enabled=False))
    (b / "image.jpg").unlink()
    (a / "two/skip.jpg").unlink()
    (a / "one/year/film.mp4").unlink()
    assert ml.scan(cfg, store)["seen"] == 1
    a.rename(a.parent / "offline")
    assert not ml.scan(cfg, store)["removed"]
    assert len(store.media_paths()) == 4


def test_browse_boundaries(archive, monkeypatch):
    cfg, store, a, b = archive
    (a / "link").symlink_to(b)
    (a / "photo.jpg").symlink_to(b / "image.jpg")
    monkeypatch.setattr(libs, "masks", lambda root: ["two"])
    assert libs.browse(a, "")["folders"] == ["one"]
    assert ml.scan(cfg, store, only=str(a))["seen"] == 2
    for path in ("../second", "/absolute", "link", "two", "one//year", ".hidden"):
        with pytest.raises(ValueError):
            libs.request(cfg, store, dict(action="browse", root=str(a), path=path))
    with pytest.raises(ValueError):
        libs.request(cfg, store, dict(action="check", root=str(a.parent)))


def test_nested_library_cannot_bypass_disabled_rule(archive):
    from dataclasses import replace
    cfg, store, a, _ = archive
    child = a / "one"
    cfg = replace(cfg, media_dirs=f"{a},{child}")
    store.save_library(str(child), 0, dict(libs.defaults(child), enabled=False))
    assert ml.scan(cfg, store)["seen"] == 1
    assert libs.describe(cfg, store)["items"][0]["locked"] == ["one"]


def test_targeted_scan_keeps_deadline(archive, monkeypatch):
    from minidv_archiver.engine import Engine
    cfg, store, a, _ = archive
    app = Engine(cfg, role="api")
    store.set_meta("media_scanned_at", "previous")
    monkeypatch.setattr(ml, "process_pending", lambda *args, **kwargs: None)
    app._media_pass(only=str(a))
    assert len(store.media_paths()) == 3
    assert store.get_meta("media_scanned_at") == "previous"


def test_discovery_after_move(archive, monkeypatch):
    from dataclasses import replace
    from minidv_archiver.library_ids import migrate
    cfg, store, a, b = archive
    store.save_library(str(a), 0, dict(libs.defaults(a), exclude=["two"]))
    assert ml.scan(cfg, store)["added"] == 3
    ids = {r["id"] for r in store.media_paths()}
    migrate(store._conn, [a, b])
    dest = a.rename(a.with_name("moved"))
    store._conn.execute("UPDATE media_roots SET root=? WHERE root=?", (str(dest), str(a)))
    store.close()
    cfg = replace(cfg, media_dirs=f"{dest},{b}")
    monkeypatch.setenv("MINIDV_MEDIA_DIRS", cfg.media_dirs)
    store = JobStore(cfg.state / "jobs.db")
    assert ml.scan(cfg, store) == dict(added=0, seen=3, removed=[])
    assert ids == {r["id"] for r in store.media_paths()}
    assert libs.describe(cfg, store)["items"][0]["rule"]["exclude"] == ["two"]
    store.save_library(str(dest), 1, libs.defaults(dest))
    assert ml.scan(cfg, store)["added"] == 1
    assert all(str(a) not in r["path"] for r in store.media_paths())
    (dest / "one/year/image.jpg").write_bytes(b"replacement")
    os.utime(dest / "one/year/image.jpg", (100, 100))
    with pytest.raises(ValueError, match="changed"):
        ml.scan(cfg, store)


def test_relink(archive):
    import shutil
    from minidv_archiver.library_ids import migrate
    from minidv_archiver.relink import preview, confirm
    cfg, store, a, b = archive
    ml.scan(cfg, store)
    db = store._conn
    migrate(db, [a, b])
    dest = shutil.copytree(a, a.with_name("copy"))
    key = db.execute("SELECT id FROM media_roots WHERE root=?", (str(a),)).fetchone()[0]
    args = db, cfg.media_dirs, key, str(dest)
    token = preview(*args)["confirmation"]
    file = dest / "two/skip.jpg"
    file.write_bytes(b"changed")
    os.utime(file, (100, 100))
    assert "confirmation" not in preview(*args)
    with pytest.raises(ValueError):
        confirm(*args, token)
    file.unlink()
    assert preview(*args)["problems"]
    media(file)
    store.save_library(str(a), 0, libs.defaults(a))
    with pytest.raises(ValueError):
        confirm(*args, token)
    assert confirm(*args, preview(*args)["confirmation"])["checked"] == 3
    assert db.execute("SELECT root FROM media_roots WHERE id=?", (key,)).fetchone()[0] == str(dest)


def test_partial_share_blocks_writes_until_reconnected(archive, monkeypatch):
    from minidv_archiver.library_ids import migrate
    cfg, store, a, b = archive
    ml.scan(cfg, store)
    migrate(store._conn, [a, b])
    store.close()
    monkeypatch.setenv("MINIDV_MEDIA_DIRS", cfg.media_dirs)
    store = JobStore(cfg.state / "jobs.db")
    before = store.media_paths()
    media(a / "new.jpg")
    (b / "image.jpg").unlink()
    media(b / "other.jpg")
    with pytest.raises(OSError, match="incomplete"):
        ml.scan(cfg, store)
    assert before == store.media_paths()
    media(b / "image.jpg")
    assert ml.scan(cfg, store) == dict(added=2, seen=6, removed=[])
    assert ml.scan(cfg, store)["added"] == 0


@pytest.mark.parametrize("names", [("A.jpg", "a.jpg"), ("é.jpg", "e\u0301.jpg")])
def test_relink_distinct_spellings(archive, names):
    import shutil
    from minidv_archiver.library_ids import migrate
    from minidv_archiver.relink import preview, confirm
    cfg, store, a, b = archive
    for name in names:
        media(a / name)
    if os.path.samefile(a / names[0], a / names[1]):
        pytest.skip("requires a case and normalization sensitive filesystem")
    ml.scan(cfg, store)
    db = store._conn
    migrate(db, [a, b])
    dest = shutil.copytree(a, a.with_name("copy"))
    key = db.execute("SELECT id FROM media_roots WHERE root=?", (str(a),)).fetchone()[0]
    args = db, cfg.media_dirs, key, str(dest)
    report = preview(*args)
    assert len(report["verified_pairs"]) == 1 and report["confirmation"]
    second = dest / names[1]
    second.unlink()
    assert "confirmation" not in preview(*args)
    os.link(dest / names[0], second)
    assert preview(*args)["conflicts"]
    with pytest.raises(ValueError):
        confirm(*args, report["confirmation"])
    second.unlink()
    media(second)
    assert confirm(*args, report["confirmation"])["checked"] == 5
