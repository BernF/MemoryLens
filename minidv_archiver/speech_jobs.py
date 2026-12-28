"""Read-only Jobs view of the optional speech worker."""
from datetime import datetime, timezone
import sqlite3
from threading import Lock
import time

from . import spoken_search
from .speech import catalog, signature


class SpeechJobs:
    def __init__(self):
        self.lock = Lock()
        self.samples = []
        self.eta = None
        self.last = None

    def estimate(self, config, updated, done, total):
        # The worker processes short clips first. Sample remaining media seconds,
        # not video count. Only read local catalog metadata, at most once a minute.
        if self.last is not None and updated - self.last < 60:
            return self.eta
        self.last = updated
        self.eta = None
        with spoken_search.reader(config) as db:
            known = dict(db.execute("SELECT id,sig FROM clips"))
        rows = catalog(config)
        pending = [r for mid, r in rows.items() if known.get(mid) != signature(r)]
        if len(rows) != total or len(pending) != total - done:
            return None  # Catalog or worker advanced between snapshots.
        remaining = sum(r["duration"] or 0 for r in pending)
        if self.samples and remaining > self.samples[-1][1]:
            self.samples.clear()
        self.samples.append((updated, remaining))
        self.samples = self.samples[-31:]
        start, initial = self.samples[0]
        elapsed = updated - start
        if elapsed >= 120 and initial > remaining > 0:
            self.eta = round(elapsed * remaining / (initial - remaining))
        return self.eta

    def builds(self, config, builds):
        # A missing or temporarily unavailable speech index must not hide other jobs.
        try:
            with self.lock:
                report = spoken_search.status(config)
                if not report:
                    return builds
                state = report["state"]
                updated = float(report["updated"])
                done, total, failed = (int(report[k]) for k in ("done", "total", "failed"))
                if state == "idle" or not total:
                    self.reset()
                    return builds
                status = {"running": "RUNNING", "retry": "RETRY"}[state]
                # Long videos can go a while without an update. Never count an
                # abandoned worker report as active indefinitely.
                if time.time() - updated > 3600:
                    self.reset()
                    return builds
                eta = None
                if self.last is not None and updated < self.last:
                    self.reset()
                if failed or state != "running":
                    self.reset()
                else:
                    try:
                        eta = self.estimate(config, updated, done, total)
                    except sqlite3.Error:
                        self.reset()
                row = dict(key="_speech/INDEX", mode="speech", tape_id="_speech", token="INDEX",
                           title="Speech recognition", status=status, done=done, total=total,
                           progress=done / total, eta_s=eta, failed=failed,
                           detail=f"{done:,} of {total:,} videos · {failed:,} failed",
                           updated_at=datetime.fromtimestamp(updated, timezone.utc).isoformat())
                return [row, *builds]
        except (sqlite3.Error, KeyError, TypeError, ValueError, OverflowError, OSError):
            return builds

    def reset(self):
        self.samples.clear()
        self.last = self.eta = None


speech_jobs = SpeechJobs()
