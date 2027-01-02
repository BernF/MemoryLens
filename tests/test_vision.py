import json
import os
import shutil
import subprocess
import time

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

from minidv_archiver import media_library as ml  # noqa: E402
from minidv_archiver import vision  # noqa: E402
from minidv_archiver.config import Config  # noqa: E402
from minidv_archiver.store import JobStore  # noqa: E402

AXES = {"red": 0, "green": 1, "blue": 2, "white": 3}


class FakeEncoder:
    """A picture becomes the direction of its main colour; a word its colour's
    direction. Enough to check what the index and the search do with vectors."""

    def image(self, rgb):
        v = np.zeros(vision.DIM, np.float32)
        r, g, b = (float(x) for x in rgb.reshape(-1, 3).mean(axis=0))
        if min(r, g, b) > 200:
            v[3] = 1
        else:
            v[int(np.argmax([r, g, b]))] = 1
        return v

    def text(self, q):
        v = np.zeros(vision.DIM, np.float32)
        v[AXES.get(q.split()[-1].lower(), 10)] = 1
        return v


@pytest.fixture
def vocab(monkeypatch):
    tags = [{"id": c, "en": c, "cat": "things", "prompts": [f"something {c}"]} for c in ("red", "blue")]
    monkeypatch.setattr(vision, "TAGS", tags)
    return tags


def _age(p):
    t = time.time() - 3600
    os.utime(p, (t, t))


def _video(path, colours, seconds=4):
    """Colour pictures with a thin grid (a flat colour counts as blank); black stays blank."""
    inputs = [x for c in colours for x in ("-f", "lavfi", "-i", f"color=c={c}:s=320x240:r=25:d={seconds}")]
    grid = ";".join(f"[{i}]{'null' if c == 'black' else 'drawgrid=w=32:h=32:t=2:c=gray'}[g{i}]"
                    for i, c in enumerate(colours))
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex",
                    grid + ";" + "".join(f"[g{i}]" for i in range(len(colours)))
                    + f"concat=n={len(colours)}:v=1,format=yuv420p", "-c:v", "libx264", str(path)], check=True)


def _photo(path, rgb):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (640, 480), rgb)
    d = ImageDraw.Draw(im)
    for x in range(0, 640, 64):
        d.line((x, 0, x, 480), fill=(128, 128, 128), width=4)
    im.save(path)


def _library(tmp_path):
    src = tmp_path / "zdjecia"
    src.mkdir()
    _photo(src / "IMG_20050101_120000.jpg", (220, 30, 30))       # red
    _photo(src / "IMG_20100101_120000.jpg", (30, 200, 40))       # green
    _video(src / "VID_20080601_120000.mp4", ["red", "black", "blue", "blue"])
    for p in src.iterdir():
        _age(p)
    cfg = Config(storage=tmp_path / "st", media_dirs=str(src), default_recording_tz="Europe/Warsaw")
    cfg.ensure_dirs()
    s = JobStore(cfg.state / "jobs.db")
    ml.scan(cfg, s)
    ml.process_pending(cfg, s)
    ids = {r["name"]: r["id"] for r in s.media_ready()}
    return cfg, s, src, ids


@needs_ffmpeg
def test_frames_are_taken_when_the_picture_changes_and_blank_ones_skipped(tmp_path):
    v = tmp_path / "v.mp4"
    _video(v, ["red", "black", "blue", "blue", "blue", "blue"])          # 24 s
    got = [(a, b) for a, b, _ in vision.sample_frames(str(v), photo=False, step=2, max_gap=10, nice=False)]
    # red 0–4; black 4–8 skipped; blue from 8, the same picture looked at again 10 s later,
    # lasting to the end
    assert got == [(0, 4), (8, 18), (18, 24)]


def test_tag_runs_join_close_frames_and_split_far_ones():
    ts = [0, 2, 4, 20, 22]
    spans = [(t, t + 2) for t in ts]
    sims = np.array([[0.2], [0.2], [0.01], [0.2], [0.15]])
    assert vision.tag_ranges(spans, sims, ["x"], 0.1, 2.0) == [("x", 0, 4, 0.2), ("x", 20, 24, 0.2)]


@needs_ffmpeg
def test_index_tags_and_search_by_text_tag_kind_date_and_people(tmp_path, vocab):
    cfg, s, src, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, s, encoder=FakeEncoder())
    assert svc.index_once() == 3
    assert svc.db.counts() == {"scenes": 3, "frames": 4}                 # 1 + 1 + red, blue (black skipped)
    assert svc.index_once() == 0                                       # nothing new
    red = svc.search({"q": "red"})["results"]
    assert {(r["kind"], r["media_id"]) for r in red} == {("photo", ids["IMG_20050101_120000.jpg"]),
                                                          ("video", ids["VID_20080601_120000.mp4"])}
    clip = next(r for r in red if r["kind"] == "video")
    assert clip["moments"] == [[0.0, 4.0]] and clip["tags"] == ["blue", "red"]
    assert [r["kind"] for r in svc.search({"q": "red", "kinds": ["photo"]})["results"]] == ["photo"]
    assert svc.search({"q": "red", "date_to": "2006"})["results"][0]["date"] == "2005-01-01"
    # by tag alone: where it is in the film
    blue = svc.search({"tags": ["blue"]})["results"]
    assert [(r["media_id"], r["moments"]) for r in blue] == [(ids["VID_20080601_120000.mp4"], [[8.0, 16.0]])]
    assert svc.search({"tags": ["red"], "not_tags": ["blue"]})["results"][0]["kind"] == "photo"
    # people: who must / mustn't be there
    with s._lock:
        s._conn.execute("INSERT INTO face_tracks (person_id, workspace, tape_id, scene_id, embedding, quality, times) "
                        "VALUES (7, 'default', ?, ?, x'00', 1, '[1, 2]')", (ml.MEDIA_TAPE, str(ids["VID_20080601_120000.mp4"])))
    assert [r["kind"] for r in svc.search({"q": "red", "with": [7]})["results"]] == ["video"]
    assert [r["kind"] for r in svc.search({"q": "red", "without": [7]})["results"]] == ["photo"]
    only = svc.search({"with": [7]})["results"]
    assert only[0]["moments"] == [[1.0, 3.0]] and only[0]["people"] == [7]
    assert {t["id"]: t["count"] for t in svc.tags()} == {"red": 2, "blue": 1}
    assert svc.search({})["results"] == []                             # nothing asked, nothing listed


@needs_ffmpeg
def test_changed_and_deleted_files_and_pausing(tmp_path, vocab):
    cfg, s, src, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, s, encoder=FakeEncoder())
    s.set_meta("vision_paused", "1")
    assert svc.index_once() == 0 and s.get_build(vision.VISION_KEY)["status"] == "PAUSED"
    s.set_meta("vision_paused", "0")
    svc.index_once()
    # the red photo becomes blue (its thumbnail changes) -> looked at again
    photo = ids["IMG_20050101_120000.jpg"]
    thumb = ml.derived(cfg, "thumbs", photo, ".jpg")
    _photo(thumb, (20, 20, 230))
    os.utime(thumb, (time.time() + 5, time.time() + 5))
    assert svc.index_once() == 1
    assert ml.MEDIA_TAPE in {r["tape_id"] for r in svc.search({"q": "blue", "kinds": ["photo"]})["results"]}
    # the video disappears from the share -> out of the index
    (src / "VID_20080601_120000.mp4").unlink()
    ml.scan(cfg, s)
    svc.index_once()
    assert svc.db.counts()["scenes"] == 2 and not svc.search({"tags": ["blue"], "kinds": ["video"]})["results"]


@needs_ffmpeg
def test_a_new_vocabulary_retags_from_the_stored_vectors(tmp_path, vocab, monkeypatch):
    cfg, s, src, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, s, encoder=FakeEncoder())
    svc.index_once()
    assert svc.distill() == 0                                         # done at the end of the round already
    monkeypatch.setattr(vision, "TAGS", vocab + [{"id": "white", "en": "w", "cat": "things",
                                                  "prompts": ["something green"]}])
    calls = []
    monkeypatch.setattr(vision, "sample_frames", lambda *a, **k: calls.append(a) or iter(()))
    assert svc.distill() == 3 and not calls                           # no frame decoded again
    assert svc.search({"tags": ["white"]})["results"][0]["media_id"] == ids["IMG_20100101_120000.jpg"]


def test_stage_two_keeps_what_the_surroundings_agree_with():
    # frames: 0-2 one scene, 3 a scene of its own; 0-3 one event; 4 alone in another event
    T = np.array([[0.11], [0.11], [0.02], [0.11], [0.11]])
    rival = np.full_like(T, 0.05)
    scene = [0, 0, 0, 1, 2]
    event = [0, 0, 0, 0, 1]
    keep = vision.distill_keep(T, rival, scene, event, thr=0.105, strong=0.125, margin=0.005, support=2)
    # 0, 1 back each other up in their scene; 3 has two others in its event; 4 is a lone weak frame
    assert keep[:, 0].tolist() == [True, True, False, True, False]
    strong = vision.distill_keep(np.array([[0.13]]), np.array([[0.05]]), [0], [0], thr=0.105, strong=0.125,
                                 margin=0.005, support=2)
    assert strong[0, 0]                                               # strong enough on its own
    # what the tag is mistaken for looks even more like this frame (sunlit sand for "snow")
    sand = vision.distill_keep(np.array([[0.13], [0.13]]), np.array([[0.15], [0.15]]), [0, 0], [0, 0],
                               thr=0.105, strong=0.125, margin=0.005, support=2)
    assert not sand.any()


def test_models_are_checked_before_use(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, "MODEL_FILES", {"m.onnx": ("m.onnx", "0" * 64)})
    with pytest.raises(RuntimeError, match="SHA-256"):
        vision.fetch_models(tmp_path, download=lambda url, dest: dest.write_bytes(b"not the model"))
    assert not list(tmp_path.glob("m.onnx*"))
    import hashlib
    monkeypatch.setattr(vision, "MODEL_FILES", {"m.onnx": ("m.onnx", hashlib.sha256(b"ok").hexdigest())})
    calls = []
    for _ in range(2):
        vision.fetch_models(tmp_path, download=lambda url, dest: calls.append(url) or dest.write_bytes(b"ok"))
    assert len(calls) == 1 and calls[0].endswith("/m.onnx")


@needs_ffmpeg
def test_frame_for_a_result_card(tmp_path, monkeypatch):
    cfg, s, src, ids = _library(tmp_path)
    vid = ids["VID_20080601_120000.mp4"]
    p = vision.frame_jpg(cfg, s, ml.MEDIA_TAPE, str(vid), 9.0)
    assert p and p.exists()
    from PIL import Image
    r, g, b = Image.open(p).convert("RGB").resize((1, 1)).getpixel((0, 0))
    assert b > 150 and r < 80                                          # blue part of the film
    assert vision.frame_jpg(cfg, s, "../etc", "passwd", 0) is None
    monkeypatch.setattr(ml, "video_path", lambda *_: pytest.fail("cached frame probed video source"))
    assert vision.frame_jpg(cfg, s, ml.MEDIA_TAPE, str(vid), 9.0) == p


def test_tag_counts_without_catalog_or_file_checks(tmp_path, vocab, monkeypatch):
    cfg = Config(storage=tmp_path)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    svc = vision.VisionService(cfg, store)
    monkeypatch.setattr(vision, "catalog", lambda *_: pytest.fail("unexpected catalog build"))
    assert all(t["count"] == 0 for t in svc.tags())
    for i, fields in enumerate([{}, {"split": 1}, {"status": "new"}, {"proxy": 1},
                                {"playable": 0}, {"playable": 1}], 1):
        store.media_seen(str(i), name=str(i), album="", kind="photo" if i < 4 else "video",
                         size=1, mtime=1, workspace="default")
        store.media_update(i, **{"status": "ready", **fields})
    store.put_index("tape", "sig", {"tape_id": "tape", "workspace": "other",
                                   "_index": {"scenes": [{"scene_id": "a"}]}})
    spans = [("red", 0, 1, 1), ("red", 4, 5, 1)]
    tags = {(ml.MEDIA_TAPE, str(i)): spans for i in range(1, 8)}
    tags.update({("tape", "a"): spans, ("tape", "deleted"): spans})
    svc.db.replace_all_tags(tags)
    assert {t["id"]: t["count"] for t in svc.tags()} == {"red": 3, "blue": 0}
    assert {t["id"]: t["count"] for t in svc.tags("other")} == {"red": 1, "blue": 0}
    store.close()


def test_concurrent_catalog_reads_share_build(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    store = JobStore(tmp_path / "jobs.db")
    entered, release = threading.Event(), threading.Event()
    builds = []

    def build(*_):
        builds.append(1)
        entered.set()
        assert release.wait(5)
        return {}

    monkeypatch.setattr(vision, "_build_catalog", build)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(vision.catalog, None, store)
        assert entered.wait(5)
        second = pool.submit(vision.catalog, None, store)
        release.set()
        assert first.result() is second.result()
    assert len(builds) == 1
    vision.catalog(None, store, max_age=0)
    assert len(builds) == 2
    store.close()


@needs_ffmpeg
def test_people_groups_search_preview_and_render(tmp_path, monkeypatch):
    from minidv_archiver import memories as mem
    from minidv_archiver.engine import Engine
    cfg, store, _, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, store, encoder=FakeEncoder())
    engine = Engine(cfg, role="api")
    with store._lock:
        for pid in range(1, 6):
            store._conn.execute("INSERT INTO face_persons (id, workspace, name) VALUES (?, ?, ?)",
                                (pid, "other" if pid == 5 else "default", f"Person {pid}"))
        for name, mid in ids.items():
            detections = ({1: [1, 2, 3, 5, 6], 3: [1, 2, 3, 5, 6], 4: [12]} if name.endswith(".mp4")
                          else {2: [0], 4: [0]} if "2005" in name else {1: [0], 2: [0]})
            for pid, seconds in detections.items():
                store._conn.execute("INSERT INTO face_tracks (person_id, workspace, tape_id, scene_id, "
                                    "embedding, quality, times) VALUES (?, 'default', ?, ?, x'00', 1, ?)",
                                    (pid, ml.MEDIA_TAPE, str(mid), json.dumps(seconds)))

    opts = {"people_groups": [[1, 2], [3, 4]], "people_mode": "strict"}
    results = svc.search(opts)
    assert (results["photos"], results["videos"]) == (1, 1)
    assert results["results"][1]["moments"] == [[1, 4], [5, 7]]
    assert svc.search(dict(opts, without=[4]))["total"] == 0
    separate = {"people_groups": [[1], [4]]}
    assert svc.search(separate)["total"] == 0
    assert svc.search(dict(separate, people_mode="recording"))["videos"] == 1
    assert svc.search(dict(opts, people_mode="moment"))["results"][1]["moments"] == [[0, 8]]
    assert engine.preview_memory(1, opts)["pieces"] == 2
    assert engine.preview_memory(1, dict(opts, date_to="2006"))["videos"] == 0
    for invalid in ([[1], [5]], [[2]], [[1], []], [[1], [1]]):
        with pytest.raises(ValueError):
            engine.preview_memory(1, dict(opts, people_groups=invalid))

    monkeypatch.setattr(mem, "W", 320)
    monkeypatch.setattr(mem, "H", 180)
    monkeypatch.setattr(mem, "_quiet_start", lambda *_: pytest.fail("strict clip shifted"))
    assert engine._film_options(1, dict(opts, title="  "))[2] == "Person 1 / Person 2 & Person 3 / Person 4"
    for bad in (True, "a" * 121, "one\ntwo"):
        with pytest.raises(ValueError):
            engine.create_memory(1, dict(opts, title=bad))
    film = engine.create_memory(1, dict(opts, title="  Summer days  "))
    assert film["title"] == film["params"]["custom_title"] == "Summer days"
    engine._render_memory({"memory_id": film["id"]}, lambda _: None)
    saved = engine.store.memory_get(film["id"])
    assert saved["status"] == "READY"
    copy = engine.create_memory(1, opts)
    engine.store.memory_add("other", 5, "Private", {})
    gallery = engine.film_gallery("default")
    assert [f["id"] for f in gallery] == [copy["id"], film["id"]]
    assert gallery[1]["pieces"] == len(saved["plan"])
    assert gallery[1]["title"] == "Summer days"
    assert not {"plan", "path"} & gallery[1].keys()
    assert "seed" not in gallery[1]["params"]
    clip = next(c for c in saved["plan"] if c["kind"] == "video")
    assert (clip["start"], clip["strict_end"]) == (1, 4)
    assert mem.fit_to_beats([clip], 2, 0, None)[0]["d"] == 3

    def call(path, query):
        return svc.search(query)

    film_opts = {"search": opts, "prefer_selected": True}
    film = engine.search_film("default", film_opts, call, preview=False)
    assert film["person_id"] == 1 and film["params"]["prefer_selected"]
    assert all(c["preferred"] for c in store.memory_get(film["id"])["plan"])
    assert engine.search_film("default", film_opts, call, preview=True)["pieces"] == 2


def test_search_uses_metadata_and_targeted_face_queries(tmp_path, monkeypatch):
    cfg = Config(storage=tmp_path)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    svc = vision.VisionService(cfg, store)
    for i in range(1, 7):
        store.media_seen(str(i), name=str(i), album="", kind="photo" if i < 3 else "video",
                         size=1, mtime=1, workspace="other" if i == 6 else "default")
        store.media_update(i, status="ready", taken="2000-06-15", duration=10, proxy=int(i in (3, 5, 6)),
                           split=int(i == 5))
    store.media_update(1, date_fix="unknown")
    store.media_update(2, date_fix="2011-09")
    for scene, ids in [(1, [1, 2]), (2, [2, 3, 4]), (3, [1, 3]), (6, [1, 3])]:
        for pid in ids:
            store._conn.execute("INSERT INTO face_tracks (person_id, workspace, tape_id, scene_id, embedding, "
                                "quality, times) VALUES (?, ?, ?, ?, x'00', 1, '[2, 3]')",
                                (pid, "other" if scene == 6 else "default", ml.MEDIA_TAPE, str(scene)))

    def unexpected(*args):
        pytest.fail("Search should not resolve media or scan the library")

    monkeypatch.setattr(vision, "catalog", unexpected)
    monkeypatch.setattr(ml, "derived", unexpected)
    monkeypatch.setattr(ml, "video_path", unexpected)
    monkeypatch.setattr(store, "media_ready", unexpected)
    calls = []
    original = store.face_scene_people

    def limited(*, workspace, keys):
        calls.append(set(keys))
        return original(workspace=workspace, keys=keys)

    monkeypatch.setattr(store, "face_scene_people", limited)
    query = {"people_groups": [[1, 2], [3]], "people_mode": "strict"}
    result = svc.search(query)
    assert calls.pop() == {(ml.MEDIA_TAPE, "2"), (ml.MEDIA_TAPE, "3")}
    assert (result["photos"], result["videos"]) == (1, 1)
    assert result["results"][0]["moments"] == [[2, 4]]
    assert result["results"][1]["people"] == [2, 3, 4]
    assert svc.search(dict(query, without=[4]))["photos"] == 0
    assert svc.search(dict(query, workspace="other"))["total"] == 1
    assert svc.search({"date_from": "2011", "date_to": "2011-09"})["total"] == 1
    assert svc.search({"date_to": "2010"})["total"] == 1
    store.media_update(2, date_fix="2001")
    assert svc.search({"date_from": "2011"})["total"] == 0
    assert svc.search({"kinds": ["photo", "video"], "limit": 1})["total"] == 3
    assert calls[-1] == {(ml.MEDIA_TAPE, "3")}
    store.close()


@needs_ffmpeg
def test_vision_failed_read_preserves_vectors_and_retries(tmp_path, vocab, monkeypatch):
    cfg, store, src, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, store, encoder=FakeEncoder(), worker=True)
    assert svc.index_once() == 3
    before = svc.db.counts()
    video = src / "VID_20080601_120000.mp4"
    original = video.read_bytes()
    video.write_bytes(b"truncated")
    assert svc.index_once() == 0
    assert svc.db.counts() == before
    assert svc.status()["progress"]["failures"] == 1
    assert svc.status()["progress"]["status"] == "PARTIAL"
    video.write_bytes(original)
    assert svc.index_once() == 1
    assert svc.status()["progress"]["failures"] == 0
    assert svc.status()["progress"]["status"] == "READY"
    src.rename(tmp_path / "offline")
    with pytest.raises(OSError):
        svc.index_once()
    assert svc.db.counts() == before


def test_vision_standby_and_vocabulary(tmp_path):
    cfg = Config(storage=tmp_path, vision_auto=False)
    cfg.ensure_dirs()
    store = JobStore(cfg.state / "jobs.db")
    svc = vision.VisionService(cfg, store, worker=True)
    assert not svc.status()["automatic"]
    assert not vision.VisionService(cfg, store).status()["automatic"]
    assert len(vision.TAGS) == len({tag["id"] for tag in vision.TAGS})
    assert all(tag["cat"] in vision.CATEGORIES for tag in vision.TAGS)
    assert {"Show jumping", "BC Ferries", "Soccer", "Camping"} <= {tag["en"] for tag in vision.TAGS}


def test_family_tag_thresholds_and_context(tmp_path):
    ids = ["pies", "kot", "running", "sanki", "snieg", "snow-play", "other"]
    lo, hi = vision.tag_limits(ids, Config(storage=tmp_path, vision_tag_t=.100, vision_tag_strong=.110))
    np.testing.assert_allclose(lo, [.095, .090, .113, .095, .100, .100, .100])
    np.testing.assert_allclose(hi, [.103, .097, .120, .105, .110, .110, .110])
    mask = np.zeros((3, len(ids)), dtype=bool)
    mask[:, 3] = True
    mask[1, 4] = mask[2, 5] = True
    vision.require_context(mask, ids)
    assert mask[:, 3].tolist() == [False, True, True]
    keys = {t["id"] for t in vision.TAGS}
    assert set(vision.TAG_THRESHOLDS) | set(vision.RIVALS) <= keys
    assert {"school-performance", "reunion", "riding-lesson", "document", "screenshot", "pov"} <= keys


@needs_ffmpeg
def test_recoverable_decode_error_keeps_frames_and_clears_on_replacement(tmp_path, vocab, monkeypatch):
    cfg, store, src, _ = _library(tmp_path)
    svc = vision.VisionService(cfg, store, encoder=FakeEncoder(), worker=True)
    ffmpeg = shutil.which("ffmpeg")
    wrapper = tmp_path / "ffmpeg"
    wrapper.write_text('#!/bin/sh\nhead -c 262144 /dev/zero >&2\nexec "' + ffmpeg + '" "$@"\n')
    wrapper.chmod(0o755)
    old_path = os.environ["PATH"]
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + old_path)
    assert svc.index_once() == 3
    assert svc.status()["decode_warnings"] == 1
    assert svc.status()["progress"]["failures"] == 0
    assert svc.db.counts()["frames"] > 2
    assert svc.index_once() == 0
    assert svc.status()["decode_warnings"] == 1
    monkeypatch.setenv("PATH", old_path)
    video = src / "VID_20080601_120000.mp4"
    os.utime(video, (time.time() + 10,) * 2)
    assert svc.index_once() == 1
    assert svc.status()["decode_warnings"] == 0
    store.close()


def test_archive_vocabulary_is_well_formed():
    for tag in vision.TAGS:
        assert all(isinstance(tag[field], str) and tag[field] for field in ("id", "en", "cat"))
        assert isinstance(tag["prompts"], list) and tag["prompts"]
        assert all(isinstance(prompt, str) and prompt for prompt in tag["prompts"])


@needs_ffmpeg
@pytest.mark.parametrize("pattern,expected", [("testsrc2", 1), ("color=black", 0)])
def test_subsecond_clip_keeps_quality_filter(tmp_path, pattern, expected):
    video = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", pattern,
                    "-t", "0.3", "-c:v", "mpeg4", str(video)], check=True)
    frames = list(vision.sample_frames(str(video), photo=False, step=2, max_gap=10, nice=False))
    assert len(frames) == expected
    if frames:
        assert frames[0][0] == 0


@needs_ffmpeg
def test_film_from_full_visual_search_without_a_person(tmp_path, vocab, monkeypatch):
    from minidv_archiver import memories as mem
    from minidv_archiver.engine import Engine
    cfg, store, _, ids = _library(tmp_path)
    svc = vision.VisionService(cfg, store, encoder=FakeEncoder())
    svc.index_once()
    engine = Engine(cfg, role="api")

    def call(path, query):
        assert path == "/search" and query["workspace"] == "default"
        return svc.search(query)

    filters = {"q": "red", "tags": ["red"], "limit": 1, "workspace": "other", "path": "/ignored"}
    opts = {"search": filters, "timing": {"before": 0, "after": 0}}
    preview = engine.search_film("default", opts, call, preview=True)
    assert (preview["pieces"], preview["photos"], preview["videos"]) == (2, 1, 1)
    monkeypatch.setattr(mem, "W", 320)
    monkeypatch.setattr(mem, "H", 180)
    film = engine.search_film("default", opts, call, preview=False)
    assert film["params"]["search"] == {"q": "red", "tags": ["red"]}
    assert film["person_id"] == 0 and "plan" not in film
    assert not engine.film_gallery("other")
    saved = engine.store.memory_get(film["id"])
    clip = next(c for c in saved["plan"] if c["kind"] == "video")
    assert clip["start"] == 0 and clip["length"] == 4
    engine._render_memory({"memory_id": film["id"]}, lambda _: None)
    assert engine.memory_file(film["id"]).exists()
    assert engine.search_film("default", film["params"], call, preview=True) == preview
