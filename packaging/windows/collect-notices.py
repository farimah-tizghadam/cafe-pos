"""Collect the license files shipped with the Windows build environment."""
from importlib.metadata import distributions
from pathlib import Path
from shutil import copyfile
import sys


destination = Path(sys.argv[1])
for package in distributions():
    for entry in package.files or ():
        if not any(part.endswith(".dist-info") for part in entry.parts):
            continue
        if not ({"licenses"} & set(entry.parts)
                or entry.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))):
            continue
        source = entry.locate()
        if source.is_file():
            folder = destination / package.metadata["Name"]
            folder.mkdir(parents=True, exist_ok=True)
            copyfile(source, folder / entry.name)

python_home = Path(sys.base_prefix)
for source in (python_home / "LICENSE.txt", *python_home.glob("tcl/*/license.terms")):
    if source.is_file():
        folder = destination / "Python"
        folder.mkdir(parents=True, exist_ok=True)
        name = source.name if source.suffix == ".txt" else f"{source.parent.name}-{source.name}"
        copyfile(source, folder / name)
