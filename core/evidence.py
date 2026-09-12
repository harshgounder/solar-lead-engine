"""Evidence wrapper: a value with its basis and its source.

Thin by design. This is the shape a later brief (0004) will attach to every
number the API returns. Nothing here is wired to a route yet, and importing
this module has no side effects.

Units travel with the caller: ``value`` keeps whatever unit its producer used,
``basis`` states how it was derived (measured, computed, assumed), and
``source`` names where it came from.
"""

from __future__ import annotations

from typing import Any


def evidence(value: Any, basis: str, source: str) -> dict:
    """Wrap a value with its derivation basis and its source.

    Returns a dict with keys ``value``, ``basis`` and ``source``. It does not
    judge the value; it only records what the caller already knows.
    """
    return {
        "value": value,
        "basis": basis,
        "source": source,
    }
