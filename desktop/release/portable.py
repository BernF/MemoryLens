"""Stage private preview archives on a Mac from isolated native builds."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import media_source
import notices

DESKTOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESKTOP))
from preview import TARGETS, manifest


def architecture(path, target):
    with path.open("rb") as stream:
        if target == "macos-arm64":
            valid = stream.read(8) == bytes.fromhex("cffaedfe0c000001")
        else:
            stream.seek(60)
            stream.seek(int.from_bytes(stream.read(4), "little"))
            machine = b"\x64\x86" if target == "windows-x64" else b"\x64\xaa"
            valid = stream.read(6) == b"PE\0\0" + machine
    if not valid:
        raise ValueError(f"Unexpected architecture for {path.name}")


def inspect(root, profiles):
    markers = [s.lower().encode(encoding) for s in profiles for encoding in ("utf8", "utf-16le")]
    for path in root.rglob("*"):
        name = path.name.lower()
        if path.is_symlink():
            if path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(root):
                raise ValueError("Unsafe symlink")
        if (name.startswith((".env", "opencv_videoio_ffmpeg", "libavcodec", "libx264"))
                or name.endswith((".db", ".sqlite", ".log", ".onnx", ".safetensors", "model.bin", ".key"))
                or name in ("av", "av.libs", "personal.id", ".ds_store")):
            raise ValueError(f"Unexpected payload {name}")
        if path.is_file() and not path.is_symlink():
            content = path.read_bytes().lower()
            if b"private key-----" in content or any(marker in content for marker in markers):
                raise ValueError(f"Private build path in {name}")


def package(target, app, service, media, output, profiles, audit, cache):
    mac = target == "macos-arm64"
    name = manifest()["assets"][target]
    source = name[:-4] + "-media-source.zip"
    output.mkdir(exist_ok=True, parents=True)
    if any((output / item).exists() for item in (name, source)):
        raise FileExistsError("Use a fresh output folder")
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp).resolve()
        media_source.archive(media, target, work / source)
        root = work / "MemoryLens"
        root.mkdir()
        if mac:
            dest = root / "MemoryLens.app"
            subprocess.run(["ditto", "--norsrc", "--noextattr", app, dest], check=True)
            shell = dest / "Contents/MacOS/memorylens-desktop"
        else:
            shell = root / "MemoryLens.exe"
            shutil.copyfile(app, shell)
        runtime = shell.parent / "personal"
        if mac:
            runtime = dest / "Contents/Resources/personal"
            subprocess.run(["ditto", "--norsrc", "--noextattr", service, runtime], check=True)
            (shell.parent / "personal").symlink_to("../Resources/personal")
        else:
            shutil.copytree(service, runtime, symlinks=True)
        architecture(shell, target)
        architecture(runtime / ("personal" if mac else "personal.exe"), target)
        for tool in (media / "tools").iterdir():
            copy = runtime / "tools" / tool.name
            architecture(copy, target)
            if media_source.digest(copy) != media_source.digest(tool):
                raise ValueError("Media tool mismatch")
        notices.write(audit, cache, target, runtime, root / "THIRD-PARTY-NOTICES")
        licenses = root / "Licenses"
        licenses.mkdir()
        shutil.copyfile(DESKTOP.parent / "LICENSE", licenses / "MemoryLens.txt")
        for notice in media_source.NOTICES:
            shutil.copyfile(media / "source" / notice, licenses / notice)
        launch = ("Open MemoryLens.app on Apple Silicon. This build is not notarized."
                  if mac else "Open MemoryLens.exe on Windows 11 with WebView2 installed.")
        (root / "README.txt").write_text(
            f"MemoryLens {manifest()['tag']} private preview ({target})\n"
            f"Extract the entire folder first. {launch}\n"
            "Unsigned local evaluation only. Do not redistribute. Respect OS warnings.\n"
            "Quit before replacing the whole application folder. Preserve your library data.\n"
            "No installer or automatic updates. Analysis models download separately.\n"
            f"FFmpeg and FFprobe (GPL v2 or later) source and build files in {source}\n",
            encoding="utf-8")
        inspect(root, profiles)
        if mac:
            subprocess.run(["codesign", "-f", "-s", "-", "--timestamp=none", dest], check=True)
            subprocess.run(["codesign", "--verify", "--deep", "--strict", dest], check=True)
            subprocess.run(["ditto", "-c", "-k", "--norsrc", "--noextattr", "--keepParent",
                            root, work / name], check=True)
        else:
            with ZipFile(work / name, "x", compression=ZIP_DEFLATED) as archive:
                for item in sorted(root.rglob("*")):
                    if item.is_symlink():
                        raise ValueError("Windows builds require regular files")
                    if item.is_file():
                        archive.write(item, item.relative_to(work))
        for item in (source, name):
            (work / item).rename(output / item)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=TARGETS)
    for arg in ("app", "service", "media", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--profile", action="append", default=[str(Path.home())])
    args = parser.parse_args()
    package(args.target, args.app, args.service, args.media, args.output, args.profile, args.audit, args.cache)
