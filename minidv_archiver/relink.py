"""Offline, content-verified relocation. Only the active root changes."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from uuid import uuid4

from .config import Config
from .libraries import directory, masks
from .locations import Locations
from .portability import portable_key


def digest(root, relative, size, mtime, listings):
    folder, _, name = relative.rpartition("/")
    # A case-insensitive mount may silently redirect an ancestor as well.
    parent = ""
    for part in folder.split("/") if folder else ():
        if (root, parent) not in listings:
            with directory(root, parent) as fd:
                listings[root, parent] = set(os.listdir(fd))
        if part not in listings[root, parent]:
            raise ValueError("missing exact folder")
        parent = f"{parent}/{part}" if parent else part
    with directory(root, folder) as fd:
        if (root, folder) not in listings:
            listings[root, folder] = set(os.listdir(fd))
        if name not in listings[root, folder]:
            raise ValueError("missing exact name")
        handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(handle, "rb") as stream:
            info = os.fstat(handle)
            if (not stat.S_ISREG(info.st_mode) or info.st_size != size or
                    int(info.st_mtime) != int(mtime) or abs(info.st_mtime - mtime) >= 1):
                raise ValueError("metadata mismatch")
            h = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
            if stream.tell() != size or os.fstat(handle).st_mtime_ns != info.st_mtime_ns:
                raise ValueError("changed during verification")
            return h.hexdigest(), (info.st_dev, info.st_ino)


def preview(db, configured, key, destination):
    bindings = Locations(db, configured)
    roots = [Path(r) for r in bindings.legacy]
    source = next((p for p in roots if bindings.legacy[str(p)][0] == key), None)
    dest = Path(destination)
    if (source is None or not dest.is_absolute() or dest.resolve(strict=True) != dest or
            str(dest) != destination or "," in destination or
            any(dest == p or dest in p.parents or p in dest.parents for p in roots)):
        raise ValueError("Choose a separate absolute destination and a known library.")
    if masks(source) or masks(dest):
        raise ValueError("Move mount exclusions into library settings first.")
    rules = db.execute("SELECT v FROM meta WHERE k='libraries_v1'").fetchone()
    if db.execute("SELECT 1 FROM meta WHERE k='media_library_rescan' AND v!=''").fetchone():
        raise ValueError("Finish queued discovery before relocating.")
    report = dict(library=key, source=str(source), destination=destination, checked=0,
                  conflicts=[], verified_pairs=[], problems=[])
    h = hashlib.sha256()
    h.update(repr((key, str(source), destination, tuple(rules or ()), sorted(bindings.legacy.items()))).encode())
    names = {}
    listings = {}
    for mid, rel, size, mtime in db.execute("""SELECT m.id,l.relative_path,m.size,m.mtime
            FROM media_locations l JOIN media m ON m.id=l.media_id
            WHERE l.library_id=? ORDER BY m.id""", (key,)):
        folded = portable_key(rel)
        try:
            original, src_id = digest(source, rel, size, mtime, listings)
            copied, dst_id = digest(dest, rel, size, mtime, listings)
            if original != copied:
                raise ValueError("different contents")
            group = names.setdefault(folded, [])
            for previous, src, dst in group:
                # Two names for the same file (including hard links) do not
                # demonstrate that the destination preserves both originals.
                if (not all(i[1] for i in (src, dst, src_id, dst_id))
                        or src == src_id or dst == dst_id):
                    report["conflicts"].append([previous, mid])
                else:
                    report["verified_pairs"].append([previous, mid])
            group.append((mid, src_id, dst_id))
        except (OSError, ValueError, TypeError) as exc:
            report["problems"].append([mid, str(exc)])
            continue
        report["checked"] += 1
        h.update(repr((mid, rel, size, mtime, original)).encode())
    if report["checked"] and not report["problems"] and not report["conflicts"]:
        report["confirmation"] = h.hexdigest()
    return report


def confirm(db, configured, key, destination, token):
    with db:
        db.execute("BEGIN IMMEDIATE")
        report = preview(db, configured, key, destination)
        if not token or report.get("confirmation") != token:
            raise ValueError("Blocked or stale relocation. Review a fresh preview.")
        db.execute("UPDATE media_roots SET root=? WHERE id=?", (destination, key))
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library")
    parser.add_argument("destination")
    parser.add_argument("--confirm")
    args = parser.parse_args()
    cfg = Config()
    dest = Path(args.destination)
    if dest == cfg.storage or cfg.storage in dest.parents or dest in cfg.storage.parents:
        parser.error("Keep originals separate from generated storage.")
    path = cfg.state / "jobs.db"
    mode = "rw" if args.confirm else "ro"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)) as db:
        params = cfg.media_dirs, args.library, args.destination
        if args.confirm:
            backup = path.with_name(f"before-relink-{uuid4().hex}.db")
            with closing(sqlite3.connect(backup)) as out:
                db.backup(out)
                if out.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError("Backup verification failed.")
            print("Verified backup", backup.name)
            confirm(db, *params, args.confirm)
            print("Relinked. Update the configured root in every service before restarting.")
        else:
            db.execute("BEGIN")
            report = preview(db, *params)
            print(json.dumps(report, indent=2))
            if "confirmation" not in report:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
