# CONTINUATION

Entry point for a fresh window. Read this first, then verify the claims against
disk rather than trusting this file.

## 1. What this repo is

Product: a solar lead qualification engine for commercial and SME rooftop.
Physics and finance scored on two axes, with the leads that are bright but
unfinanceable held back and said so in words. Base was cloned from
github.com/arkadeepnag/HackX by the owner's permission; PROVENANCE.md records
the origin, the upstream commit e88d31758e4a5fc72957dcf3db63f25e51a84289, the
permission, and the six inherited defects by name.

Repo: github.com/harshgounder/solar-lead-engine, PRIVATE. Never flip any repo
public without the user naming that repo and "public" in the same instruction.

State: HEAD 3d69a9f, 84 files, branch main, local equals remote.

## 2. Hard rules

- ALL source code is written by the opencode CLI. Hermes writes briefs, audits
  diffs, runs the tests, and commits. Docs and briefs are Hermes territory.
- Planning: Hermes writes plans only when asked. No solo starts.
- Small batches. Land one item verified and pushed, then stop and list the queue.
- No em dashes. No AI-tell words. This holds in code comments and strings too.
- Never delete a file without per-item approval. Destructive items go on a
  numbered YOUR-CALL list.
- Containment: product repo stays around 40 files. Research corpora live in a
  separate repo. One number, one home. Generated files are not tracked.

## 3. What has landed

- the repo, private, with PROVENANCE.md, PLAN.md and .gitignore as the first commit
- a security fix: the upstream .env.example carried a literal RAAH_API_KEY that
  guards every endpoint except /health and /docs. The value was removed before
  the first commit and is absent from all history. The upstream owner should
  rotate it; it is public in his repo.
- 33 .pyc files and a stray zip are no longer tracked (nothing deleted from disk)
- docs/BRIEF-0001-physics-units.md, committed, which is the first opencode job

## 4. What is running

opencode session on BRIEF-0001: fix the discovery path's unit defects. Three
named files may change (solar_engine.py, solar_resource.py, ingest_engine.py)
plus a new backend/tests/test_physics_units.py with cases G1 to G6. Verify on
landing: read the full diff, run the four acceptance commands, then plant a
0.001 mutation in a scratch copy and confirm G1 goes red. Nothing is committed
from a delegate without that.

## 5. The inherited defects, all six named in PROVENANCE.md

d1 generation formula 1000x too small (solar_engine.py, the /1000 at the end)
d2 provider specific yield double-counts module efficiency, 5x too small
d3 PVGIS E_d is a daily value stored as an annual one
d4 the provider emits a key no consumer reads, so both paths silently take a
   hardcoded 1450 fallback
d5 understand.py, a dead second physics implementation with the same defect,
   imported by nothing
d6 no magnitude test anywhere in the 37-test suite, which is why none of it
   was caught

## 6. The transport map, from the full read of ~/lunar-tie-r0

r0 is 17 modules, 196 of 196 tests green, built gate-first with opencode writing
all source and Hermes running all verification. HEAD 967a108, 84 tracked files.
Read in full: every module, PROGRESS-LOG, 5 of 6 tickets, all 198 test functions.

Lift these, in value order:
  1  conformal.py three-way gate (ACCEPT/ABSTAIN/REJECT) plus the tier-stamped
     metrics panel. This is our DISPATCH/REVIEW/DROP, done better.
  2  pipeline.py's holdout split: calibrate on even-index residuals, gate on
     odd. Documented in code as "a gate cannot fail on its own training quantile".
  3  coverage.py ANMS uniform selection: which roofs to visit on one field trip.
     Sprawl beats score by design.
  4  photometric.py rank transform and ratio normalization: shading, and the
     dark-roof versus shadow problem, gain and offset invariant.
  5  masking.py triple mask with the anti-latch minority rule for shadows.
  6  subpixel.py phase correlation with the shift-invariant SNR gate.
  7  resample.py cross-GSD matching for 20x to 320x scale gaps.
  8  the provenance ladder, stamped per record in code.
  9  spice_angles.py: incidence from geometry by ilumin and subpnt, never assumed.
  10 the gate loop itself, and the six documented lie-hunt catches.

Reference only, no code anywhere in our repos: quad-hash and its unrun A1
experiment, LeJEPA/SIGReg, GaussianImage, Keypt2Subpx. LeJEPA is NOT in r0; it
lives in ~/sih-2026 (GRAND-BUILD-PLAN-v2.md, ideas/IDEATION-DEEP-01) and was
verified in r6 as literature.

## 7. Three numbers that size our work

n1 A finite conformal threshold needs n_cal >= 19 at alpha 0.05, or >= 9 at
   alpha 0.10. With 20 labelled records the gate returns q_hat = inf and accepts
   everything. Target for the evaluation set: about 38 labelled leads at 0.05.
n2 min_distance beats the target count in ANMS. That parameter is the corridor
   width for a field trip.
n3 a validity metric must be invariant to the nuisance parameter, or it rejects
   correct work.

## 8. Open decisions, all the user's

- the product name. Repo still carries RAAH_* env prefixes, the Prabha UI string,
  raah.db and the raah-backend service name. Two candidates were offered, Solvra
  and Dach, or the user supplies one. The rename is BRIEF-0002.
- the business model. Recommendation on the table: B2B2C priced on funded
  outcomes, per qualified commercial lead plus per funded customer. The
  arithmetic is in PLAN.md and section 3 of the earlier plan.
- the frontend and the fin page. Explicitly deferred by the user, untouched.
- the license. None chosen, repo stays private until one is.
- whether the 11:00 final pitch on 2026-09-12 was still live.

## 9. Verify, do not trust

```
cd ~/solar-lead-engine
git log --oneline -3          # expect 3d69a9f at the top
git ls-remote --heads origin refs/heads/main   # must equal git rev-parse HEAD
git ls-files | wc -l          # 84
git grep -c "5-jsnI0" $(git rev-list --all) || true   # must be 0
cd backend && python3 scripts/check_data.py
```
