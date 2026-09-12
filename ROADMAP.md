# ROADMAP

Every idea, method and tactic from our earlier work, with its ring, its home, and
its status. This file exists so nothing is lost and nothing is silently built.

Read the rings as cost, not as importance: R0 is one hour and load-bearing, R1 is
hours and rigor, R2 is a differentiator that needs data we do not have yet.

    status CARRIED   has a milestone in ARCHITECTURE.md
           QUEUED    belongs here, not scheduled, with the trigger named
           REJECTED  consciously not doing it, with the reason

## Part A, the 31 ideas

     1  conformal dispatch gate                    R0  CARRIED    M2
     2  shadow to height, with an error budget     R1  QUEUED     trigger: imagery path M5
     3  multi-temporal shadow stereo, residual as
        a label-free certificate                   R1  QUEUED     trigger: two dated images
     4  photometric division, remove shadows
        analytically instead of learning them      R1  QUEUED     trigger: imagery path M5
     5  condition-indexed dispatch, not one global
        threshold                                  R0  CARRIED    M2
     6  quad-hash, identify one roof across dates  R2  QUEUED     trigger: the A1 error-budget
                                                                  experiment, never run
     7  roof corners as finite-rate-of-innovation
        signals                                    R2  QUEUED     trigger: corner extraction at scale
     8  a territory representation trained without
        reconstruction (LeJEPA)                    R2  QUEUED     trigger: a labelled roof corpus
     9  the four-layer product contract            R0  CARRIED    M4
    10  leads die after the quote, so model it as
        survival                                   R1  QUEUED     trigger: outcome logs, M6
    11  the questionnaire asks the MINIMUM number
        of questions                               R1  CARRIED    M1 (it is a change to the
                                                                  funnel we already run)
    12  leads sat on is a queue, not a CRM feature R1  QUEUED     trigger: M6 leakage data
    13  routing is an assignment problem           R1  QUEUED     trigger: M6, needs partner
                                                                  capacity data
    14  a training-free classical baseline for
        roof boundaries                            R1  QUEUED     trigger: M5
    15  goal 5 is a control system                 R1  QUEUED     trigger: M3, the visit selector
                                                                  is its first controller
    16  a plausibility veto on suspiciously perfect
        leads                                      R0  CARRIED    M1, as a decide.py rule
    17  a frozen negative suite                    R0  CARRIED    M1, as part of make check
    18  the four veto families                     R0  CARRIED    M1, with 16
    19  azimuth-reversal pairs as free ground truth R2  QUEUED     trigger: imagery path
    20  a relight engine, repurposed               R2  QUEUED     trigger: imagery path
    21  the CRB and Fisher-information floor on the
        area estimate                              R1  QUEUED     trigger: imagery path, states the
                                                                  precision floor before measuring
    22  verify two photos of one roof came from the
        same device (PRNU)                        R2  QUEUED     trigger: photo uploads at volume
    23  state the REAL resolution, not the nominal  R0  CARRIED    M4, as an evidence field
    24  a drift dashboard                          R1  QUEUED     trigger: M6
    25  per-bin conformal abstention               R0  CARRIED    M2
    26  separate the physical screen from the
        economic screen, visibly                   R0  CARRIED    M7
    27  the zero-input baseline                    R0  CARRIED    M1 (one command, no keys,
                                                                  no network)
    28  the traceability matrix                    R0  CARRIED    M4
    29  the kill ledger                            R0  CARRIED    M1, docs/KILLS.md
    30  sensitivity ranking of the payback inputs  R1  QUEUED     trigger: M4 evidence fields exist
    31  the bonus view, done properly              R0  CARRIED    M5

## Part B, the 16 guerrilla inversions

Four are defended and the rest are stated briefly, as before. All of them need
imagery, so all of them sit behind M5.

    the solar water heater on the roof reveals an adopter
    diesel generator soot reveals an already-paid backup cost
    the outdoor AC condenser count reveals the cooling load
    water tanker deliveries reveal the panel-cleaning cost
    plus twelve more, in the source document

    status QUEUED, R1 for the four defended, R2 for the rest. Home: a pitch
    appendix and an imagery feature, in that order. These are a differentiator
    and they are cheap to state, but they are not load-bearing and they must
    never be claimed as verified without an image to point at.

## Part C, the method assets

These are not features. They are how we work, and several of them are why the
gates in this repo can be trusted.

    the axiom census, about 50 theories in four tables        CARRIED as method
      geometry and inference, statistics and control, learning and signal,
      decision and human layers. Every mechanism we ship cites the row it came
      from. It lives in the research repo, not here.
    the unit decomposition with rings, 65 units              CARRIED as this file
      R0 38, R1 17, R2 10. Part A above is its solar instantiation.
    the monster hunt: prune with a triple check, screen, then gate on a
      held-out split                                             CARRIED  M6
    pre-registration: decide the mechanisms before looking at
      the held-out set, and report N                             CARRIED  M6
    the registry: frozen params, monthly re-test, demotion to a
      watchlist                                                  CARRIED  M6
    the read-back rule: a write is not done when the command
      exits zero, it is done when a different command reads the
      result off disk                                            CARRIED  law L11
    publish the kills: our own refuted claims are evidence of
      rigor                                                      CARRIED  law L12
    the state vocabulary: DONE, LANDED, VERIFIED, OPEN,
      BLOCKED, HELD, DEAD                                        CARRIED  law L9
    the eleven numbers that do not exist publicly, and the
      searches that failed to find them                          CARRIED  as COUNT-MISSING.md
    the four-layer product contract, restated as: UI contract,
      service contract, evidence contract, model contract        CARRIED  M4
    the falsifier discipline: every mechanism carries the
      measurement that would prove it wrong                      CARRIED  every brief

## Part D, the unit coverage, our decomposition against this plan

    D1  prospect discovery            flow/ingest            COVERED
    D2  roof geometry                 core/geometry          COVERED, plus placement
    D3  solar resource and generation core/resource, yield   COVERED
    D4  residential economics         core/economics         COVERED
    D5  commercial economics          core/economics         COVERED
    D6  finance readiness, guarantee  core/decide            COVERED
    D7  qualification, the conversation flow/funnel          MISSING, now added
    D8  scoring and dispatch          core/decide            COVERED
    D9  routing and leakage           flow/route, track      COVERED
    D10 product and honesty           core/evidence, tools   COVERED
    D11 operations and self-audit     tools, docs            MISSING, now added

Two of our own eleven units were absent from the first draft of the architecture.
D7 is the qualification conversation, which is problem-statement beat 2 and which
already works in this repo. D11 is the operations layer: the gates, the ledgers,
the drift view. Both are added.

Also missing from the first draft and now added:

    panel placement, row spacing, tilt and azimuth optimisation, and the ground
    coverage ratio. Our own placement engine already computes this in 563 tested
    lines and the base repo has nothing like it. It becomes core/placement.py.
    the dispatch-cost economics: cost per lead worked, expected value per lead,
    and max net value per cell. Without this in the decide layer, a lead can only
    ever be dropped for affordability, never for economics, which is the whole
    point of our own limits matrix.

## Part E, deliberately not here

    the idea bank, 8,071 entries in 9 families    REJECTED as a repo artifact.
        It is a search space, not a curated set, and it caused the last repo to
        reach 335 files. It stays in the research repo and we query it there.
    the research corpora: 15 territory passes, 12 dossiers, 10 data-source
        reports, 6 scout waves, 1,001 source registry   REJECTED as tracked here.
        Same reason. One repo for product, one for research.
    the vendored trees from three other projects      REJECTED. Provenance is
        recorded in PROVENANCE.md instead of the code being copied in.
    the 40 falsifiable ideas in the SIH method dossier REJECTED as tracked.
        They are subsumed: most are Part A above, and the rest are research.
