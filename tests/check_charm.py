#!/usr/bin/env python3
"""Check that a packed charm can execute its hook entry points."""

import stat
import sys
from pathlib import Path
from zipfile import ZipFile


def check(path: Path) -> None:
    with ZipFile(path) as archive:
        for name in ("dispatch", "src/charm.py"):
            mode = archive.getinfo(name).external_attr >> 16
            if not mode & stat.S_IXUSR:
                raise SystemExit(f"{path.name}: {name} is not executable")
            if not archive.read(name).startswith(b"#!"):
                raise SystemExit(f"{path.name}: {name} has no interpreter directive")


if __name__ == "__main__":
    for argument in sys.argv[1:]:
        check(Path(argument))
