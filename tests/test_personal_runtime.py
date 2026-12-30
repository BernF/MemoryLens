import os

import pytest

from minidv_archiver import runtime
from minidv_archiver.config import Config
from minidv_archiver.media_library import roots


def test_personal_is_explicit_and_preserves_picker_paths(tmp_path, monkeypatch):
    home = tmp_path / "personal"
    monkeypatch.setattr(runtime, "personal_home", lambda: home)
    folder = tmp_path / "Summer, autumn"
    cfg = runtime.personal_config([folder])
    assert cfg.storage == home and not home.exists()
    assert cfg.runtime == "standalone" and cfg.archive_only
    assert (cfg.bind, cfg.port) == ("127.0.0.1", 0)
    assert not any((cfg.media_auto, cfg.media_remove_missing, cfg.faces_enabled,
                    cfg.vision_auto, cfg.vision_url, cfg.local_settings))
    assert roots(cfg) == [folder]
    assert runtime.personal_config().media_dirs == ()
    assert Config().runtime == "server"
    assert roots(Config(media_dirs="/one,/two")) == [type(home)("/one"), type(home)("/two")]


def test_separate_storage(tmp_path, monkeypatch):
    home = tmp_path / "personal"
    monkeypatch.setattr(runtime, "personal_home", lambda: home)
    other = tmp_path / "media"
    for sources in ("bad", ["relative"], [home], [home / "state"], [tmp_path],
                    [other, other], [other / "a", other], [other / ".." / "b"]):
        with pytest.raises(ValueError):
            runtime.personal_config(sources)


def test_no_posix_priority(monkeypatch):
    monkeypatch.delattr(os, "nice", raising=False)
    runtime.background_priority(15)
