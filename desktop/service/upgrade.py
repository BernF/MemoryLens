"""Protect standalone catalogs before any engine or worker can migrate them."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from uuid import uuid4

# Increment for data transformations that do not change SQL declarations.
REVISION = 1
DATABASES = ("jobs.db", "vision.db", "speech.db")
STAMP = "catalog-schema.json"


def schema():
    from minidv_archiver import speech, store, vision
    with closing(sqlite3.connect(":memory:")) as db:
        speech.initialize(db)
        speech_sql = db.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()
    definitions = [store._SCHEMA, store._MIGRATIONS, vision._SCHEMA, speech_sql]
    digest = hashlib.sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest()
    return {"revision": REVISION, "definitions": digest}


def snapshot(path, destination):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source, \
            closing(sqlite3.connect(destination)) as target:
        source.backup(target, pages=1024)
        if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Catalog backup did not pass verification.")


def prepare(root, open_engine):
    """Caller owns both locks. Publish the snapshot before allowing writes."""
    state = root / "state"
    stamp = root / STAMP
    backups = root / "backups"
    files = [state / name for name in DATABASES]
    if any(p.is_symlink() for p in (state, stamp, backups, *files)):
        raise ValueError("Invalid catalog path.")
    expected = schema()
    previous = json.loads(stamp.read_text(encoding="ascii")) if stamp.exists() else None
    if previous and previous["revision"] > REVISION:
        raise ValueError("This catalog requires a newer MemoryLens version.")
    existing = [p for p in files if p.exists()]
    if (previous or existing) and files[0] not in existing:
        raise ValueError("Missing main catalog. Restore the library before opening it.")
    if previous == expected:
        return open_engine()
    if existing:
        backups.mkdir(exist_ok=True, mode=0o700)
        label = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex
        stage = Path(tempfile.mkdtemp(dir=backups, prefix=".partial-"))
        try:
            shutil.copyfile(root / "personal.id", stage / "personal.id")
            if stamp.exists():
                shutil.copyfile(stamp, stage / STAMP)
            for path in existing:
                snapshot(path, stage / path.name)
            stage.rename(backups / label)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    engine = open_engine()
    temp = stamp.with_suffix(".tmp-" + uuid4().hex)
    temp.write_text(json.dumps(expected), encoding="ascii")
    temp.replace(stamp)
    return engine
