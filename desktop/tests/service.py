"""Exercise a private local bundle using only generated media and a temporary home."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile

package = Path(__file__).resolve().parents[1] / 'dist' / 'personal'
suffix = '.exe' if os.name == 'nt' else ''
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    env = dict(os.environ, HOME=tmp, LOCALAPPDATA=tmp, XDG_DATA_HOME=tmp,
               MINIDV_STORAGE=str(home / 'forbidden'), MINIDV_MEDIA_DIRS=tmp)
    movie = home / 'sample.mp4'
    subprocess.run([str(package / 'tools' / ('ffmpeg' + suffix)), '-v', 'error',
                    '-f', 'lavfi', '-i', 'color=c=blue:s=320x240:d=1',
                    '-c:v', 'libx264', str(movie)], check=True, timeout=30)
    subprocess.run([str(package / 'tools' / ('ffprobe' + suffix)), '-v', 'error',
                    str(movie)], check=True, timeout=15)
    identities = set()
    for _ in range(2):
        child = subprocess.Popen([str(package / ('personal' + suffix))], env=env, cwd=tmp,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            port, identity = child.stdout.readline().decode().strip().split()
            identities.add(identity)
            for path, code in [('/desktop/status', 200), ('/desktop/connect', 200),
                               ('/app.js', 200), ('/api/settings', 403), ('/api/memories', 200)]:
                conn = http.client.HTTPConnection('127.0.0.1', int(port), timeout=10)
                conn.request('GET', path)
                response = conn.getresponse()
                assert response.status == code, (path, response.status)
                body = response.read()
                if path == '/desktop/status':
                    assert json.loads(body)['library'] == identity
                conn.close()
        finally:
            child.stdin.close()
            try:
                assert child.wait(timeout=10) == 0
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
                child.stdout.close()
    assert len(identities) == 1 and not (home / 'forbidden').exists()
    assert len(list(home.rglob('jobs.db'))) == 1
    print('Isolated service, identity, interface, restrictions, shutdown and media tools OK')
