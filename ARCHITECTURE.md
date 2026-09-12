# ARCHITECTURE

The whole plan: what the product is, the laws that keep it small, the target
tree, the units and their seams, the build order, and the cut list.

Read `PROVENANCE.md` for where the base came from, `PLAN.md` for the product and
the business model, `CONTINUATION.md` to resume work.

## 1. The product in one paragraph

An EPC or a lender needs to know which roofs are worth money. This product takes
roofs from open data and imagery, computes what each one can generate, computes
what it is worth in rupees under the customer's own tariff and the current
subsidy, and then decides per roof: send a field team, hold for review, or drop
it. The decision is made on two axes, physics and finance, and the leads that are
bright but unfinanceable are held back with the reason written in words. Every
number carries its basis and its source. The metric the product is judged on is
cost per funded customer.

## 2. The laws. Each one has an enforcer, or it is not a law

    L1  the tree stays small. Hard caps: core <= 8 files, flow <= 5, api <= 3,
        tracked files <= 60. Enforcer: tools/budget.py, run by make check.
    L2  one number, one home. Every quoted number lives in COUNTS.json. A doc may
        quote it, never redefine it. Enforcer: tools/check_counts.py.
    L3  one implementation of anything. Two implementations that disagree is how
        this codebase got a factor of 1000 (d1) and a factor of 2 (d7). Import,
        never reimplement. Enforcer: review rule, plus test_g6's hand anchor.
    L4  a stub is not a file. Unbuilt work is a line in a brief. Enforcer: budget
        check refuses files whose body is a docstring and a raise.
    L5  generated files are never tracked. Enforcer: .gitignore plus
        tools/check_generated.py, which fails if a tracked path matches the
        generated list.
    L6  one brief per landed change. docs/BRIEF-NNNN-*.md is the spec and the
        audit trail. No brief, no change. Enforcer: make check requires the head
        commit to name a brief, or the change is docs only.
    L7  every number the API returns carries basis and source. Enforcer:
        tools/check_evidence.py walks a sample response and fails on a bare
        number.
    L8  nothing is deleted without a numbered per-item approval. Moves are listed
        before they happen. Enforcer: this file's cut list, plus review.
    L9  honesty states are used exactly: DONE requires a command that was run,
        LANDED means on disk unchecked, VERIFIED means a check passed, OPEN and
        BLOCKED require a named reason. Enforcer: briefs carry the state.
    L10 no em dashes, no AI-tell words, in code, comments, strings, docs.
        Enforcer: make check grep sweep.
    L11 the read-back rule. A write is not done when the command exits zero. It
        is done when a different command reads the result off disk, in the same
        turn. Enforcer: the loop in section 8 step 8, and every brief's
        acceptance block names the read-back, not the exit code.
    L12 publish the kills. A refuted claim is an asset and goes in docs/KILLS.md
        with the measurement that killed it. Enforcer: the brief template has a
        kills line, and a brief with an empty kills line when a claim moved is
        incomplete.

## 3. The target tree

```
solar-lead-engine/
  ARCHITECTURE.md          this file
  PLAN.md                  product, business model, pricing
  PROVENANCE.md            origin, permission, defect register, queue
  CONTINUATION.md          resume here in a fresh window
  COUNTS.json              every number the docs and the page may quote
  Makefile                 make check, make data, make api, make page
  .gitignore

  docs/
    BRIEF-0001-physics-units.md
    BRIEF-0002-...         one per change, appended

  core/                    pure functions. no IO, no HTTP, no clock, no store
    geometry.py            roof from footprint, shading
    placement.py           panel layout, row spacing, tilt, ground coverage ratio
    resource.py            sun angles, plane insolation, provider cache
    yield.py               capacity and generation. THE sizing rule lives here
    economics.py           tariff, savings, subsidy, EMI, payback, IRR, and the
                           dispatch-cost table: cost per lead worked, expected
                           value per lead, max net value per cell
    decide.py              two-axis scores, the gate, the calibration, the
                           plausibility veto, and the drop for economics
    evidence.py            the value-plus-basis wrapper and its contract

  flow/                    IO and state. no business maths
    ingest.py              candidates to leads
    funnel.py              the qualification conversation. problem-statement
                           beat 2, already running upstream, left working
    route.py               assignment, capacity guardrail, visit selection
    track.py               lifecycle, leakage, cost per funded customer
    store.py               SQLite. the only place state lives

  api/
    app.py                 FastAPI wiring, one router per surface

  tools/
    budget.py check_counts.py check_generated.py check_evidence.py
    build_page.py          generates web/index.html

  web/
    index.html             generated, single file, opens from disk

  tests/
    test_geometry.py test_resource.py test_yield.py test_economics.py
    test_decide.py test_evidence.py test_ingest.py test_route.py
    test_track.py test_end_to_end.py

  data/
    records.json           the shipped 20-record baseline
    demo/                  generated, untracked
```

Thirteen product modules across core, flow and api, where `backend/app` now holds
thirty-two Python files, of which fourteen are engines and six are providers.
Ten test files, where there are now five.

Every idea, method and tactic from our earlier work is tracked in `ROADMAP.md`,
with a ring, a home and a status, including the ones this plan consciously does
not build and the reason for each. That file is the answer to "did anything get
left out". Nothing is only in someone's head.

## 4. The data flow

```
  open data / file / image
        |
        v
  [flow/ingest]  candidates -> leads          store.py
        |
        v
  [core/geometry]  footprint -> usable area, shading
        |
        v
  [core/resource]  lat/lon -> insolation, specific yield
        |
        v
  [core/yield]  capacity, generation          <- the one sizing rule
        |
        v
  [core/economics]  savings, subsidy, EMI, payback, IRR
        |
        v
  [core/decide]  solar score, finance score -> DISPATCH / REVIEW / DROP
        |                                       + reason codes, + q_hat
        v
  [flow/route]  partner assignment, visit selection under a budget
        |
        v
  [flow/track]  lifecycle, leakage, cost per funded customer
        |
        v
  [core/evidence] wraps every number on the way out
        |
        v
  [api/app]  ->  [web/index.html]
```

One direction, no cycles. `core` never imports `flow`, `flow` never imports
`api`, and nothing imports a test.

## 5. The units, with the signature that defines the seam

    core/geometry.py
      roof_from_footprint(geom, height_m) -> Roof(usable_m2, blockers)
      shade_fraction(roof, neighbours) -> float
      shade_from_image(img, mask) -> ShadeMap          (M5, optional path)

    core/placement.py
      layout(roof, tilt, azimuth) -> Placement(rows, pitch, panels, kwp)
      optimum_tilt_azimuth(lat, lon) -> (tilt, azimuth)
      ground_coverage_ratio(tilt, pitch) -> float      (lifted from our own
                                                       563-line engine, which the
                                                       base repo has no match for)

    core/resource.py
      sun_series(lat, lon) -> SunSeries                (angles computed, never assumed)
      plane_insolation(sun, tilt, azimuth) -> kWh/m2/yr
      resource(lat, lon, mode) -> Resource(irradiance, specific_yield, source, confidence)

    core/yield.py
      capacity(usable_m2) -> kWp                       (L3: the only sizing rule)
      generation(kwp, insolation, pr, shade) -> kWh/yr

    core/economics.py
      tariff(monthly_kwh, segment) -> rs/kWh
      savings(generation, tariff, consumption) -> rs/yr
      subsidy(capacity_kw, segment, state) -> rs
      emi(principal, rate, years) -> rs/month
      payback(...) -> years
      irr(cashflows) -> pct
      dispatch_cost(...) -> rs per lead worked
      value_per_lead(...) -> rs          (expected value at a stated conversion rate)
      max_net_per_cell(...) -> rs        (the limits matrix, as a function)

    core/decide.py
      calibrate(residuals, alpha) -> q_hat             (n_cal >= 19 at 0.05, said out loud)
      plausibility_veto(lead) -> breach | None         (a suspiciously perfect lead)
      score_solar(...) -> 0..100
      score_finance(...) -> 0..100
      gate(solar, finance, value, cost, q_hat) -> decision + reason_codes
        the economics term is what lets a lead be dropped because working it
        costs more than it is worth, not only because it cannot be financed

    core/evidence.py
      ev(value, basis, source) -> dict                 (basis: sourced | computed | assumed)
      check(payload) -> list[violation]

    flow/ingest.py
      from_records(rows) -> [Lead]
      from_file(path) -> [Lead]

    flow/funnel.py
      step(session, message) -> reply + session        (the qualification
                                                        conversation, worked in
                                                        upstream and kept)
    flow/route.py
      assign(lead, partners) -> partner_id | None
      select_visits(leads, budget, min_distance) -> [lead_id]   (M3, ANMS)

    flow/track.py
      record(lead_id, event) -> None
      leakage() -> buckets
      cost_per_funded() -> rs | None

## 6. What comes from where

    from the upstream base        the engine set, the funnel, the catalogs, the
                                   partner registry, the store, the API shell,
                                   the React surface
    from lunar-tie-r0, tested     the three-way calibrated gate and the tier-
                                   stamped panel, the holdout split, ANMS visit
                                   selection, the rank and ratio photometric
                                   normalisers, the Otsu triple mask with the
                                   anti-latch rule, phase-correlation subpixel
                                   with the SNR gate, cross-GSD resampling,
                                   the provenance ladder, the loud-error policy
    from our own earlier work      the lead limits matrix, the two-axis gate,
                                   the reason codes, the evidence field, the
                                   idea and the falsifier discipline
    new here                       the sizing rule decision, the evaluation set,
                                   cost per funded customer as the headline

Every lifted module keeps its own tests. A graft is not done until those tests
run here.

## 7. The build order

Each milestone is one or more briefs. Each has an acceptance gate that a command
can check. Confidence is my own, on this scale: 0.95 is near certain, 0.7 is real
but with unknowns.

    M0  the unit defects, DONE. brief 0001.
        Gate: 43 tests pass, G1/G5/G6 go red under a planted 0.001 factor, the
        endpoint returns 2,250,234 kWh for a 1,607 kWp roof. VERIFIED.

    M1  the spine. Move the fourteen engines and six providers into the seven core
        units and five flow units, keep behaviour identical except the d7 sizing
        decision. Two lifts come with it because they are cheap and load-bearing:
        the qualification conversation into flow/funnel (it already works
        upstream, and it is problem-statement beat 2), and our own 563-line
        placement engine into core/placement (the base has no match for it).
        Also in M1: README, Makefile, COUNTS.json, docs/KILLS.md,
        COUNT-MISSING.md, tools/budget.py, and the check suite including the
        frozen negative suite and the plausibility veto.
        Gate: make check green, all 43 tests still green, tracked files <= 60,
        and the read-back named in the brief for every claim.
        Risk: the move is the biggest single change. Mitigation: keep each old
        module as a one-line re-export until the suites pass, then remove them in
        the same brief.  conf 0.85

    M2  the calibrated gate. Lift core/decide from r0's conformal three-way gate
        and the holdout split. Replace the fixed SLA thresholds. When q_hat is
        infinite, say so as a reason code rather than silently dispatching all.
        Gate: the gate's accept fraction on a synthetic set matches the nominal
        coverage, the even/odd split is asserted, and a planted self-referential
        calibration fails the suite.  conf 0.9

    M3  the field-trip selector. Lift ANMS into flow/route with min_distance
        exposed, and surface an ordered visit list.
        Gate: a clustered set of high scorers returns fewer than the budget, and
        the spread metric improves against pure top-k.  conf 0.9

    M4  evidence on every number. core/evidence plus the response change plus the
        page chips.
        Gate: tools/check_evidence.py fails on a bare number and passes after.
        conf 0.9

    M5  the imagery path. Photometric and mask lift, an optional shade estimate
        from a single image, and the heatmap's dead generation column fixed.
        Gate: on the demo rasters, the shade map separates a dark roof from a
        shadow, and the per-cell generation is no longer zero.  conf 0.7

    M6  the loop. Outcome logging, cost per funded customer, a held-out split for
        the learner (fixes d6), pre-registration of what is being tested with N
        reported.
        Gate: the learner reports an out-of-sample number, and the in-sample
        number it used to report is superseded in the panel.  conf 0.75

    M7  the surface. Three screens and the public fin page, then the container.
        This is the milestone you said waits for your word.  conf 0.85

    M8  the rename to our identity, BRIEF-0002, whenever the name lands.
        Gate: no RAAH or Prabha string in the tree, provenance intact.  conf 0.95

## 8. How a day looks, so it stays unmessy

    1  pick one milestone item
    2  write the brief: goal, files that may change, files that may not, numbered
       acceptance tests that can fail, the exact commands to run
    3  commit the brief before firing anything
    4  opencode implements. One shot, background, no commit from it
    5  read the full diff. Run the acceptance commands yourself
    6  plant a mutation and confirm the new tests go red
    7  hygiene sweep: em dashes, AI-tell words, generated files, budget
    8  append the ledger row, commit, push, verify local equals remote
    9  stop and report. One item landed, then the queue

## 9. The cut list, numbered, for approval

    c1  backend/understand.py, 1,234 lines, imported by nothing, carries the same
        unit defect. Deleting removes the second physics implementation
        completely. RECOMMENDED.
    c2  backend/tests/hackx4.0-main.zip, an 11.9 KB archive copy of another
        project's pipeline source, sitting in the test directory. Nothing reads
        it. Checked: the string "hackx4.0-main" does appear elsewhere, but only
        as the sibling directory path for the module 1-2 ingest seam, which is a
        different thing from this archive. RECOMMENDED.
    c3  backend/app/__init--.py, a typo duplicate of __init__.py. RECOMMENDED.
    c4  the fourteen engines and six providers, once M1 has moved their content
        into core and flow. Not before.
    c5  the 12 React components, if M7 builds a lighter surface. Defer the
        decision to M7.

Nothing in c1 to c3 is used by any test or any import. I checked imports before
listing them.

## 10. What I need from you, in order

    1  the d7 decision: one sizing rule. 200 W per square metre, which is what
       the discovery path already does, is the number I would keep, because the
       ingest path's 100 W per square metre implies 10 square metres per kWp,
       which no current module matches.
    2  the product name, for M8
    3  approval for the c1 to c3 cuts
    4  whether M1 starts now
