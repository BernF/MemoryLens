import http.client
import threading
from unittest.mock import Mock

import pytest

from minidv_archiver import desktop, server


@pytest.fixture
def client(monkeypatch):
    engine = Mock()
    engine.media_set_date.return_value = {}
    engine.create_memory.return_value = {}
    monkeypatch.setattr(server, "ENGINE", engine)
    with server.ArchiveServer(("127.0.0.1", 0), desktop.DesktopHandler) as listener:
        host = f"127.0.0.1:{listener.server_port}"
        listener.desktop_host = host
        listener.allow_dates = False
        listener.library = "a" * 32
        thread = threading.Thread(target=listener.serve_forever, daemon=True)
        thread.start()

        def request(path, method="GET", payload="{}", **headers):
            conn = http.client.HTTPConnection(host, timeout=5)
            try:
                conn.request(method, path, payload, {"Content-Type": "application/json",
                                                     "Origin": "http://" + host, **headers})
                result = conn.getresponse()
                return result.status, result.read()
            finally:
                conn.close()

        try:
            yield listener, engine, request
        finally:
            listener.shutdown()
            thread.join()


def test_desktop_access(client):
    listener, engine, request = client
    assert request("/desktop/connect")[0] == 200
    assert request("/desktop/status", Host="other.invalid")[0] == 403
    assert b"localSettings" not in request("/api/ui.js")[1]
    for path in ("/api/settings", "/api/settings/libraries", "/api/status", "/api/jobs",
                 "/api/media/1/original", "/api/faces/scan", "/api/media/rescan",
                 "/api/persons/1/merge", "/api/media/1/details/extra", "/api/vision/pause",
                 "/api/media/1/date", "/api/persons/delete", "/api/workspaces/other"):
        for method in ("GET", "POST", "DELETE", "HEAD"):
            assert request(path, method)[0] == 403
    assert request("/api/persons/1/memories", "POST", Origin="null")[0] == 403
    assert request("/api/persons/1/memories", "POST", '{"music":"auto"}')[0] == 403
    assert request("/api/memories/search", "POST", '{"music":"auto"}')[0] == 403
    assert not engine.mock_calls
    engine.search_film.return_value = {"pieces": 3}
    assert request("/api/memories/search/preview", "POST")[0] == 200
    assert request("/api/memories/search", "POST")[0] == 202
    assert request("/api/persons/1/memories", "POST")[0] == 202
    listener.allow_dates = True
    assert request("/api/media/1/date", "POST", '{"date":null,"whole":true}')[0] == 403
    assert request("/api/media/1/date", "POST", '{"date":"2001-01-01"}')[0] == 200
    engine.media_set_date.assert_called_once_with(1, "2001-01-01", whole=False)


def test_personal_naming_is_separate_from_shared_access(client):
    listener, engine, request = client
    engine.update_person.return_value = {"id": 1}
    payload = '{"name":"Sample","membership":"revision"}'
    assert request("/api/persons/1", "POST", payload)[0] == 403
    listener.personal = True
    assert request("/api/persons/1", "POST", '{"name":"Sample"}')[0] == 403
    assert request("/api/persons/1", "POST", '{"hidden":true}')[0] == 403
    assert request("/api/persons/1", "POST", payload)[0] == 200
    engine.update_person.assert_called_once_with(1, name="Sample", hidden=None, group=None, membership="revision")
