# solar-lead-engine

An EPC or a lender needs to know which roofs are worth money. This engine takes roofs
from free open data, computes what each can generate under real weather, computes what
that is worth in rupees under the customer's own tariff and the current subsidy, and
decides per roof: visit, hold or drop. Every number carries its basis, its source and
its licence.

This is the product repo. Planning documents live in `~/solar-lead-engine-notes/`, on
purpose, so the repo stays small.

## Status, honestly

Working and verified: the physics (a 1,607 kWp roof returns 2,250,234 kWh a year, with
the inherited factor of 1000 fixed and mutation-proven), the lead funnel, the offer
economics with the subsidy subtracted, the conformal gate and the limits matrix adopted
from our own earlier work, three screens in one generated file, and the ERA5 weather
rail (Jaipur 1 June 2024 came back 6.74 kWh per square metre per day, which is right).

Not built yet: the derate stack (temperature, soiling, ageing, inverter, availability as
named terms), hourly simulation, prospect accounting over the target area, the
existing-panel check, and the gate wired into the decision instead of sitting in a file.

Known and disclosed, not hidden: the shading helper that finds the worst day of the year
is not yet wired into ingest, so the product still defaults to the June solstice, which
is the most optimistic day. The finance readiness score is being separated from the
project's own economics, because a score that moves when the payback moves is not a
measure of the customer.

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt

## Run the checks

    make check

That is the tests, the size budget and the two hygiene sweeps. The budget fails the build
when the tracked tree drifts past 60 files, and the hygiene sweeps fail on an em dash or
a resurrected `backend/app`.

## Run the API

    .venv/bin/uvicorn api.app:app --port 8077

## Build the page

    .venv/bin/python tools/build_page.py

That writes `web/index.html`, one self-contained file: no React, no npm, no bundler, no
tile server, no CDN, no network call. Open it directly in a browser, or serve it:

    python3 -m http.server 8099 --directory web

## Try a roof without any keys and without a network

    .venv/bin/python -m pytest tests -q

The suites run offline against committed fixtures. Nothing here needs an API key to
boot, and nothing calls out while the tests run.

## The rules this repo is held to

    code only, one tracked document (this file) and the NOTICE
    one number, one home, so a constant lives once and is imported
    generated output is never tracked, and a stub is never committed
    nothing is deleted without a numbered list and an approval
    every number carries its basis and its source

## Provenance

The base is `github.com/arkadeepnag/HackX`, cloned and used by permission of its author.
What we adopted from our own earlier repositories, and the exact blob hashes, are in the
NOTICE file and in `PROVENANCE.md` in the notes directory.
