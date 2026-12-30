"""Check a pinned media build and save its corresponding source for review."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

SCRIPT = Path(__file__).with_name("media-tools.sh")
NOTICES = ("COPYING.GPLv2", "LICENSE.md", "dav1d-COPYING", "x264-COPYING", "zlib-LICENSE")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(root, target):
    source = root / "source"
    if (source / "media-tools.sh").read_bytes() != SCRIPT.read_bytes():
        raise ValueError("Different media build recipe")
    if (source / "BUILD.txt").read_text().strip() != f"bash media-tools.sh {target} output":
        raise ValueError("Unexpected media target")
    suffix = "" if target == "macos-arm64" else ".exe"
    tools = {f"tools/{name}{suffix}" for name in ("ffmpeg", "ffprobe")}
    names = tools | {f"source/{name}" for name in (*NOTICES, "media-tools.sh", "BUILD.txt")}
    archives = list(source.glob("*.tar.*"))
    hashes = {line.split()[-1] for line in SCRIPT.read_text().splitlines() if line.startswith("fetch ")}
    if len(archives) != 4 or {digest(f) for f in archives} != hashes:
        raise ValueError("Unexpected media sources")
    names.update("source/" + path.name for path in archives)
    actual = {f.relative_to(root).as_posix() for folder in (source, root / "tools")
              for f in folder.iterdir() if f.is_file() and not f.is_symlink()}
    if names != actual:
        raise ValueError("Unexpected or missing media build files")
    expected = {f"{digest(root / name)}  {name}" for name in names}
    if set((root / "SHA256SUMS").read_text().splitlines()) != expected:
        raise ValueError("Media checksum mismatch")
    return sorted(names - tools)


def archive(root, target, output):
    files = verify(root, target)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as bundle:
        for name in files:
            bundle.write(root / name, Path(name).name)
        bundle.write(root / "SHA256SUMS", "BUILD-SHA256SUMS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("target", choices=("macos-arm64", "windows-arm64", "windows-x64"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archive(args.root, args.target, args.output)
