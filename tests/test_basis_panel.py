"""BRIEF 0009. The basis panel must stay on the lead detail screen.

The reference shows confident numbers with no basis. Our one honest advantage
is that every number carries the derate terms that were applied and the
hazards that were NOT modelled. This test fails the build if either list is
removed from the API payload or from the component that renders it, so a
silent removal cannot pass.
"""

import glob
import os
import tempfile
from pathlib import Path

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "basis.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.app import app  # noqa: E402
from flow import store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASIS_COMPONENT = ROOT / "frontend" / "src" / "components" / "BasisPanel.tsx"

RECORD = {
    "building_id": "BASIS-001",
    "latitude": 26.7833,
    "longitude": 75.8667,
    "roof_area_m2": 900,
    "segment": "factory",
    "pincode": "302022",
    "sanctioned_load_kw": 150,
    "monthly_consumption_kwh": 16000,
    "gst_registered": True,
    "business_vintage_years": 6,
}


@pytest.fixture(autouse=True)
def _clean():
    store.reset_db()
    yield


def _ingest_one() -> dict:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/ingest/candidates",
            json={
                "records": [RECORD],
                "data_mode": "offline",
                "auto_route": False,
                "include_leads": False,
            },
        )
        assert response.status_code == 200, response.text
        lead = client.get("/api/v1/leads/DSC-BASIS-001")
        assert lead.status_code == 200, lead.text
        return lead.json()


def test_api_carries_the_applied_and_not_modelled_lists():
    lead = _ingest_one()
    derate = lead.get("derate")
    assert derate, "the lead response carries no derate stack"

    applied = derate.get("applied") or []
    not_modelled = derate.get("not_modelled") or []
    assert applied, "the applied derate list is empty"
    assert not_modelled, "the not-modelled derate list is empty"
    assert set(not_modelled) >= {"soiling", "hail", "canopy"}

    # Every applied term must resolve to evidence with a value and a source.
    for name in applied:
        term = derate["evidence"][name]
        assert term["value"] is not None, f"{name} has no value"
        assert term["unit"], f"{name} has no unit"
        assert term["source"], f"{name} has no source"

    # The shading basis must be present and non-empty, including the honest
    # default when no obstacles were supplied.
    basis = lead.get("shading_basis")
    assert basis, "the lead response carries no shading basis"


def test_component_renders_both_lists_and_the_shading_basis():
    source = BASIS_COMPONENT.read_text(encoding="utf-8")
    assert "derate?.applied" in source, "the applied list left the component"
    assert "derate?.not_modelled" in source, "the not-modelled list left the component"
    assert "lead.shading_basis" in source, "the shading basis left the component"
    assert "data-testid={testId}" in source
    assert 'testId="applied-terms"' in source
    assert 'testId="not-modelled-terms"' in source
    assert "ASSUMPTION" in source


def test_built_bundle_still_carries_the_basis_panel():
    bundles = glob.glob(str(ROOT / "frontend" / "dist" / "assets" / "*.js"))
    if not bundles:
        pytest.skip("frontend/dist is not built; run npm run build first")
    text = "".join(Path(bundle).read_text(encoding="utf-8") for bundle in bundles)
    for marker in (
        "Derate terms applied",
        "Derate terms not modelled",
        "shading_basis",
        "not_modelled",
    ):
        assert marker in text, f"the built bundle lost {marker!r}"
