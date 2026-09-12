# BRIEF 0001: the physics unit defects, and the tests that would have caught them

Delegate: this brief is the specification. Follow it exactly. If something in it
is ambiguous or wrong, say so in your report rather than inventing a decision.

## GOAL

Make the discovery path report physically correct generation numbers, make the
resource provider's specific yield correct and reachable, and add tests that
would fail on a factor-of-1000 error. Nothing else changes.

Because: the discovery path currently reports a 1,607 kWp roof generating 2,250
kWh per year. The correct figure is about 2,250,000. Every number downstream
inherits the error: payback, IRR, the financing score, and the routing class.

## DEFECTS, with the exact locations and the correct form

### D1 the generation formula is 1000 times too small

`backend/app/engines/solar_engine.py`, in the per-building loop, lines 653 to 660:

```python
annual_generation = (
    usable_area
    * solar_irradiation
    * 0.20
    * 0.86
    / 1000
)
```

`usable_area` is square metres. `solar_irradiation` is the annual plane
insolation in kWh per square metre per year, already divided by 1000 upstream.
`0.20` is module efficiency. So `usable_area * 0.20` is already the kWp, which
this file also computes separately in `building_engine` as `pv_capacity_kw`. The
correct expression is:

```python
annual_generation = pv_capacity_kw * solar_irradiation * 0.86
```

Derivation, state it in a comment: one kWp of module occupies `1 / 0.20` square
metres, so `usable_area * 0.20` is the kWp; a kWp receiving `I` kWh per square
metre per year on its plane produces `I * 0.86` kWh after the performance ratio;
therefore `kWh per year = kWp * I * 0.86`. The `0.20` appears once, inside the
kWp, and must not appear again.

### D2 the provider's specific yield double-counts efficiency

`backend/app/providers/solar_resource.py`, three places: line 136 (the PVGIS
path), lines 245 to 249 (NASA POWER), lines 313 to 317 (the offline model). All
three compute:

```python
"annual_pv_yield_kwh_per_kw": annual_irradiation * 0.20 * 0.86
```

Specific yield is already per kWp, so the module efficiency is inside it. The
offline model at Jaipur returns 283.7 kWh per kW per year. The correct value is
about 1,419, which is `1650 * 0.86`. Correct form:

```python
"annual_pv_yield_kwh_per_kw": annual_irradiation * 0.86
```

### D3 the PVGIS irradiation field is a daily value labelled as annual

`backend/app/providers/solar_resource.py`, lines 119 to 130. PVGIS returns
`E_d` in kWh per square metre per DAY and `E_y` in kWh per kW per YEAR. The code
stores `E_d` directly into `annual_irradiation_kwh_m2`, so the field reads 4.48
where the annual figure is about 1,636. Multiply the daily value by 365.

### D4 a key nobody reads, and a silent hardcoded fallback

The provider emits `annual_pv_yield_kwh_per_kw`. The consumers read
`annual_specific_yield` or `specific_yield_kwh_per_kw`
(`backend/app/engines/ingest_engine.py` lines 325 to 327, 515, and 530 to 531).
No consumer reads the key the provider emits, so both paths silently take the
hardcoded `1450.0`. This is why the discovery path and the ingest path disagree
by a factor of 1000 on one screen.

Fix both sides, minimally:

- the provider also emits `specific_yield_kwh_per_kw`, with the same corrected
  value, and keeps `annual_pv_yield_kwh_per_kw` so nothing existing breaks
- the ingest path keeps its order of preference and therefore now finds a real
  value instead of the fallback, and its `source` field must stop reporting
  `fallback_resource_unavailable` when a real value was found

### D5 the same key is emitted by a second, unreachable implementation

`backend/understand.py` line 992 also emits `annual_pv_generation_kwh`, and it
divides by 1000 at lines 865, 888 and 933. That file is imported by nothing.
Do NOT change it. Note it in your report as dead code with the same defect, so
whoever removes it later knows.

## TESTS TO ADD

New file: `backend/tests/test_physics_units.py`. Plain pytest. No network: use
the provider's offline mode and a recorded fixture for the PVGIS shape. Every
test must be able to fail. State the number you assert and where it comes from.

    G1  Specific yield band. For every building the solar engine returns, the
        implied yield `annual_pv_generation_kwh / pv_capacity_kw` must land
        between 900 and 2000 kWh per kW per year. Run it over the 180-building
        demo file. This test fails on the code as it stands today.
    G2  The horizontal-plane identity. At zero tilt the plane of array IS the
        horizontal plane, so the annual plane insolation must equal the annual
        GHI the resource layer uses, within 2 percent. This is the check that
        catches a snapshot sold as an annual mean.
    G3  Provider yield. The offline model at latitude 26.9124, longitude 75.7873
        must return `specific_yield_kwh_per_kw` between 1200 and 2000, and it
        must equal `annual_irradiation_kwh_m2 * 0.86` within 1 percent.
    G4  PVGIS shape, no network. Given a fixture dictionary with `E_d` 4.48 and
        `E_y` 1633.66, the PVGIS parse must return
        `annual_irradiation_kwh_m2` of 1635.2 (4.48 times 365) and
        `annual_pv_yield_kwh_per_kw` of 1633.66. Refactor the parse so the
        parsing is callable without a network call, or inject the payload.
    G5  Cross-path agreement. For one synthetic candidate of 1000 square metres
        at the offline Jaipur resource, the ingest path's `annual_generation_kwh`
        and the discovery path's `annual_pv_generation_kwh` must agree within
        2 percent. Today they disagree by a factor of about 1000, which is the
        contradiction a judge sees on one screen.
    G6  Hand-computed anchor. 1000 square metres of usable roof, 200 W per square
        metre, plane insolation 1800 kWh per square metre per year, performance
        ratio 0.86. Capacity 200 kWp. Generation 200 * 1800 * 0.86 = 309,600 kWh
        per year, to the digit. This is the test that pins the arithmetic.

## ACCEPTANCE, the exact commands the reviewer will run

```
cd backend
python3 -m pytest tests/ -q                     # all suites, all must pass
python3 -m pytest tests/test_physics_units.py -q  # the new file alone
python3 scripts/check_data.py                   # must still report as before
python3 -m uvicorn app.main:app --port 8077     # must still boot
```

Then the reviewer will call `/api/v1/solar/analyze` on the demo file and check
that `annual_pv_generation_kwh` is about 1000 times its previous value, and that
the implied yields on the returned rows land inside the G1 band.

## BOUNDARY RULES

1. Files you may change: `backend/app/engines/solar_engine.py`,
   `backend/app/providers/solar_resource.py`,
   `backend/app/engines/ingest_engine.py`, and the new test file. Nothing else.
2. Do NOT modify `backend/understand.py`, any other engine, the routers, the
   schemas, `backend/scripts/`, or the frontend.
3. Do NOT rename or remove any existing response key. Add keys, never remove.
4. Do NOT add a dependency. numpy and the standard library only.
5. Do NOT git commit. Leave the working tree for review.
6. No em dashes anywhere, in code, comments, docstrings or strings. Use a comma,
   a colon, or a full stop. No AI-tell words either: no leverage, robust,
   seamless, showcase, unlock, elevate, actionable, nuanced, holistic, delve,
   crucial, pivotal, or underscore.
7. Every changed formula carries a comment stating the derivation and the units.
   A reader must be able to check the arithmetic without leaving the file.

## REPORT BACK

State: the files changed, the exact diff summary, the verbatim output of the four
acceptance commands, the measured implied yield before and after on one named
building, and anything in this brief you found wrong or ambiguous.
