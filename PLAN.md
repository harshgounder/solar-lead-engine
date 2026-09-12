# PLAN

What this product is, what goes in this repository, and the order of work.
One page, because the point of this repository is that it stays small.

## The product in one paragraph

An EPC installer pays about 515 rupees to work one lead, and about 2 percent of
leads become sales. A 100 kW commercial roof is worth roughly 16,000 to 26,000
rupees per lead in expectation. A 3 kW house is worth minus 31, because a house
buys 3 kW no matter how big its roof is. So the product finds both kinds of roof
from open data, scores physical feasibility and financial readiness on separate
axes, blocks the leads that are bright but unfinanceable, and prices itself on
funded outcomes rather than on volume.

## What may live in this repository

    allowed      application code, the one data file it ships, the page, tests,
                 and the documents needed to run or extend it
    not allowed  research corpora, idea banks, vendored third-party trees,
                 generated inventory or evidence files, audit ledgers, compiled
                 artefacts, populated .env files

    the rule       one fact, one home. A generated file is never committed, it is
                   rebuilt by a command. A stub is never committed, it is a line
                   in the task queue below.

The previous iteration of this work reached 335 files with four research corpora
and five documents that each restated the same counts. The cause was not haste,
it was admitting research into the product repository. That is the specific
mistake this section exists to prevent.

## The business model, decided on computed numbers

    commercial EPC        pays per qualified lead, 3,000 to 5,000 rupees, and
                          per funded customer, 25,000 to 50,000 rupees
    lender or NBFC        pays per pre-qualified financeable borrower, priced
                          against a loan ticket near 5.1 million at 80 percent
                          loan to value
    homeowner             never pays. The homeowner-facing tool is a funnel and a
                          neighbourhood-proof device, and it feeds the referral
                          channel, which is the only residential channel the
                          arithmetic supports

Residential cost-per-lead is not a business. That is a computed result from the
48-cell limits matrix in our earlier work, not an opinion, and the pitch must not
claim otherwise.

## The graft map

Depth from our earlier work onto the breadth of the upstream base, in order.
Each row names the seam it enters.

    g1  the placement engine replaces the generation formula in
        backend/app/engines/solar_engine.py. Row pitch, ground coverage ratio,
        tilt sweep, and two plausibility gates that refuse impossible numbers.
    g2  the limits matrix enters the scoring path, so a lead can be dropped for
        economics rather than only for affordability.
    g3  the calibrated gate replaces the fixed thresholds in
        backend/app/models/schemas.py and the financing engine, with an
        evaluation set that makes its coverage measurable.
    g4  an evidence field on every number the API returns: basis, and source.
    g5  the minimal-question rule enters the WhatsApp flow, so an unviable lead
        is dropped in two or three exchanges rather than eight.
    g6  a queueing guardrail enters the partner engine: utilisation and backlog,
        the formal definition of a lead that is being sat on.
    g7  the learner gets a held-out split, so its feature importance means
        something.

## The order of work

    1  the four defect fixes and the README: t1 to t5 in PROVENANCE.md
    2  graft g1, g2, g3. These three are what the product is for.
    3  graft g4 and g2's display surface: the evidence card.
    4  the public page: a roof in, an offer out, with the coverage statement
       rendered as a sentence and the blocked case visible
    5  grafts g5, g6, g7
    6  deployment, one origin, a volume for the database

Deliberately out of scope: imagery pipelines, the guerrilla layer, survival
models, cluster heatmaps, multi-tenant billing, and the idea bank.

## What we can connect today, with no keys and no paid accounts

    NASA POWER          irradiance, no authentication, already the sourced input
    OpenStreetMap       building footprints through Overpass
    public tariff orders and scheme rules
    the local API       forty routes, runs from a cold clone
    WhatsApp            the console adapter, which exercises the real code path

Not available today: payments, live WhatsApp sending, commercial imagery, and any
credit bureau signal, which is not permissible for this purpose.
