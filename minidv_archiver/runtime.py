"""Platform choices for a personal desktop service. Importing creates no files."""
from __future__ import annotations

import os
from pathlib import Path
import sys


def source_paths(value):
    """Preserve the server's CSV convention. Desktop pickers supply a tuple."""
    if isinstance(value, tuple):
        return value
    return tuple(part for part in (value or "").split(",") if part.strip())


def personal_home():
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    if not base.is_absolute() or str(base).startswith(("//", "\\\\")):
        raise ValueError("Personal data requires a local application directory.")
    return base / "MemoryLens-Dev" / "Personal"


def personal_config(sources=()):
    """Opt in explicitly. Never infer a personal catalog from server variables."""
    from .config import Config

    if not isinstance(sources, (tuple, list)):
        raise ValueError("Expected selected folders.")
    home = personal_home()
    folders = []
    for value in sources:
        path = Path(value)
        if not path.is_absolute() or ".." in path.parts or path == path.parent:
            raise ValueError("Choose an absolute folder below a volume root.")
        if any(path == other or path in other.parents or other in path.parents
               for other in [home, *folders]):
            raise ValueError("Choose separate media and personal data folders.")
        folders.append(path)
    return Config(runtime="standalone", storage=home, bind="127.0.0.1", port=0,
                  archive_only=True, local_settings=False,
                  media_dirs=tuple(map(str, folders)), media_workspace="default",
                  media_remove_missing=False, media_auto=False, faces_enabled=False,
                  faces_protect_named=True, faces_models="", vision_auto=False,
                  vision_models="", vision_url="")


def background_priority(increment):
    try:
        os.nice(increment)
    except (AttributeError, OSError):
        pass  # No POSIX scheduling on Windows, or priority changes unavailable.
