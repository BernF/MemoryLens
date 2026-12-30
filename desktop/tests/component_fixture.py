"""Seed a disposable Windows profile with previously downloaded wheels, offline."""
import os
from pathlib import Path
import shutil


def seed(home, args):
    if os.name != "nt":
        return
    if len(args) != 3:
        raise SystemExit("Supply the model directory and the Windows analysis-components directory")
    output = home / "MemoryLens-Dev" / "Personal" / "analysis-components"
    output.mkdir(parents=True)
    (output.parent / "personal.id").write_text("a" * 32, encoding="ascii")
    for source in Path(args[2]).glob("*.whl"):
        shutil.copyfile(source, output / source.name)
