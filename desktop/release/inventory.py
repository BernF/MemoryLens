"""Collect private review material from the build environment. No publishing."""
import argparse
from importlib import metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess

from media_source import digest

DESKTOP = Path(__file__).resolve().parents[1]


def notice(path):
    return path.is_file() and path.name.lower().startswith(
        ("license", "licence", "notice", "copying", "copyright", "thirdpartynotice"))


def gather(folder, files):
    result = []
    for i, path in enumerate(sorted(files)):
        folder.mkdir(exist_ok=True, parents=True)
        dest = folder / f"{i}-{path.name}"
        shutil.copyfile(path, dest)
        result.append(dest.name)
    return result


def python_packages(out):
    for dist in metadata.distributions():
        key = f"{dist.name}-{dist.version}"
        files = [Path(dist.locate_file(f)) for f in dist.files or () if notice(Path(dist.locate_file(f)))]
        license_id = dist.metadata.get("License-Expression") or dist.metadata.get("License", "")
        yield dict(package=key, declared=license_id.splitlines()[0][:100] if license_id else "",
                   notices=gather(out / "python" / key, files))


def rust_packages(target, out):
    args = ["cargo", "metadata", "--locked", "--format-version", "1",
            "--features", "personal", "--filter-platform", target]
    data = json.loads(subprocess.check_output(args, cwd=DESKTOP))
    for pkg in data["packages"]:
        if not pkg["source"]:
            continue
        key = pkg["name"] + "-" + pkg["version"]
        base = Path(pkg["manifest_path"]).parent
        files = {p for p in base.iterdir() if notice(p)}
        if pkg["license_file"]:
            files.add(base / pkg["license_file"])
        yield dict(package=key, declared=pkg["license"], notices=gather(out / "rust" / key, files))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", type=Path)
    parser.add_argument("target", choices=("aarch64-apple-darwin", "aarch64-pc-windows-msvc",
                                           "x86_64-pc-windows-msvc"))
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.service.resolve(strict=True)
    if not (root / "_internal").is_dir():
        parser.error("Expected a packaged service")
    args.out.mkdir()
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.resolve(strict=True).is_relative_to(root):
            parser.error("External symlink in service")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = digest(path)
    report = dict(target=args.target, python=platform.python_version(),
                  python_environment=list(python_packages(args.out)),
                  cargo_graph=list(rust_packages(args.target, args.out)), files=files)
    (args.out / "inventory.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for section in ("python_environment", "cargo_graph"):
        entries = report[section]
        print(section, len(entries), "without notice files", sum(not p["notices"] for p in entries))


if __name__ == "__main__":
    main()
