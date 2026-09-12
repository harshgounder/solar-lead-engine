# PROVENANCE

This repository did not start from nothing. It started from someone else's work,
by their permission, and this file records exactly what came from where so the
link is provable rather than asserted.

## Where the base came from

    upstream     https://github.com/arkadeepnag/HackX
    owner        Arkadeep Nag
    commit       e88d31758e4a5fc72957dcf3db63f25e51a84289
    commit date  2026-09-12 07:22:05 +0530
    message      Delete README.md
    contents     115 tracked files, 1.8 MB, at the moment of the clone
    cloned       2026-09-12, into this directory

The upstream project is called RAAH internally and Prabha in its interface. It
was built for the same problem statement as our own earlier work: HackX 4.0,
Fintech theme, Problem Statement 2, Solar Lead Discovery and Qualification.

## The permission

The owner stated, and it was relayed to us on 2026-09-12, that this repository
may be cloned and continued under another name. On that basis the clone is kept,
the upstream commit is recorded above, and all further work happens here rather
than in the upstream repository.

Two things follow from that permission and are worth stating plainly:

1. Attribution stays. Arkadeep Nag is the origin of everything present in the
   first commit of this repository. That is a fact about the code, not a courtesy.
2. No license existed upstream. The GitHub API returned `licenseInfo: null`,
   which means all rights were reserved by default. Permission to continue was
   given directly by the owner. This repository will carry its own license, and
   until that is decided the repository stays private.

## What this repository is for

A commercial and SME solar lead qualification engine, built as a product rather
than as a demonstration. The working shape is broad from the upstream base and
deep from our own earlier work, which is described in `PLAN.md`.

## A credential that was committed upstream, and what we did about it

`backend/app/.env.example` contained a literal value for `RAAH_API_KEY`. That key
guards every endpoint other than `/health`, `/docs` and the Meta webhook, per the
upstream deployment notes. It was committed to a public repository.

We removed the value from our copy before the first commit. The key name is kept
so the variable is still documented; the value is empty.

Two things should happen on the upstream side, and they are the owner's call:
rotate that key, and ship an example file that does not carry a value.

## What is in this repository, and what is not

This repository holds the product only. It does not hold research corpora, idea
banks, vendored third-party trees, or generated files. The reason is recorded in
`PLAN.md`: the previous project of ours grew to 335 files with four research
corpora and five generated documents computing the same facts, and the discipline
here is the opposite of that.

    in this repo     application code, the data file it ships with, the page, tests,
                     and the documents a person needs to run it
    not in this repo research corpora, idea banks, vendored trees, generated
                     inventory files, audit ledgers

## Known defects inherited with the base

These are present in the upstream code as cloned. They are listed here so nobody
mistakes them for something we introduced, and so the fix order is explicit.

    d1  the discovery path computes annual generation a factor of 1000 too small.
        Measured: a 1,607 kWp roof reports 2,250 kWh a year. The correct figure is
        2,250,000. `backend/app/engines/solar_engine.py`, the generation formula.
    d2  the resource provider's `annual_pv_yield_kwh_per_kw` multiplies irradiance
        by module efficiency a second time, giving 284 kWh per kW where the correct
        value is about 1,419. No consumer reads the key, so the practical effect
        today is nil, but it is wrong and it is reachable.
    d3  no test asserts the magnitude of any physical quantity. Thirty-seven tests
        pass and none of them would catch d1.
    d4  the README was deleted upstream. The repository as cloned has no run
        instructions at the top level.
    d5  33 compiled Python files and an unrelated zip archive are tracked.
    d6  the closed-loop learner fits a decision tree on all labelled rows with no
        held-out split, so its reported feature importance is in-sample.
    d7  the two paths size a system differently. `ingest_engine.py` divides roof
        area by 10 for kWp, which is 100 W per square metre. `building_engine.py`
        divides usable area by 5, which is 200 W per square metre. A factor of 2
        between two halves of the same product, found while writing brief 0001 and
        left alone because that file was outside the brief's boundary.
    d8  the PVGIS parse stored `E_d`, which is kWh per square metre per DAY, in a
        field named annual. Fixed in brief 0001, with the shape now parsed by a
        callable that takes a recorded payload instead of requiring a network call.

## The task queue

    t1  fix d1 and add a magnitude test that fails on a factor-of-1000 error
        DONE, brief 0001. Six tests, G1 to G6. Proven to fail by mutation.
    t2  fix d2 and add the specific-yield band as a test, not a comment
        DONE, brief 0001. The band is asserted in G3 and G1.
    t9  resolve d7, the factor of 2 in capacity sizing. This changes generation on
        whichever path is wrong, so it needs a decision before it needs a patch.
    t10 record the fixed values as the new baseline: a 1,607 kWp roof returns
        2,250,234 kWh a year and 1,399.6 kWh per kWp, measured after the fix.
    t3  write the README that runs from a cold clone
    t4  one command that a stranger can run with no keys and no network
    t5  the placement engine, the limits matrix, and the calibrated gate from our
        earlier project, grafted at the seams named in PLAN.md
    t6  an evidence field on every number, carrying its basis and its source
    t7  remove the compiled files and the zip from version control, on approval
    t8  a held-out split for the learner, so its numbers mean something
