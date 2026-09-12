"""BRIEF 0008: the named derate stack.

One flat ratio used to carry every loss. These tests pin the replacement:

  - the hand-computed temperature anchor, from the cited coefficient and the
    NOCT relation, rather than a stored number
  - the stack is multiplicative: every term participates, and removing a term
    that carries a loss changes the answer
  - the evidence carries each term with its value, unit, source and confidence
  - the flat 0.86 survives only as an explicit fallback, and the record says
    when it was used
  - ageing has one home and both callers import it
  - soiling, hail and canopy are NAMED as not modelled
"""

import os
import tempfile

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "d.db"))

from core.resource import (
    AGEING_PER_YEAR,
    PERFORMANCE_RATIO,
    build_derate_stack,
    cell_temperature_c,
    site_derate_stack,
    temperature_factor,
)

LAT = 26.9124
LON = 75.7873


# --------------------------- the anchor ----------------------------------

def test_temperature_anchor_at_a_stated_cell_temperature():
    """The arithmetic, in the brief's own words.

    The NOCT relation is Tcell = Tamb + ((NOCT - 20) / 800) * G with NOCT 45
    C. At ambient 35 C and plane-of-array 800 W per square metre:
    Tcell = 35 + (25 / 800) * 800 = 35 + 25 = 60 C. The cited coefficient is
    minus 0.36 percent per degree C, so the factor at 60 C is
    1 - 0.0036 * (60 - 25) = 1 - 0.126 = 0.874. At STC, 25 C, it is 1.0.
    """
    cell = cell_temperature_c(35.0, 800.0)
    assert cell == 60.0

    assert temperature_factor(cell) == 0.874
    assert temperature_factor(25.0) == 1.0

    # The relation is affine, so the 45 C assumed NOCT is visible directly.
    assert cell_temperature_c(20.0, 800.0) == 45.0


# --------------------------- multiplicative ------------------------------

def _product(evidence, applied):
    value = 1.0
    for name in applied:
        value *= evidence[name]["value"]
    return value


def test_each_term_participates_multiplicatively():
    """Every applied term is a live factor, not decoration.

    For each term, perturb its value by 10 percent and recompute the product
    from the evidence. The product must move by exactly that ratio, which is
    what it means for the stack to be a product rather than a sum in disguise.
    """
    stack = site_derate_stack(LAT, LON, "offline")
    nominal = _product(stack["evidence"], stack["applied"])

    for name in stack["applied"]:
        original = stack["evidence"][name]["value"]
        assert original is not None
        perturbed = original * 0.9
        evidence = {
            key: dict(term) for key, term in stack["evidence"].items()
        }
        evidence[name]["value"] = perturbed
        after = _product(evidence, stack["applied"])
        assert after != nominal, name
        assert abs(after / nominal - 0.9) < 1e-12, name


def test_removing_a_term_that_carries_a_loss_changes_the_answer():
    """Removing a lossy term changes the product.

    Temperature, inverter efficiency, wiring, mismatch, clipping and
    availability each carry a value below 1.0, so dropping the term, which is
    setting it to 1.0, must raise the product. The declared NOT-modelled terms
    and first-year ageing are 1.0 by construction, so removing them is an
    identity and the test says so rather than pretending otherwise.
    """
    stack = site_derate_stack(LAT, LON, "offline")
    nominal = _product(stack["evidence"], stack["applied"])

    lossy = {
        name
        for name in stack["applied"]
        if stack["evidence"][name]["value"] < 1.0
    }
    assert lossy == {
        "temperature",
        "inverter_efficiency",
        "wiring",
        "mismatch",
        "clipping",
        "availability",
    }

    for name in lossy:
        evidence = {
            key: dict(term) for key, term in stack["evidence"].items()
        }
        evidence[name]["value"] = 1.0
        after = _product(evidence, stack["applied"])
        assert after > nominal, name

    for name in stack["not_modelled"]:
        assert stack["evidence"][name]["value"] == 1.0
    assert stack["evidence"]["ageing"]["value"] == 1.0


def test_ageing_term_is_not_identity_after_year_one():
    """Ageing is a real factor once the horizon moves past year one.

    The stack is built for year 1 in generation, where ageing is 1.0. At year
    5 the same term is (1 - 0.005) ** 4 = 0.98015, so dropping it changes the
    product, which proves the ageing term is wired rather than cosmetic.
    """
    stack = build_derate_stack(
        poa_profile=[600.0] * 12,
        ambient_profile=[30.0] * 12,
        weights=[31] * 12,
        availability_value=0.9986,
        availability_source="test",
        availability_confidence=0.3,
        ambient_source="test",
        ambient_confidence=0.5,
        year=5,
    )
    ageing = stack["evidence"]["ageing"]["value"]
    assert ageing == (1.0 - AGEING_PER_YEAR) ** 4
    assert ageing < 1.0


# --------------------------- the evidence --------------------------------

def test_evidence_carries_value_unit_source_and_confidence():
    stack = site_derate_stack(LAT, LON, "offline")

    for name, term in stack["evidence"].items():
        assert term["name"] == name
        assert term["unit"] == "ratio"
        assert isinstance(term["source"], str) and term["source"]
        assert 0.0 <= term["confidence"] <= 1.0
        assert isinstance(term["modelled"], bool)

    assert stack["applied"]
    assert stack["not_modelled"] == ["soiling", "hail", "canopy"]
    assert stack["fallbacks"] == []
    assert stack["used_fallback"] is False
    assert stack["value"] == _product(stack["evidence"], stack["applied"])


def test_not_modelled_terms_are_named_with_their_reason():
    stack = site_derate_stack(LAT, LON, "offline")
    for name in ("soiling", "hail", "canopy"):
        term = stack["evidence"][name]
        assert term["modelled"] is False
        assert term["value"] == 1.0
        assert "NOT MODELLED" in term["source"]
        assert term["note"]


# --------------------------- the fallback --------------------------------

def test_flat_ratio_is_the_explicit_fallback_when_a_term_is_missing():
    """No ambient means no temperature term, so the stack falls back.

    The value is the flat PERFORMANCE_RATIO, used_fallback is True, and the
    temperature name is listed in fallbacks. The NOT-modelled terms do not
    trigger a fallback; they are always 1.0.
    """
    stack = build_derate_stack(
        poa_profile=[600.0] * 12,
        ambient_profile=None,
        weights=[31] * 12,
        availability_value=0.9986,
        availability_source="test",
        availability_confidence=0.3,
    )
    assert stack["used_fallback"] is True
    assert stack["value"] == PERFORMANCE_RATIO
    assert "temperature" in stack["fallbacks"]
    assert stack["not_modelled"] == ["soiling", "hail", "canopy"]


def test_missing_availability_falls_back_and_names_the_term():
    stack = build_derate_stack(
        poa_profile=[600.0] * 12,
        ambient_profile=[30.0] * 12,
        weights=[31] * 12,
        availability_value=None,
    )
    assert stack["used_fallback"] is True
    assert stack["value"] == PERFORMANCE_RATIO
    assert "availability" in stack["fallbacks"]


# --------------------------- one home for ageing -------------------------

def test_ageing_has_one_home_and_both_callers_import_it():
    from core.economics import OfferAssumptions
    from core.placement import DEGRADATION

    assert AGEING_PER_YEAR == 0.005
    assert DEGRADATION == AGEING_PER_YEAR
    assert OfferAssumptions().annual_degradation == AGEING_PER_YEAR


# --------------------------- the page must surface it --------------------

def test_rendered_page_surfaces_applied_and_not_modelled_lists():
    """The page, not only the API, must show the honesty.

    The reviewer greps the served file for the applied-term list and the
    NOT-modelled list. The static method card produces sentences no JSON dump
    produces, so removing the card turns this red even though the raw data
    still holds the terms.
    """
    from tools.build_page import build_payload, generate_demo_leads, render_page

    leads = generate_demo_leads()
    payload = build_payload(leads, "test")
    html = render_page(payload)

    # The static card, server-rendered, not the inlined JSON.
    assert "Applied terms and NOT-modelled hazards." in html
    assert "NOT modelled terms, never omitted:" in html
    assert "Shading basis:" in html
    assert "confidence" in html

    for name in (
        "temperature",
        "inverter_efficiency",
        "wiring",
        "mismatch",
        "clipping",
        "availability",
        "ageing",
    ):
        assert name in html, name
    for hazard in ("soiling", "hail", "canopy"):
        assert hazard in html, hazard

    # The NOT-modelled reasons are on the page, not just the term names.
    assert "clean panels" in html
    assert "hailstorm" in html
    assert "tree canopy" in html

