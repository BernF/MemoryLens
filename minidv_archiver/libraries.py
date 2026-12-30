"""Private discovery rules within administrator-mounted library roots."""
from __future__ import annotations

import json
import os
import re
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import media_library as ml


def masks(root):
    """Recognize read-only empty bind mounts used by the local Compose setup."""
    result = []
    try:
        with open("/proc/self/mountinfo") as mounts:
            for line in mounts:
                source, target, flags = line.split()[3:6]
                if "ro" not in flags.split(",") or not source.endswith(("/local/empty", "/local/empty-file")):
                    continue
                path = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), target))
                if root in path.parents:
                    result.append(str(path.relative_to(root)))
    except FileNotFoundError:
        pass
    return sorted(result)


def defaults(root):
    return dict(name=root.name, enabled=True, kinds=["photo", "video"], include=[], exclude=[])


def relative(value):
    if not isinstance(value, str) or not value or len(value) > 4096 or "\0" in value:
        raise ValueError("Invalid library path.")
    if any(not part or part.startswith(".") or part.lower() in ml.SKIP_DIRS for part in value.split("/")):
        raise ValueError("Choose a visible path inside the library.")
    return value


def validate(rule):
    if not isinstance(rule, dict) or set(rule) != {"name", "enabled", "kinds", "include", "exclude"}:
        raise ValueError("Invalid library settings.")
    if type(rule["enabled"]) is not bool or not isinstance(rule["name"], str) or not 1 <= len(rule["name"].strip()) <= 100:
        raise ValueError("Enter a library name of up to 100 characters.")
    kinds = rule["kinds"]
    if not isinstance(kinds, list) or not kinds or any(k not in ("photo", "video") for k in kinds):
        raise ValueError("Select photos, videos or both.")
    for key in ("include", "exclude"):
        paths = rule[key]
        if not isinstance(paths, list) or len(paths) > 500:
            raise ValueError("Use at most 500 paths per list.")
        for path in paths:
            relative(path)
    if any(within(path, set(rule["exclude"])) for path in rule["include"]):
        raise ValueError("An included folder is also excluded. Remove the conflicting rule.")
    return rule


def state(store):
    raw = store.get_meta("libraries_v1")
    return json.loads(raw) if raw else {"revision": 0, "rules": {}}


def active_rules(store):
    rules = state(store)["rules"]
    current = store.locations.current
    return {current.get(root, root): rule for root, rule in rules.items() if not current or root in current}


def boundaries(config, root):
    # A nested mount has its own discovery policy. Never import it twice.
    return sorted(set(masks(root)) | {str(r.relative_to(root)) for r in ml.roots(config)
                                      if root in r.parents})


def describe(config, store):
    current = state(store)
    rules = active_rules(store)
    return {"revision": current["revision"], "items": [
        dict(root=str(root), rule=rules.get(str(root), defaults(root)), locked=boundaries(config, root))
        for root in ml.roots(config)]}


def within(path, parents):
    while parents:
        if path in parents:
            return True
        path, sep, _ = path.rpartition("/")
        if not sep:
            break
    return False


class Scope:
    def __init__(self, root, rule, config=None):
        self.root = root
        self.rule = rule
        self.locked = boundaries(config, root) if config else masks(root)
        self.skip = set(self.locked + rule["exclude"])
        self.includes = set(rule["include"])
        self.errors = 0
        self.present = set()
        self.entries = 0
        self.skipped = 0

    def allows(self, rel, kind=None):
        if not self.rule["enabled"] or within(rel, self.skip):
            return False
        inside = not self.includes or within(rel, self.includes)
        if kind is None:
            return inside or within_any_child(rel, self.includes)
        return inside and kind in self.rule["kinds"]

    def protects(self, path, kind):
        rel = Path(path).relative_to(self.root).as_posix()
        if not self.allows(rel, kind):
            return True
        if ml.is_dvd({"path": path}):
            return any(part.lower().startswith(rel.lower() + "_") and ml._DVD_PART.fullmatch(Path(part).name)
                       for part in self.skip)
        return False


def within_any_child(rel, paths):
    return any(p.startswith(rel + "/") for p in paths)


@contextmanager
def directory(root, rel=""):
    """Walk components by descriptor, never resolving user-selected symlinks."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        if rel != "":
            for part in relative(rel).split("/"):
                child = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = child
        yield fd
    finally:
        os.close(fd)


def browse(root, rel, check=False, config=None):
    hidden = set(boundaries(config, root) if config else masks(root))
    if rel != "" and within(relative(rel), hidden):
        raise ValueError("This path is masked by Docker.")
    folders, files = [], []
    with directory(root, rel) as fd, os.scandir(fd) as entries:
        for entry in entries:
            name = entry.name
            if (f"{rel}/{name}" if rel else name) in hidden:
                continue
            if name.startswith(".") or name.lower() in ml.SKIP_DIRS or entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                folders.append(name)
            elif (ml.kind_of(Path(name)) and not ml._SCREENSHOT.match(name)
                  and (not ml._DVD_FILE.match(name) or ml._DVD_PART.match(name))
                  and entry.is_file(follow_symlinks=False)):
                files.append(name)
            else:
                continue
            if check:
                return {"status": "Readable"}
    if check:
        return {"status": "Readable, no visible folders or media"}
    return {"folders": sorted(folders, key=str.casefold), "files": sorted(files, key=str.casefold)}


def preview(scope, store, progress):
    """Compare file metadata only. Never enqueue work or write the catalog."""
    known = {r["path"]: r for r in store.media_paths() if scope.root in Path(r["path"]).parents}
    counts = dict(new=0, changed=0, unchanged=0, photo=0, video=0, bytes=0)
    samples = []
    for path, _, kind, size, mtime in ml.walk_scope(scope, progress):
        row = known.get(str(path))
        counts[kind] += 1
        if row and row["size"] == size and abs((row["mtime"] or 0) - mtime) < 1:
            counts["unchanged"] += 1
            continue
        counts["changed" if row else "new"] += 1
        counts["bytes"] += size
        if len(samples) < 8:
            samples.append(str(path.relative_to(scope.root)))
    counts["retained"] = sum(scope.protects(r["path"], r["kind"]) for r in known.values())
    return dict(counts, samples=samples, errors=scope.errors, skipped=scope.skipped)


# One preview at a time per API process. No long-running request holds a database lock.
_lock = threading.Lock()
_job = {}


def start_preview(scope, store):
    token = uuid.uuid4().hex
    with _lock:
        if _job.get("running"):
            raise RuntimeError("Another import preview is running.")
        _job.clear()
        _job.update(token=token, running=True, checked=0, cancel=False)

    def report(n):
        with _lock:
            _job["checked"] = n
            if _job["cancel"]:
                raise RuntimeError("Preview stopped.")

    def run():
        try:
            result = {"result": preview(scope, store, report)}
        except RuntimeError:
            result = {"error": "Preview stopped."}
        except Exception:
            result = {"error": "Preview failed. Check the library connection."}
        with _lock:
            _job.update(result, running=False)

    threading.Thread(target=run, daemon=True).start()
    return {"token": token}


def request(config, store, body):
    if not isinstance(body, dict):
        raise ValueError("Invalid library request.")
    op = body.get("action")
    if op in ("progress", "cancel"):
        with _lock:
            if not _job or body.get("token") != _job["token"]:
                raise ValueError("Preview expired. Start a new preview.")
            if op == "cancel":
                _job["cancel"] = True
            return dict(_job)
    root = next((r for r in ml.roots(config) if str(r) == body.get("root")), None)
    if root is None or not root.is_absolute() or root == Path("/"):
        raise ValueError("Choose a configured library.")
    try:
        if op in ("browse", "check"):
            return browse(root, body.get("path", ""), op == "check", config)
        current = state(store)
        revision = body.get("revision")
        if type(revision) is not int or revision != current["revision"]:
            raise RuntimeError("Library settings changed. Reload before continuing.")
        if op == "scan":
            rule = active_rules(store).get(str(root), defaults(root))
            if not rule["enabled"]:
                raise ValueError("Enable this library before scanning.")
            browse(root, "", True, config)
            store.queue_library(str(root), revision)
            return {"queued": True}
        rule = validate(body.get("rule"))
        if op == "preview":
            if not rule["enabled"]:
                raise ValueError("Enable this library to preview imports.")
            return start_preview(Scope(root, rule, config), store)
        if op == "save":
            store.save_library(str(root), revision, rule)
            return describe(config, store)
        raise ValueError("Unknown library action.")
    except OSError as exc:
        raise ValueError("Folder unavailable. Check the mount and permissions.") from exc
