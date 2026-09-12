#!/usr/bin/env python3
"""The spine budget. Fails when the module count drifts past the brief.

Limits, from BRIEF 0003 W5:

  - the whole tracked product tree at most 60 files
  - core at most 8 modules
  - flow at most 5 modules
  - api at most 3 modules

A module is a Python file that is not ``__init__.py``. Counting tracked plus
new but not ignored files keeps this honest while the work is uncommitted;
the report prints the tree it counted so the number can be checked by eye.

Exit status is 1 on any breach.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRODUCT_DIRS = ("core", "flow", "api", "tools", "tests", "data")
ROOT_FILES = ("pytest.ini", "Makefile")
TOTAL_LIMIT = 60
DIR_LIMITS = {"core": 8, "flow": 5, "api": 3}


def _list_files() -> list[str]:
    """Tracked plus untracked-not-ignored files, relative to the repo root."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        # A file deleted in the working tree but not yet staged still appears
        # in the index; the budget measures the tree on disk, so drop it.
        return [
            line
            for line in result.stdout.splitlines()
            if line.strip() and (ROOT / line).exists()
        ]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for path in ROOT.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                files.append(str(path.relative_to(ROOT)))
        return files


def _product_files(files: list[str]) -> list[str]:
    kept = []
    for name in files:
        parts = Path(name).parts
        if not parts:
            continue
        if parts[0] in PRODUCT_DIRS:
            kept.append(name)
        elif name in ROOT_FILES:
            kept.append(name)
    return kept


def _module_count(files: list[str], directory: str) -> int:
    prefix = directory + "/"
    return sum(
        1
        for name in files
        if name.startswith(prefix)
        and name.endswith(".py")
        and not name.endswith("/__init__.py")
        and "/__pycache__/" not in name
    )


def main() -> int:
    files = _list_files()
    product = _product_files(files)

    failures = []
    total = len(product)
    if total > TOTAL_LIMIT:
        failures.append(f"tracked product files {total} > {TOTAL_LIMIT}")

    print(f"tracked product files : {total} / {TOTAL_LIMIT}")
    for directory, limit in DIR_LIMITS.items():
        count = _module_count(product, directory)
        print(f"{directory + ' modules':22s}: {count} / {limit}")
        if count > limit:
            failures.append(f"{directory} modules {count} > {limit}")

    if failures:
        print("\nBUDGET FAILED")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    print("\nBUDGET OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
