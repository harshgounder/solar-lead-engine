"""W3 of BRIEF-0007: the product path uses the worst shading day, and says so.

`worst_case_shading` existed but had no caller outside its test, so ingest
still defaulted to day 172, the most optimistic day. These tests pin the two
outcomes the record must now distinguish:

  - obstacle geometry supplied: the worst of the three days is used and the
    day is stamped on the record
  - no obstacle geometry: the optimistic single-day default is used and the
    basis field states that plainly, instead of leaving the number silent
"""

import os
import tempfile

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "s.db"))

import pytest

from api.schemas import SLAProfile
from core.geometry import worst_case_shading
from flow import store
from flow.ingest import get_ingestor

OBSTACLES = [{"x": 10.0, "y": 1.0, "w": 6.0, "d": 1.0, "height": 3.0}]

DEFAULT_BASIS = (
    "optimistic_single_day_default_172_summer_solstice_no_obstacles_supplied"
)


@pytest.fixture(autouse=True)
def _clean():
    store.reset_db()
    yield


def _base_record(candidate_id: str) -> dict:
    return {
        "candidate_id": candidate_id,
        "segment": "industrial",
        "roof_area_m2": 300.0,
        "monthly_consumption_kwh": 5000,
        "sanctioned_load_kw": 40,
        "gst_registered": True,
        "latitude": 26.8840,
        "longitude": 75.7640,
        "pincode": "302022",
    }


def test_candidate_with_obstacles_carries_the_worst_day_and_the_day():
    record = _base_record("OBS-01")
    record["roof_width_m"] = 20.0
    record["roof_depth_m"] = 15.0
    record["obstacles"] = OBSTACLES

    out = get_ingestor().ingest([record], SLAProfile(), data_mode="offline")
    lead = out["leads"][0]

    expected = worst_case_shading(20.0, 15.0, OBSTACLES)
    assert expected["day_of_year"] == 355
    assert lead["annual_shading_loss_pct"] == expected["shading_loss_pct"]
    assert lead["shading_day_of_year"] == 355
    assert lead["shading_day_label"] == "winter_solstice"
    assert "355" in lead["shading_basis"]
    assert "winter_solstice" in lead["shading_basis"]


def test_candidate_without_obstacles_states_the_default_basis():
    record = _base_record("OBS-02")

    out = get_ingestor().ingest([record], SLAProfile(), data_mode="offline")
    lead = out["leads"][0]

    assert lead["annual_shading_loss_pct"] == 10.0
    assert lead["shading_basis"] == DEFAULT_BASIS
    assert lead["shading_day_of_year"] is None
    assert lead["shading_day_label"] is None
