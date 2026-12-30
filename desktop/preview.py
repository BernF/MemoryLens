"""Describe portable preview assets without building or publishing them."""
import argparse
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parent
TARGETS = ("macos-arm64", "windows-arm64", "windows-x64")


def manifest(root=ROOT, tag=None):
    cargo = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))["package"]
    version = cargo["version"]
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        raise ValueError("Expected a numeric desktop version X.Y.Z")
    expected = "v" + version
    if tag is not None and tag != expected:
        raise ValueError(f"Expected release tag {expected}")
    config = json.loads((root / "tauri.conf.json").read_text(encoding="utf-8"))
    title = f"MemoryLens {expected} Preview"
    if config["version"] != version or config["app"]["windows"][0]["title"] != title:
        raise ValueError("Update the Tauri version and window title to match Cargo.toml")
    packages = tomllib.loads((root / "Cargo.lock").read_text(encoding="utf-8"))["package"]
    if [p["version"] for p in packages if p["name"] == cargo["name"]] != [version]:
        raise ValueError("Refresh the desktop Cargo.lock")
    return {"version": version, "tag": expected, "prerelease": True,
            "assets": {target: f"MemoryLens-{version}-{target}.zip" for target in TARGETS}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require an exact match with the proposed tag")
    args = parser.parse_args()
    try:
        print(json.dumps(manifest(tag=args.tag), indent=2))
    except ValueError as exc:
        parser.error(str(exc))
