"""Build a local, unredistributed service using explicitly supplied media tools."""
import argparse
from importlib.metadata import version
import os
from pathlib import Path
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
repo = here.parents[1]
dist = here.parent / 'dist'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('tools', type=Path, help='Directory containing FFmpeg and FFprobe')
args = parser.parse_args()
analysis_args = ['--collect-all', 'ctranslate2']
if os.name == 'nt':
    if sys.version_info[:2] != (3, 13):
        parser.error("Pinned Windows components require CPython 3.13")
    analysis_args = ['--exclude-module', 'ctranslate2', '--exclude-module', 'numpy',
                     '--hidden-import', 'ctypes.util', '--hidden-import', 'platform',
                     '--hidden-import', 'statistics', '--hidden-import', 'decimal']
if version("faster-whisper") != "1.2.1":
    parser.error("Review the array-only speech adapter before changing faster-whisper")
suffix = '.exe' if os.name == 'nt' else ''
binaries = [args.tools.resolve() / (name + suffix) for name in ('ffmpeg', 'ffprobe')]
for program in binaries:
    subprocess.run([str(program), '-version'], check=True, timeout=10, stdout=subprocess.DEVNULL)
if 'libx264 ' not in subprocess.check_output([str(binaries[0]), '-hide_banner', '-encoders'],
                                             text=True, timeout=10):
    parser.error('Current rendering requires libx264')
dist.mkdir(exist_ok=True)
subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir',
                '--noupx', '--name', 'personal', '--paths', str(repo),
                '--add-data', f'{repo / "frontend"}:frontend',
                '--collect-data', 'tzdata', '--hidden-import', 'PIL.Image',
                *analysis_args, '--exclude-module', 'av',
                '--exclude-module', 'faster_whisper.audio',
                '--collect-data', 'certifi', '--copy-metadata', 'tokenizers',
                '--copy-metadata', 'huggingface_hub',
                '--specpath', str(dist), '--workpath', str(dist / 'build'),
                '--distpath', str(dist), str(here / 'personal.py')], check=True, cwd=dist)
# PyInstaller collects this optional Windows video backend even though the
# desktop service uses OpenCV only for image processing and face inference.
if os.name == 'nt':
    for plugin in (dist / 'personal' / '_internal' / 'cv2').glob('opencv_videoio_ffmpeg*.dll'):
        plugin.unlink()
    sys.path.insert(0, str(here.parent / 'release'))
    from native_review import prune_windows
    prune_windows(dist / 'personal' / '_internal')
for path in (dist / 'personal').rglob('*'):
    name = path.name.lower()
    if (name in {'av', 'av.libs'} or name.startswith(('libx264', 'libx265'))
            or (name.startswith('silero_vad') and name.endswith('.onnx'))):
        parser.error(f"Unexpected speech dependency in the service: {path.name}")
tools = dist / 'personal' / 'tools'
tools.mkdir(exist_ok=True)
for program in binaries:
    shutil.copy2(program, tools / program.name)
