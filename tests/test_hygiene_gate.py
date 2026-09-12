"""W2 of BRIEF-0007: the hygiene sweep must cover every tracked text file.

The sweep looks at the whole tracked tree, not five directories, and catches
em dashes, en dashes and AI-tell words together. This test plants one of each
in a temporary file, asserts the sweep goes red, then removes them.
"""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)
TELL_WORD = "del" + "ve"


def _plant(name: str, text: str) -> Path:
    probe = ROOT / "tests" / name
    probe.write_text(text, encoding="utf-8")
    return probe


def test_hygiene_sweep_catches_each_forbidden_pattern():
    probes = [
        _plant("_hygiene_probe_em.txt", "a" + EM_DASH + "b"),
        _plant("_hygiene_probe_en.txt", "a" + EN_DASH + "b"),
        _plant("_hygiene_probe_ai.txt", "we " + TELL_WORD + " into this"),
    ]
    try:
        result = subprocess.run(
            ["make", "hygiene-text"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        output = result.stdout + result.stderr
        assert result.returncode != 0
        assert "em dash in" in output
        assert "en dash in" in output
        assert "ai tell word in" in output
        assert "HYGIENE FAILED" in output
    finally:
        for probe in probes:
            probe.unlink()
