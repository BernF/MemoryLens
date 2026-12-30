"""Produce local prerelease review files. Never create a tag or upload assets."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import notices
import covered
import native_notices
import privacy

from portable import manifest, media_source
import native_review


def inspect_payload(bundle, profiles):
    private = privacy.markers(profiles)
    with TemporaryDirectory() as temp:
        for item in bundle.infolist():
            name = Path(item.filename).name.lower()
            privacy.check_name(name)
            if item.is_dir() or (item.external_attr >> 16) & 0o170000 == 0o120000:
                continue
            if name in ("base_library.zip", "personal", "personal.exe"):
                path = Path(temp) / name
                path.write_bytes(bundle.read(item))
                privacy.inspect_file(path, private)
            else:
                privacy.check(bundle.read(item), name, private)


def check(folder, target, filename, profiles):
    app = folder / filename
    source = folder / (app.stem + "-media-source.zip")
    mac = target == "macos-arm64"
    prefix = "MemoryLens/" + ("MemoryLens.app/Contents/MacOS/" if mac else "")
    runtime = prefix.replace("/MacOS/", "/Resources/")
    with ZipFile(app) as bundle, ZipFile(source) as sources:
        for archive in (bundle, sources):
            if archive.testzip() or len(archive.namelist()) != len(set(archive.namelist())):
                raise ValueError("Corrupt or duplicate ZIP entries")
        covered.verify(bundle, target)
        notices.verify_archive(bundle, target)
        native_notices.verify(bundle, target)
        for name in media_source.NOTICES:
            if bundle.read("MemoryLens/Licenses/" + name) != sources.read(name):
                raise ValueError("Media license mismatch")
        if bundle.read("MemoryLens/Licenses/MemoryLens.txt") != (notices.HERE.parents[1] / "LICENSE").read_bytes():
            raise ValueError("Application license mismatch")
        readme = bundle.read("MemoryLens/README.txt").decode()
        if any(text not in readme for text in (target, source.name, "Do not redistribute", manifest()["tag"])):
            raise ValueError("Missing platform or source information")
        inspect_payload(bundle, profiles)
        if not mac:
            native_review.check(bundle, target)
        bundle.getinfo(prefix + ("memorylens-desktop" if mac else "MemoryLens.exe"))
        bundle.getinfo(runtime + "personal/personal" + ("" if mac else ".exe"))
        if sources.read("BUILD.txt").decode().strip() != f"bash media-tools.sh {target} output":
            raise ValueError("Mismatched source target")
        if sources.read("media-tools.sh") != media_source.SCRIPT.read_bytes():
            raise ValueError("Unexpected build script")
        hashes = dict(line.split("  ")[::-1] for line in sources.read("BUILD-SHA256SUMS").decode().splitlines())
        expected = {name.removeprefix("source/") for name in hashes if name.startswith("source/")}
        if set(sources.namelist()) != expected | {"BUILD-SHA256SUMS"}:
            raise ValueError("Incomplete source archive")
        pinned = {line.split()[-1] for line in media_source.SCRIPT.read_text().splitlines()
                  if line.startswith("fetch ")}
        if {hashes["source/" + name] for name in expected if ".tar." in name} != pinned:
            raise ValueError("Unrecognized media sources")
        for name in sources.namelist():
            if name != "BUILD-SHA256SUMS":
                if hashlib.sha256(sources.read(name)).hexdigest() != hashes["source/" + name]:
                    raise ValueError("Source checksum mismatch")
        for tool in ("ffmpeg", "ffprobe"):
            path = "tools/" + tool + ("" if mac else ".exe")
            if hashlib.sha256(bundle.read(runtime + "personal/" + path)).hexdigest() != hashes[path]:
                raise ValueError("Media tool checksum mismatch")
    return app, source


def prepare(folder, tag, profiles):
    info = manifest(tag=tag)
    files = [asset for target, name in info["assets"].items() for asset in check(folder, target, name, profiles)]
    if set(files) != set(folder.iterdir()) or any(p.is_symlink() for p in files):
        raise ValueError("Expected only three private previews and their matching media sources")
    sums = "".join(f"{media_source.digest(p)}  {p.name}\n" for p in sorted(files))
    (folder / "SHA256SUMS").write_text(sums, encoding="utf-8")
    (folder / "RELEASE.md").write_text(f"""# MemoryLens {tag} preview

Private review only. Do not distribute these builds.
Windows analysis components download from PyPI only after approval.
Native x64 verification is deferred. Native runtime
distribution review and explicit release approval are still required.

Browse a local library or join a trusted shared library. Analysis models
download separately. Choose macos-arm64 for Apple Silicon or windows-arm64
or windows-x64 for Windows 11 with WebView2 and the matching Visual C++
runtime installed separately. The media-source ZIP contains
the corresponding FFmpeg sources and build recipe. See Dependency-Sources
in the application ZIP for MPL sources, patches and applicable SDK notices.

Verify SHA256SUMS before extraction. Extract the complete application ZIP
to a local folder. Open MemoryLens.app or MemoryLens.exe. These unsigned
builds may be blocked. Respect OS warnings. There is no installer or updater.

To upgrade, finish active work, quit, back up the personal data folder and
keep the previous build. Extract into a fresh folder. Launch one copy and
confirm the expected library, names and settings before retiring the old
folder. If recovery is needed, quit and restore both the saved data and
matching app together. Never open a newer catalog with an older app.
""", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tag")
    parser.add_argument("--profile", action="append", default=[str(Path.home())])
    args = parser.parse_args()
    prepare(args.folder, args.tag, args.profile)
