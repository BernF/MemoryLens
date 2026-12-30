import http.client
import json
import threading
from unittest.mock import Mock

import pytest

from minidv_archiver import modes, server


@pytest.fixture
def library(monkeypatch):
    engine = Mock()
    engine.media_set_date.return_value = {}
    engine.create_memory.return_value = {}
    engine.delete_memory.return_value = {}
    monkeypatch.setattr(server, "ENGINE", engine)
    with server.ArchiveServer(("127.0.0.1", 0), modes.LibraryHandler) as listener:
        host = f"127.0.0.1:{listener.server_port}"
        modes.configure(listener, "b" * 32, host, editing=True)
        thread = threading.Thread(target=listener.serve_forever, args=(0.02,), daemon=True)
        thread.start()

        def request(path, body=None, key=None, method="POST", **headers):
            conn = http.client.HTTPConnection(host, timeout=5)
            try:
                if key:
                    headers["X-MemoryLens-Editor"] = key
                conn.request(method, path, json.dumps(body or {}),
                             {"Origin": "http://" + host, "Content-Type": "application/json", **headers})
                result = conn.getresponse()
                return result.status, result.read()
            finally:
                conn.close()

        try:
            yield listener, engine, request
        finally:
            listener.shutdown()
            thread.join()


def test_viewer_and_editor(library):
    listener, engine, call = library
    assert call("/desktop/mode", {"mode": "editor"}, Origin="null")[0] == 403
    assert call("/desktop/mode", {"mode": "admin"})[0] == 403
    key = json.loads(call("/desktop/mode", {"mode": "editor"})[1])["key"]
    assert json.loads(call("/desktop/mode", {"mode": "viewer"})[1]) == {"mode": "viewer"}
    for path in ["/api/persons/1/merge", "/api/persons/delete", "/api/media/1/details",
                 "/api/faces/tracks/1/move", "/api/media/1/date", "/api/persons/1"]:
        assert call(path)[0] == call(path, key="editor")[0] == 403
    for path in ["/api/jobs", "/api/settings", "/api/media/rescan", "/api/faces/scan"]:
        for method in ["GET", "POST", "DELETE"]:
            assert call(path, key=key, method=method)[0] == 403
    assert call("/api/memories/2", method="DELETE")[0] == 403
    assert not engine.mock_calls
    assert call("/api/persons/1/memories")[0] == 202
    assert call("/api/media/1/date", {"date": "2001-01-01"}, key)[0] == 200
    assert call("/api/memories/2", key=key, method="DELETE")[0] == 200
    assert call("/api/media/1/date")[0] == 403
    listener.edit_key = None
    assert call("/desktop/mode", {"mode": "editor"})[0] == 403
    assert call("/api/media/1/date", key=key)[0] == 403
    engine.media_set_date.assert_called_once()


def test_browser_chooser(library):
    listener, _, call = library
    assert b'Open MemoryLens' in call("/", method="GET")[1]
    assert b'window.libraryMode' in call("/api/ui.js", method="GET")[1]
    assert call("/viewer", method="GET")[0] == 200
    assert call("/editor", method="GET")[0] == 200
    assert listener.edit_key.encode() not in call("/desktop/status", method="GET")[1]
    listener.edit_key = None
    assert call("/editor", method="GET")[0] == 403
    assert call("/viewer", method="GET")[0] == 200
