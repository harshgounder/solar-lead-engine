#!/usr/bin/env python3
"""The spine budget. Fails when the file count drifts past the brief.

Limits, from BRIEF 0003 W5 and tightened by BRIEF 0007 W1:

  - EVERY tracked engine file in the repository, at most 60
  - core at most 8 modules
  - flow at most 5 modules
  - api at most 3 modules

BRIEF 0009 moved the product site into a real React application under
``frontend/``. The user's instruction is explicit that the engine keeps its
containment budget while the frontend becomes a real application, so the
frontend source is reported separately and does not move the 60 file ceiling.
Its node_modules and dist are gitignored.

There is no other directory exception. The count is ``git ls-files`` plus
untracked-not-ignored files, so a new engine file still moves the total while
the work is uncommitted. Counting tracked plus new but not ignored keeps this
honest on a dirty tree; the report prints the whole tree it counted so the
number can be checked by eye.

A module is a Python file that is not ``__init__.py``.

Exit status is 1 on any breach.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TOTAL_LIMIT = 60
DIR_LIMITS = {"core": 8, "flow": 5, "api": 3}
FRONTEND_PREFIX = "frontend/"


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
            if (
                path.is_file()
                and "__pycache__" not in path.parts
                and ".git" not in path.parts
            ):
                files.append(str(path.relative_to(ROOT)))
        return files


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
    listed = _list_files()
    frontend = [name for name in listed if name.startswith(FRONTEND_PREFIX)]
    files = [name for name in listed if not name.startswith(FRONTEND_PREFIX)]

    failures = []
    total = len(files)
    if total > TOTAL_LIMIT:
        failures.append(f"tracked files {total} > {TOTAL_LIMIT}")

    print(f"tracked files         : {total} / {TOTAL_LIMIT}")
    print(f"frontend files        : {len(frontend)} (outside the engine budget)")
    for directory, limit in DIR_LIMITS.items():
        count = _module_count(files, directory)
        print(f"{directory + ' modules':22s}: {count} / {limit}")
        if count > limit:
            failures.append(f"{directory} modules {count} > {limit}")

    print("\ntree counted:")
    for name in sorted(files):
        print(f"  {name}")

    if failures:
        print("\nBUDGET FAILED")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    print("\nBUDGET OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
