"""BRIEF 0010. The two site API defects.

D3: /api/v1/frontend/leads called get_leads with four positional arguments,
so limit=100 landed in the status parameter and the query filtered
status == "100". The endpoint was permanently empty. This test pins the
count against /api/v1/leads and fails if the call goes positional again.

D4: /api/v1/heatmap/leads required all four bbox parameters and 422ed
without them. They are now optional and fall back to the target-area box
around EPIP-Sitapura, so "give me everything" is expressible.
"""

import os
import tempfile

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "site.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.app import app  # noqa: E402
from flow import store  # noqa: E402

RECORDS = [
    {
        "building_id": "SITE-001",
        "latitude": 26.7833,
        "longitude": 75.8667,
        "roof_area_m2": 900,
        "segment": "factory",
        "pincode": "302022",
        "sanctioned_load_kw": 150,
        "monthly_consumption_kwh": 16000,
        "gst_registered": True,
        "business_vintage_years": 6,
    },
    {
        "building_id": "SITE-002",
        "latitude": 26.79,
        "longitude": 75.85,
        "roof_area_m2": 1200,
        "segment": "warehouse",
        "pincode": "302022",
        "sanctioned_load_kw": 200,
        "monthly_consumption_kwh": 24000,
        "gst_registered": True,
        "business_vintage_years": 8,
    },
]


@pytest.fixture(autouse=True)
def _clean():
    store.reset_db()
    yield


def _seed() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/ingest/candidates",
            json={
                "records": RECORDS,
                "data_mode": "offline",
                "auto_route": False,
                "include_leads": False,
            },
        )
        assert response.status_code == 200, response.text


def test_frontend_leads_returns_the_same_set_as_leads():
    _seed()
    with TestClient(app) as client:
        direct = client.get("/api/v1/leads")
        frontend = client.get("/api/v1/frontend/leads")

    assert direct.status_code == 200, direct.text
    assert frontend.status_code == 200, frontend.text

    direct_body = direct.json()
    frontend_body = frontend.json()
    assert direct_body["total"] > 0
    assert frontend_body["total"] == direct_body["total"]
    assert frontend_body["count"] == direct_body["count"]
    assert frontend_body["count"] > 0


def test_frontend_leads_honours_the_limit_keyword():
    _seed()
    with TestClient(app) as client:
        response = client.get("/api/v1/frontend/leads?limit=1")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    assert body["limit"] == 1


def test_heatmap_bbox_defaults_to_the_target_area():
    _seed()
    with TestClient(app) as client:
        response = client.get("/api/v1/heatmap/leads")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert body["features"], "the target-area default returned no leads"

    lng, lat = body["features"][0]["geometry"]["coordinates"]
    assert 75.0 < lng < 76.5, lng
    assert 26.3 < lat < 27.3, lat


def test_heatmap_accepts_a_partial_bbox():
    _seed()
    with TestClient(app) as client:
        response = client.get("/api/v1/heatmap/leads?min_lat=26.7")

    assert response.status_code == 200, response.text
    assert response.json()["features"]
