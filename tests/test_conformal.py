"""Acceptance tests for the solar conformal DISPATCH / REVIEW / DROP gate."""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.solar_conformal import (  # noqa: E402
    conformal_calibrate,
    conformal_gate,
    deployable_gate,
    export_panel,
    load_panel,
    metrics_panel,
    nonconformity,
    three_way_gate,
)

COVERAGE_ALPHA = 0.10


def _coverage_experiment(seed=0, n_cal=2000, n_test=2000, base_rate=0.25):
    """Draw calibration and test leads from one population and measure precision.

    Both sets are drawn from the same generator, so they are exchangeable.

    ``base_rate`` is the share of leads that are genuinely finance-ready. It
    defaults to 0.25 rather than the 0.90 this experiment used to assume, because
    0.90 made any gate look good: precision given dispatch cannot be much below a
    0.90 base rate whatever the gate does, so the old assertion passed for the
    wrong reason. A quarter is a realistic share of inbound leads that are worth
    a site visit, and it is the number the limits matrix already implies.
    """
    rng = np.random.default_rng(seed)

    def draw(n):
        y = (rng.random(n) < base_rate).astype(int)
        z = np.where(
            y == 1,
            rng.normal(2.0, 1.0, n),
            rng.normal(0.0, 1.0, n),
        )
        p = 1.0 / (1.0 + np.exp(-z))
        return p, y

    p_cal, y_cal = draw(n_cal)
    p_test, y_test = draw(n_test)
    q_hat = conformal_calibrate(nonconformity(p_cal, y_cal), COVERAGE_ALPHA)
    labels = conformal_gate(nonconformity(p_test, y_test), q_hat)
    dispatched = labels == "DISPATCH"
    precision = float(y_test[dispatched].mean()) if dispatched.any() else 0.0
    # what conformal DOES promise: the true label sits inside the prediction set
    # at the nominal rate. Measured on the same draws, so the two numbers are
    # directly comparable and the difference is the whole point.
    covered = labels != "DROP"
    # COVERAGE is the share of test points whose true label is inside the set,
    # so it is the mean of the boolean, NOT the label mean among covered. Taking
    # the label mean there is precision again, which is the exact confusion this
    # test exists to prevent.
    coverage = float(covered.mean()) if covered.size else 0.0
    return precision, int(dispatched.sum()), coverage


def test_1_calibrate_order_statistic_hand_computed():
    # scores sorted: 0.05 0.15 0.25 0.35 0.45 0.55 0.65 0.75 0.85 0.95, n = 10
    # alpha = 0.20 -> k = ceil((10 + 1) * (1 - 0.20)) = ceil(8.8) = 9
    # q_hat = sorted_s[k - 1] = sorted_s[8] = 0.85.
    scores = np.arange(0.05, 1.00, 0.10)
    assert conformal_calibrate(scores, alpha=0.20) == pytest.approx(0.85)


def test_2_calibrate_returns_inf_when_k_exceeds_n():
    # n = 3, alpha = 0.01 -> k = ceil(4 * 0.99) = 4 > 3, so no order statistic.
    scores = np.array([0.2, 0.4, 0.6])
    assert conformal_calibrate(scores, alpha=0.01) == float("inf")


def test_3_calibrate_raises_on_empty_input():
    with pytest.raises(ValueError):
        conformal_calibrate(np.array([]), alpha=0.10)


def test_4_calibrate_raises_on_nan_input():
    with pytest.raises(ValueError):
        conformal_calibrate(np.array([0.1, 0.2, np.nan]), alpha=0.10)
    with pytest.raises(ValueError):
        conformal_calibrate(np.array([0.1, 0.2, np.inf]), alpha=0.10)


def test_5_nonconformity_corner_values():
    assert nonconformity(0.0, 0) == pytest.approx(0.0)
    assert nonconformity(0.0, 1) == pytest.approx(1.0)
    assert nonconformity(1.0, 0) == pytest.approx(1.0)
    assert nonconformity(1.0, 1) == pytest.approx(0.0)


def test_6_coverage_holds_and_precision_is_not_a_guarantee():
    """Conformal prediction guarantees marginal coverage, NOT precision.

    This test previously asserted P(finance ready | dispatched) >= 1 - alpha.
    That is not a property conformal prediction has. Precision given dispatch is
    driven by the base rate of the population, so on a population where a quarter
    of leads are genuinely ready, a correctly calibrated gate dispatches a set
    whose precision sits near a quarter while coverage still holds. Asserting the
    old claim would ship a statistical promise the method cannot keep, which is
    the kind of thing a fintech panel is entitled to catch.

    Both numbers are checked here, and the second one is asserted to FAIL the old
    claim, so the false guarantee cannot quietly return.
    """
    precision, n_dispatched, coverage = _coverage_experiment()
    assert n_dispatched > 0
    # the real guarantee: coverage at the nominal rate, with finite-sample slack
    assert coverage >= (1.0 - COVERAGE_ALPHA) - 0.10
    # the claim the method does not make: precision is not pinned to 1 - alpha
    assert precision < (1.0 - COVERAGE_ALPHA) - 0.20


def test_7_three_way_ladder_produces_all_labels():
    scores_cal = np.full(20, 0.1)
    # n = 20, alpha = 0.10 -> k = ceil(21 * 0.9) = 19 -> q_hat = 0.1.
    # penalty = 1.5 -> hi = 0.15.
    scores_test = np.array([0.05, 0.12, 0.50])
    flags = np.zeros(20, dtype=bool)
    labels = three_way_gate(scores_test, scores_cal, flags,
                            alpha=0.10, abstain_penalty=1.5)
    assert list(labels) == ["DISPATCH", "REVIEW", "DROP"]


def test_8_empty_test_arrays_return_empty_labels():
    empty = conformal_gate(np.array([]), 0.5)
    assert empty.size == 0
    empty3 = three_way_gate(np.array([]), np.array([0.1, 0.2]),
                            np.array([False, False]))
    assert empty3.size == 0


def test_9_nan_test_scores_raise():
    with pytest.raises(ValueError):
        conformal_gate(np.array([0.1, np.nan]), 0.5)
    with pytest.raises(ValueError):
        three_way_gate(np.array([0.1, np.nan]), np.array([0.1, 0.2]),
                       np.array([False, False]))


def test_10_metrics_panel_rejects_bad_tier_label():
    scores = np.array([0.1, 0.2, 0.3, 0.4])
    inliers = np.array([True, True, True, False])
    for bad in (-1, 6, 99):
        with pytest.raises(ValueError):
            metrics_panel(scores, inliers, 0.3, bad)


def test_11_panel_export_load_round_trip(tmp_path):
    scores = np.array([0.1, 0.2, 0.3, 0.4])
    inliers = np.array([True, True, True, False])
    panel = metrics_panel(scores, inliers, 0.3, tier_label=2,
                          provenance_seed=7, alpha=0.10)
    path = os.path.join(str(tmp_path), "panel.json")
    export_panel(panel, path)
    loaded = load_panel(path)
    assert loaded == panel
    assert loaded["provenance"]["seed"] == 7
    assert loaded["tier_label"] == 2
    assert loaded["gate_name"]
    assert loaded["provenance"]["date"]
    assert loaded["provenance"]["git_sha"]


def test_12_dispatch_implies_the_positive_label_is_covered():
    """DISPATCH implies coverage of y = 1. It does not imply precision.

    This test previously built the ex-post set by feeding 1 - p as though it were
    a true label, then asserted the two sets coincide. That is true by
    construction and tests nothing: the "label" was the prediction. The honest
    statement is one-directional. Dispatching a lead means p >= 1 - q_hat, which
    means the nonconformity score of the POSITIVE label is at most q_hat, so a
    genuinely ready lead is never dropped. The converse does not hold and must
    not be asserted: a lead with a low score sits inside the prediction set as a
    negative and is reviewed rather than dispatched.
    """
    p_test = np.array([0.0, 0.05, 0.1, 0.5, 0.85, 0.9, 0.95, 1.0])
    q_hat = 0.2
    deployable = deployable_gate(p_test, q_hat)
    dispatched = p_test[deployable == "DISPATCH"]
    # every dispatched lead carries the positive label inside the set
    assert (1.0 - dispatched <= q_hat).all()
    # and the implication is strict, not an equality: low scores are not dispatched
    assert (deployable == "DISPATCH").sum() < p_test.size


def test_13_deployable_gate_produces_all_labels():
    # q_hat = 0.2, penalty = 1.5 -> DISPATCH at p >= 0.8, DROP at p < 0.7.
    labels = deployable_gate(np.array([0.5, 0.75, 0.9]), q_hat=0.2)
    assert list(labels) == ["DROP", "REVIEW", "DISPATCH"]


def test_14_deployable_gate_empty_returns_empty():
    empty = deployable_gate(np.array([]), q_hat=0.5)
    assert empty.size == 0


def test_15_deployable_gate_raises_on_nan():
    with pytest.raises(ValueError):
        deployable_gate(np.array([0.1, np.nan]), q_hat=0.5)
    with pytest.raises(ValueError):
        deployable_gate(np.array([0.1, np.inf]), q_hat=0.5)


def test_16_deployable_precision_is_not_guaranteed():
    # A WEAK score at a low base rate: p carries no class information, so the
    # score separates the classes poorly. Conformal score coverage still holds,
    # but precision among dispatched leads is NOT guaranteed to reach
    # 1 - alpha. This test asserts the honest, weaker statement.
    rng = np.random.default_rng(2024)
    alpha = COVERAGE_ALPHA
    base_rate = 0.05

    def draw(n):
        y = (rng.random(n) < base_rate).astype(int)
        p = rng.random(n)
        return p, y

    p_cal, y_cal = draw(2000)
    p_test, y_test = draw(20000)
    q_hat = conformal_calibrate(nonconformity(p_cal, y_cal), alpha)
    labels = deployable_gate(p_test, q_hat)
    dispatched = labels == "DISPATCH"
    assert dispatched.any()
    precision = float(y_test[dispatched].mean())
    print("observed precision among dispatched leads:", precision)
    assert precision < 1.0 - alpha
