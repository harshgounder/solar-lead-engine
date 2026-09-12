#!/usr/bin/env python3
"""Boot the app in process and snapshot every route it answers.

W0 of BRIEF 0003. This is the proof that the spine refactor changes no
behaviour: run it before the move into snapshots/before.json, run it after
into snapshots/after.json, and diff. The only lines allowed to differ are the
ones the seven decisions change.

Design rules, so two runs on the same code produce identical bytes:

  - fastapi TestClient only. No network, no live server.
  - a fixed SQLite path, wiped before every run.
  - a fixed demo GeoJSON, generated from the same seed every run.
  - fixed inputs for every route.
  - timestamps and random WhatsApp lead ids are replaced with placeholders,
    because wall-clock time and uuid4 differ between runs by construction.
  - JSON is canonical: keys sorted, floats rounded to six places.

Usage:
    /tmp/rival-venv/bin/python tools/snapshot_api.py --out snapshots/before.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------- paths
# This file lives in tools/. The repository root is one level up.
ROOT = Path(__file__).resolve().parents[1]

# Put the repository root and the pre-refactor backend/ on the path so both
# the old tree (app.main) and the new tree (api.app) can be imported by the
# same script. The old path is tried first only because it exists first.
for _candidate in (ROOT / "backend", ROOT):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

# A fixed working directory keeps the generated file paths and the SQLite
# path stable, so nothing they touch leaks into the snapshot as a diff.
WORK = Path(tempfile.gettempdir()) / "solar_snapshot_w0"
BUILDINGS_PATH = WORK / "buildings.geojson"
PARCELS_PATH = WORK / "parcels.geojson"
DB_PATH = WORK / "snapshot.db"

LAT = 26.9124
LON = 75.7873


# ------------------------------------------------------- app import
def _load_app():
    try:
        from app.main import app as fastapi_app  # pre-refactor layout
        return fastapi_app
    except ModuleNotFoundError:
        from api.app import app as fastapi_app  # post-refactor layout
        return fastapi_app


# ------------------------------------------------------- fixtures
def _rect(lon: float, lat: float, w: float, h: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[
            [lon, lat], [lon + w, lat], [lon + w, lat + h],
            [lon, lat + h], [lon, lat],
        ]],
    }


def _demo_buildings() -> dict:
    """Twelve fixed footprints: six industrial sheds, six homes.

    Industrial roofs are large (about 2500 square metres), residential roofs
    are small (about 1000 square metres), so the usable-fraction decision and
    the sizing rule are both exercised on the same run.
    """
    features = []
    for i in range(6):
        lon = LON + (i - 2) * 0.0020
        lat = LAT + 0.0060
        w, h = 0.0018, 0.0014
        features.append({
            "type": "Feature",
            "properties": {
                "id": f"IND-{i:02d}",
                "building": "industrial",
                "building:levels": 1,
            },
            "geometry": _rect(lon, lat, w, h),
        })
    for i in range(6):
        lon = LON + (i - 2) * 0.0012
        lat = LAT - 0.0060
        w, h = 0.00035, 0.00035
        features.append({
            "type": "Feature",
            "properties": {
                "id": f"RES-{i:02d}",
                "building": "residential",
                "building:levels": 2,
            },
            "geometry": _rect(lon, lat, w, h),
        })
    return {"type": "FeatureCollection", "features": features}


def _demo_parcels() -> dict:
    features = []
    size = 0.0040
    for row in range(-2, 3):
        for col in range(-2, 3):
            lat = LAT + row * size
            lon = LON + col * size
            features.append({
                "type": "Feature",
                "properties": {
                    "khasra_no": f"KH-{1000 + len(features)}",
                    "land_use": "industrial",
                    "zone": "Ward-1",
                    "ownership": "private",
                },
                "geometry": _rect(lon, lat, size, size),
            })
    return {"type": "FeatureCollection", "features": features}


def _write_fixtures() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    BUILDINGS_PATH.write_text(json.dumps(_demo_buildings()), encoding="utf-8")
    PARCELS_PATH.write_text(json.dumps(_demo_parcels()), encoding="utf-8")
    for suffix in ("", "-wal", "-shm"):
        stale = Path(str(DB_PATH) + suffix)
        if stale.exists():
            stale.unlink()


# ------------------------------------------------------- canonical json
_ISO_TS = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
)
_WA_ID = re.compile(r"WA-[0-9A-F]{10}")


def _normalise_string(value: str) -> str:
    value = _ISO_TS.sub("<TS>", value)
    value = _WA_ID.sub("<WA-LEAD>", value)
    return value


def _canonical(obj):
    if isinstance(obj, dict):
        return {str(k): _canonical(v) for k, v in sorted(obj.items())}
    if isinstance(obj, (list, tuple)):
        return [_canonical(v) for v in obj]
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):
            return None
        return round(obj, 6)
    if isinstance(obj, int):
        return obj
    if isinstance(obj, str):
        return _normalise_string(obj)
    return _normalise_string(str(obj))


# ------------------------------------------------------- the run
def _run() -> dict:
    _write_fixtures()
    os.environ["RAAH_DB_PATH"] = str(DB_PATH)
    app = _load_app()

    from fastapi.testclient import TestClient

    snapshot: dict = {}
    covered: set[str] = set()

    def call(key: str, method: str, path: str, **kwargs):
        with TestClient(app) as client:
            response = client.request(method, path, **kwargs)
        covered.add(f"{method} {path}")
        try:
            body = response.json()
        except Exception:
            body = {"_text": response.text}
        snapshot[key] = {
            "method": method,
            "path": path,
            "status_code": response.status_code,
            "body": body,
        }
        return body

    # ---- fixed inputs ----
    analysis_request = {
        "latitude": LAT,
        "longitude": LON,
        "radius_m": 1500,
        "building_source": str(BUILDINGS_PATH),
        "customer": {"segment": "residential"},
        "data_mode": "offline",
        "max_buildings": 50,
        "detail_top_n": 10,
    }
    industrial_request = dict(analysis_request)
    industrial_request["customer"] = {"segment": "industrial"}

    # 1. system
    call("health", "GET", "/health")
    call("system_status", "GET", "/api/v1/system/status")

    # 2. discovery and analysis
    call("solar_analyze", "POST", "/api/v1/solar/analyze", json={
        "latitude": LAT, "longitude": LON, "radius_m": 1500,
        "building_source": str(BUILDINGS_PATH), "data_mode": "offline",
        "max_buildings": 50, "detail_top_n": 5,
    })
    analyze_body = call("analyze", "POST", "/api/v1/analyze",
                        json=analysis_request)
    industrial_body = call("analyze_industrial", "POST", "/api/v1/analyze",
                           json=industrial_request)
    call("frontend_analyze", "POST", "/api/v1/frontend/analyze",
         json=analysis_request)

    leads = analyze_body.get("leads") or []
    lead_id = leads[0]["building_uid"] if leads else "MISSING"

    # 3. lead reads
    call("leads_list", "GET", "/api/v1/leads",
         params={"limit": 10})
    call("lead_get", "GET", f"/api/v1/leads/{lead_id}")
    call("lead_patch_qualification", "PATCH",
         f"/api/v1/leads/{lead_id}/qualification",
         json={"lead_id": lead_id, "sanctioned_load_kw": 7.5,
               "monthly_consumption_kwh": 900, "owned_roof": True})
    call("frontend_leads", "GET", "/api/v1/frontend/leads",
         params={"limit": 10})
    call("frontend_lead", "GET", f"/api/v1/frontend/leads/{lead_id}")

    # 4. the score endpoints
    call("financing_evaluate", "POST", "/api/v1/financing/evaluate", json={
        "solar_score": 72.0, "payback_years": 5.5, "irr_pct": 15.0,
        "annual_solar_savings_rs": 120000.0, "annual_emi_rs": 90000.0,
        "gst_registered": True, "business_vintage_years": 6.0,
        "credit_score": 74.0,
    })
    call("scoring_evaluate", "POST", "/api/v1/scoring/evaluate", json={
        "solar_score": 72.0, "payback_years": 5.5, "irr_pct": 15.0,
        "tariff_rs_kwh": 8.0, "outage_hours": 10.0,
        "financing_score": 66.0, "owned_roof": True,
        "bill_count": 3, "roof_photo_uploaded": True,
    })
    call("policy_learn", "POST", "/api/v1/policy/learn", json={
        "rows": [
            {"solar_score": 70, "financing_score": 60, "funded": 1},
            {"solar_score": 40, "financing_score": 30, "funded": 0},
            {"solar_score": 65, "financing_score": 55, "funded": 1},
            {"solar_score": 35, "financing_score": 45, "funded": 0},
            {"solar_score": 80, "financing_score": 70, "funded": 1},
            {"solar_score": 50, "financing_score": 35, "funded": 0},
            {"solar_score": 60, "financing_score": 65, "funded": 1},
            {"solar_score": 30, "financing_score": 25, "funded": 0},
            {"solar_score": 75, "financing_score": 50, "funded": 1},
            {"solar_score": 45, "financing_score": 40, "funded": 0},
            {"solar_score": 85, "financing_score": 75, "funded": 1},
            {"solar_score": 55, "financing_score": 20, "funded": 0},
        ],
        "target": "funded",
        "min_samples": 10,
    })
    call("tracking_evaluate", "POST", "/api/v1/tracking/evaluate", json={
        "lead_id": lead_id, "status": "contacted",
        "timestamp": "2026-01-01T10:00:00+00:00",
        "contract_sla_hours": 24.0,
    })

    # 5. partners and analytics
    call("partners", "GET", "/api/v1/partners")
    call("partners_reload", "POST", "/api/v1/partners/reload")
    call("partners_route", "POST", "/api/v1/partners/route", json={
        "lead_id": lead_id, "segment": "industrial",
        "capacity_kw": 100.0, "pincode": "302015",
    })
    call("partners_scorecard", "GET", "/api/v1/partners/scorecard",
         params={"window_days": 30})
    call("analytics_leakage", "GET", "/api/v1/analytics/leakage",
         params={"stale_hours": 48.0})
    call("analytics_funnel", "GET", "/api/v1/analytics/funnel",
         params={"window_days": 90})
    call("analytics_retrain", "POST", "/api/v1/analytics/retrain",
         params={"min_samples": 30})
    call("analytics_events", "GET", "/api/v1/analytics/events",
         params={"limit": 50})

    # 6. heatmap and learning
    call("heatmap_cluster", "POST", "/api/v1/heatmap/cluster", json={
        "latitude": LAT, "longitude": LON, "radius_m": 1500,
        "building_source": str(BUILDINGS_PATH),
        "cadastral_source": str(PARCELS_PATH),
        "mode": "both", "cell_size_m": 200, "run_solar": False,
    })
    call("heatmap_leads", "GET", "/api/v1/heatmap/leads", params={
        "min_lon": 75.0, "min_lat": 26.0, "max_lon": 76.5,
        "max_lat": 27.5, "min_propensity": 0, "limit": 100,
    })
    call("learning_mistakes", "GET", "/api/v1/learning/mistakes")
    call("learning_calibration", "GET", "/api/v1/learning/calibration",
         params={"bins": 5})
    call("learning_model_before", "GET", "/api/v1/learning/model")
    call("learning_run", "POST", "/api/v1/learning/run",
         params={"min_samples": 30})
    call("learning_model_after", "GET", "/api/v1/learning/model")
    call("learning_apply", "POST", "/api/v1/learning/apply",
         json={"propensity_score": 72.0, "financing_score": 66.0})

    # 7. partner portal
    call("partner_portal_leads", "GET",
         "/api/v1/partner-portal/EPC-JAI-001/leads",
         params={"limit": 50})
    call("partner_portal_summary", "GET",
         "/api/v1/partner-portal/EPC-JAI-001/summary",
         params={"window_days": 30})
    call("partner_portal_status", "POST",
         f"/api/v1/partner-portal/EPC-JAI-002/leads/{lead_id}/status",
         params={"status": "contacted"})
    call("partner_portal_reject", "POST",
         f"/api/v1/partner-portal/EPC-JAI-002/leads/{lead_id}/reject",
         params={"reason": "capacity mismatch"})

    # 8. ingestion
    call("ingest_candidates", "POST", "/api/v1/ingest/candidates", json={
        "records": [{
            "building_id": "08b2f4a10001fff",
            "place_name": "Sitapura Textiles",
            "place_category": "manufacturer",
            "place_address": "Plot 14, Sitapura, Jaipur, 302022",
            "segment": "C&I",
            "building_area_m2": 3548.62,
            "latitude": 26.8498, "longitude": 75.8221,
            "industrial_cluster": "RIICO Sitapura",
            "industrial_cluster_match": True,
            "candidate_pincode": 302022,
            "udyam_available": True, "mca_available": True,
            "gst_available": True,
            "candidate_rank": 1, "candidate_priority": 7,
        }],
        "data_mode": "offline",
        "include_leads": True,
    })
    call("ingest_schema", "GET", "/api/v1/ingest/schema")

    # 9. WhatsApp: webhook handshake, then a full eleven-question funnel in
    # English and again in Hindi, capturing every reply string.
    call("whatsapp_verify", "GET", "/api/v1/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.challenge": "12345",
        "hub.verify_token": "raah-verify",
    })
    call("whatsapp_webhook_receive", "POST", "/api/v1/webhooks/whatsapp", json={
        "entry": [{"changes": [{"value": {"messages": [{
            "id": "wamid.SNAP", "from": "919000000099",
            "type": "text", "text": {"body": "1"},
        }]}}]}],
    })

    en_phone = "919000000001"
    en_turns = [
        "", "1", "2", "1", "302015", "9000", "150",
        "180000 175000 190000", "1", "8", "skip", "1",
    ]
    _simulate(snapshot, covered, "whatsapp_en", en_phone, en_turns)

    hi_phone = "919000000002"
    hi_turns = [
        "", "2", "2", "1", "302015", "9000", "150",
        "180000 175000 190000", "1", "8", "skip", "1",
    ]
    _simulate(snapshot, covered, "whatsapp_hi", hi_phone, hi_turns)

    call("whatsapp_session", "GET", f"/api/v1/whatsapp/session/{en_phone}")
    call("whatsapp_transcript", "GET",
         f"/api/v1/whatsapp/transcript/{en_phone}", params={"limit": 50})
    call("whatsapp_reset", "DELETE", f"/api/v1/whatsapp/session/{en_phone}")

    # /api/v1/ingest/file is deliberately not called: it needs a readable
    # path and the brief marks it skipped.
    skipped = ["POST /api/v1/ingest/file"]

    return {
        "route_count": len(covered),
        "routes_covered": sorted(covered),
        "routes_skipped": skipped,
        "snapshot": snapshot,
    }


def _simulate(snapshot, covered, key, phone, turns):
    from fastapi.testclient import TestClient

    app = _load_app()
    transcript = []
    with TestClient(app) as client:
        for turn in turns:
            response = client.post("/api/v1/whatsapp/simulate", json={
                "phone": phone, "text": turn or None,
            })
            covered.add("POST /api/v1/whatsapp/simulate")
            try:
                body = response.json()
            except Exception:
                body = {"_text": response.text}
            transcript.append({
                "input": turn,
                "status_code": response.status_code,
                "body": body,
            })
    snapshot[key] = transcript


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path,
                        default=ROOT / "snapshots" / "before.json")
    args = parser.parse_args()

    result = _run()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_canonical(result), indent=2, sort_keys=True)
    args.out.write_text(payload + "\n", encoding="utf-8")

    size = args.out.stat().st_size
    print(f"routes covered : {result['route_count']}")
    print(f"routes skipped : {len(result['routes_skipped'])} "
          f"({', '.join(result['routes_skipped'])})")
    print(f"wrote          : {args.out}  ({size} bytes)")


if __name__ == "__main__":
    main()
