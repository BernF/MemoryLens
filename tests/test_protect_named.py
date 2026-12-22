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
