from minidv_archiver.config import Config


def _server(tmp_path, monkeypatch):
    import minidv_archiver.server as srv
    monkeypatch.setattr(srv, "CONFIG", Config(storage=tmp_path))
    tape = tmp_path / "tapes" / "TAPE-0001"
    (tape / "thumbnails").mkdir(parents=True)
    (tape / "0001_x.mp4").write_bytes(b"mp4")
    (tape / "thumbnails" / "0001_x.jpg").write_bytes(b"jpg")
    (tmp_path / "tapes" / "secret.txt").write_text("nope")
    return srv


def test_archive_file_serves_files_inside_the_tape(tmp_path, monkeypatch):
    srv = _server(tmp_path, monkeypatch)
    assert srv.archive_file("TAPE-0001", "0001_x.mp4").read_bytes() == b"mp4"
    assert srv.archive_file("TAPE-0001", "thumbnails/0001_x.jpg").read_bytes() == b"jpg"


def test_archive_file_blocks_traversal_and_missing(tmp_path, monkeypatch):
    srv = _server(tmp_path, monkeypatch)
    assert srv.archive_file("TAPE-0001", "../secret.txt") is None
    assert srv.archive_file("TAPE-0001", "../../etc/passwd") is None
    assert srv.archive_file("TAPE-0001", "thumbnails/../../secret.txt") is None
    assert srv.archive_file("TAPE-0001/../TAPE-0001", "0001_x.mp4") is None
    assert srv.archive_file("..", "secret.txt") is None
    assert srv.archive_file("TAPE-0001", "/etc/passwd") is None
    assert srv.archive_file("TAPE-0001", "does-not-exist.mp4") is None
    assert srv.archive_file("MISSING", "0001_x.mp4") is None


def test_content_type_covers_archive_extensions(tmp_path, monkeypatch):
    srv = _server(tmp_path, monkeypatch)
    assert srv.content_type("0001_x.dv.zst") == "application/zstd"
    assert srv.content_type("tape.sha256") == "text/plain"
    assert srv.content_type("0001_x.mp4") == "video/mp4"


def test_search_people_returns_only_named_options_in_workspace(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from minidv_archiver.store import JobStore

    srv = _server(tmp_path, monkeypatch)
    store = JobStore(tmp_path / "jobs.db")
    monkeypatch.setattr(srv, "ENGINE", SimpleNamespace(store=store))
    store.face_person_create("default")
    for ws in ("default", "other"):
        pid = store.face_person_create(ws)
        store.face_person_update(pid, name="Example")
        path = "/api/persons/named" + ("?workspace=other" if ws == "other" else "")
        request = SimpleNamespace(path=path, json=lambda data: data)
        assert srv.Handler.do_GET(request) == [{"id": pid, "name": "Example", "cover": None}]
    store.close()


def test_face_thumbnail_cache_and_refinement(tmp_path, monkeypatch):
    from http.client import HTTPConnection
    from threading import Thread

    srv = _server(tmp_path, monkeypatch)
    thumb = tmp_path / "faces" / "1.jpg"
    thumb.parent.mkdir()
    thumb.write_bytes(b"first")
    with srv.ArchiveServer(("127.0.0.1", 0), srv.Handler) as server:
        assert server.request_queue_size >= 128
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            def get(headers):
                conn = HTTPConnection(*server.server_address, timeout=3)
                try:
                    conn.request("GET", "/api/faces/thumb/1.jpg", headers=headers)
                    res = conn.getresponse()
                    return res.status, res.headers, res.read()
                finally:
                    conn.close()

            status, headers, body = get({})
            assert (status, body) == (200, b"first")
            assert headers["Cache-Control"] == "private, max-age=300"
            check = {"If-None-Match": headers["ETag"]}
            assert get(check)[0] == 304
            thumb.write_bytes(b"refined")
            assert get(check)[::2] == (200, b"refined")
            thumb.unlink()
            assert get(check)[0] == 404
        finally:
            server.shutdown()
            worker.join()


def test_archive_status_uses_only_library_builds(tmp_path, monkeypatch):
    from types import SimpleNamespace

    srv = _server(tmp_path, monkeypatch)
    builds = [{"mode": mode} for mode in ("memory", "faces", "media", "vision", "basket")]
    builds.append({"mode": "montage", "tape_id": "_playlist"})
    store = SimpleNamespace(list_builds=lambda: builds + [{"mode": "reprobe"}, {"mode": "restore"}])
    monkeypatch.setattr(srv, "ENGINE", SimpleNamespace(store=store))
    request = SimpleNamespace(path="/api/archive/status", json=lambda data: data)
    assert srv.Handler.do_GET(request) == {"compress": builds}


def test_archive_ui_flag(tmp_path, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace

    srv = _server(tmp_path, monkeypatch)
    for enabled in (False, True):
        monkeypatch.setattr(srv, "CONFIG", Config(storage=tmp_path, archive_only=enabled))
        headers = {}
        request = SimpleNamespace(path="/api/ui.js", send_response=lambda code: None,
                                  send_header=headers.__setitem__, end_headers=lambda: None, wfile=BytesIO())
        srv.Handler.do_GET(request)
        assert headers["Cache-Control"] == "no-store"
        assert request.wfile.getvalue().decode() == f"window.archiveOnly = {str(enabled).lower()};"


def _range_request(srv, output):
    handler = object.__new__(srv.Handler)
    handler.path = "/api/tapes/TAPE-0001/files/0001_x.mp4"
    handler.headers = {"Range": "bytes=1-2"}
    handler.command = "GET"
    handler.request_version = "HTTP/1.1"
    handler.close_connection = False
    handler.wfile = output
    handler.responses_sent = []
    handler.log_request = lambda status, *args: handler.responses_sent.append(status)
    return handler


def test_cancelled_video_range_does_not_send_second_response(tmp_path, monkeypatch):
    from unittest.mock import Mock
    srv = _server(tmp_path, monkeypatch)
    for writes in ([BrokenPipeError()], [None, ConnectionResetError()], [None, ConnectionAbortedError()]):
        output = Mock()
        output.write.side_effect = [*writes, None, None]
        handler = _range_request(srv, output)
        handler.do_GET()
        assert handler.responses_sent == [206]
        assert handler.close_connection
        assert output.write.call_count == len(writes)


def test_video_range_response(tmp_path, monkeypatch):
    from io import BytesIO
    handler = _range_request(_server(tmp_path, monkeypatch), BytesIO())
    handler.do_GET()
    assert handler.responses_sent == [206]
    headers, body = handler.wfile.getvalue().split(b"\r\n\r\n")
    assert b"Content-Range: bytes 1-2/3" in headers and body == b"p4"


def test_source_disconnect_is_not_a_cancelled_seek(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import MagicMock
    import pytest

    handler = _range_request(_server(tmp_path, monkeypatch), BytesIO())
    source = MagicMock()
    source.name = "movie.mp4"
    source.stat.return_value.st_size = 3
    source.open.return_value.__enter__.return_value.read.side_effect = ConnectionResetError("source")
    with pytest.raises(ConnectionResetError, match="source"):
        handler.send_file(source)
