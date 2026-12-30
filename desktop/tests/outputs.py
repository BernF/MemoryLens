"""Run the packaged converter with a disposable destination and no user media."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time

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
    movie = src / "sample.avi"
    subprocess.run([str(bundle / "tools" / ("ffmpeg" + suffix)), "-v", "error",
                    "-f", "lavfi", "-i", "color=c=blue:s=640x480:d=2",
                    "-c:v", "mpeg4", str(movie)], check=True, timeout=30)
    os.utime(movie, (1000000000, 1000000000))
    before = hashlib.sha256(movie.read_bytes()).digest()
    with subprocess.Popen([str(bundle / ("personal" + suffix))], cwd=temp, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        port, _ = child.stdout.readline().decode().split()
        assert send("mode", key="editor")["editing"]
        key = send("select", path=str(src))["key"]
        send("preview", key=key, exclude=[])
        assert wait()["job"]["stage"] == "preview"
        send("import", key=key, exclude=[])
        state = wait()
        offer = state["outputs"]["batch"]
        assert offer and offer["count"] == 1 and offer["estimate"] > 0, state
        assert not list(home.rglob("*.mp4"))
        assert "error" in send("copies", path=str(src))
        send("films", path=str(destination))
        out = Path(send("copies", path=str(destination))["outputs"]["copies"])
        backup = home / "offline"
        destination.rename(backup)
        out.mkdir(parents=True)
        send("convert", key=offer["id"])
        paused = wait()["outputs"]
        assert paused["approved"] and paused["message"].startswith("Paused"), paused
        assert not list(out.iterdir())
        out.rmdir()
        destination.rmdir()
        backup.rename(destination)
        send("convert", key=offer["id"])
        finished = wait()["outputs"]
        assert finished["batch"] is None, finished
        assert len(list(out.glob("*.mp4"))) == 1
        assert hashlib.sha256(movie.read_bytes()).digest() == before
        conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=10)
        conn.request("GET", "/api/media/1/video", headers={"Range": "bytes=0-99"})
        response = conn.getresponse()
        assert response.status == 206 and len(response.read()) == 100
        conn.close()
        child.stdin.close()
        assert child.wait(timeout=10) == 0
    print("Batch approval, destination identity, pause, resume and playback OK")
