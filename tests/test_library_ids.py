from pathlib import Path
import sqlite3

import pytest

from minidv_archiver.library_ids import installed, migrate


def catalog():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE media(id INTEGER PRIMARY KEY,path TEXT UNIQUE,parent_id INTEGER)")
    db.executemany("INSERT INTO media VALUES(?,?,?)",
                   [(1, "/a/A.jpg", None), (2, "/a/a.jpg", None), (3, "/clips/generated.mp4", 1)])
    db.commit()
    return db


def test_stable_ids_and_reversal():
    db = catalog()
    original = db.execute("SELECT * FROM media").fetchall()
    roots = [Path("/a"), Path("/b")]
    assert migrate(db, roots) == 2
    rows = db.execute("SELECT * FROM media_locations").fetchall()
    assert rows[0][1] == rows[1][1] and rows[0][2] != rows[1][2]
    assert migrate(db, roots[::-1]) == 2
    assert rows == db.execute("SELECT * FROM media_locations").fetchall()
    db.execute("INSERT INTO media VALUES(4,'/b/b.mp4',NULL)")
    assert db.execute("SELECT relative_path FROM media_locations WHERE media_id=4").fetchone() == ("b.mp4",)
    db.execute("DELETE FROM media WHERE id=4")
    db.commit()
    assert migrate(db, roots) == 2
    migrate(db, roots, undo=True)
    assert not installed(db) and original == db.execute("SELECT * FROM media").fetchall()


def test_unmapped_path_rolls_back_schema():
    db = catalog()
    for roots in [[Path("/x")], [Path("/a"), Path("/a/b")]]:
        with pytest.raises(ValueError):
            migrate(db, roots)
        assert not installed(db)


def test_resolve_exact_originals_and_leave_clips():
    from minidv_archiver.locations import Locations
    db = catalog()
    migrate(db, [Path("/a")])
    db.execute("UPDATE media_roots SET root='/mounted'")
    with pytest.raises(ValueError):
        Locations(db, "/a")
    loc = Locations(db, "/mounted")
    rows = list(loc.read(db, "*", "ORDER BY id", speech=True))
    assert [r["path"] for r in rows] == ["/mounted/A.jpg", "/mounted/a.jpg", "/clips/generated.mp4"]
    assert rows[0]["_signature_path"] == "/a/A.jpg"
    db.execute("UPDATE media_locations SET relative_path='../x' WHERE media_id=1")
    with pytest.raises(ValueError):
        Locations(db, "/mounted")
