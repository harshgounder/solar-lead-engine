from __future__ import annotations

import datetime
import json
import subprocess

import numpy as np


# ---- merged from backend/app/engines/scoring_engine.py ----
def clamp(
    value,
    minimum=0,
    maximum=100
):

    return float(
        np.clip(
            value,
            minimum,
            maximum
        )
    )


def normalize(
    value,
    low,
    high
):

    if high <= low:
        return 50.0

    return clamp(
        (
            value - low
        )
        / (
            high - low
        )
        * 100
    )


def calculate_solar_score(
    annual_irradiation_kwh_m2,
    direct_sun_hours_year,
    shading_loss_pct,
    usable_roof_area_m2,
    tariff_rs_kwh,
    grid_reliability_score=50
):

    irradiation_score = normalize(
        annual_irradiation_kwh_m2,
        1000,
        2100
    )

    sunlight_score = normalize(
        direct_sun_hours_year / 365,
        2,
        9
    )

    shading_score = clamp(
        100 - shading_loss_pct
    )

    roof_score = normalize(
        usable_roof_area_m2,
        20,
        1000
    )

    tariff_score = normalize(
        tariff_rs_kwh,
        3,
        12
    )

    reliability_score = clamp(
        grid_reliability_score
    )

    score = (
        irradiation_score * 0.30
        + sunlight_score * 0.15
        + shading_score * 0.20
        + roof_score * 0.15
        + tariff_score * 0.10
        + reliability_score * 0.10
    )

    return clamp(score)


def calculate_propensity_score(
    solar_score,
    payback_years,
    irr_pct,
    tariff_rs_kwh,
    outage_hours,
    owned_roof,
    bill_count,
    roof_photo_uploaded,
    sla
):

    solar_component = (
        solar_score
    )

    payback_component = clamp(
        100
        - (
            payback_years
            / max(
                sla.max_payback_years,
                1
            )
            * 50
        )
    )

    irr_component = clamp(
        irr_pct
        / max(
            sla.minimum_irr_pct,
            1
        )
        * 50
    )

    tariff_component = normalize(
        tariff_rs_kwh,
        3,
        12
    )

    outage_component = clamp(
        outage_hours
        / max(
            sla.outage_hours_opportunity,
            1
        )
        * 50
    )

    readiness = 0

    if owned_roof is True:
        readiness += 20

    if bill_count >= 3:
        readiness += 10

    if roof_photo_uploaded:
        readiness += 10

    score = (
        solar_component * 0.40
        + payback_component * 0.20
        + irr_component * 0.10
        + tariff_component * 0.10
        + outage_component * 0.10
        + min(readiness, 40)
    )

    return clamp(score)


def determine_routing_class(
    propensity_score,
    financing_score,
    propensity_bar=55.0,
    financing_bar=50.0
):
    """
    Map a lead onto the dual-axis quadrant.

    Previously the thresholds left a hole: a lead at propensity 62 with a
    financing score of 100 matched no rule and fell through to
    "discard_or_nurture" -- discarding a financeable, above-bar lead. The
    quadrant is now a clean two-way split on each axis, so every point
    lands in exactly one class.
    """

    strong_propensity = (
        propensity_score >= propensity_bar
    )

    strong_financing = (
        financing_score >= financing_bar
    )

    if (
        strong_propensity
        and strong_financing
    ):
        return "high_priority"

    if (
        strong_propensity
        and not strong_financing
    ):
        return (
            "high_propensity_finance_risk"
        )

    if (
        not strong_propensity
        and strong_financing
    ):
        return (
            "low_propensity_financeable"
        )

    return "discard_or_nurture"


def evaluate_sla(
    propensity_score,
    financing_score,
    solar_score,
    payback_years,
    sla
):

    failures = []

    if (
        solar_score
        < sla.minimum_solar_score
    ):
        failures.append(
            "solar_score"
        )

    if (
        propensity_score
        < sla.minimum_propensity_score
    ):
        failures.append(
            "propensity_score"
        )

    if (
        financing_score
        < sla.minimum_financing_score
    ):
        failures.append(
            "financing_score"
        )

    if (
        payback_years
        > sla.max_payback_years
    ):
        failures.append(
            "payback_years"
        )

    return {
        "eligible":
            len(failures) == 0,

        "failed_conditions":
            failures
    }


# ---- merged from backend/app/engines/financing_engine.py ----
def clamp(
    value,
    minimum=0,
    maximum=100
):

    return float(
        np.clip(
            value,
            minimum,
            maximum
        )
    )


def calculate_financing_score(
    gst_registered,
    business_vintage_years,
    credit_score=None,
    owned_roof=None,
    rented_roof=None,
    bill_count=None
):
    """Score the CUSTOMER, not the array.

    The project terms that used to live here (solar score, payback, IRR and
    the savings-against-EMI comparison) duplicated what evaluate_sla already
    checks and made this "finance" axis a re-measurement of the propensity
    axis. Project eligibility has one home, evaluate_sla; this function reads
    customer facts only. A fact that was never supplied is named in the
    reasons, so a missing fact is visible rather than silently neutral.
    """

    score = 50.0

    reasons = []

    # GST registration is the single strongest finance signal a micro or
    # small business can supply: it is a verifiable trading identity.
    if gst_registered is True:
        score += 12
        reasons.append(
            "GST registration available"
        )
    elif gst_registered is False:
        score -= 8
        reasons.append(
            "no GST registration"
        )
    else:
        reasons.append(
            "GST registration not supplied"
        )

    # Business vintage proxies for the trading history a lender reads.
    if business_vintage_years is None:
        reasons.append(
            "business vintage not supplied"
        )
    elif business_vintage_years >= 5:
        score += 15
        reasons.append(
            "business vintage >= 5 years"
        )
    elif business_vintage_years >= 3:
        score += 10
        reasons.append(
            "business vintage >= 3 years"
        )
    elif business_vintage_years >= 1:
        score += 3
        reasons.append(
            "business vintage 1 to 3 years"
        )
    else:
        score -= 15
        reasons.append(
            "business vintage < 1 year"
        )

    # A supplied bureau score moves the axis by half a point per point away
    # from the neutral 50.
    if credit_score is None:
        reasons.append(
            "credit score not supplied"
        )
    else:
        score += (
            credit_score - 50
        ) * 0.5
        if credit_score >= 70:
            reasons.append(
                "strong credit signal"
            )
        elif credit_score < 40:
            reasons.append(
                "weak credit signal"
            )
        else:
            reasons.append(
                "moderate credit signal"
            )

    # Site control: an owned roof needs no landlord consent, a rented one
    # does, and an unanswered question counts as unanswered.
    if owned_roof is True:
        score += 10
        reasons.append(
            "owns the roof site"
        )
    elif owned_roof is False or rented_roof is True:
        score -= 5
        reasons.append(
            "does not own the roof site"
        )
    else:
        reasons.append(
            "roof ownership not supplied"
        )

    # Bill history length is the lender's proof of payment behaviour.
    if bill_count is None or bill_count < 1:
        reasons.append(
            "bill history length not supplied"
        )
    elif bill_count >= 12:
        score += 10
        reasons.append(
            "bill history >= 12 months"
        )
    elif bill_count >= 3:
        score += 5
        reasons.append(
            "bill history >= 3 months"
        )
    else:
        score -= 5
        reasons.append(
            "bill history under 3 months"
        )

    return (
        clamp(score),
        reasons
    )


# ---- merged from core/conformal.py ----
"""Split-conformal DISPATCH / REVIEW / DROP gate for solar finance-ready leads.

The pipeline must say "I do not know" loudly when it cannot prove a tie. This
module provides split-conformal calibration on per-lead nonconformity scores,
a three-way DISPATCH / REVIEW / DROP ladder, and a metrics panel exporter
that stamps every number with a truth-tier label.

The nonconformity score
-----------------------
Given a lead with a model score ``p`` in [0, 1] (propensity to be a viable
lead) and a true label ``y`` in {0, 1} (1 means genuinely finance-ready), the
nonconformity score ``s`` is::

    s = 1 - p   if y == 1   (a genuinely good lead we scored low)
    s = p       if y == 0   (a bad lead we scored high)

Both branches always lie in [0, 1]. A low ``s`` means the model agreed with
reality.

The guarantee
-------------
For a new lead, if we act when ``s <= q_hat``, then over draws from the same
distribution the nonconformity score is covered::

    P(nonconformity score <= q_hat) >= 1 - alpha

That marginal score coverage is the theorem. It is distribution-free and
finite-sample valid under exchangeability.

What is NOT guaranteed
----------------------
Precision among the dispatched leads is a different quantity and is not
guaranteed. Precision is a function of how well the score separates the two
classes and of the base rate. It must be measured on a held-out evaluation
set, never asserted. A strong score can hold precision at 1.0 while a weak
score collapses it to near the base rate, even when score coverage holds at
every base rate.

Exchangeability
---------------
The guarantee requires that calibration leads and test leads are
exchangeable: both sets must be drawn from the same population.

Pure numpy plus the standard library.

Ambiguity policy: an empty test array returns an empty labels array without
crashing; :func:`conformal_calibrate` raises ``ValueError`` on empty or
non-finite input; :func:`metrics_panel` raises ``ValueError`` when
``tier_label`` is not one of {0, 1, 2, 3, 4, 5}, where 0 is the unlabeled
honesty tier that a live pipeline stamps when the manifest omits a tier.
"""







GATE_NAME = "solar lead conformal gate"
ALPHA_DEFAULT = 0.05
ABSTAIN_PENALTY_DEFAULT = 1.5
SEED_DEFAULT = 0


def _git_sha():
    """Current HEAD sha via git, or 'unknown' when unavailable."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL)
        return out.decode().strip()
    except Exception:
        return "unknown"


def nonconformity(p, y):
    """Nonconformity score ``s`` for a lead with model score ``p`` and label ``y``.

    ``s = 1 - p`` when ``y == 1`` and ``s = p`` when ``y == 0``. Both branches
    lie in [0, 1], and a low ``s`` means the model agreed with reality. The
    function is vectorised over numpy arrays; scalar inputs return a Python
    float.
    """
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    s = np.where(y == 1, 1.0 - p, p)
    if s.ndim == 0:
        return float(s)
    return s


def conformal_calibrate(scores_cal, alpha=0.05):
    """Split-conformal quantile of the calibration nonconformity scores.

    ``q_hat`` is the k-th order statistic with ``k = ceil((n + 1)(1 - alpha))``,
    the finite-sample-exact split-conformal quantile. ``scores_cal`` are the
    nonconformity scores of held-out calibration leads. Raises ``ValueError``
    if the input is empty or contains non-finite values.

    Small-n behaviour (exactness): when ``k > n`` the exact order statistic
    does not exist, so ``q_hat = +inf`` is returned. Coverage ``>= 1 - alpha``
    then holds trivially and a downstream gate dispatches everything, which is
    the honest conservative reading of a too-small calibration set. A finite
    ``q_hat`` is returned only when ``k <= n``.
    """
    scores_cal = np.asarray(scores_cal, dtype=np.float64)
    if scores_cal.size == 0:
        raise ValueError("scores_cal is empty")
    if not np.isfinite(scores_cal).all():
        raise ValueError("scores_cal contains non-finite values")
    n = scores_cal.size
    k = int(np.ceil((n + 1) * (1.0 - alpha)))
    if k > n:
        return float("inf")
    sorted_s = np.sort(scores_cal)
    return float(sorted_s[k - 1])


def conformal_gate(scores_test, q_hat, sigma_thr=None):
    """Binary DISPATCH / DROP gate on test nonconformity scores.

    DISPATCH iff ``score <= q_hat`` (and ``<= sigma_thr`` when provided); else
    DROP. An empty ``scores_test`` returns an empty labels array.

    A non-finite test score raises ``ValueError`` (one loud policy, shared
    with :func:`conformal_calibrate`). NaN never compares ``<= q_hat``, so a
    silent NaN pass would be DROP laundering rather than honesty; the module
    refuses the input instead.
    """
    scores_test = np.asarray(scores_test, dtype=np.float64)
    if scores_test.size == 0:
        return np.array([], dtype=object)
    if not np.isfinite(scores_test).all():
        raise ValueError("scores_test contains non-finite values")
    if sigma_thr is not None:
        dispatch = (scores_test <= q_hat) & (scores_test <= sigma_thr)
    else:
        dispatch = scores_test <= q_hat
    return np.where(dispatch, "DISPATCH", "DROP")


def three_way_gate(scores_test, scores_cal, outliers_flag_cal, alpha=0.05,
                   abstain_penalty=1.5):
    """Three-way DISPATCH / REVIEW / DROP ladder on test nonconformity scores.

    ``q_hat`` is calibrated on the inlier calibration scores (leads flagged by
    ``outliers_flag_cal`` are excluded; if none remain, all are used). The
    ladder is exact::

        score <= q_hat                       -> DISPATCH
        q_hat < score <= q_hat * penalty     -> REVIEW (a human looks)
        score >  q_hat * penalty             -> DROP

    REVIEW is neither trusted nor discarded. An empty ``scores_test`` returns
    an empty labels array.

    CONTRACT: ``scores_cal`` MUST be real calibration scores; passing
    zeros or placeholders makes ``q_hat = 0`` and every pair DROPs (no REVIEW
    band). A non-finite test score raises ``ValueError`` (one loud policy,
    shared with :func:`conformal_calibrate`): NaN satisfies no branch of the
    ladder, so it would otherwise come out as an uninitialised label slot.
    """
    scores_test = np.asarray(scores_test, dtype=np.float64)
    if scores_test.size == 0:
        return np.array([], dtype=object)
    if not np.isfinite(scores_test).all():
        raise ValueError("scores_test contains non-finite values")
    scores_cal = np.asarray(scores_cal, dtype=np.float64)
    outliers_flag_cal = np.asarray(outliers_flag_cal, dtype=bool)
    inliers = scores_cal[~outliers_flag_cal]
    if inliers.size == 0:
        inliers = scores_cal
    q_hat = conformal_calibrate(inliers, alpha)
    hi = q_hat * abstain_penalty

    labels = np.full(scores_test.size, "DROP", dtype=object)
    labels[scores_test <= q_hat] = "DISPATCH"
    labels[(scores_test > q_hat) & (scores_test <= hi)] = "REVIEW"
    labels[scores_test > hi] = "DROP"
    return labels


def deployable_gate(p_test, q_hat, penalty=1.5):
    """DISPATCH / REVIEW / DROP using only the model score. No labels needed.

    At dispatch time a new lead has no true label ``y``, so the score-based
    gates cannot run in production; they are backtesting tools. The standard
    conformal prediction-set construction removes the need for ``y``. For a
    new lead, label 1 is in the prediction set iff ``1 - p <= q_hat``, that
    is iff ``p >= 1 - q_hat``, and label 0 is in the set iff ``p <= q_hat``.
    The deployable ladder therefore uses only ``p``::

        DISPATCH  p >= 1 - q_hat
        REVIEW    1 - q_hat * penalty <= p < 1 - q_hat
        DROP      p < 1 - q_hat * penalty

    Equivalence: a dispatched lead has ``p >= 1 - q_hat``, hence
    ``1 - p <= q_hat``, which is exactly the condition the score-based gate
    applies when ``y == 1``. Dispatching on ``p`` alone is the same decision
    the ex-post gate makes for a genuinely finance-ready lead, and that is
    what makes this gate deployable rather than ex-post.

    Pure numpy plus the standard library. An empty input returns an empty
    labels array. A non-finite ``p`` raises ``ValueError`` (one loud policy,
    shared with :func:`conformal_calibrate`).
    """
    p_test = np.asarray(p_test, dtype=np.float64)
    if p_test.size == 0:
        return np.array([], dtype=object)
    if not np.isfinite(p_test).all():
        raise ValueError("p_test contains non-finite values")
    dispatch_thr = 1.0 - q_hat
    drop_thr = 1.0 - q_hat * penalty
    labels = np.full(p_test.size, "DROP", dtype=object)
    labels[(p_test >= drop_thr) & (p_test < dispatch_thr)] = "REVIEW"
    labels[p_test >= dispatch_thr] = "DISPATCH"
    return labels


def metrics_panel(scores, inliers, q_hat, tier_label, extra=None,
                  alpha=ALPHA_DEFAULT, provenance_seed=SEED_DEFAULT):
    """JSON-serialisable metrics panel stamped with a truth-tier label.

    ``ece_proxy`` is ``|inlier_ratio - (1 - alpha)|``; ``alpha`` defaults to
    ``ALPHA_DEFAULT`` and callers that calibrated at a different level must
    pass the same ``alpha`` so the proxy basis matches. It is a PROXY only: it
    does not bin by predicted probability, so it is an honest stand-in, not a
    full calibration error. ``tier_label`` must be one of {0, 1, 2, 3, 4, 5}:
    0 is the unlabeled honesty tier a live pipeline stamps when the manifest
    omits a tier (an unlabeled chain must still export its panel), {1..5} are
    the labeled tiers; any other value raises ``ValueError``.

    ``provenance_seed`` is the seed actually used by the randomized stages of
    the producing chain; it defaults to ``SEED_DEFAULT`` only for direct
    callers without a chain, and a live pipeline passes its real seed so the
    panel provenance never lies about randomness.
    """
    if tier_label not in (0, 1, 2, 3, 4, 5):
        raise ValueError("tier_label must be one of {0,1,2,3,4,5}")
    scores = np.asarray(scores, dtype=np.float64)
    inliers = np.asarray(inliers, dtype=bool)
    n_leads = int(scores.size)
    n_inliers = int(inliers.sum())
    inlier_ratio = float(n_inliers / n_leads) if n_leads else 0.0
    rms_score = float(np.sqrt(np.mean(scores ** 2))) if n_leads else 0.0
    sub = scores[inliers]
    rms_inlier_score = float(np.sqrt(np.mean(sub ** 2))) if sub.size else 0.0
    ece_proxy = float(abs(inlier_ratio - (1.0 - alpha)))

    hi = q_hat * ABSTAIN_PENALTY_DEFAULT
    if n_leads:
        coverage_gates = {
            "dispatch": float(np.mean(scores <= q_hat)),
            "review": float(np.mean((scores > q_hat) & (scores <= hi))),
            "drop": float(np.mean(scores > hi)),
        }
    else:
        coverage_gates = {"dispatch": 0.0, "review": 0.0, "drop": 0.0}

    panel = {
        "n_leads": n_leads,
        "n_inliers": n_inliers,
        "inlier_ratio": inlier_ratio,
        "rms_score": rms_score,
        "rms_inlier_score": rms_inlier_score,
        "q_hat": float(q_hat),
        "ece_proxy": ece_proxy,
        "coverage_gates": coverage_gates,
        "tier_label": int(tier_label),
        "gate_name": GATE_NAME,
        "provenance": {
            "date": datetime.date.today().isoformat(),
            "git_sha": _git_sha(),
            "seed": int(provenance_seed),
        },
    }
    if extra:
        panel.update(extra)
    return panel


def export_panel(panel, path):
    """Write the panel dict to ``path`` as JSON with indent=2."""
    with open(path, "w") as f:
        json.dump(panel, f, indent=2)


def load_panel(path):
    """Read a panel dict back from a JSON file; round-trip exact."""
    with open(path) as f:
        return json.load(f)
