"""Standalone source workflow with temporary media and no network folders."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import Image

bundle = Path(__file__).resolve().parents[1] / "dist" / "personal"
program = bundle / ("personal.exe" if os.name == "nt" else "personal")


def send(action, **body):
    child.stdin.write((json.dumps(dict(action=action, **body)) + "\n").encode())
    child.stdin.flush()
    return json.loads(child.stdout.readline())


def wait():
    for _ in range(200):
        state = send("status")["job"]
        if state["stage"] not in ("previewing", "importing"):
            return state
        time.sleep(.1)
    raise TimeoutError()


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    env = dict(os.environ, HOME=temp, LOCALAPPDATA=temp, XDG_DATA_HOME=temp)
    for attempt in range(2):
        with subprocess.Popen([str(program)], cwd=temp, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as child:
            port, _ = child.stdout.readline().decode().split()
            assert send("mode", key="editor")["editing"]
            if attempt:
                assert len(send("status")["folders"]) == 2
                break
            for number in (1, 2):
                path = home / f"Holiday, {number}"
                skip = path / "folder" / "skip"
                skip.mkdir(parents=True)
                original = path / "picture.jpg"
                for img in (original, skip / "hidden.jpg"):
                    Image.new("RGB", (1024, 768), "blue").save(img)
                    os.utime(img, (1000000000, 1000000000))
                before = hashlib.sha256(original.read_bytes()).digest()
                selection = send("select", path=str(path))
                assert "key" in selection, selection
                key = selection["key"]
                assert "error" in send("import", key=key)
                send("preview", key=key, exclude=["folder/skip"])
                result = wait()
                assert result["stage"] == "preview" and result["counts"]["new"] == 1, result
                assert len(send("status")["folders"]) == number - 1
                assert "error" in send("import", key=key, exclude=[])
                send("import", key=key, exclude=["folder/skip"])
                result = wait()
                assert result.get("added") == 1, result
                conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=10)
                conn.request("GET", f"/api/media/{number}/view")
                response = conn.getresponse()
                assert response.status == 200, response.status
                assert response.read()[:2] == bytes([255, 216])
                conn.close()
                assert hashlib.sha256(original.read_bytes()).digest() == before
            assert "error" in send("select", path=str(skip))
            child.stdin.close()
            assert child.wait(timeout=10) == 0
    print("Two sources, nested exclusions, previews, import, retrieval and restart OK")
