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
the inherited factor of 1000 fixed and mutation-proven), the derate stack as named
terms with their sources, the lead funnel, the offer economics with the subsidy
subtracted, the conformal gate and the limits matrix, the ERA5 weather rail, and a
nine screen React product site served by the same FastAPI process.

Not built yet: hourly simulation, prospect accounting over the target area, and the
existing-panel check.

Known and disclosed, not hidden: the derate stack does not model soiling, hail or
canopy, and declares each one with its reason and confidence 0.0 rather than assuming
clean panels. Wiring and mismatch loss are still absent from the stack, so generation
is optimistic by the standard 1 to 2 percent each.

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    cd frontend && npm ci

## Run the checks

    make check

That is the tests, the engine size budget and the two hygiene sweeps. The budget fails
the build when the tracked engine tree drifts past 60 files; the frontend source is
reported separately because BRIEF 0009 moved the product site into a real application.
The hygiene sweeps fail on an em dash, an en dash, an AI-tell word, or a resurrected
`backend/app`.

## Seed the demo database

`raah.db` starts empty, which is why an unwired page draws nothing. Put real leads in
through the API, then run the three data checks:

    .venv/bin/uvicorn api.app:app --port 8000
    .venv/bin/python tools/seed_demo.py

The seed POSTs the demo candidates to `/api/v1/ingest/candidates`, drives the live
qualification funnel, runs one learning cycle, and prints every count plus a per-table
row count. It exits non-zero with a named error when the API is unreachable.

## Run the product site

Build the site, then serve the whole product from one process at one origin:

    cd frontend && npm run build
    cd .. && .venv/bin/uvicorn api.app:app --port 8000

Open http://localhost:8000. The FastAPI app mounts `frontend/dist`, so there is no
CORS problem and no second process.

For development, run the API and the vite server with its `/api` proxy:

    .venv/bin/uvicorn api.app:app --port 8000
    cd frontend && npm run dev

Open http://localhost:5173. The screens use hash routing, so `#/map`, `#/leads`,
`#/qualify`, `#/ops`, `#/model`, `#/data` and `#/partners` each load straight from a
URL.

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
