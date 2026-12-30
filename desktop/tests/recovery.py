"""Process ownership and restart checks with a disposable catalog."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

bundle = Path(__file__).resolve().parents[1] / "dist" / "personal"
exe = str(bundle / ("personal.exe" if os.name == "nt" else "personal"))


def send(action, **fields):
    child.stdin.write((json.dumps(dict(action=action, **fields)) + "\n").encode())
    child.stdin.flush()
    return json.loads(child.stdout.readline())


with tempfile.TemporaryDirectory() as temp:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from component_fixture import seed
    seed(Path(temp), sys.argv)
    env = dict(os.environ, HOME=temp, LOCALAPPDATA=temp, XDG_DATA_HOME=temp)
    identities = set()
    for iteration in range(3):
        with subprocess.Popen([exe], cwd=temp, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as child:
            port, identity = child.stdout.readline().split()
            assert send("mode", key="editor")["editing"]
            identities.add(identity)
            if iteration == 0:
                second = subprocess.run([exe], cwd=temp, env=env, input=b"",
                                        capture_output=True, timeout=30)
                assert second.returncode and not second.stdout
                models = next(Path(temp).rglob("jobs.db")).parent / "models"
                models.mkdir(exist_ok=True)
                for file in Path(sys.argv[1]).glob("face_*.onnx"):
                    shutil.copy(file, models)
                assert send("models")["options"]["faces"]["installed"]
                send("analyze", key="faces")
                send("pause")
                for _ in range(100):
                    if not send("models")["task"]:
                        break
                    time.sleep(.1)
                assert send("models")["paused"]
            else:
                state = send("models")
                assert state["paused"] and state["kind"] == "faces"
            if iteration == 1:
                child.kill()
                child.wait(timeout=10)
            else:
                child.stdin.close()
                assert child.wait(timeout=10) == 0
    assert len(identities) == 1
    print("Exclusive ownership, pause, clean restart and crash recovery OK")
