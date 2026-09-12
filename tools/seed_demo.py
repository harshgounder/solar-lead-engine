#!/usr/bin/env python3
"""Seed the demo database through the live API.

BRIEF 0009 W0. The map drew nothing because raah.db held zero rows in every
table. This script puts real leads in through the public HTTP surface, not by
writing SQL behind the API's back, so what a viewer sees is what the engine
actually produced.

Flow:
  1. refuse to run when the API does not answer, with a named error and a
     non-zero exit (a silent no-op seed is the defect this replaces)
  2. POST the demo candidates to /api/v1/ingest/candidates, offline mode, so
     no key and no network are needed
  3. drive the real qualification funnel through /api/v1/whatsapp/simulate
  4. POST one webhook so the processed_messages table is exercised too
  5. run the closed loop once so a model version row exists
  6. print every count the API returns, plus a per-table row count read from
     the same SQLite file the API is using

Re-runnable: candidate ids are stable, so a second run upserts the same leads
instead of doubling the population.

    RAAH_API=http://localhost:8000 /tmp/rival-venv/bin/python tools/seed_demo.py
"""

from __future__ import annotations

import json
import os
import random
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("RAAH_API", "http://localhost:8000").rstrip("/")
DB_PATH = Path(os.getenv("RAAH_DB_PATH", str(ROOT / "raah.db")))
TIMEOUT = float(os.getenv("RAAH_SEED_TIMEOUT", "60"))

# EPIP-Sitapura, the one named target cluster, from core/sizing.TARGET_AREA.
SITAPURA = (26.7833, 75.8667)


def _request(method: str, path: str, body: dict | None = None) -> dict:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        BASE + path,
        data=payload,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError("HTTP %s on %s: %s" % (error.code, path, detail))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(
            "API unreachable at %s (%s). Start it with "
            "'/tmp/rival-venv/bin/uvicorn api.app:app --port 8000' from the "
            "repository root, then run this seed again." % (BASE, error)
        )
    return json.loads(raw) if raw else {}


def _require_api() -> dict:
    try:
        return _request("GET", "/api/v1/system/status")
    except RuntimeError as error:
        print("SEED FAILED: %s" % error, file=sys.stderr)
        raise SystemExit(2)


def _candidates() -> list[dict]:
    """Deterministic demo candidates across the Sitapura belt and Jaipur."""
    rng = random.Random(42)
    records: list[dict] = []

    industrial = [
        ("Sitapura Auto Components", "factory", 1400, 260, 26000, True, 9),
        ("Sitapura Packaging Works", "warehouse", 950, 160, 15000, True, 6),
        ("Vishwakarma Fabrication", "manufacturing", 620, 110, 9800, True, 4),
        ("Sitapura Textile Processing", "factory", 1750, 320, 31000, True, 12),
        ("EPIP Tooling Unit", "factory", 480, 80, 7200, True, 3),
        ("Shree Balaji Plastics", "warehouse", 780, 130, 11000, True, 7),
        ("Sitapura Ceramic Traders", "commercial", 540, 90, 8800, True, 5),
        ("Jaipur Precision Castings", "factory", 1220, 240, 22000, True, 10),
        ("Rajasthan Cold Storage", "warehouse", 1600, 300, 19000, True, 8),
        ("EPIP Pharma Pack", "factory", 860, 150, 13500, True, 6),
    ]
    for index, (name, category, area, load, kwh, gst, vintage) in enumerate(
        industrial, start=1
    ):
        lat = SITAPURA[0] + rng.uniform(-0.02, 0.02)
        lon = SITAPURA[1] + rng.uniform(-0.02, 0.02)
        record = {
            "building_id": "DEMO-IND-%03d" % index,
            "entity_name": name,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "roof_area_m2": area,
            "segment": "C&I",
            "place_category": category,
            "pincode": "302022",
            "sanctioned_load_kw": load,
            "monthly_consumption_kwh": kwh,
            "gst_registered": gst,
            "business_vintage_years": vintage,
            "udyam_available": True,
            "industrial_cluster": "EPIP Sitapura",
            "industrial_cluster_match": True,
            "address": "EPIP Sitapura Industrial Area, Jaipur",
        }
        # Two sheds carry obstacle geometry so the record shows the
        # worst-of-days shading basis rather than the single-day default.
        if index in (1, 8):
            record["roof_width_m"] = 40.0
            record["roof_depth_m"] = 30.0
            record["obstacles"] = [
                {"x": 8.0, "y": 6.0, "w": 4.0, "d": 4.0, "height": 6.0},
                {"x": 26.0, "y": 18.0, "w": 6.0, "d": 3.0, "height": 4.5},
            ]
        records.append(record)

    commercial = [
        ("Sitapura Retail Plaza", "commercial", 320, 45, 4200),
        ("Sitapura Hotel Grand", "commercial", 520, 70, 7800),
        ("Jaipur Diagnostic Centre", "commercial", 240, 30, 3100),
        ("Sitapura Banquet Hall", "commercial", 410, 55, 5200),
        ("Malviya Nagar Showroom", "commercial", 280, 40, 3800),
    ]
    for index, (name, category, area, load, kwh) in enumerate(
        commercial, start=1
    ):
        lat = SITAPURA[0] + rng.uniform(-0.03, 0.03)
        lon = SITAPURA[1] + rng.uniform(-0.03, 0.03)
        records.append({
            "building_id": "DEMO-COM-%03d" % index,
            "entity_name": name,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "roof_area_m2": area,
            "segment": "C&I",
            "place_category": category,
            "pincode": "302022" if index <= 4 else "302015",
            "sanctioned_load_kw": load,
            "monthly_consumption_kwh": kwh,
            "gst_registered": True,
            "business_vintage_years": rng.randint(2, 12),
        })

    residential = [
        ("302022", 110, 4, 520),
        ("302022", 150, 5, 700),
        ("302022", 90, 3, 420),
        ("302015", 130, 4, 600),
        ("302015", 170, 6, 820),
        ("302001", 200, 7, 950),
    ]
    for index, (pincode, area, load, kwh) in enumerate(residential, start=1):
        lat = SITAPURA[0] + rng.uniform(-0.04, 0.04)
        lon = SITAPURA[1] + rng.uniform(-0.04, 0.04)
        records.append({
            "building_id": "DEMO-RES-%03d" % index,
            "entity_name": "Household %d" % index,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "roof_area_m2": area,
            "segment": "residential",
            "place_category": "house",
            "pincode": pincode,
            "sanctioned_load_kw": load,
            "monthly_consumption_kwh": kwh,
            "gst_registered": False,
        })

    institutional = [
        ("Sitapura Public School", 600, 90, 9000, "school"),
        ("Sitapura Community Health Centre", 380, 60, 6200, "hospital"),
        ("EPIP Training Institute", 450, 70, 7100, "college"),
    ]
    for index, (name, area, load, kwh, category) in enumerate(
        institutional, start=1
    ):
        records.append({
            "building_id": "DEMO-INS-%03d" % index,
            "entity_name": name,
            "latitude": round(SITAPURA[0] + rng.uniform(-0.02, 0.02), 6),
            "longitude": round(SITAPURA[1] + rng.uniform(-0.02, 0.02), 6),
            "roof_area_m2": area,
            "segment": "institutional",
            "place_category": category,
            "pincode": "302022",
            "sanctioned_load_kw": load,
            "monthly_consumption_kwh": kwh,
            "gst_registered": True,
            "business_vintage_years": rng.randint(3, 15),
        })

    return records


def _drive_funnel() -> list[dict]:
    """Run the real state machine for two conversational leads."""
    scripts = {
        "919000000101": [
            "1", "1", "1", "1", "302022", "700", "5", "2400 2250 2500", "skip",
        ],
        "919000000102": [
            "1", "1", "2", "1", "302022", "9000", "150",
            "180000 175000 190000", "1", "8",
        ],
    }
    results = []
    for phone, turns in scripts.items():
        _request("POST", "/api/v1/whatsapp/simulate", {"phone": phone})
        reply = {}
        for text in turns:
            reply = _request(
                "POST",
                "/api/v1/whatsapp/simulate",
                {"phone": phone, "text": text},
            )
            if reply.get("terminal"):
                break
        transcript = _request(
            "GET", "/api/v1/whatsapp/transcript/%s" % phone
        )
        results.append({
            "phone": phone,
            "state": reply.get("state"),
            "lead_id": reply.get("lead_id"),
            "turns": len(transcript.get("messages", [])),
        })
    return results


def _post_webhook() -> dict:
    payload = {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "id": "wamid.seed.0001",
                        "from": "919000000103",
                        "type": "text",
                        "text": {"body": "1"},
                    }]
                }
            }]
        }]
    }
    return _request("POST", "/api/v1/webhooks/whatsapp", payload)


def _table_counts() -> dict[str, int]:
    if not DB_PATH.exists():
        return {}
    conn = sqlite3.connect(DB_PATH)
    try:
        names = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
                " AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        return {
            name: int(conn.execute("SELECT COUNT(*) FROM %s" % name).fetchone()[0])
            for name in names
        }
    finally:
        conn.close()


def main() -> int:
    status = _require_api()
    print("API        : %s" % BASE)
    print("engine     : %s" % status.get("status"))
    print("db file    : %s" % DB_PATH)

    candidates = _candidates()
    print("candidates : %d" % len(candidates))

    ingest = _request(
        "POST",
        "/api/v1/ingest/candidates",
        {
            "records": candidates,
            "data_mode": "offline",
            "auto_route": True,
            "include_leads": False,
            "sla": {"minimum_propensity_score": 0},
        },
    )
    print("\ningest response counts:")
    for key in sorted(ingest):
        if isinstance(ingest[key], (int, float)):
            print("  %-22s %s" % (key, ingest[key]))
    if ingest.get("skipped_detail"):
        print("  skipped_detail               %s" % ingest["skipped_detail"])

    leads = _request("GET", "/api/v1/leads?limit=5")
    print("  /leads total           %s" % leads.get("total"))
    print("  /leads returned        %s" % leads.get("count"))

    heat = _request(
        "GET",
        "/api/v1/heatmap/leads?min_lon=75.7&min_lat=26.6"
        "&max_lon=76.1&max_lat=27.0&min_propensity=0&limit=2000",
    )
    print("  heatmap type           %s" % heat.get("type"))
    print("  heatmap features       %s" % len(heat.get("features", [])))

    funnels = _drive_funnel()
    print("\nfunnel leads:")
    for item in funnels:
        print("  %-14s state=%-6s lead=%-16s messages=%s"
              % (item["phone"], item["state"], item["lead_id"], item["turns"]))

    webhook = _post_webhook()
    print("webhook    : %s" % webhook)

    model = _request("POST", "/api/v1/learning/run?min_samples=1")
    print("model run  : mode=%s version=%s samples=%s"
          % (model.get("mode"), model.get("version"),
             model.get("sample_count")))

    counts = _table_counts()
    print("\nper-table row counts (%s):" % DB_PATH.name)
    for name in sorted(counts):
        print("  %-20s %d" % (name, counts[name]))

    expected = ["leads", "models", "sessions", "events", "messages",
                "processed_messages"]
    empty = [name for name in expected if not counts.get(name)]
    if empty:
        print("\nSEED INCOMPLETE: empty tables: %s" % ", ".join(empty))
        return 1

    print("\nSEED OK: every table is non-empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
