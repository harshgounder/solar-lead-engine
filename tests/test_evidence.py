"""The evidence wrapper: a value with its basis and source.

Not wired to a route yet; brief 0004 does that. This only checks the shape.
"""

from core.evidence import evidence


def test_evidence_keeps_value_basis_and_source():
    wrapped = evidence(1418.63, "computed", "offline_model")
    assert wrapped == {
        "value": 1418.63,
        "basis": "computed",
        "source": "offline_model",
    }
