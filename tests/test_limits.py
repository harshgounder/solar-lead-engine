"""d9: importing core.limits must have no side effect.

The adopted limits module used to makedirs and write its CSV at import time,
so any importer triggered a filesystem write. The script now sits behind a
main() guard. A failure means the side effect returned.
"""

import importlib
from pathlib import Path

import core.limits as limits


def test_d9_import_does_not_write_the_results_file():
    results = Path("results/limits/lead-limits-matrix.csv")
    if results.exists():
        results.unlink()

    importlib.reload(limits)

    assert not results.exists(), "importing core.limits wrote its CSV"
    assert callable(limits.main)
    assert callable(limits.max_net_per_dispatch)
