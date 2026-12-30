"""Generate package notices from a private build inventory and pinned supplements."""
import argparse
import covered
import hashlib
import json
from pathlib import Path
import re
import subprocess

from media_source import digest

HERE = Path(__file__).resolve().parent
TARGETS = {"macos-arm64": "aarch64-apple-darwin", "windows-arm64": "aarch64-pc-windows-msvc",
           "windows-x64": "x86_64-pc-windows-msvc"}
SOURCES = json.loads((HERE / "supplements.json").read_text())
SOURCES.update(covered.DOWNLOADS)
FRONTEND = {"Alpine-3.14.9": "alpine", "TailAdmin-2.3.0": "tailadmin", "Tailwind-4.3.5": "tailwind"}
EXTRA = {"ctranslate2-4.9.5": "ctranslate2", "tokenizers-0.23.3": "tokenizers",
         "alloc-stdlib-0.3.0": "alloc", "selectors-0.41.0": "selectors",
         "webview2-com-0.39.1": "web", "webview2-com-sys-0.39.1": "web",
         "webview2-com-macros-0.8.1": "webm", "CPython-3.13.11": "py11",
         "CPython-3.13.18": "py18", **FRONTEND,
         "OpenSSL-3.6.2": "openssl-mac", "OpenSSL-3.5.10": "openssl-win",
         "libffi-3.4.4": "libffi"}
OBJC = {"block2-0.6.2": "block", "dispatch2-0.3.1": "dispatch", "objc2-0.6.5": "objc",
        "objc2-encode-4.1.0": "encode", "objc2-exception-helper-0.1.1": "encode",
        **{f"objc2-{name}-0.3.2": "objcf" for name in (
            "app-kit", "core-foundation", "core-graphics", "foundation", "io-surface",
            "quartz-core", "web-kit")}}


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    for key, spec in SOURCES.items():
        path = cache / key
        if not path.exists():
            data = subprocess.check_output(["curl", "-fsSL", "--proto", "=https", "--max-time", "60", spec["url"]])
            if hashlib.sha256(data).hexdigest() != spec["sha256"]:
                raise ValueError(f"Unexpected upstream license for {key}")
            path.write_bytes(data)
        supplement(cache, key)


def supplement(cache, key):
    path = cache / key
    if path.is_symlink() or digest(path) != SOURCES[key]["sha256"]:
        raise ValueError(f"License checksum mismatch for {key}")
    return path.read_bytes()


def load_report(audit, target, service):
    report = json.loads((audit / "inventory.json").read_text(encoding="utf8"))
    if report["target"] != TARGETS[target]:
        raise ValueError("Wrong inventory target")
    actual = {p.relative_to(service).as_posix(): digest(p) for p in service.rglob("*") if p.is_file()}
    if not actual or actual != report["files"]:
        raise ValueError("Rebuild the inventory for this exact service")
    return report


def collect(report, audit, cache):
    packages = {}
    windows = report.get("target", "").endswith("-windows-msvc")
    runtimes = ["CPython-" + report["python"]]
    runtimes.extend(["OpenSSL-3.5.10", "libffi-3.4.4"] if windows else ["OpenSSL-3.6.2"])
    for kind, entries in (("python", report["python_environment"]), ("rust", report["cargo_graph"]),
                          ("runtime", [{"package": name} for name in runtimes]),
                          ("frontend", [{"package": k} for k in FRONTEND])):
        for item in entries:
            name = item["package"]
            if (kind == "python" and windows
                    and name.split("-")[0].lower() in {"numpy", "ctranslate2"}):
                # Build environment only. Windows downloads the pinned wheels separately.
                continue
            key = f"{kind}/{name}"
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", name) or key in packages:
                raise ValueError(f"Invalid or duplicate package {key}")
            texts = set()
            for filename in item.get("notices", []):
                path = audit / kind / name / filename
                if path.name != filename or path.is_symlink() or not path.resolve().is_relative_to(audit.resolve()):
                    raise ValueError(f"Unsafe notice path for {key}")
                texts.add(path.read_bytes())
            if name in EXTRA:
                texts.add(supplement(cache, EXTRA[name]))
            if name in OBJC:
                texts.add(supplement(cache, OBJC[name]))
                # The workspace points to the MIT terms without a package-specific copyright line.
                texts.add(b"MIT License\n\n" + supplement(cache, "mit").split(b"\n\n", 2)[2])
            if not texts or any(not t.strip() or b"\0" in t for t in texts):
                raise ValueError(f"Missing or invalid license for {key}")
            packages[key] = {hashlib.sha256(t).hexdigest(): t for t in texts}
    return packages


def fingerprint(packages):
    return {k: hashlib.sha256("".join(sorted(v)).encode()).hexdigest() for k, v in packages.items()}


def verify(packages, target):
    expected = {}
    for line in (HERE / "notices.lock").read_text().splitlines():
        mask, key, checksum = line.split()
        if mask[list(TARGETS).index(target)] == "1":
            expected[key] = checksum
    current = fingerprint(packages)
    changed = sorted(k for k in current.keys() | expected.keys() if current.get(k) != expected.get(k))
    if changed:
        raise ValueError("Review dependency or notice changes: " + ", ".join(changed))


def write(audit, cache, target, service, output):
    packages = collect(load_report(audit, target, service), audit, cache)
    verify(packages, target)
    output.mkdir()
    for texts in packages.values():
        for sha, data in texts.items():
            (output / (sha + ".txt")).write_bytes(data)
    (output / "INDEX.txt").write_text(render(packages), encoding="utf8")
    return len(packages)


def render(packages):
    index = ["MemoryLens third-party notices", "",
             "Includes build dependencies for completeness. Inclusion does not imply runtime use.",
             "PyAV is a build dependency excluded from the packaged service.",
             "Media tool licenses are in the separate Licenses folder.", "",
             "Packages and corresponding notice files", ""]
    for key, texts in sorted(packages.items()):
        index.append(key)
        for sha in sorted(texts):
            filename = sha + ".txt"
            index.append("  " + filename)
        name = key.split("/")[1]
        if name in EXTRA or name in OBJC:
            index.append("  " + SOURCES[EXTRA.get(name) or OBJC[name]]["url"])
    return "\n".join(index) + "\n"


def verify_archive(bundle, target):
    prefix = "MemoryLens/THIRD-PARTY-NOTICES/"
    index = bundle.read(prefix + "INDEX.txt").decode("utf8")
    packages = {}
    key = None
    for line in index.splitlines()[8:]:
        if not line.startswith("  "):
            key = line
            packages[key] = set()
        elif line.endswith(".txt") and not line.startswith("  https://"):
            filename = line.strip()
            data = bundle.read(prefix + filename)
            sha = hashlib.sha256(data).hexdigest()
            if filename != sha + ".txt" or not data.strip():
                raise ValueError("Damaged notice file")
            packages[key].add(sha)
    verify(packages, target)
    if index != render(packages):
        raise ValueError("Unexpected notice index")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Fetch only pinned public license texts")
    parser.add_argument("--candidate", type=Path, help="Print a private inventory fingerprint for review")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.cache)
    if args.candidate:
        report = json.loads((args.candidate / "inventory.json").read_text(encoding="utf8"))
        print(json.dumps(fingerprint(collect(report, args.candidate, args.cache)), sort_keys=True, indent=2))
