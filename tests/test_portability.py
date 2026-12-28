import sqlite3

from minidv_archiver.config import Config
from minidv_archiver.portability import assess, mappings
from minidv_archiver.store import JobStore


def test_mappings():
    from pathlib import Path
    items, problems, conflicts = mappings([
        (1, "/one/A.jpg", None), (2, "/one/a.jpg", None),
        (3, "/one/nested/b.mov", None), (4, "/elsewhere/a.jpg", None),
        (5, "/one/../b", None), (6, "/generated/clip.mp4", 3),
        (7, "/two/a.jpg", None)], list(map(Path, ["/one", "/two", "/one/nested"])))
    assert conflicts == [[1, 2]]
    assert [p["reason"] for p in problems] == ["ambiguous", "unmapped", "unsafe"]
    assert items[2] == {"id": 6, "parent": 3}
    assert items[0]["relative"] == "A.jpg"


def test_audit_is_read_only_and_detects_changes(tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()
    source = folder / "test.jpg"
    source.write_bytes(b"file")
    cfg = Config(storage=tmp_path / "data", media_dirs=str(folder))
    cfg.ensure_dirs()
    path = cfg.state / "jobs.db"
    store = JobStore(path)
    store.media_seen(str(source), album="a", name="test.jpg", kind="photo",
                     size=4, mtime=source.stat().st_mtime, workspace="default")
    store.close()
    before = path.read_bytes()
    first = assess(cfg, True)
    assert first["file_issues"] == [] and not any(first["relationships"].values())
    assert first["unavailable"] == ["speech", "vision"]
    assert assess(cfg, True) == first and before == path.read_bytes()
    source.unlink()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE media SET date_fix='2000-01-01'")
    after = assess(cfg, True)
    assert after["file_issues"] == [{"id": 1, "reason": "missing-or-renamed"}]
    assert after["indexes"]["media"] != first["indexes"]["media"]
