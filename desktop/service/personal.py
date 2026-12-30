"""Private child process for the desktop application. stdin is its lifetime."""
import json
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
    from minidv_archiver import modes, runtime, server

    config = runtime.personal_config()
    root = config.storage
    marker = root / 'personal.id'
    if root.is_symlink() or marker.is_symlink():
        raise ValueError('Invalid personal directory')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    from lifecycle import lock_catalog, recover, watch_worker
    worker = len(sys.argv) == 3 and sys.argv[1] == "--analyze"
    if worker:
        watch_worker()
        if sys.argv[2] == "speech" and getattr(sys, "frozen", False):
            # Avoid faster-whisper's unconditional PyAV import in this child only.
            import array_audio
            sys.modules["faster_whisper.audio"] = array_audio
    # Retain the OS lock until the process exits, including on failed startup.
    owner = lock_catalog(root, "analysis" if worker else "service")
    if not marker.exists():
        if worker or any(path.name != "service.lock" for path in root.iterdir()):
            raise ValueError('Unrecognized data directory')
        with marker.open('x', encoding='ascii') as file:
            file.write(uuid.uuid4().hex)
    identity = uuid.UUID(hex=marker.read_text(encoding='ascii')).hex
    from components import local_components
    components = local_components(root, sys.argv[2] if worker else None)
    if worker and components.missing(sys.argv[2]):
        raise RuntimeError("Analysis components unavailable")
    server.CONFIG = config
    from folders import Folders
    if worker:
        folders = Folders(server.build_engine('api'))
    else:
        from upgrade import prepare
        # A surviving analysis process must finish before the upgrade.
        with lock_catalog(root, "analysis"):
            folders = prepare(root, lambda: Folders(server.build_engine('api')))
    from analysis import Analysis, scan
    if worker:
        scan(sys.argv[2], folders.engine)
        return
    from lan import Sharing
    sharing = Sharing(identity)
    recover(folders.store)
    analysis = Analysis(folders.config, folders.store, components)
    folders.resume_import()
    threading.Thread(target=folders.outputs.film_worker, args=(folders.engine,), daemon=True).start()
    with server.ArchiveServer((config.bind, 0), modes.LibraryHandler) as http:
        port = http.server_port
        modes.configure(http, identity, f'127.0.0.1:{port}')
        print(f'{port} {identity}', flush=True)
        pipe, sys.stdout = sys.stdout, sys.stderr

        def watch_parent():
            try:
                for raw in sys.stdin.buffer:
                    try:
                        data = json.loads(raw)
                        if data["action"] == "mode":
                            editor = data.get("key") == "editor"
                            if not editor:
                                sharing.stop()
                            modes.configure(http, identity, http.desktop_host, editing=editor)
                            reply = {"editing": editor}
                        elif not http.edit_key and data["action"] != "status":
                            reply = {"error": "Open in Editor mode to manage this library."}
                        elif data["action"] in ("networks", "shareViewer", "shareEditor", "stopSharing"):
                            reply = sharing.request(data["action"], data.get("key"))
                        elif data["action"] in ("components", "install", "analyze", "models", "pause"):
                            reply = analysis.request(data["action"], data.get("key"))
                        else:
                            reply = folders.request(data)
                    except (ValueError, RuntimeError) as exc:
                        reply = {"error": str(exc)}
                    except Exception:
                        reply = {"error": "Folder unavailable. Check access and reconnect."}
                    print(json.dumps(reply), file=pipe, flush=True)
            finally:
                sharing.stop()
                analysis.close()
                http.shutdown()

        threading.Thread(target=watch_parent, daemon=True).start()
        http.serve_forever(poll_interval=0.25)


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
