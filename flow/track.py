from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sklearn.tree import DecisionTreeClassifier

from flow import store


# ---- merged from backend/app/engines/tracking_engine.py ----
"""
Lead lifecycle tracking, SLA enforcement and leakage control.

This module was imported by main.py but did not exist, so the service
could not start. It implements the PS requirements the architecture
diagram labels "Analytics & Feedback": contact SLA enforcement, untouched
and stalled lead detection, and cost per funded customer.
"""








# Order matters: a lead may only move forward through the funnel.
FUNNEL = [
    "new", "assigned", "contacted", "qualified",
    "submitted", "funded",
]
TERMINAL = {"dropped", "rejected", "funded"}

# Stage -> the SLA field that governs how long it may sit there.
STAGE_SLA_FIELD = {
    "new": "max_assignment_hours",
    "assigned": "max_first_response_minutes",
    "contacted": "max_qualification_hours",
    "qualified": "max_submission_hours",
}


def _parse(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def evaluate_event(event: Any) -> dict:
    """
    Record a lifecycle event and judge it against the contract SLA.

    Accepts the LeadEvent pydantic model or a plain dict, so the same
    function serves the API and the internal WhatsApp flow.
    """
    data = event if isinstance(event, dict) else event.model_dump()

    lead_id = data["lead_id"]
    status = data["status"]
    timestamp = data.get("timestamp")
    sla_hours = float(data.get("contract_sla_hours") or 24)

    history = sorted(
        store.list_events(lead_id=lead_id),
        key=lambda e: e["created_at"],
    )
    previous = history[-1] if history else None

    event_time = _parse(timestamp)
    previous_time = _parse(previous["created_at"]) if previous else event_time
    elapsed_hours = max(0.0, (event_time - previous_time).total_seconds() / 3600)

    breached = elapsed_hours > sla_hours and status not in {"new"}

    # A lead going backwards usually means a partner is reopening a dead
    # lead to reset their SLA clock. Worth surfacing, not silently allowing.
    regression = False
    if previous and previous["event_type"] in FUNNEL and status in FUNNEL:
        regression = FUNNEL.index(status) < FUNNEL.index(previous["event_type"])

    store.record_event(
        status,
        lead_id=lead_id,
        partner_id=data.get("partner_id"),
        payload={
            "funded_amount_rs": data.get("funded_amount_rs"),
            "acquisition_cost_rs": data.get("acquisition_cost_rs"),
            "elapsed_hours": round(elapsed_hours, 2),
            "sla_breached": breached,
        },
        timestamp=event_time.isoformat(),
    )

    lead = store.get_lead(lead_id)
    if lead:
        lead["status"] = status
        if data.get("partner_id"):
            lead["partner_id"] = data["partner_id"]
        if data.get("funded_amount_rs") is not None:
            lead["funded_amount_rs"] = data["funded_amount_rs"]
        if data.get("acquisition_cost_rs") is not None:
            lead["acquisition_cost_rs"] = data["acquisition_cost_rs"]
        store.upsert_lead(lead)

    return {
        "lead_id": lead_id,
        "status": status,
        "previous_status": previous["event_type"] if previous else None,
        "elapsed_hours": round(elapsed_hours, 2),
        "contract_sla_hours": sla_hours,
        "sla_breached": breached,
        "status_regression": regression,
        "terminal": status in TERMINAL,
        "recorded_at": event_time.isoformat(),
    }


def detect_leakage(sla: Any | None = None, stale_hours: float = 48.0) -> dict:
    """
    Find leads that were routed and then went quiet.

    Three distinct failure modes, because they need different fixes:
      untouched  -- assigned but never contacted (partner ignoring the queue)
      stalled    -- contacted but frozen mid-funnel (partner sitting on it)
      unrouted   -- qualified but never assigned (our own routing gap)
    """
    now = datetime.now(timezone.utc)

    assignment_hours = getattr(sla, "max_assignment_hours", 2.0) if sla else 2.0
    first_response_minutes = (
        getattr(sla, "max_first_response_minutes", 30) if sla else 30
    )

    latest: dict[str, dict] = {}
    for e in sorted(store.list_events(limit=5000), key=lambda x: x["created_at"]):
        if e["lead_id"]:
            latest[e["lead_id"]] = e

    untouched, stalled, unrouted = [], [], []

    for lead_id, last in latest.items():
        if last["event_type"] in TERMINAL:
            continue

        idle_hours = (now - _parse(last["created_at"])).total_seconds() / 3600
        lead = store.get_lead(lead_id) or {}

        record = {
            "lead_id": lead_id,
            "partner_id": last["partner_id"],
            "current_status": last["event_type"],
            "idle_hours": round(idle_hours, 2),
            "pincode": lead.get("pincode"),
            "propensity_score": lead.get("propensity_score"),
            "financing_score": lead.get("financing_score"),
        }

        if last["event_type"] == "assigned":
            limit = first_response_minutes / 60.0
            if idle_hours > limit:
                record["sla_limit_hours"] = round(limit, 2)
                record["severity"] = (
                    "critical" if idle_hours > limit * 4 else "warning"
                )
                untouched.append(record)

        elif last["event_type"] == "new":
            if idle_hours > assignment_hours:
                record["sla_limit_hours"] = assignment_hours
                unrouted.append(record)

        elif idle_hours > stale_hours:
            record["sla_limit_hours"] = stale_hours
            stalled.append(record)

    for bucket in (untouched, stalled, unrouted):
        bucket.sort(key=lambda r: r["idle_hours"], reverse=True)

    return {
        "generated_at": now.isoformat(),
        "untouched_count": len(untouched),
        "stalled_count": len(stalled),
        "unrouted_count": len(unrouted),
        "untouched": untouched,
        "stalled": stalled,
        "unrouted": unrouted,
    }


def partner_scorecard(window_days: int = 30) -> list[dict]:
    """Per-partner conversion and responsiveness. Feeds routing weights."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    events = [
        e for e in store.list_events(limit=10000)
        if e["created_at"] >= cutoff and e["partner_id"]
    ]

    by_partner: dict[str, dict] = {}
    for e in events:
        p = by_partner.setdefault(e["partner_id"], {
            "partner_id": e["partner_id"], "assigned": 0, "contacted": 0,
            "funded": 0, "dropped": 0, "rejected": 0,
            "response_hours": [], "sla_breaches": 0,
        })
        kind = e["event_type"]
        if kind in p:
            p[kind] += 1
        if kind == "contacted":
            elapsed = (e["payload"] or {}).get("elapsed_hours")
            if elapsed is not None:
                p["response_hours"].append(elapsed)
        if (e["payload"] or {}).get("sla_breached"):
            p["sla_breaches"] += 1

    scorecards = []
    for p in by_partner.values():
        assigned = max(p["assigned"], 1)
        responses = p["response_hours"]
        scorecards.append({
            "partner_id": p["partner_id"],
            "assigned": p["assigned"],
            "contacted": p["contacted"],
            "funded": p["funded"],
            "dropped": p["dropped"],
            "rejected": p["rejected"],
            "contact_rate_pct": round(p["contacted"] / assigned * 100, 1),
            "conversion_rate_pct": round(p["funded"] / assigned * 100, 1),
            "median_response_hours": (
                round(sorted(responses)[len(responses) // 2], 2)
                if responses else None
            ),
            "sla_breaches": p["sla_breaches"],
        })

    scorecards.sort(key=lambda s: s["conversion_rate_pct"], reverse=True)
    return scorecards


def funnel_metrics(window_days: int = 90) -> dict:
    """
    Cost per funded customer -- the PS calls this the only metric that
    matters. Everything else here exists to explain its movement.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    events = [e for e in store.list_events(limit=20000) if e["created_at"] >= cutoff]

    counts = {stage: 0 for stage in FUNNEL + ["dropped", "rejected"]}
    seen: dict[str, set] = {}
    total_acquisition_cost = 0.0
    total_funded_amount = 0.0

    for e in events:
        stage = e["event_type"]
        if stage not in counts:
            continue
        bucket = seen.setdefault(stage, set())
        if e["lead_id"] in bucket:
            continue
        bucket.add(e["lead_id"])
        counts[stage] += 1

        payload = e["payload"] or {}
        if payload.get("acquisition_cost_rs"):
            total_acquisition_cost += float(payload["acquisition_cost_rs"])
        if payload.get("funded_amount_rs"):
            total_funded_amount += float(payload["funded_amount_rs"])

    funded = counts.get("funded", 0)
    assigned = counts.get("assigned", 0)

    return {
        "window_days": window_days,
        "funnel": counts,
        "assigned_to_funded_pct": (
            round(funded / assigned * 100, 2) if assigned else 0.0
        ),
        "total_acquisition_cost_rs": round(total_acquisition_cost, 2),
        "total_funded_amount_rs": round(total_funded_amount, 2),
        "cost_per_funded_customer_rs": (
            round(total_acquisition_cost / funded, 2) if funded else None
        ),
        "note": (
            "cost_per_funded_customer_rs is null until at least one lead "
            "reaches funded status."
        ),
    }


def training_rows() -> list[dict]:
    """
    Assemble labelled rows for PolicyLearner: every lead that reached a
    terminal outcome, with its scores at the time of routing.
    """
    outcomes: dict[str, str] = {}
    for e in sorted(store.list_events(limit=20000), key=lambda x: x["created_at"]):
        if e["event_type"] in TERMINAL and e["lead_id"]:
            outcomes[e["lead_id"]] = e["event_type"]

    rows = []
    for lead_id, outcome in outcomes.items():
        lead = store.get_lead(lead_id)
        if not lead:
            continue
        row = {
            k: lead.get(k) for k in (
                "solar_score", "annual_shading_loss_pct",
                "annual_solar_irradiation_kwh_m2", "usable_roof_area_m2",
                "tariff_rs_kwh", "payback_years", "irr_pct", "outage_hours",
                "financing_score", "propensity_score",
            )
        }
        row["funded"] = 1 if outcome == "funded" else 0
        rows.append(row)
    return rows


# ---- merged from backend/app/engines/learning_engine.py ----
"""
Closed-loop learning from scoring mistakes.

The PS is specific: feed disbursed, dropped and rejected outcomes back into
scoring so cost per funded customer falls every cycle. That means the
system has to name its own errors, not just report an accuracy number.

Two error classes, with opposite costs:

  false_positive -- scored above the routing bar, then died. Every one of
                    these burned a field visit. Expensive.
  false_negative -- scored below the bar but funded anyway. Every one of
                    these is revenue the filter would have thrown away.
                    Invisible unless you deliberately look for it, which is
                    why sub-threshold leads must still be tracked.

Output is a calibration adjustment applied on top of the rule-based score,
never a replacement for it. The rules stay explainable; the learned layer
is a bounded correction with a stated reason.
"""










MODEL_NAME = "lead_scoring_policy"

# The learned correction is deliberately capped. An early model trained on
# a few dozen outcomes should nudge the rules, not overrule them.
MAX_ADJUSTMENT = 15.0


@dataclass
class Outcome:
    lead_id: str
    funded: bool
    terminal_status: str
    propensity_score: float | None
    financing_score: float | None
    solar_score: float | None
    routed: bool
    features: dict


def collect_outcomes() -> list[Outcome]:
    """Every lead that reached a terminal state, with its scores at routing."""
    terminal_by_lead: dict[str, str] = {}
    routed_leads: set[str] = set()

    for event in sorted(
        store.list_events(limit=50000), key=lambda e: e["created_at"]
    ):
        if not event["lead_id"]:
            continue
        if event["event_type"] == "assigned":
            routed_leads.add(event["lead_id"])
        if event["event_type"] in TERMINAL:
            terminal_by_lead[event["lead_id"]] = event["event_type"]

    outcomes = []
    for lead_id, status in terminal_by_lead.items():
        lead = store.get_lead(lead_id)
        if not lead:
            continue
        outcomes.append(Outcome(
            lead_id=lead_id,
            funded=(status == "funded"),
            terminal_status=status,
            propensity_score=lead.get("propensity_score"),
            financing_score=lead.get("financing_score"),
            solar_score=lead.get("solar_score"),
            routed=lead_id in routed_leads,
            features={f: lead.get(f) for f in FEATURES},
        ))
    return outcomes


def analyse_mistakes(
    outcomes: list[Outcome],
    propensity_bar: float = 55.0,
    financing_bar: float = 50.0,
) -> dict:
    """
    Split terminal outcomes into correct calls and mistakes, and quantify
    what each mistake class cost.
    """
    false_positives, false_negatives = [], []
    true_positives, true_negatives = [], []

    for outcome in outcomes:
        propensity = outcome.propensity_score or 0
        financing = outcome.financing_score or 0
        predicted_good = (
            propensity >= propensity_bar and financing >= financing_bar
        )

        record = {
            "lead_id": outcome.lead_id,
            "propensity_score": propensity,
            "financing_score": financing,
            "terminal_status": outcome.terminal_status,
            "routed": outcome.routed,
        }

        if predicted_good and not outcome.funded:
            record["cost"] = (
                "field visit spent on a lead that did not fund"
                if outcome.routed else "qualified but never converted"
            )
            false_positives.append(record)
        elif not predicted_good and outcome.funded:
            record["cost"] = "revenue that the current bar would discard"
            false_negatives.append(record)
        elif predicted_good:
            true_positives.append(record)
        else:
            true_negatives.append(record)

    total = len(outcomes)
    flagged = len(true_positives) + len(false_positives)

    # Which failure mode dominates tells you which way to move the bar.
    if len(false_positives) > len(false_negatives) * 1.5:
        bias = "over_optimistic"
        guidance = (
            "The score is routing leads that do not fund. Raise the "
            "financing bar before raising the propensity bar -- most "
            "false positives die at underwriting, not at interest."
        )
    elif len(false_negatives) > len(false_positives) * 1.5:
        bias = "over_conservative"
        guidance = (
            "Leads below the bar are funding. The filter is discarding "
            "revenue; loosen the bar or re-weight the features that the "
            "missed leads share."
        )
    else:
        bias = "balanced"
        guidance = "Error classes are roughly balanced at the current bar."

    return {
        "sample_count": total,
        "funded_count": sum(1 for o in outcomes if o.funded),
        "true_positives": len(true_positives),
        "false_positives": len(false_positives),
        "true_negatives": len(true_negatives),
        "false_negatives": len(false_negatives),
        "precision": round(
            len(true_positives) / flagged, 3
        ) if flagged else None,
        "recall": round(
            len(true_positives)
            / (len(true_positives) + len(false_negatives)), 3
        ) if (len(true_positives) + len(false_negatives)) else None,
        "bias": bias,
        "guidance": guidance,
        "worst_false_positives": sorted(
            false_positives,
            key=lambda r: r["propensity_score"], reverse=True
        )[:10],
        "worst_false_negatives": sorted(
            false_negatives,
            key=lambda r: r["propensity_score"]
        )[:10],
    }


def calibrate(outcomes: list[Outcome], bins: int = 5) -> list[dict]:
    """
    Observed funding rate per propensity band.

    A well-calibrated score funds monotonically more often as it rises. A
    band where the funded rate drops as the score climbs is the clearest
    signal that a feature weight is wrong.
    """
    scored = [o for o in outcomes if o.propensity_score is not None]
    if not scored:
        return []

    width = 100.0 / bins
    table = []

    for index in range(bins):
        low, high = index * width, (index + 1) * width
        bucket = [
            o for o in scored
            if low <= o.propensity_score < high
            or (index == bins - 1 and o.propensity_score == 100)
        ]
        if not bucket:
            table.append({
                "band": f"{int(low)}-{int(high)}", "count": 0,
                "funded_rate": None, "expected_rate": round(
                    (low + high) / 200, 3
                ),
            })
            continue

        funded_rate = sum(1 for o in bucket if o.funded) / len(bucket)
        expected = (low + high) / 200
        table.append({
            "band": f"{int(low)}-{int(high)}",
            "count": len(bucket),
            "funded_rate": round(funded_rate, 3),
            "expected_rate": round(expected, 3),
            "drift": round(funded_rate - expected, 3),
        })

    for previous, current in zip(table, table[1:]):
        if (
            previous["funded_rate"] is not None
            and current["funded_rate"] is not None
            and current["funded_rate"] < previous["funded_rate"]
        ):
            current["warning"] = (
                "funding rate falls as score rises -- feature weights "
                "likely mis-specified in this band"
            )
    return table


def learn(min_samples: int = 30) -> dict:
    """
    Run a full learning cycle and persist the result as a new model
    version. Safe to call with no data: it returns the prior and says so.
    """
    outcomes = collect_outcomes()
    mistakes = analyse_mistakes(outcomes)
    calibration = calibrate(outcomes)

    rows = []
    for outcome in outcomes:
        row = dict(outcome.features)
        row["funded"] = 1 if outcome.funded else 0
        rows.append(row)

    tree = PolicyLearner().learn(
        rows=rows, target="funded", min_samples=min_samples
    )

    adjustments = _derive_adjustments(calibration, mistakes)

    model = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "mode": tree["mode"],
        "sample_count": tree.get("sample_count", len(rows)),
        "feature_importance": tree.get("feature_importance", {}),
        "thresholds": tree.get("thresholds", []),
        "mistakes": mistakes,
        "calibration": calibration,
        "adjustments": adjustments,
        "reason": tree.get("reason"),
    }

    model["version"] = store.save_model(MODEL_NAME, model)
    return model


def _derive_adjustments(calibration: list[dict], mistakes: dict) -> dict:
    """
    Turn observed drift into a bounded per-band score correction.

    Deliberately conservative: a band must have at least five outcomes
    before it earns any correction, and the correction is capped.
    """
    per_band = {}
    for band in calibration:
        if not band.get("count") or band["count"] < 5:
            continue
        drift = band.get("drift")
        if drift is None:
            continue
        delta = max(-MAX_ADJUSTMENT, min(MAX_ADJUSTMENT, drift * 100))
        per_band[band["band"]] = round(delta, 2)

    return {
        "propensity_band_delta": per_band,
        "bias_correction": mistakes["bias"],
        "max_adjustment": MAX_ADJUSTMENT,
        "note": (
            "Applied additively to the rule-based propensity score, then "
            "clamped to 0-100. Bands with fewer than 5 outcomes are left "
            "untouched."
        ),
    }


def apply_learned_adjustment(
    propensity_score: float,
    financing_score: float | None = None,
) -> dict:
    """
    Apply the persisted model to a fresh score.

    Returns the original alongside the adjusted value and a plain-language
    reason, so a caller reading the dashboard can always see why a lead
    moved. Falls through untouched when no model exists.
    """
    model = store.get_model(MODEL_NAME)

    if not model or model.get("mode") != "outcome_trained":
        return {
            "propensity_score": propensity_score,
            "adjusted_propensity_score": propensity_score,
            "adjustment": 0.0,
            "model_version": model.get("version") if model else None,
            "reason": "no outcome-trained model yet; rule-based score used",
        }

    deltas = model["adjustments"]["propensity_band_delta"]
    band_index = min(int(propensity_score // 20), 4)
    band_key = f"{band_index * 20}-{(band_index + 1) * 20}"
    delta = deltas.get(band_key, 0.0)

    adjusted = max(0.0, min(100.0, propensity_score + delta))

    if delta > 0:
        reason = (
            f"leads scoring {band_key} funded more often than the rules "
            f"predicted; score raised by {delta:.1f}"
        )
    elif delta < 0:
        reason = (
            f"leads scoring {band_key} funded less often than the rules "
            f"predicted; score cut by {abs(delta):.1f}"
        )
    else:
        reason = f"band {band_key} has too few outcomes to adjust"

    return {
        "propensity_score": propensity_score,
        "adjusted_propensity_score": round(adjusted, 2),
        "adjustment": delta,
        "band": band_key,
        "model_version": model["version"],
        "trained_at": model["trained_at"],
        "reason": reason,
    }


def current_model() -> dict | None:
    return store.get_model(MODEL_NAME)


# ---- merged from backend/app/engines/policy_learner.py ----
FEATURES = [
    "solar_score",
    "annual_shading_loss_pct",
    "annual_solar_irradiation_kwh_m2",
    "usable_roof_area_m2",
    "tariff_rs_kwh",
    "payback_years",
    "irr_pct",
    "outage_hours",
    "financing_score",
    "propensity_score"
]


class PolicyLearner:

    def learn(
        self,
        rows,
        target="funded",
        min_samples=30
    ):

        if len(rows) < min_samples:

            return {
                "mode":
                    "sla_prior",

                "sample_count":
                    len(rows),

                "feature_importance":
                    {},

                "thresholds":
                    [],

                "reason":
                    "insufficient historical outcomes"
            }

        X = []
        y = []

        for row in rows:

            if target not in row:
                continue

            X.append([
                float(
                    row.get(
                        feature,
                        0
                    ) or 0
                )
                for feature in FEATURES
            ])

            y.append(
                int(
                    bool(
                        row[target]
                    )
                )
            )

        if len(y) < min_samples:

            return {
                "mode":
                    "sla_prior",

                "sample_count":
                    len(y),

                "feature_importance":
                    {},

                "thresholds":
                    [],

                "reason":
                    "insufficient labelled records"
            }

        if len(set(y)) < 2:

            return {
                "mode":
                    "sla_prior",

                "sample_count":
                    len(y),

                "feature_importance":
                    {},

                "thresholds":
                    [],

                "reason":
                    "historical data contains one outcome class"
            }

        model = DecisionTreeClassifier(
            max_depth=3,
            min_samples_leaf=max(
                5,
                len(y) // 20
            ),
            random_state=42
        )

        model.fit(
            X,
            y
        )

        importance = {}

        for feature, value in zip(
            FEATURES,
            model.feature_importances_
        ):

            if value > 0:

                importance[
                    feature
                ] = float(value)

        thresholds = []

        for node in range(
            model.tree_.node_count
        ):

            threshold = (
                model.tree_
                .threshold[node]
            )

            if threshold < 0:
                continue

            feature_index = (
                model.tree_
                .feature[node]
            )

            if feature_index < 0:
                continue

            feature = FEATURES[
                feature_index
            ]

            thresholds.append({
                "feature":
                    feature,

                "threshold":
                    float(threshold)
            })

        return {
            "mode":
                "outcome_trained",

            "sample_count":
                len(y),

            "feature_importance":
                importance,

            "thresholds":
                thresholds
        }

    def calibrate_sla(
        self,
        sla
    ):

        return {
            "minimum_solar_score":
                sla.minimum_solar_score,

            "minimum_propensity_score":
                sla.minimum_propensity_score,

            "minimum_financing_score":
                sla.minimum_financing_score,

            "max_payback_years":
                sla.max_payback_years,

            "minimum_irr_pct":
                sla.minimum_irr_pct,

            "max_stale_hours":
                sla.max_stale_hours,

            "max_assignment_hours":
                sla.max_assignment_hours,

            "max_qualification_hours":
                sla.max_qualification_hours,

            "max_submission_hours":
                sla.max_submission_hours,

            "outage_hours_opportunity":
                sla.outage_hours_opportunity
        }
