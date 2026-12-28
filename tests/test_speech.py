import sqlite3

from minidv_archiver import speech, spoken_search
from minidv_archiver.config import Config
from minidv_archiver.store import JobStore


def test_speech(tmp_path):
    cfg = Config(storage=tmp_path)
    cfg.state.mkdir()
    store = JobStore(cfg.state / "jobs.db")
    db = sqlite3.connect(cfg.state / "speech.db")
    speech.initialize(db)
    for i, ws in enumerate(["default", "private"], 1):
        store.media_seen(str(i), album="album", name="video", kind="video", size=1, mtime=1, workspace=ws)
        store.media_update(i, status="ready", playable=1, duration=60, taken="2020-01-01")
        speech.save(db, i, speech.signature(speech.catalog(cfg)[i]),
                    [[20+j, 21+j, t] for j, t in enumerate("Call the phone".split())])

    def search(text="calL da phnoe", **opts):
        return spoken_search.search(cfg, store, dict(speech=text, workspace="default", **opts), None)

    assert search()["total"] == 1
    assert search()["results"][0]["moments"] == [[19, 25]]
    assert search()["results"][0]["snippets"] == ["Call the phone"]
    assert search("phone the call")["total"] == 0
    assert search(kinds=["photo"])["total"] == 0
    assert search(date_from="2021")["total"] == 0
    assert search(people_groups=[[1]])["total"] == 0
    store.matching_scenes = lambda ws, groups: {("@media", "1")}
    store.face_scene_people = lambda **kwargs: {("@media", "1"): {1: [12], 2: [50]}}
    assert search(people_groups=[[1]])["total"] == 1
    assert search(people_groups=[[1]], people_mode="strict")["total"] == 0
    assert search(people_groups=[[2]])["total"] == 0
    assert search(people_groups=[[2]], people_mode="recording")["total"] == 1
    assert search(without=[1])["total"] == 0
    speech.save(db, 1, "changed", [[0, 1, "phone"]])
    assert search("phone")["total"] == 0
    assert db.execute("SELECT count(*) FROM terms WHERE id=1").fetchone()[0] == 1


def test_alignment():
    words = speech.joined_words([[0, 1, "Peek"], [1, 2, "-a"], [2, 3, "-boo"], [11, 12, "again"]])
    assert spoken_search.matches(words, [{"peekaboo": 1}])
    assert not spoken_search.matches(words, [{"peekaboo": 1}, {"again": 1}])


def test_speech_jobs(tmp_path):
    import json
    import time
    from minidv_archiver.speech_jobs import SpeechJobs

    cfg = Config(storage=tmp_path)
    cfg.state.mkdir()
    jobs = SpeechJobs()
    existing = [{"mode": "vision"}]
    assert jobs.builds(cfg, existing) == existing
    store = JobStore(cfg.state / "jobs.db")
    db = sqlite3.connect(cfg.state / "speech.db")
    speech.initialize(db)
    for i, seconds in enumerate([20, 200], 1):
        store.media_seen(str(i), album="album", name="video", kind="video", size=1, mtime=1, workspace="default")
        store.media_update(i, status="ready", playable=1, duration=seconds)

    now = time.time()

    def report(state, done, age=0, failed=0):
        with db:
            db.execute("REPLACE INTO progress VALUES(1,?)", (json.dumps(dict(
                state=state, done=done, total=2, failed=failed, updated=now-age)),))
        return jobs.builds(cfg, existing)

    assert report("running", 0, 120)[0]["eta_s"] is None
    speech.save(db, 1, speech.signature(speech.catalog(cfg)[1]), [])
    row, vision = report("running", 1)
    assert vision == existing[0] and row["status"] == "RUNNING"
    assert row["progress"] == .5 and row["eta_s"] == 1200
    assert report("running", 1, failed=1)[0]["failed"] == 1
    assert report("retry", 1, failed=1)[0]["status"] == "RETRY"
    assert report("idle", 2) == report("running", 1, 3601) == existing
    assert not store.list_builds()
    store.close()
    db.close()
