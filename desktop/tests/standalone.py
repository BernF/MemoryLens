"""Offline desktop workflow using temporary files and synthetic face associations."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
from pathlib import Path
import sqlite3
import sys
import subprocess
import tempfile
import time

from PIL import Image

bundle = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "dist" / "personal"
suffix = ".exe" if os.name == "nt" else ""


def send(action, **body):
    child.stdin.write((json.dumps(dict(action=action, **body)) + "\n").encode())
    child.stdin.flush()
    return json.loads(child.stdout.readline())


def wait():
    for _ in range(300):
        state = send("status")
        if state["job"]["stage"] not in ("previewing", "importing") and not state["outputs"]["busy"]:
            return state
        time.sleep(.1)
    raise TimeoutError()


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    env = dict(os.environ, HOME=temp, LOCALAPPDATA=temp, XDG_DATA_HOME=temp)
    src = home / "input"
    src.mkdir()
    destination = home / "drive"
    destination.mkdir()
    for i in range(6):
        photo = src / f"sample{i}.jpg"
        Image.new("RGB", (640, 480), (30 * i, 55, 100)).save(photo)
        stamp = 1000000000 + i * 86400
        os.utime(photo, (stamp, stamp))

    def hashes():
        return {p.name: hashlib.sha256(p.read_bytes()).digest() for p in src.iterdir()}

    def api(path, data=None, playback=False, *, editor=None, denied=False):
        conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=20)
        headers = {"Origin": "http://127.0.0.1:" + port, "Content-Type": "application/json"}
        if editor:
            headers["X-MemoryLens-Editor"] = editor
        if playback:
            headers["Range"] = "bytes=0-99"
        conn.request("GET" if data is None else "POST", path,
                     None if data is None else json.dumps(data), headers)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        if denied:
            assert response.status == 403, response.status
            return
        if playback:
            assert response.status == 206 and len(body) == 100
            return
        assert response.status in (200, 202), body
        return json.loads(body)

    before = hashes()
    current = bundle
    previous = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else current
    for step, bundle in enumerate((previous, current)):
        with subprocess.Popen([str(bundle / ("personal" + suffix))], cwd=temp, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            port, identity = child.stdout.readline().decode().split()
            assert "error" in send("select", path=str(src))
            api("/desktop/mode", {"mode": "editor"}, denied=True)
            if step:
                api("/api/media/1/date", {"date": None}, editor=grant, denied=True)
            assert send("mode", key="editor")["editing"]
            assert not send("networks")["active"]
            grant = api("/desktop/mode", {"mode": "editor"})["key"]
            assert api("/desktop/mode", {"mode": "viewer"}) == {"mode": "viewer"}
            if step == 0:
                key = send("select", path=str(src))["key"]
                send("preview", key=key, exclude=[])
                assert wait()["job"]["stage"] == "preview"
                send("import", key=key, exclude=[])
                assert wait()["job"]["stage"] == "done"
                assert "error" not in send("films", path=str(destination))
                db = sqlite3.connect(next(home.rglob("jobs.db")))
                with db:
                    db.execute("INSERT INTO face_persons(workspace,n,created_at) VALUES('default',6,'2026-01-01')")
                    db.execute("""INSERT INTO face_tracks(person_id,workspace,tape_id,scene_id,embedding,times)
                                  SELECT 1,'default','@media',id,zeroblob(512),'[0]' FROM media""")
                db.close()
                person = api("/api/persons/1")
                rename = {"name": "Example", "membership": person["membership"]}
                api("/api/persons/1", rename, denied=True)
                api("/api/persons/1", rename, editor=grant)
                with ThreadPoolExecutor(max_workers=4) as clients:
                    reads = [clients.submit(api, "/api/persons/1") for _ in range(3)]
                    write = clients.submit(api, "/api/media/1/date", {"date": "2005-06-01"}, editor=grant)
                    api("/api/media/1/date", {"date": None}, denied=True)
                    assert all(read.result()["name"] == "Example" for read in reads)
                    assert write.result()["date"] == "2005-06-01"
                assert api("/api/media/1/details")["media"]["date"] == "2005-06-01"
                assert api("/api/vision/search", {"with": [1]})["total"] == 6
                offline = destination.rename(home / "offline")
                api("/api/persons/1/memories", {"title": "Example film", "sources": ["photo"], "length": "short"})
                time.sleep(3)
                assert api("/api/memories")[0]["status"] == "QUEUED" and not destination.exists()
            else:
                assert api("/api/persons/1")["name"] == "Example"
                offline.rename(destination)
                for _ in range(180):
                    film = api("/api/memories")[0]
                    if film["status"] not in ("QUEUED", "RUNNING"):
                        break
                    time.sleep(1)
                assert film["status"] == "READY", film
                api(film["url"], playback=True)
                subprocess.run([str(bundle / "tools" / ("ffprobe" + suffix)), "-v", "error",
                                str(next(destination.rglob("*.mp4")))], check=True, timeout=15)
            assert not send("mode", key="viewer")["editing"]
            api("/api/media/1/date", {"date": None}, editor=grant, denied=True)
            assert "error" in send("networks")
            child.stdin.close()
            assert child.wait(timeout=10) == 0
    assert before == hashes()
    print("Concurrent modes, expired editing access, people search, queued film restart, playback and originals OK")
