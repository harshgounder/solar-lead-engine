# BRIEF 0002: adopt the six files, wire them, and settle the sizing rule

Delegate: this brief is the specification. Follow it exactly. If something is
ambiguous or wrong, say so in your report instead of inventing a decision.

## GOAL

Make the six files already copied into this repository part of it: importable,
tested, and green under one command. Then settle defect d7, the factor of 2 in
capacity sizing, by adopting the single rule 200 watts per square metre.

The files are already here, copied verbatim, with their provenance recorded in
PROVENANCE.md. Do not edit their logic. Adapt how they are reached and where the
one shared constant lives.

## STATE AS YOU FIND IT

    core/placement.py     our panel placement and yield engine. numpy and stdlib
    core/conformal.py     the calibrated gate: calibrate, binary gate, three-way
                          ladder, deployable gate, tier-stamped metrics panel
    core/limits.py        the dispatch-cost economics: funnel_product,
                          value_of_deal, max_net_per_dispatch
    tools/falsify_precision.py   the falsifier that refuted our own precision claim
    tools/textrules.py    the hygiene rulebook, clean()
    tests/test_conformal.py     13 tests for core/conformal.py. Imports
                                 `src.solar_conformal`, which does not exist here.
    tools/falsify_precision.py   imports `solar_conformal` after a sys.path insert.

## TASK 1, make the adopted tests run

Create a root `pytest.ini` so that ONE command runs both suites from the repo
root:

    [pytest]
    pythonpath = . backend
    testpaths = tests backend/tests

Then adapt the imports in `tests/test_conformal.py` and
`tools/falsify_precision.py` from `src.solar_conformal` and `solar_conformal` to
`core.conformal`. Change ONLY the import lines and any sys.path line that exists
to serve them. Do not change a single assertion, tolerance or test name.

Add `core/__init__.py` if the import needs it. Keep it empty.

## TASK 2, one sizing rule, and it is 200 watts per square metre

The two paths currently disagree by a factor of 2:

    backend/app/engines/ingest_engine.py:322   roof_capacity_kw = (roof_area * usable_fraction) / 10.0
    backend/app/engines/building_engine.py:324 pv_capacity_kw = usable_roof_area_m2 / 5.0

Both statements describe a power density per square metre. Dividing square metres
by 10 is 100 W per square metre, dividing by 5 is 200. The correct figure for a
modern module is about 211 W per square metre (545 Wp over 2.58 square metres),
so 200 is the rule and the /10 is wrong. This is defect d7 in PROVENANCE.md.

Create `core/sizing.py`, which is the seed of `core/yield.py` in ARCHITECTURE.md:

    WATTS_PER_M2 = 200.0
    MODULE_WP = 545.0
    MODULE_M2 = 2.58
    USABLE_FRACTION = 0.80

    def capacity_kw(usable_m2: float) -> float
        """Installed kWp for a usable roof area. THE one sizing rule."""

    def usable_area_m2(gross_m2: float, fraction: float = USABLE_FRACTION) -> float

Then change `backend/app/engines/ingest_engine.py` to call `capacity_kw` instead
of dividing by 10, so both paths use the same rule. Do NOT change
`building_engine.py`; instead add a comment there naming `core/sizing.py` as the
one home and noting that its /5.0 agrees with the rule. Note in your report if
that comment is the only change in that file.

CONSEQUENCE, which you must state in your report: a 300 square metre roof with an
80 percent usable fraction now sizes at 48 kWp where it previously sized at
24 kWp on the ingest path. Every ingest-path lead therefore doubles in capacity
and in generation. Some of those numbers feed payback, and where savings are
capped by the customer's own consumption a doubled system does not double the
savings, so payback gets worse on those leads. Report which of the ingest-path
leads change direction, and by how much.

## TASK 3, update the cross-path test, and add the rule test

`backend/tests/test_physics_units.py::test_g5_ingest_and_discovery_paths_agree`
currently feeds the discovery engine the capacity the ingest path sized, so it
compares the generation formula and not the sizing rule. After task 2 that
workaround is no longer needed. Rewrite G5 to assert the real property: the same
roof area yields the same capacity through both paths, because both call the same
rule. Keep it able to fail.

Add `tests/test_sizing.py` with:

    S1  capacity_kw(200.0) == 40.0 exactly, at 200 W per square metre
    S2  the rule is stated once: WATTS_PER_M2 == 200.0, and
        MODULE_WP / MODULE_M2 is within 10 percent of it, so the rule is
        consistent with the module it describes
    S3  usable_area_m2(100.0) == 80.0 at the default fraction
    S4  the two paths agree: build one ingest candidate and one discovery building
        for the same 300 square metre roof, and assert their capacities are equal
        within 1 percent

Each test must be able to fail. State in the test docstring what a failure means.

## TASK 4, wire the adopted gate and economics in, read-only for now

Do not change any endpoint behaviour in this brief. Instead add
`tests/test_adopted_wiring.py` which proves the adopted modules are reachable and
behave, so a later milestone can wire them with confidence:

    W1  core.conformal imports and its 13 tests are collected by the root
        pytest command
    W2  core.limits.max_net_per_dispatch runs on the figures already used in our
        own earlier report: a 100 kW commercial deal at a 2.1 percent conversion
        rate nets a positive figure, and a 3 kW residential deal at the same rate
        does not
    W3  core.placement exposes its real API and behaves: `row_pitch(tilt, edge_height)`
        returns a positive pitch for a 25 degree tilt, `gcr_at_tilt(25.0)` lands in
        (0, 1], `yield_surface(26.9124, 5.4355, 4.8989, 2.0225)` returns a positive
        optimum, and `economics(...)` returns a positive annual generation for a
        300 square metre, 25 degree, south-facing case
    W4  tools.falsify_precision.run executes for one base rate and separation pair
        without error

If any of W1 to W4 cannot pass because of how the adopted module is written,
report it rather than editing the adopted logic.

## TASK 5, audit the constants that now exist twice

Adoption brought our constants into a codebase that already had its own. Three
of them disagree, which is the same class of fault as d1 and d7 and the reason
law L3 exists. Do NOT change any value in this brief. Measure, tabulate, and stop.

    performance ratio     core/placement.py PERF_RATIO = 0.80
                          the base engines use 0.86
    cost per kW           core/placement.py MODULE_COST_INR = 64000
    (turnkey)             the base engine default is 55000
    specific yield        core/limits.py SPECIFIC_YIELD = 1500, labelled ASSUMPTION
                          the base provider now returns 1418.63 at Jaipur

Write `docs/CONSTANTS-AUDIT.md`: one row per constant, the name, both values, the
file and line of each, whether the source labels it SOURCED or ASSUMED, and what
the difference means for a number a customer would see. Include the tariff
constants if they also appear in both places. State for each row which value you
would keep and why, as a recommendation only, and mark it clearly as a
recommendation awaiting the reviewer.

Then say in your report how many constants disagree in total. If it is more than
the three above, list them all. A constant that appears twice with two values is
a future defect and the reviewer needs the count.

## BOUNDARY RULES

1. Files you may change or create: `pytest.ini`, `core/__init__.py`,
   `core/sizing.py`, `tests/test_sizing.py`, `tests/test_adopted_wiring.py`,
   `docs/CONSTANTS-AUDIT.md`, the import lines of `tests/test_conformal.py` and
   `tools/falsify_precision.py`, `backend/app/engines/ingest_engine.py`, one
   comment in `backend/app/engines/building_engine.py`, and
   `backend/tests/test_physics_units.py` for G5 only.
2. Do NOT edit `core/placement.py`, `core/conformal.py` or `core/limits.py`. If
   they need a change, report why instead.
3. Do NOT touch the frontend, the routers, the store, or any other engine.
4. Do NOT add a dependency.
5. Do NOT git commit.
6. No em dashes anywhere. No AI-tell words. Every new function carries its units
   in the docstring.

## ACCEPTANCE, the exact commands the reviewer runs

The interpreter with the dependencies is `/tmp/rival-venv/bin/python` (python
3.11, fastapi, pydantic, numpy, pandas, geopandas, shapely, pyproj, pvlib,
scikit-learn, pytest, httpx). The system `python3` has no pytest, so use the venv
interpreter explicitly. Do not attempt to install anything.

```
cd ~/solar-lead-engine
/tmp/rival-venv/bin/python -m pytest -q                       # both suites, one command
/tmp/rival-venv/bin/python -m pytest tests/test_sizing.py -q  # the new rule tests
/tmp/rival-venv/bin/python -m pytest tests/ -q                # the adopted conformal suite
cd backend && /tmp/rival-venv/bin/python -m uvicorn app.main:app --port 8077
```

Then the reviewer will: flip `WATTS_PER_M2` to 100.0 in a scratch copy and
confirm S1, S4 and G5 go red; and differential-test `core/placement.py`,
`core/conformal.py` and `core/limits.py` against the originals in
`~/hackx-solar` on identical inputs, requiring identical outputs to floating
point. Anything less than identical means the adoption changed behaviour.

## REPORT BACK

State: files created and changed, the verbatim output of every acceptance
command, the ingest-path leads whose payback changed direction after the sizing
fix with before and after figures, anything in this brief you found wrong or
ambiguous, and whether any adopted module needs a change.
