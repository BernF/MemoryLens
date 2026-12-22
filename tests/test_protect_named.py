"""Named membership is opt-in per deployment and immutable to background jobs."""
import numpy as np
import pytest

from minidv_archiver import faces, face_refine
from minidv_archiver.config import Config
from minidv_archiver.engine import Engine

VECTOR = np.array([1, 0, 0], dtype=np.float32)


@pytest.fixture
def engine(tmp_path):
    app = Engine(Config(storage=tmp_path, faces_protect_named=True), role="api")
    yield app
    app.store.close()


def add(store, scene, pid=None):
    pid = pid or store.face_person_create("default", VECTOR.tobytes(), 1)
    tid, = store.face_save_scene("@media", str(scene), "model", [
        dict(person_id=pid, workspace="default", embedding=VECTOR.tobytes(), quality=1, times=[1])])
    store.face_save_refined(tid, arc=VECTOR.tobytes(), rq=50, frontal=1, tag="test")
    return pid, tid


def version(app, pid):
    return next(p["membership"] for p in app.persons("default") if p["id"] == pid)


def name(app, pid):
    app.update_person(pid, name="Ada", membership=version(app, pid))


def test_scan_and_scene_replacement_cannot_change_named_people(engine):
    s = engine.store
    pid, tid = add(s, 1)
    match = faces.Matcher(s, 0.4)
    assert match.assign("default", VECTOR) == pid
    name(engine, pid)
    assert match.assign("default", VECTOR) != pid
    assert ("@media", "1") in s.face_scanned_keys("next-model")
    assert s.face_save_scene("@media", "1", "next-model", []) is None
    assert s.face_save_scene("@media", "2", "model", [{"person_id": pid}]) is None
    assert s.face_drop_tracks("@media", ["1"]) == ([], set())
    assert s.face_track(tid)["person_id"] == pid


def test_protected_people_are_suggested_only_until_approved(engine):
    s = engine.store
    pid, a = add(s, 1)
    name(engine, pid)
    _, b = add(s, 2)
    _, c = add(s, 3)
    face_refine.recluster(engine.config, s, "default")
    src = s.face_track(b)["person_id"]
    assert src == s.face_track(c)["person_id"] != pid
    suggestion, = engine.face_suggestions("default")
    assert suggestion["suggest"]["id"] == pid
    assert suggestion["membership"] == engine.person(src)["membership"]
    engine.merge_persons(src, pid, source_version=suggestion["membership"], target_version=version(engine, pid))
    face_refine.recluster(engine.config, s, "default")
    assert {t["id"] for t in s.face_tracks(pid)} == {a, b, c}
    engine.move_face(c, None)
    face_refine.recluster(engine.config, s, "default")
    assert {t["id"] for t in s.face_tracks(pid)} == {a, b}
    assert not engine.face_suggestions("default")


def test_stale_approval_and_duplicate_name_do_not_merge(engine):
    s = engine.store
    pid, a = add(s, 1)
    name(engine, pid)
    src, b = add(s, 2)
    before = version(engine, src)
    with pytest.raises(ValueError):
        engine.update_person(src, name="Ada", membership=before)
    add(s, 3, src)
    with pytest.raises(ValueError):
        engine.merge_persons(src, pid, source_version=before, target_version=version(engine, pid))
    with pytest.raises(ValueError):
        engine.update_person(src, name="Another", membership=before)
    assert s.face_track(b)["person_id"] == src
    assert [t["id"] for t in s.face_tracks(pid)] == [a]


def test_reject_stale_or_invalid_regrouping(engine):
    s = engine.store
    pid, a = add(s, 1)
    src, b = add(s, 2)
    gen = s.faces_gen()
    name(engine, pid)
    assert not s.face_apply_clusters("default", gen, [])
    for dest, track in [(pid, b), (src, a)]:
        assert not s.face_apply_clusters("default", s.faces_gen(), [{"person_id": dest, "tracks": [track]}])
    assert s.face_track(a)["person_id"] == pid
    assert s.face_track(b)["person_id"] == src


def queue(app):
    s = app.store
    pid, _ = add(s, 1)
    name(app, pid)
    a, _ = add(s, 2)
    add(s, 3, a)
    b, _ = add(s, 4)
    cards = [{"id": p, "membership": version(app, p)} for p in (a, b)]
    return pid, {"target_version": version(app, pid), "cards": cards}


def test_approve_all_one_person(engine):
    target, payload = queue(engine)
    result = engine.approve_suggestions(target, payload)
    assert result == {"id": target, "faces": 3, "approved": 2}
    assert len(engine.store.face_tracks(target)) == 4
    assert len(engine.persons("default")) == 1
    with pytest.raises(ValueError):
        engine.approve_suggestions(target, payload)


@pytest.mark.parametrize("change", ["new", "rejected", "duplicate", "missing", "membership", "renamed", "hidden"])
def test_approve_all_refuses_changed_review(engine, change):
    target, payload = queue(engine)
    cards = payload["cards"]
    other = cards[-1]["id"]
    if change == "new":
        add(engine.store, 5)
    elif change == "rejected":
        engine.reject_suggestion(other, target)
    elif change == "duplicate":
        cards.append(cards[-1])
    elif change == "missing":
        cards.pop()
    elif change == "membership":
        add(engine.store, 5, other)
    elif change == "hidden":
        engine.update_person(other, hidden=True)
    elif change == "renamed":
        engine.update_person(target, name="Pat", membership=version(engine, target))
    before = engine.persons("default")
    with pytest.raises(ValueError):
        engine.approve_suggestions(target, payload)
    assert engine.persons("default") == before


def test_approve_all_rolls_back_failed_refresh(engine, monkeypatch):
    target, payload = queue(engine)
    before = engine.persons("default")

    def fail(store, pid):
        assert len(store.face_tracks(pid)) == 4
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(faces, "recompute_person", fail)
    with pytest.raises(RuntimeError, match="simulated failure"):
        engine.approve_suggestions(target, payload)
    assert engine.persons("default") == before
    assert engine.store.face_feedback() == []


def test_review_excludes_one_appearance_from_a_mixed_suggestion(engine):
    target, payload = queue(engine)
    src = payload["cards"][0]["id"]
    bad, good = engine.store.face_tracks(src)
    before = engine.persons("default")
    data = engine.suggestion_review(target, "default")
    assert before == engine.persons("default")
    assert len(data["tracks"]) == len(data["scenes"]) == 3
    assert all(t["times"] == [1] for t in data["tracks"])
    assert all(t["scene_id"] != "1" for t in data["tracks"])
    with pytest.raises(FileNotFoundError):
        engine.suggestion_review(target, "other")
    data["excluded"] = [bad["id"]]
    assert engine.approve_suggestions(target, data)["faces"] == 2
    assert engine.store.face_track(bad["id"])["person_id"] == src
    assert engine.store.face_track(good["id"])["person_id"] == target
    assert engine.store.face_person(src)["name"] is None
    assert not engine.suggestion_review(target, "default")["tracks"]


def test_review_reject_everything_and_invalid_track_rollback(engine):
    target, _ = queue(engine)
    before = engine.persons("default")
    data = engine.suggestion_review(target, "default")
    with pytest.raises(ValueError):
        engine.approve_suggestions(target, dict(data, excluded=[engine.store.face_tracks(target)[0]["id"]]))
    assert engine.persons("default") == before
    assert not engine.store.face_feedback()
    data["excluded"] = [t["id"] for t in data["tracks"]]
    assert engine.approve_suggestions(target, data)["faces"] == 0
    assert not engine.face_suggestions("default")
    assert engine.persons("default") == before


def test_review_combines_one_recording_without_losing_preview_times(engine):
    data = faces.appearances(engine.store, [
        dict(id=i, tape_id="@media", scene_id="3", times=ts, quality=1)
        for i, ts in [(1, [2, 3]), (2, [7, 12])]], include_times=True)
    scene, = data["scenes"]
    assert scene["tracks"] == [1, 2]
    assert scene["segments"] == [[2, 3], [7, 7], [12, 12]]
    assert data["tracks"][1]["first"] == 7


def test_media_details_review(engine):
    s = engine.store
    s.media_seen("/test", album="demo", name="test", kind="video", size=1, mtime=1, workspace="default")
    ada = s.face_person_create("default")
    other = s.face_person_create("default")
    a, b, c = s.face_save_scene("@media", "1", "model", [
        dict(person_id=pid, workspace="default", embedding=VECTOR.tobytes(), quality=1, times=[1, 2, 7])
        for pid in (ada, other, other)])
    _, outside = add(s, 2, other)
    name(engine, ada)
    s.face_save_refined(b, arc=VECTOR.tobytes(), rq=50, frontal=1, tag="test")
    data = engine.media_details(None, 1)
    assert data["tracks"][0]["segments"] == [[1, 2], [7, 7]]

    def edit(action, tid=None, **kw):
        return engine.media_details(None, 1, dict(action=action, track_id=tid, version=data["version"], **kw))

    with pytest.raises(FileNotFoundError):
        engine.media_details("other", 1)
    for tid in (a, outside):
        with pytest.raises(ValueError):
            edit("ignore", tid)
    with pytest.raises(ValueError):
        edit("assign", b, person_id=ada, name="Stale")
    updated = edit("assign", c, person_id=ada, name="Ada")
    with pytest.raises(ValueError):
        edit("ignore-all")
    data = updated
    data = edit("ignore-all")
    assert [t["id"] for t in data["ignored"]] == [b]
    assert [t["person_id"] for t in data["tracks"]] == [ada, ada]
    assert s.face_track(outside)["person_id"] == other
    assert s.face_track(b) is None
    data = edit("unassign", c)
    assert s.face_track(c)["person_id"] != ada
    data = edit("ignore", c)
    data = edit("restore", b)
    assert s.face_track(b)["person_id"] not in (ada, other)
    assert s._conn.execute("SELECT refined FROM face_tracks WHERE id=?", (b,)).fetchone()[0] == "test"
    data = edit("restore-all")
    assert not data["ignored"] and len(data["tracks"]) == 3
    assert s.face_track(a)["person_id"] == ada


def test_ignored_alone_blocks_replacement(engine):
    s = engine.store
    pid, tid = add(s, 1)
    version = s.media_faces("default", 1)["version"]
    s.edit_media_faces("default", 1, dict(action="ignore-all", version=version), faces.recompute_person)
    assert not s.face_person(pid)
    assert ("@media", "1") in s.face_scanned_keys("next-model")
    assert s.face_save_scene("@media", "1", "next-model", []) is None
    assert s.media_faces("default", 1)["ignored"][0]["id"] == tid


def test_details_create_person_moves_only_one_appearance(engine):
    s = engine.store
    s.media_seen("/test", album="demo", name="test", kind="video", size=1, mtime=1, workspace="default")
    old = s.face_person_create("default")
    a, b = s.face_save_scene("@media", "1", "model", [
        dict(person_id=old, workspace="default", embedding=VECTOR.tobytes(), quality=1, times=[2, 7])
        for _ in range(2)])
    _, outside = add(s, 2, old)
    initial = engine.media_details(None, 1)
    assert not initial["names"]

    def create(state, tid, name):
        return engine.media_details(None, 1, dict(action="create-person", track_id=tid,
                                                 name=name, version=state["version"]))

    for invalid in [" ", None, "x" * 81]:
        with pytest.raises(ValueError):
            create(initial, a, invalid)
    with pytest.raises(ValueError):
        create(initial, outside, "Other")
    updated = create(initial, a, "  Zoë  ")
    new = s.face_track(a)["person_id"]
    assert updated["names"] == [dict(id=new, name="Zoë")]
    assert new != old and s.face_person(old)["name"] is None
    assert [t["id"] for t in s.face_tracks(new)] == [a]
    assert s.face_tracks(new)[0]["times"] == [2, 7]
    assert s.face_track(b)["person_id"] == s.face_track(outside)["person_id"] == old
    assert s.face_save_scene("@media", "1", "next-model", []) is None
    with pytest.raises(ValueError):
        create(initial, b, "Stale")
    with pytest.raises(ValueError):
        create(updated, b, " ZOË ")
    with pytest.raises(ValueError):
        create(updated, a, "Already named")
    assert len(s.face_persons("default")) == 2
    result = engine.media_details(None, 1, dict(action="ignore-all", version=updated["version"]))
    assert [t["id"] for t in result["tracks"]] == [a]
    assert s.face_track(outside)["person_id"] == old
