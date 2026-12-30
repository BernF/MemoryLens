"""A library binding is fixed for the lifetime of a worker. Relink offline."""
import os
from pathlib import Path

from .runtime import source_paths


class Locations:
    def __init__(self, db, configured=None, *, verify=True):
        self.current = {}
        self.legacy = {}
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='media_roots'").fetchone():
            return
        if configured is None:
            configured = os.getenv("MINIDV_MEDIA_DIRS", "")
        roots = [str(Path(r)) for r in source_paths(configured)]
        for key, old, root in db.execute("SELECT id,legacy_root,root FROM media_roots"):
            self.current[old] = root
            self.legacy[root] = (key, old)
        if not roots or sorted(roots) != sorted(self.legacy):
            raise ValueError("Mounted library configuration changed. Review the bindings offline.")
        for root in roots:
            path = Path(root)
            if (not path.is_absolute() or ".." in path.parts or path == Path("/")
                    or any(str(p) in self.legacy for p in path.parents)):
                raise ValueError("Invalid library root.")
        if verify:
            # Compare every legacy path before serving mapped data. No file IO.
            bad = db.execute("""SELECT m.id FROM media m
                LEFT JOIN media_locations l ON l.media_id=m.id
                LEFT JOIN media_roots r ON r.id=l.library_id
                WHERE (m.parent_id IS NULL AND (r.id IS NULL OR
                    m.path != r.legacy_root || '/' || l.relative_path OR
                    l.relative_path='' OR instr('/'||l.relative_path||'/', '/../') OR
                    instr('/'||l.relative_path||'/', '/./') OR instr('/'||l.relative_path||'/', '//')))
                    OR (m.parent_id IS NOT NULL AND l.media_id IS NOT NULL) LIMIT 1""").fetchone()
            if bad:
                raise ValueError(f"Check the location of media {bad[0]}.")

    def read(self, db, columns, where="", args=(), *, speech=False):
        query = f"SELECT {columns} FROM media {where}"
        if self.current:
            fields = "m.*" if columns == "*" else columns
            query = f"""SELECT {fields},r.root AS _root,l.relative_path AS _rel,r.legacy_root AS _old
                FROM media m LEFT JOIN media_locations l ON l.media_id=m.id
                LEFT JOIN (SELECT id AS uuid,root,legacy_root FROM media_roots) r ON r.uuid=l.library_id
                {where}"""
        cursor = db.execute(query, args)
        names = [c[0] for c in cursor.description]
        for values in cursor:
            row = dict(zip(names, values))
            if self.current:
                root, rel, old = row.pop("_root"), row.pop("_rel"), row.pop("_old")
                if row.get("parent_id") is None:
                    if (not root or self.current.get(old) != root or not rel or
                            row["path"] != old + "/" + rel or
                            any(p in ("", ".", "..") for p in rel.split("/"))):
                        raise ValueError("Missing or invalid media binding.")
                    if speech:
                        row["_signature_path"] = row["path"]
                    row["path"] = root + "/" + rel
            yield row

    def identify(self, path):
        for root, (key, old) in self.legacy.items():
            if path.startswith(root + "/"):
                relative = path[len(root) + 1:]
                if all(p not in ("", ".", "..") for p in relative.split("/")):
                    return key, relative, old + "/" + relative
        raise ValueError("File is outside the configured libraries.")
