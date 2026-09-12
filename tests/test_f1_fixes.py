"""F1 fixes: the shading worst case, the export credit cap, consent order and
the reachable bright-but-unfinanceable class.

Four tests, one per work item. Each one is written so that reverting the fix
turns it red:

  W1  the shading day must be the worst of the three, not the June default
  W2  an oversized system's savings must stop scaling with its size
  W3  no personal field may be collected before consent, and a refusal
      must create no lead
  W4  the high_propensity_finance_risk class must be populated by the real
      demo engine, not by a hardcoded label
"""
import os
import tempfile

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "f1.db"))

import pytest

from flow import funnel as wf
from flow import store


@pytest.fixture(autouse=True)
def _clean():
    store.reset_db()
    yield


# ------------------------------- W1 --------------------------------------

def test_w1_winter_solstice_is_the_worst_day_for_a_south_obstruction():
    """W1: the worst of the three days is carried, with the day on the record.

    A 20 m x 15 m roof with a 3 m obstruction on its SOUTH edge. At Jaipur's
    latitude the winter sun is low and to the south, so that obstruction
    throws its longest shadow onto the roof on the winter solstice, day 355.
    The June solstice, day 172, is the shortest-shadow day, so the old
    default would understate the shading.
    """
    from core.geometry import worst_case_shading

    obstacles = [{"x": 10.0, "y": 1.0, "w": 6.0, "d": 1.0, "height": 3.0}]
    record = worst_case_shading(20.0, 15.0, obstacles)

    assert record["day_of_year"] == 355
    assert record["day_label"] == "winter_solstice"

    means = record["per_day_mean"]
    assert set(means) == {355, 81, 172}
    assert means[355] == max(means.values())
    assert means[355] > means[172]

    # The reported number is the worst day's mean, not the June best case.
    assert record["shading_loss_pct"] == round(means[355] * 100.0, 4)
    assert record["shading_loss_pct"] > means[172] * 100.0


# ------------------------------- W2 --------------------------------------

def test_w2_oversized_system_savings_stop_scaling_and_surplus_is_visible():
    """W2: export is credited only up to own annual consumption.

    Consumption 100,000 kWh per year, tariff Rs 9, specific yield 1,500 kWh
    per kWp per year. A 200 kWp system generates 300,000 kWh and a 800 kWp
    system generates 1,200,000. Both may credit only 100,000 kWh of export,
    so both save 100,000 * 9 + 100,000 * 9 = Rs 1,800,000. The oversized
    system's extra surplus earns zero and is reported.
    """
    from core.economics import OfferAssumptions, build_offer

    consumption = 100_000.0
    tariff = 9.0
    specific_yield = 1_500.0
    assumptions = OfferAssumptions()

    def offer(capacity_kw):
        return build_offer(
            "commercial",
            capacity_kw,
            capacity_kw * specific_yield,
            consumption,
            tariff,
            assumptions=assumptions,
        )["capex_option"]

    double = offer(200.0)
    huge = offer(800.0)

    assert huge["annual_savings_rs"] == double["annual_savings_rs"]
    assert huge["exported_kwh"] == consumption
    assert huge["export_credit_cap_kwh"] == consumption
    assert huge["zero_credit_surplus_kwh"] > 0
    assert (
        huge["self_consumed_kwh"]
        + huge["exported_kwh"]
        + huge["zero_credit_surplus_kwh"]
        == pytest.approx(800.0 * specific_yield)
    )


# ------------------------------- W3 --------------------------------------

def test_w3_no_personal_field_is_collected_before_consent():
    """W3: consent is asked before any personal field is captured.

    After the language choice the next state is consent, and a personal
    field sent before consent is not stored; the gate re-asks instead.
    """
    phone = "919100000001"
    wf.handle_message(phone)
    second = wf.handle_message(phone, "1")            # English

    assert second.state == wf.ASK_CONSENT
    assert "pincode" not in store.get_session(phone)["context"]

    third = wf.handle_message(phone, "302015")        # a PIN, too early
    assert third.state == wf.ASK_CONSENT
    assert "pincode" not in store.get_session(phone)["context"]


def test_w3_a_refusal_creates_no_lead():
    """W3: a consent refusal ends the session cleanly with no lead."""
    phone = "919100000002"
    wf.handle_message(phone)
    wf.handle_message(phone, "1")                     # English
    refused = wf.handle_message(phone, "2")           # no consent

    assert refused.state == wf.DROPPED
    assert refused.terminal is True
    assert refused.lead_id is None
    assert store.count_leads() == 0
    assert store.get_lead_by_phone(phone) is None
    assert not any(
        event["event_type"] == "qualified" for event in store.list_events()
    )


# ------------------------------- W4 --------------------------------------

def test_w4_bright_but_unfinanceable_class_is_populated():
    """W4: the headline class is a real demo engine outcome.

    The demo must contain at least one lead whose solar viability and
    propensity clear the bars while its financing signals do not, so the
    bright roof nobody will lend against is on screen. BRIEF-0006 W2 adds
    the margin: the headline case must be clearly in its class, not balanced
    on a threshold, so propensity is held at least 58 and financing at most
    40.
    """
    from tools.build_page import generate_demo_leads

    leads = generate_demo_leads()
    risk = [
        lead for lead in leads
        if lead["routing_class"] == "high_propensity_finance_risk"
    ]

    assert risk, "the bright-but-unfinanceable class is unpopulated"
    case = next(
        (lead for lead in risk if lead["candidate_id"] == "RISK-01"),
        risk[0],
    )
    assert case["solar_score"] >= 55.0
    assert case["propensity_score"] >= 58.0
    assert case["financing_score"] <= 40.0
    assert case["financing_score"] < 50.0
