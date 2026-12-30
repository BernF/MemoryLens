"""Resolve a desktop source without accepting redirected subfolders."""
import os
from pathlib import Path


def mapped_target(path, drive_root, resolved):
    """Allow only a drive-letter substitution, preserving every selected component."""
    return (path.is_absolute() and len(path.drive) == 2 and path.drive.endswith(":")
            and drive_root.drive.startswith("\\\\") and not drive_root.drive.startswith(("\\\\?", "\\\\."))
            and drive_root.joinpath(*path.parts[1:]) == resolved)


def source_root(path: Path):
    resolved = path.resolve(strict=True)
    if path == resolved:
        return resolved
    if (os.name == "nt" and path.is_absolute() and ".." not in path.parts
            and mapped_target(path, Path(path.anchor).resolve(strict=True), resolved)
            and path.samefile(resolved)):
        # Persist the UNC path so remapping the letter cannot change the library.
        return resolved
    raise ValueError("Choose the original location directly.")
