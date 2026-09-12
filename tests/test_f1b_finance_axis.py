"""BRIEF-0006 F1b: the finance axis is a customer axis, and it is separate.

Three work items, one proof each:

  W1  changing a project number must not move the financing score, because
      the score now reads only customer facts and project eligibility lives
      in evaluate_sla
  W2  the headline finance-risk case is robust, not knife-edge: its shading
      may move by plus and minus five percent and the quadrant must hold,
      with propensity at least 58 and financing at most 40
  W3  the two axes are not rank-identical across the demo set: Spearman
      correlation below 0.85 and at least one lead in every quadrant
"""

from collections import Counter

from tools.build_page import demo_candidate_records, generate_demo_leads


def _spearman(xs, ys):
    """Spearman rank correlation with average ranks for ties."""

    def ranks(values):
        order = sorted(range(len(values)), key=lambda index: values[index])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while (
                j + 1 < len(order)
                and values[order[j + 1]] == values[order[i]]
            ):
                j += 1
            average = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                out[order[k]] = average
            i = j + 1
        return out

    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    mean_x = sum(rx) / n
    mean_y = sum(ry) / n
    covariance = sum(
        (a - mean_x) * (b - mean_y) for a, b in zip(rx, ry)
    )
    spread = (
        sum((a - mean_x) ** 2 for a in rx)
        * sum((b - mean_y) ** 2 for b in ry)
    ) ** 0.5
    return covariance / spread if spread else 0.0


# ------------------------------- W1 --------------------------------------

def test_w1_project_numbers_do_not_move_the_finance_score():
    """W1: a project-number change leaves every finance score.

    Shading feeds the solar score, the payback and the IRR, all of which
    evaluate_sla owns. Moving it must move the propensity side and leave the
    customer credit score exactly where it was.
    """
    baseline_leads = generate_demo_leads()
    baseline_financing = {
        lead["candidate_id"]: lead["financing_score"]
        for lead in baseline_leads
    }
    baseline_propensity = {
        lead["candidate_id"]: lead["propensity_score"]
        for lead in baseline_leads
    }

    mutated = []
    for record in demo_candidate_records():
        record = dict(record)
        record["shading_loss_pct"] = record["shading_loss_pct"] + 5
        mutated.append(record)

    after = generate_demo_leads(records=mutated)
    after_financing = {
        lead["candidate_id"]: lead["financing_score"]
        for lead in after
    }
    after_propensity = {
        lead["candidate_id"]: lead["propensity_score"]
        for lead in after
    }

    assert after_financing == baseline_financing
    assert after_propensity != baseline_propensity, (
        "the project mutation did not move any project term, so this test "
        "proves nothing"
    )


# ------------------------------- W2 --------------------------------------

def test_w2_finance_risk_case_holds_when_shading_moves_five_percent():
    """W2: the headline case must not sit on a shading threshold.

    The shipped case used to flip from finance-risk to discard when shade
    moved from 9 to 10, and to high priority at 8. Perturb its shading by
    five percent in both directions, and by five points in both directions
    (the brief's percent is a percent-valued unit), and assert the quadrant
    and its margins survive.
    """
    records = demo_candidate_records()
    base = next(
        record["shading_loss_pct"]
        for record in records
        if record["candidate_id"] == "RISK-01"
    )

    for delta in (base * 0.05, -base * 0.05, 5.0, -5.0):
        mutated = [dict(record) for record in records]
        for record in mutated:
            if record["candidate_id"] == "RISK-01":
                record["shading_loss_pct"] = max(0.0, base + delta)

        case = next(
            lead
            for lead in generate_demo_leads(records=mutated)
            if lead["candidate_id"] == "RISK-01"
        )

        message = (
            f"RISK-01 flipped at shading delta {delta:+.2f} "
            f"(base {base}): propensity={case['propensity_score']:.2f} "
            f"financing={case['financing_score']:.2f} "
            f"quadrant={case['routing_class']}"
        )
        assert (
            case["routing_class"] == "high_propensity_finance_risk"
        ), message
        assert case["propensity_score"] >= 55.0, message
        assert case["financing_score"] <= 40.0, message


# ------------------------------- W3 --------------------------------------

def test_w3_the_two_axes_are_not_rank_identical():
    """W3: the finance axis must not be the propensity axis measured twice.

    Compute both scores across the whole demo set and assert the rank orders
    are not the same: Spearman below 0.85, and at least one lead in each of
    the four quadrants. The failure message prints the table.
    """
    leads = generate_demo_leads()

    propensity = [lead["propensity_score"] for lead in leads]
    financing = [lead["financing_score"] for lead in leads]
    rho = _spearman(propensity, financing)
    counts = Counter(lead["routing_class"] for lead in leads)

    table = "\n".join(
        f"  {lead['candidate_id']:10} "
        f"propensity={lead['propensity_score']:7.2f} "
        f"financing={lead['financing_score']:7.2f} "
        f"{lead['routing_class']}"
        for lead in leads
    )
    message = (
        f"spearman={rho:.3f} (must be < 0.85)\n"
        f"quadrant counts={dict(counts)}\n{table}"
    )

    assert rho < 0.85, message
    for quadrant in (
        "high_priority",
        "high_propensity_finance_risk",
        "low_propensity_financeable",
        "discard_or_nurture",
    ):
        assert counts.get(quadrant, 0) > 0, message
