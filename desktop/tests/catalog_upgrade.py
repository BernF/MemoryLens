"""Run directly with the desktop service dependencies. Uses disposable data."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch

desktop = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(desktop.parent), str(desktop / "service")]
import upgrade


def read(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT value FROM example").fetchall()


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    state = root / "state"
    state.mkdir()
    (root / "personal.id").write_text("a" * 32)
    backups = root / "backups"
    stamp = root / upgrade.STAMP
    jobs = state / "jobs.db"

    def create():
        with closing(sqlite3.connect(jobs)) as db:
            db.execute("CREATE TABLE example(value)")
        return "ready"

    assert upgrade.prepare(root, create) == "ready"
    assert not backups.exists()
    stamp.unlink()  # Simulate a pre-preview installation.
    for name in upgrade.DATABASES[1:]:
        with closing(sqlite3.connect(state / name)) as db:
            db.execute("CREATE TABLE example(value)")
    with closing(sqlite3.connect(jobs)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("INSERT INTO example VALUES (42)")
        db.commit()

        def migrate():
            saved, = backups.iterdir()
            assert read(saved / "jobs.db") == [(42,)]
            assert (saved / "personal.id").read_text() == "a" * 32
            assert all((saved / name).exists() for name in upgrade.DATABASES)
            db.execute("DELETE FROM example")
            db.commit()

        upgrade.prepare(root, migrate)
    upgrade.prepare(root, lambda: None)
    assert len(list(backups.iterdir())) == 1
    with patch.object(upgrade, "REVISION", 2):
        with patch.object(upgrade, "snapshot", side_effect=OSError("full disk")):
            try:
                upgrade.prepare(root, lambda: sys.exit("Opened after failed backup"))
            except OSError:
                pass
            else:
                raise AssertionError("Expected backup failure")
        assert len(list(backups.iterdir())) == 1
        assert json.loads(stamp.read_text())["revision"] == 1
        upgrade.prepare(root, lambda: None)
        assert len(list(backups.iterdir())) == 2
    try:
        upgrade.prepare(root, lambda: sys.exit("Opened a newer catalog"))
    except ValueError:
        pass
    else:
        raise AssertionError("Downgrade accepted")
print("Fresh, legacy, WAL, unchanged, backup failure, upgrade and downgrade checks passed")
