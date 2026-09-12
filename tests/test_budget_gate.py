"""W1 of BRIEF-0007: the budget gate must be seen to fail.

The gate counts every tracked file, so the only way to prove it is real is to
push the total past the limit and watch it go red. A gate that has never been
seen to fail is a decoration.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUDGET = ROOT / "tools" / "budget.py"


def _run_budget() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BUDGET)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def _total(stdout: str) -> int:
    for line in stdout.splitlines():
        if line.startswith("tracked files"):
            return int(line.split(":")[1].split("/")[0].strip())
    raise AssertionError("the budget did not print its tracked total")


def test_budget_passes_on_the_current_tree():
    result = _run_budget()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "BUDGET OK" in result.stdout
    assert _total(result.stdout) <= 60


def test_budget_fails_when_the_total_is_pushed_past_the_limit():
    probe_dir = ROOT / "tests" / "_budget_probe"
    probe_dir.mkdir(exist_ok=True)
    current = _total(_run_budget().stdout)
    created = []
    try:
        for index in range(current, 61):
            probe = probe_dir / ("probe_%03d.txt" % index)
            probe.write_text("probe\n", encoding="utf-8")
            created.append(probe)

        result = _run_budget()
        assert result.returncode != 0
        assert "BUDGET FAILED" in result.stdout
        assert "tracked files 61 > 60" in result.stdout
    finally:
        for probe in created:
            probe.unlink()
        probe_dir.rmdir()
