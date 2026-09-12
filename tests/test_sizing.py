"""Tests for the one sizing rule in core/sizing.py, defect d7.

Each test states what a failure would mean. These are the tests the reviewer
mutates: flipping ``WATTS_PER_M2`` to 100.0 must turn S1, S4 and G5 red.
"""

import json
import os
import tempfile

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "t.db"))

from flow.ingest import get_ingestor
from core.economics import OfferAssumptions
from core.geometry import load_candidates
from api.schemas import SLAProfile
from core.sizing import (
    MODULE_M2,
    MODULE_WP,
    USABLE_FRACTION,
    WATTS_PER_M2,
    capacity_kw,
    usable_area_m2,
)

LAT = 26.9124
LON = 75.7873


def test_s1_capacity_rule_is_200_watts_per_square_metre():
    """S1: capacity_kw(200.0) is exactly 40.0 kWp at 200 W per square metre.

    Units: 200.0 square metres in, 40.0 kilowatts-peak out. A failure means
    WATTS_PER_M2 is no longer 200.0 (for example 100.0, the old ingest path
    rule), which is defect d7 returning.
    """
    assert capacity_kw(200.0) == 40.0


def test_s2_rule_is_stated_once_and_matches_the_module():
    """S2: WATTS_PER_M2 is 200.0 and MODULE_WP / MODULE_M2 is within 10 percent.

    Units: MODULE_WP is Wp, MODULE_M2 is square metres, so the ratio is W per
    square metre. A failure means the rule disagrees with the module it claims
    to describe, or the rule has drifted from 200.0.
    """
    assert WATTS_PER_M2 == 200.0
    module_w_per_m2 = MODULE_WP / MODULE_M2
    assert abs(module_w_per_m2 - WATTS_PER_M2) / WATTS_PER_M2 <= 0.10, (
        module_w_per_m2,
        WATTS_PER_M2,
    )


def test_s3_usable_area_default_fraction():
    """S3: usable_area_m2(100.0) is 80.0 square metres at the default fraction.

    Units: 100.0 square metres of gross roof in, 80.0 square metres of usable
    roof out at USABLE_FRACTION = 0.80. A failure means the default usable
    fraction changed, which would move every capacity sized through it.
    """
    assert usable_area_m2(100.0) == 80.0
    assert USABLE_FRACTION == 0.80


def test_s4_ingest_and_discovery_paths_agree():
    """S4: both paths size the same usable roof at 200 W per square metre.

    One ingest candidate is built for a 300 square metre commercial roof. The
    ingest path sizes its usable area with capacity_kw, which is the one rule.
    The discovery path's sizing expression is usable area / 5.0, which is the
    same power density (1000 W per kW divided by 200 W per square metre). The
    two capacities must agree within 1 percent.

    A failure means the two paths no longer share the 200 W per square metre
    rule, which is defect d7 returning. Note that the comparison is made on
    the same usable area, not the same gross area: the ingest path applies a
    0.80 usable fraction while building_engine applies 0.70, a separate
    geometry question outside this brief.
    """
    ingestor = get_ingestor()
    candidate = {
        "id": "SYN-300",
        "latitude": LAT,
        "longitude": LON,
        "roof_area_m2": 300.0,
        "segment": "commercial",
        "monthly_consumption_kwh": 1_000_000_000.0,
        "shading_loss_pct": 1e-9,
    }

    lead = ingestor._process(
        candidate, 0, SLAProfile(), "offline", OfferAssumptions()
    )

    ingest_kw = float(lead["capacity_kw"])
    usable_m2 = float(lead["usable_roof_area_m2"])
    # The discovery building carries this same usable area and the discovery
    # sizing expression from building_engine.py:329, usable_m2 / 5.0.
    discovery_kw = usable_m2 / 5.0

    assert ingest_kw > 0.0
    assert abs(ingest_kw - discovery_kw) / ingest_kw <= 0.01, (
        ingest_kw,
        discovery_kw,
    )


def test_d10_same_gross_roof_sizes_identically_on_both_paths(tmp_path):
    """D10: one gross commercial roof, one usable fraction, one capacity.

    Defect d10 was that the geometry path applied a flat 0.70 usable fraction
    while the ingest path applied 0.80 for commercial, so the same roof sized
    differently. Both now read core.sizing.usable_fraction, so a commercial
    roof must size the same through load_candidates and through the ingest
    path. The comparison uses the footprint area the geometry path measured,
    so no rounding in the input can hide the disagreement.

    A failure means the two paths disagree on the usable fraction or on the
    sizing rule, which is d10 (or d7) returning.
    """
    side = 0.0005
    feature = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"id": "D10-1", "building": "commercial"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [LON, LAT], [LON + side, LAT],
                    [LON + side, LAT + side], [LON, LAT + side],
                    [LON, LAT],
                ]],
            },
        }],
    }
    path = tmp_path / "d10.geojson"
    path.write_text(json.dumps(feature), encoding="utf-8")

    buildings, _ = load_candidates(str(path), LAT, LON, 1000, 10)
    gross_m2 = float(buildings["footprint_area_m2"].iloc[0])
    discovery_kw = float(buildings["pv_capacity_kw"].iloc[0])

    candidate = {
        "id": "D10-1",
        "latitude": LAT,
        "longitude": LON,
        "roof_area_m2": gross_m2,
        "segment": "commercial",
        "monthly_consumption_kwh": 1_000_000_000.0,
        "shading_loss_pct": 1e-9,
    }
    lead = get_ingestor()._process(
        candidate, 0, SLAProfile(), "offline", OfferAssumptions()
    )
    ingest_kw = float(lead["capacity_kw"])

    assert discovery_kw > 0.0
    assert abs(ingest_kw - discovery_kw) / discovery_kw <= 0.01, (
        gross_m2,
        ingest_kw,
        discovery_kw,
    )
