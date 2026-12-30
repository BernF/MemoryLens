"""Offline analysis on a synthetic pattern and silence. Supply local model packs."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

bundle = Path(__file__).resolve().parents[1] / "dist" / "personal"
suffix = ".exe" if os.name == "nt" else ""


def send(action, **body):
    child.stdin.write((json.dumps(dict(action=action, **body)) + "\n").encode())
    child.stdin.flush()
    reply = json.loads(child.stdout.readline())
    assert "error" not in reply, reply
    return reply


def wait():
    for _ in range(600):
        state = send("status")
        if state["job"]["stage"] not in ("previewing", "importing"):
            return state
        time.sleep(.1)
    raise TimeoutError()


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from component_fixture import seed
    seed(Path(temp), sys.argv)
    env = dict(os.environ, HOME=temp, LOCALAPPDATA=temp, XDG_DATA_HOME=temp)
    src = home / "input"
    src.mkdir()
    movie = src / "pattern.mp4"
    subprocess.run([str(bundle / "tools" / ("ffmpeg" + suffix)), "-v", "error",
                    "-f", "lavfi", "-i", "testsrc2=s=640x480:d=2",
                    "-f", "lavfi", "-i", "anullsrc=d=2", "-c:v", "libx264",
                    "-c:a", "aac", str(movie)], check=True, timeout=30)
    os.utime(movie, (1000000000, 1000000000))
    with subprocess.Popen([str(bundle / ("personal" + suffix))], cwd=temp, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        port, _ = child.stdout.readline().decode().split()
        assert send("mode", key="editor")["editing"]
        state = next(home.rglob("jobs.db")).parent
        assert not any(item["installed"] for item in send("models")["options"].values())
        shutil.copytree(sys.argv[1], state / "models", dirs_exist_ok=True)
        key = send("select", path=str(src))["key"]
        send("preview", key=key, exclude=[])
        assert wait()["job"]["stage"] == "preview"
        send("import", key=key, exclude=[])
        assert wait()["job"]["stage"] == "done"
        for kind, database, table in [("faces", "jobs", "face_scanned"),
                                      ("visual", "vision", "frames"), ("speech", "speech", "clips")]:
            assert send("models")["options"][kind]["installed"]
            started = time.monotonic()
            send("analyze", key=kind)
            for _ in range(4800):
                status = send("models")
                if not status["task"]:
                    break
                time.sleep(.25)
            db = sqlite3.connect(state / (database + ".db"))
            rows = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            db.close()
            print(kind, status["message"], rows, round(time.monotonic() - started, 1), "seconds", flush=True)
            assert rows and status["message"] == "Analysis complete."
        child.stdin.close()
        assert child.wait(timeout=10) == 0
