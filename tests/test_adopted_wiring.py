"""Wiring proof for the four adopted modules, read-only.

These tests do not change endpoint behaviour. They prove that the adopted
modules are reachable from the repository root, that their public API behaves,
and that a later milestone can wire them with confidence. A failure means an
adopted module is unreachable, renamed, or changed shape.
"""

import importlib.util
import os
import tempfile
from pathlib import Path

os.environ.setdefault("RAAH_DB_PATH", os.path.join(tempfile.mkdtemp(), "t.db"))

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_w1_conformal_imports_and_suite_is_collected():
    """W1: core.conformal imports and its test suite is collected.

    The brief states 13 tests; the adopted file actually carries 16
    (test_1 to test_16), so this asserts at least the brief count of 13
    rather than the measured 16. A failure means the module cannot be
    imported, or the suite shrank below the count the brief recorded.
    """
    import core.conformal as conformal

    assert callable(conformal.conformal_calibrate)
    assert callable(conformal.deployable_gate)
    assert callable(conformal.metrics_panel)

    spec = importlib.util.spec_from_file_location(
        "adopted_conformal_suite",
        REPO_ROOT / "tests" / "test_conformal.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    collected = [name for name in dir(module) if name.startswith("test_")]
    assert len(collected) >= 13, len(collected)


def test_w2_limits_separates_a_commercial_and_a_residential_deal():
    """W2: core.limits.max_net_per_dispatch runs on our earlier report figures.

    A 100 kW commercial deal at a 2.1 percent conversion rate nets a positive
    figure, and a 3 kW residential deal at the same rate does not. Units: kw
    is kilowatts-peak, lead_to_close is a fraction, cpl_inr is INR per lead,
    and the returns are INR. A failure means the adopted economics changed
    shape.
    """
    from core.limits import max_net_per_dispatch

    commercial_net, _, _ = max_net_per_dispatch(100, "commercial", 0.021, 150)
    residential_net, _, _ = max_net_per_dispatch(3, "residential", 0.021, 150)

    assert commercial_net > 0.0, commercial_net
    assert residential_net < 0.0, residential_net


def test_w3_placement_api_behaves():
    """W3: core.placement exposes its real API and returns physical values.

    Units: row_pitch takes a tilt in degrees and a row-edge height in metres
    and returns a pitch in metres; gcr_at_tilt returns a ratio in (0, 1];
    yield_surface takes a latitude in degrees and insolation in kWh per
    square metre per day and returns (tilt deg, azimuth deg, kWh/m2/day);
    economics returns annual generation in kWh. A failure means the adopted
    placement engine is unreachable or changed shape.
    """
    from core.placement import economics, gcr_at_tilt, row_pitch, yield_surface
    from core.sizing import capacity_kw

    assert row_pitch(25.0, 1.0) > 0.0

    gcr = gcr_at_tilt(25.0)
    assert 0.0 < gcr <= 1.0

    (tilt, azimuth, insol), _, _ = yield_surface(
        26.9124, 5.4355, 4.8989, 2.0225
    )
    assert insol > 0.0

    case = economics(
        capacity_kw(300.0), 25.0, 180.0, 26.9124,
        5.4355, 4.8989, 2.0225, "commercial", tilt, insol,
    )
    assert case["annual_generation_kwh"] > 0.0


def test_w4_falsify_precision_runs_one_pair():
    """W4: tools.falsify_precision.run executes for one base rate and
    separation pair without error.

    Units: base_rate and separation are fractions; the return is (dispatched
    count, score coverage, precision). A failure means the adopted falsifier
    no longer imports or runs, so the refutation of the precision claim is not
    reproducible.
    """
    import tools.falsify_precision as falsifier

    result = falsifier.run(0.20, 1.0)

    assert len(result) == 3
