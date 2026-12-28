"""Opt-in, additive mapping of catalog originals to stable libraries."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
from uuid import uuid4

from .config import Config
from .media_library import roots
from .portability import locate


def installed(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='media_roots'").fetchone() is not None


def _install(db):
    db.execute("""CREATE TABLE media_roots (
        id TEXT PRIMARY KEY NOT NULL, legacy_root TEXT UNIQUE NOT NULL, root TEXT UNIQUE NOT NULL)""")
    db.execute("""CREATE TABLE media_locations (
        media_id INTEGER PRIMARY KEY REFERENCES media(id),
        library_id TEXT NOT NULL REFERENCES media_roots(id),
        relative_path TEXT NOT NULL COLLATE BINARY,
        UNIQUE(library_id, relative_path))""")
    # Legacy writers can still insert originals. Derived clips retain their own
    # storage paths and link to the mapped original via parent_id.
    db.execute("""CREATE TRIGGER map_original AFTER INSERT ON media
        WHEN NEW.parent_id IS NULL BEGIN
        INSERT INTO media_locations SELECT NEW.id,id,substr(NEW.path,length(legacy_root)+2)
        FROM media_roots WHERE substr(NEW.path,1,length(legacy_root)+1)=legacy_root||'/';
        END""")
    db.execute("""CREATE TRIGGER unmap_original AFTER DELETE ON media BEGIN
        DELETE FROM media_locations WHERE media_id=OLD.id;
        END""")


def migrate(db, configured, *, undo=False):
    """Run with writers stopped. All DDL and data changes share one transaction."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if undo:
            if not installed(db):
                return 0
            if db.execute("SELECT 1 FROM media_roots WHERE legacy_root!=root").fetchone():
                raise ValueError("Restore the original mounts before removing mappings.")
            for stmt in ("DROP TRIGGER map_original", "DROP TRIGGER unmap_original",
                         "DROP TABLE media_locations", "DROP TABLE media_roots"):
                db.execute(stmt)
            return 0
        if not configured or len(set(configured)) != len(configured):
            raise ValueError("Configure distinct library roots.")
        for root in configured:
            if (not root.is_absolute() or root == Path("/") or ".." in root.parts
                    or any(p in configured for p in root.parents)):
                raise ValueError("Use separate, absolute library roots without nesting.")
        if not installed(db):
            _install(db)
        existing = {Path(r): (key, Path(old)) for key, old, r in db.execute("SELECT * FROM media_roots")}
        if existing and set(existing) != set(configured):
            raise ValueError("Configured roots changed. Review library locations first.")
        if not existing:
            db.executemany("INSERT INTO media_roots VALUES (?,?,?)",
                           [(str(uuid4()), str(r), str(r)) for r in configured])
        ids = {old: key for key, old in db.execute("SELECT id,legacy_root FROM media_roots")}
        legacy = [Path(r) for r in ids]
        rows = db.execute("""SELECT m.id,m.path,l.library_id,l.relative_path FROM media m
                             LEFT JOIN media_locations l ON l.media_id=m.id WHERE m.parent_id IS NULL""")
        missing = []
        count = 0
        for mid, path, key, rel in rows:
            owner, name = locate(path, legacy)
            if key is None:
                missing.append((mid, ids[owner], name))
            elif (key, rel) != (ids[owner], name):
                raise ValueError(f"Conflicting mapping for media {mid}.")
            count += 1
        db.executemany("INSERT INTO media_locations VALUES (?,?,?)", missing)
        if db.execute("SELECT count(*) FROM media_locations").fetchone()[0] != count:
            raise ValueError("Unexpected library mapping count.")
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--undo", action="store_true")
    args = parser.parse_args()
    cfg = Config()
    path = cfg.state / "jobs.db"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        backup = path.with_name(f"before-library-ids-{uuid4().hex}.db")
        with closing(sqlite3.connect(backup)) as out:
            db.backup(out)
            if out.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Backup verification failed.")
        print("Verified backup", backup.name)
        print("Mapped originals", migrate(db, roots(cfg), undo=args.undo))


if __name__ == "__main__":
    main()
