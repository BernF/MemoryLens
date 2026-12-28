"""Read-only library migration assessment. Reports contain private paths."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import unicodedata

from . import media_library as media
from .config import Config
from .libraries import directory


def locate(path, roots):
    """Preserve spelling. Never guess which of two configured roots owns a file."""
    source = Path(path)
    if not source.is_absolute() or ".." in source.parts or str(source) != path:
        raise ValueError("unsafe")
    owners = [r for r in roots if r in source.parents]
    if len(owners) != 1:
        raise ValueError("ambiguous" if owners else "unmapped")
    return str(owners[0]), str(source.relative_to(owners[0]))


def portable_key(path):
    return unicodedata.normalize("NFC", path).casefold()


def mappings(rows, roots):
    result, problems, collisions = [], [], defaultdict(list)
    for mid, path, parent in rows:
        if parent is not None:
            result.append(dict(id=mid, parent=parent))
            continue
        try:
            root, rel = locate(path, roots)
        except ValueError as exc:
            problems.append(dict(id=mid, path=path, reason=str(exc)))
            continue
        result.append(dict(id=mid, root=root, relative=rel))
        collisions[root, portable_key(rel)].append(mid)
    return result, problems, [ids for ids in collisions.values() if len(ids) > 1]


def inspect_files(items, attributes):
    """List each parent once. A case-insensitive lookup alone can match another file."""
    groups = defaultdict(list)
    for item in items:
        if "relative" in item:
            folder, _, name = item["relative"].rpartition("/")
            groups[item["root"], folder].append((item["id"], name))
    for (root, folder), group in groups.items():
        try:
            with directory(Path(root), folder) as fd:
                names = set(os.listdir(fd))
                for mid, name in group:
                    size, mtime = attributes[mid]
                    if media.is_dvd({"path": "/" + name}):
                        yield mid, "virtual-title"
                        continue
                    if name not in names:
                        yield mid, "missing-or-renamed"
                        continue
                    try:
                        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError:
                        yield mid, "unreadable"
                        continue
                    if not stat.S_ISREG(info.st_mode):
                        yield mid, "not-regular"
                    elif info.st_size != size or abs(info.st_mtime - (mtime or 0)) >= 1:
                        yield mid, "metadata-changed"
        except (ValueError, OSError):
            for mid, _ in group:
                yield mid, "folder-unavailable"


# Stable row order and typed values detect changed relationships even when totals agree.
def fingerprint(db, table, fields="*"):
    digest = hashlib.sha256()
    count = 0
    order = "term,id" if table == "speech.terms" else "rowid"
    for row in db.execute(f"SELECT {fields} FROM {table} ORDER BY {order}"):
        for value in row:
            data = value if isinstance(value, bytes) else repr(value).encode()
            digest.update(b"B" if isinstance(value, bytes) else b"V")
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
        count += 1
    return dict(rows=count, sha256=digest.hexdigest())


def assess(config, check_files=False):
    roots = media.roots(config)
    jobs = config.state / "jobs.db"
    report = dict(indexes={}, relationships={}, unavailable=[])
    with closing(sqlite3.connect(jobs.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        for alias in ("speech", "vision"):
            path = config.state / (alias + ".db")
            if path.is_file():
                db.execute(f"ATTACH DATABASE ? AS {alias}", (path.resolve().as_uri() + "?mode=ro",))
            else:
                report["unavailable"].append(alias)
        db.execute("BEGIN")
        from .locations import Locations
        bindings = Locations(db, config.media_dirs)
        rows = ((r["id"], r["path"], r["parent_id"])
                for r in bindings.read(db, "id,path,parent_id", "ORDER BY id"))
        items, problems, conflicts = mappings(rows, roots)
        report.update(items=items, problems=problems, conflicts=conflicts)
        report["roots"] = dict(Counter(i["root"] for i in items if "root" in i))
        attrs = {i: (size, mtime) for i, size, mtime in db.execute("SELECT id,size,mtime FROM media")}
        row = db.execute("SELECT v FROM meta WHERE k='libraries_v1'").fetchone()
        report["libraries"] = json.loads(row[0]) if row else {}
        tables = ["face_tracks", "face_persons", "face_feedback", "face_scanned",
                  "ignored_face_tracks", "memories"]
        report["indexes"]["media"] = fingerprint(db, "media", "id,path,parent_id,workspace,kind,size,mtime,"
                                                 "taken,date_fix,album,name,status,proxy,split,clip_start,clip_end")
        checks = dict(parents="SELECT count(*) FROM media WHERE parent_id IS NOT NULL "
                              "AND parent_id NOT IN (SELECT id FROM media)",
                      people="SELECT count(*) FROM face_tracks WHERE person_id NOT IN (SELECT id FROM face_persons)")
        scenes = ["face_tracks", "ignored_face_tracks", "face_scanned"]
        if "vision" not in report["unavailable"]:
            tables += ["vision.scanned", "vision.frames", "vision.tags", "vision.failures", "vision.decode_warnings"]
            scenes.append("vision.scanned")
            for table in ("frames", "tags"):
                checks[table] = (f"SELECT count(*) FROM vision.{table} t WHERE NOT EXISTS "
                                 "(SELECT 1 FROM vision.scanned s WHERE s.tape_id=t.tape_id AND s.scene_id=t.scene_id)")
        if "speech" not in report["unavailable"]:
            tables += ["speech.clips", "speech.terms"]
            checks["clips"] = "SELECT count(*) FROM speech.clips WHERE id NOT IN (SELECT id FROM media)"
            checks["terms"] = "SELECT count(*) FROM speech.terms WHERE id NOT IN (SELECT id FROM speech.clips)"
        for table in scenes:
            checks[table] = (f"SELECT count(*) FROM {table} t WHERE tape_id='@media' AND NOT EXISTS "
                             "(SELECT 1 FROM media m WHERE m.id=t.scene_id)")
        for key, query in checks.items():
            report["relationships"][key] = db.execute(query).fetchone()[0]
        for table in tables:
            report["indexes"][table] = fingerprint(db, table)
    if check_files:
        report["file_issues"] = [dict(id=i, reason=r) for i, r in inspect_files(items, attrs)]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-files", action="store_true", help="Check mounted file names, sizes and timestamps")
    parser.add_argument("--compare", type=Path, help="Compare against a previous private report")
    args = parser.parse_args()
    report = assess(Config(), args.check_files)
    if args.compare:
        before = json.loads(args.compare.read_text())
        report["differences"] = [k for k in report if report[k] != before.get(k)]
    print(json.dumps(report, ensure_ascii=True))
    if report.get("differences") or report["problems"] or any(report["relationships"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
