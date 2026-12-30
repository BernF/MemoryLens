"""Personal catalog ownership and restart recovery. No machine-wide service."""
import os
import sys
import threading

from minidv_archiver.store import FACES_KEY
from minidv_archiver.vision import VISION_KEY


def lock_catalog(root, name="service"):
    """Keep this handle open. The OS releases the lock even after a crash."""
    path = root / (name + ".lock")
    if path.is_symlink():
        raise RuntimeError("Invalid catalog lock.")
    handle = path.open("a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise RuntimeError("This personal library is already open.") from exc
    return handle


def watch_worker():
    # A worker may only operate while its owning service keeps this pipe open.
    if sys.stdin.buffer.readline() != b"personal-worker\n":
        raise RuntimeError("Start analysis from MemoryLens.")

    def orphaned():
        os.read(sys.stdin.fileno(), 1)
        os._exit(1)

    threading.Thread(target=orphaned, daemon=True).start()


def recover(store, *, analysis_only=False):
    for build in store.list_builds():
        if build["status"] not in ("QUEUED", "RUNNING"):
            continue
        if build["key"] in (FACES_KEY, VISION_KEY):
            store.put_build(dict(build, status="CANCELLED", detail="Interrupted. Resume from Analysis."))
        elif not analysis_only and build.get("mode") == "memory":
            mid = build["memory_id"]
            record = store.memory_get(mid)
            if record and record["status"] == "READY":
                store.put_build(dict(build, status="READY"))
            elif record:
                store.memory_update(mid, status="QUEUED", progress=0, error=None)
                store.put_build(dict(build, status="QUEUED", progress=0))
            else:
                store.put_build(dict(build, status="CANCELLED"))
