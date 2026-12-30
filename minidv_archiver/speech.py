"""Offline English speech worker. Only the speech database is writable here."""
from __future__ import annotations

from contextlib import closing
import json
import os
import re
import sqlite3
import subprocess
import time

from .runtime import background_priority
from .config import Config
from .media_library import require_original, video_path

VERSION = "large-v3-turbo-en-no-vad-1"
RATE = 16000


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower().replace("-", "").replace("’", "").replace("'", ""))


def joined_words(words):
    # Whisper sometimes splits a hyphenated word across several timestamps.
    out = []
    for start, end, text in words:
        text = text.strip()
        if out and text.startswith("-"):
            out[-1][1] = end
            out[-1][2] += text
        else:
            out.append([start, end, text])
    return out


def load_model(config):
    from faster_whisper import WhisperModel
    precision = "int8"
    if getattr(config, "runtime", "") == "standalone":
        from ctranslate2 import get_supported_compute_types
        if "int8" not in get_supported_compute_types("cpu"):
            precision = "float32"
    return WhisperModel(str(config.state / "models" / "speech"), device="cpu",
                        compute_type=precision, cpu_threads=2, num_workers=1, local_files_only=True)


def transcribe(model, path):
    if not path:
        raise FileNotFoundError()
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0",
                                     "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
                                    stderr=subprocess.DEVNULL, timeout=60)
    if not probe.strip():
        return []
    try:
        return _decode(model, path, strict=True)
    except _DecodeError:
        # Discard the entire partial result. Preserve gaps so timestamps still
        # refer to the original video even when AAC packets cannot be decoded.
        return _decode(model, path, strict=False)


class _DecodeError(RuntimeError):
    pass


def _words(model, samples, offset):
    import numpy as np
    duration = len(samples) / RATE

    def aligned(audio):
        segments, _ = model.transcribe(audio, language="en", beam_size=3, temperature=0,
                                       condition_on_previous_text=False, word_timestamps=True,
                                       vad_filter=False)
        # Iteration itself can fail. Do not retain a partial chunk on retry.
        return [w for segment in segments for w in segment.words or ()]

    try:
        words = aligned(samples)
    except IndexError as exc:
        if "boolean index did not match" not in str(exc):
            raise
        # A tiny final window can leave Whisper with no alignment indices.
        words = aligned(np.pad(samples, (0, RATE)))
    return [[round(offset + w.start, 2), round(offset + min(duration, w.end), 2), w.word.strip()]
            for w in words if 0 <= w.start < duration and w.end >= w.start]


def _decode(model, path, *, strict):
    import numpy as np
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if strict:
        cmd.append("-xerror")
    cmd += ["-threads", "1", "-i", str(path), "-map", "0:a:0", "-vn"]
    if not strict:
        cmd += ["-af", f"aresample={RATE}:async=1:first_pts=0"]
    cmd += ["-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    words = []
    offset = 0
    chunk = 2 * RATE * 300
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            while raw := proc.stdout.read(chunk):
                if len(raw) < chunk and proc.wait():
                    raise _DecodeError("Audio decode failed")
                samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
                words.extend(_words(model, samples, offset))
                offset += len(samples) / RATE
            if proc.wait() or not offset:
                raise _DecodeError("Audio decode failed")
        finally:
            if proc.poll() is None:
                proc.kill()
    return words


def initialize(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS clips(id INTEGER PRIMARY KEY, sig TEXT, words TEXT);
        CREATE TABLE IF NOT EXISTS terms(term TEXT, id INTEGER, PRIMARY KEY(term,id)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS by_clip ON terms(id);
        CREATE TABLE IF NOT EXISTS progress(singleton INTEGER PRIMARY KEY, data TEXT);
    """)


def save(db, mid, sig, words):
    words = joined_words(words)
    terms = {t for _, _, word in words for t in tokens(word)}
    with db:
        db.execute("DELETE FROM terms WHERE id=?", (mid,))
        db.executemany("INSERT INTO terms VALUES(?,?)", ((t, mid) for t in terms))
        db.execute("REPLACE INTO clips VALUES(?,?,?)", (mid, sig, json.dumps(words)))


def catalog(config):
    with closing(sqlite3.connect(f"file:{config.state}/jobs.db?mode=ro", uri=True)) as src:
        from .locations import Locations
        bindings = Locations(src, getattr(config, "media_dirs", None), verify=False)
        return {r["id"]: r for r in bindings.read(src, "*", """
            WHERE kind='video' AND status='ready' AND coalesce(split,0)=0
            AND (playable=1 OR proxy=1) ORDER BY duration, id
        """, speech=True)}


def signature(row):
    return json.dumps([VERSION, row.get("_signature_path", row["path"]), row["size"], row["mtime"], row["proxy"],
                       row["clip_start"], row["clip_end"]])


def main():
    background_priority(15)
    config = Config()
    db = sqlite3.connect(config.state / "speech.db")
    initialize(db)
    model = None
    retry = {}
    while True:
        rows = catalog(config)
        known = dict(db.execute("SELECT id,sig FROM clips"))
        with db:
            for mid in known.keys() - rows.keys():
                db.execute("DELETE FROM terms WHERE id=?", (mid,))
                db.execute("DELETE FROM clips WHERE id=?", (mid,))
        pending = [r for mid, r in rows.items() if known.get(mid) != signature(r)]
        done = len(rows) - len(pending)
        retry = {mid: until for mid, until in retry.items() if mid in rows and until > time.monotonic()}
        failed = len(retry)
        consecutive = 0

        def report(state):
            with db:
                db.execute("REPLACE INTO progress VALUES(1,?)", (json.dumps(dict(
                    state=state, total=len(rows), done=done, failed=failed, updated=time.time())),))

        started = time.monotonic()
        for row in pending:
            if row["id"] in retry:
                continue
            if time.monotonic() - started > 1800:
                break  # Refresh the catalog during a large import.
            report("running")
            if model is None:
                model = load_model(config)
            try:
                if "_signature_path" in row and row["playable"]:
                    require_original(row)
                words = transcribe(model, video_path(config, row))
                if "_signature_path" in row and row["playable"]:
                    require_original(row)
            except Exception as exc:
                print("Speech failed", row["id"], type(exc).__name__)
                failed += 1
                retry[row["id"]] = time.monotonic() + 3600
                consecutive += 1
                if consecutive >= 5:
                    break
                continue
            save(db, row["id"], signature(row), words)
            done += 1
            consecutive = 0
        else:
            report("retry" if failed else "idle")
            model = None
            time.sleep(300)
            continue
        if consecutive >= 5:
            report("retry")
            time.sleep(300)


if __name__ == "__main__":
    main()
