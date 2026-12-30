"""Personal output locations and explicit, resumable playback-copy batches."""
import json
from pathlib import Path
import shutil
import subprocess
import threading
from uuid import uuid4

from minidv_archiver import libraries, media_library as media


class Outputs:
    def __init__(self, store, storage):
        self.store = store
        self.storage = storage
        self.data = json.loads(store.get_meta("personal_outputs") or "{}")
        self.lock = threading.RLock()
        self.busy = False
        self.message = ""
        self.film_message = ""

    def save(self):
        self.store.set_meta("personal_outputs", json.dumps(self.data))

    def check_source(self, root):
        for item in self.data.get("destinations", {}).values():
            path = Path(item)
            if root == path or path in root.parents or root in path.parents:
                raise ValueError("Keep original and generated files in separate folders.")

    def choose(self, kind, folder, sources):
        if kind not in ("films", "copies"):
            raise ValueError("Unknown destination.")
        base = Path(folder).resolve(strict=True)
        with self.lock:
            if kind == "films" and any(job["status"] in ("QUEUED", "RUNNING")
                                      for job in self.store.list_builds()):
                raise ValueError("Wait for queued films to finish before changing storage.")
            if kind == "copies" and (self.busy or self.data.get("approved")):
                raise ValueError("Finish the approved conversions before changing storage.")
            for source in [self.storage, *map(Path, sources)]:
                if source == base or source in base.parents or base in source.parents:
                    raise ValueError("Choose a separate output folder.")
            token = uuid4().hex
            target = base / f"MemoryLens-{kind}-{token[:8]}"
            target.mkdir(mode=0o700)
            (target / ".memorylens").write_text(token, encoding="ascii")
            self.data.setdefault("destinations", {})[token] = str(target)
            self.data[kind] = token
            self.save()

    def folder(self, token):
        if not token:
            return self.storage / "media" / "proxy"
        target = Path(self.data["destinations"][token])
        marker = target / ".memorylens"
        if (target.resolve(strict=True) != target or marker.is_symlink()
                or marker.read_text(encoding="ascii") != token):
            raise OSError("Reconnect the selected output drive.")
        return target

    def films(self):
        token = self.data.get("films")
        if token:
            return self.folder(token)
        path = self.storage / "memories"
        path.mkdir(exist_ok=True)
        return path

    def proxy(self, mid):
        saved = self.data.get("completed", {}).get(str(mid))
        if not saved:
            return None
        try:
            path = self.folder(saved["token"]) / saved["name"]
            return path if path.is_file() and not path.is_symlink() else None
        except OSError:
            return None

    def offer(self, root, rule):
        scope = libraries.Scope(root, rule)
        with self.lock:
            pending = self.data.setdefault("batches", [])
            known = {mid for batch in pending for mid in batch["ids"]}
            rows = [row for row in self.store.media_needing_proxy(limit=-1)
                    if row["id"] not in known and root in Path(row["path"]).parents
                    and not scope.protects(row["path"], "video")]
            if not rows:
                return
            # Planning allowance for CRF output, including audio. Actual size varies.
            estimate = sum(int(max(row["size"], (row["duration"] or 0) *
                                   (1500000 if (row["height"] or 0) >= 720 else 600000))) for row in rows)
            pending.append(dict(id=uuid4().hex, ids=[r["id"] for r in rows], estimate=estimate))
            self.save()

    def status(self):
        with self.lock:
            batch = next(iter(self.data.get("batches", [])), None)
            paths = self.data.get("destinations", {})
            return dict(films=paths.get(self.data.get("films")), copies=paths.get(self.data.get("copies")),
                        batch=dict(id=batch["id"], count=len(batch["ids"]), estimate=batch["estimate"])
                        if batch else None, approved=bool(self.data.get("approved")),
                        busy=self.busy, message=self.message, film_message=self.film_message)

    def decide(self, batch_id, skip):
        with self.lock:
            batch = next(iter(self.data.get("batches", [])), None)
            if not batch or batch["id"] != batch_id or self.busy:
                raise ValueError("Refresh the conversion list.")
            self.message = ""
            if skip:
                self.data["batches"].pop(0)
                self.data.pop("approved", None)
                self.save()
                return
            self.data["approved"] = batch_id
            self.save()
            self.busy = True
            threading.Thread(target=self.convert, args=(batch,), daemon=True).start()

    def convert(self, batch):
        token = self.data.get("copies")
        try:
            while batch["ids"]:
                mid = batch["ids"][0]
                row = self.store.media_get(mid)
                media.require_original(row)
                target = self.folder(token)
                if not token:
                    target.mkdir(parents=True, exist_ok=True)
                if shutil.disk_usage(target).free < max(row["size"], 100000000):
                    raise OSError("Low storage")
                src = media.source(row)
                dest = target / f"{mid}-{uuid4().hex}.mp4"
                temp = dest.with_suffix(".part.mp4")
                cmd = media.proxy_cmd(self.config, src, temp, media.video_shape(src))
                cmd[cmd.index("-y")] = "-n"
                try:
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    media.require_original(row)
                    self.folder(token)
                    fps = media.file_fps(temp)
                    temp.replace(dest)
                finally:
                    if self.folder(token) == target:
                        temp.unlink(missing_ok=True)
                with self.lock, self.store._lock, self.store._immediate():
                    self.data.setdefault("completed", {})[str(mid)] = dict(token=token, name=dest.name)
                    self.store.media_update(mid, proxy=1, fps=fps)
                    batch["ids"].pop(0)
                    if not batch["ids"]:
                        self.data["batches"].pop(0)
                        self.data.pop("approved", None)
                    self.save()
            self.message = "Playback copies ready."
        except Exception:
            self.message = "Paused. Check the original, destination, available space and codec, then resume."
        finally:
            self.busy = False

    def film_worker(self, engine):
        """Hold queued films while their destination is absent. Never remount it."""
        import time
        while True:
            time.sleep(2)
            if not any(row["status"] == "QUEUED" and row.get("mode") == "memory"
                       for row in self.store.list_builds()):
                continue
            try:
                self.films()
            except OSError:
                self.film_message = "Films paused. Reconnect the selected destination."
                continue
            self.film_message = ""
            build = self.store.claim_next_build()
            if not build:
                continue
            if build.get("mode") != "memory":
                self.store.put_build(dict(build, status="ERROR", error="Unsupported desktop job"))
                continue
            try:
                engine._render_memory(build, lambda progress: None)
                self.store.put_build(dict(build, status="READY"))
            except Exception as exc:
                try:
                    self.films()
                except OSError:
                    self.store.memory_update(build["memory_id"], status="QUEUED", progress=0, error=None)
                    self.store.put_build(dict(build, status="QUEUED"))
                    continue
                self.store.put_build(dict(build, status="ERROR", error=str(exc)[-300:]))
