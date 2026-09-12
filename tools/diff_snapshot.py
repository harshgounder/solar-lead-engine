#!/usr/bin/env python3
"""Diff two canonical route snapshots and report every changed leaf.

This is the second half of the W0 proof. Run snapshot_api.py before the
refactor and after it, then diff. The report lists each changed JSON path with
its old and new value, plus a per-key count, so a reviewer can map every line
to a named decision.

Usage:
    /tmp/rival-venv/bin/python tools/diff_snapshot.py before.json after.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def _walk(path, before, after, diffs):
    if type(before) is not type(after):
        diffs.append((path, before, after))
        return
    if isinstance(before, dict):
        for key in sorted(set(before) | set(after)):
            _walk(f"{path}.{key}", before.get(key), after.get(key), diffs)
    elif isinstance(before, list):
        if len(before) != len(after):
            diffs.append((path + ".[len]", len(before), len(after)))
        for index, (left, right) in enumerate(zip(before, after)):
            _walk(f"{path}[{index}]", left, right, diffs)
    elif before != after:
        diffs.append((path, before, after))


def _fmt(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if len(text) > 160:
        text = text[:157] + "..."
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--fail-on-diff", action="store_true",
                        help="exit 1 when any leaf differs")
    args = parser.parse_args()

    before = json.loads(args.before.read_text(encoding="utf-8"))
    after = json.loads(args.after.read_text(encoding="utf-8"))

    diffs: list[tuple[str, object, object]] = []
    _walk("$", before, after, diffs)

    print(f"changed leaves: {len(diffs)}")
    by_key = Counter(path.split(".")[-1] for path, _, _ in diffs)
    if by_key:
        print("\nby leaf key:")
        for key, count in by_key.most_common():
            print(f"  {count:6d}  {key}")

    for path, left, right in diffs:
        print(f"\n{path}\n  before: {_fmt(left)}\n  after : {_fmt(right)}")

    if not diffs:
        return 0
    return 1 if args.fail_on_diff else 0


if __name__ == "__main__":
    sys.exit(main())
