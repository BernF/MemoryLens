"""Private child process for the desktop application. stdin is its lifetime."""
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid


def tools():
    root = Path(sys.executable).parent / 'tools'
    suffix = '.exe' if os.name == 'nt' else ''
    for name in ('ffmpeg', 'ffprobe'):
        program = root / (name + suffix)
        subprocess.run([str(program), '-version'], check=True, timeout=10,
                       stdout=subprocess.DEVNULL)
    os.environ['PATH'] = str(root) + os.pathsep + os.environ.get('PATH', '')


def main():
    # Never inherit a server deployment or forward its administrative listener.
    for key in list(os.environ):
        if key.startswith(('MINIDV_', 'MEMORYLENS_')):
            del os.environ[key]
    tools()
    from minidv_archiver import desktop, runtime, server

    config = runtime.personal_config()
    root = config.storage
    marker = root / 'personal.id'
    if root.is_symlink() or marker.is_symlink():
        raise ValueError('Invalid personal directory')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not marker.exists():
        if any(root.iterdir()):
            raise ValueError('Unrecognized data directory')
        with marker.open('x', encoding='ascii') as file:
            file.write(uuid.uuid4().hex)
    identity = uuid.UUID(hex=marker.read_text(encoding='ascii')).hex
    server.CONFIG = config
    server.build_engine('api')
    with server.ArchiveServer((config.bind, 0), desktop.DesktopHandler) as http:
        port = http.server_port
        http.library = identity
        http.allow_dates = True
        http.desktop_host = f'127.0.0.1:{port}'
        print(f'{port} {identity}', flush=True)
        sys.stdout = sys.stderr

        def watch_parent():
            sys.stdin.buffer.read()
            http.shutdown()

        threading.Thread(target=watch_parent, daemon=True).start()
        http.serve_forever(poll_interval=0.25)


if __name__ == '__main__':
    main()
