# ADOPTION VERIFICATION

The six files copied from `~/hackx-solar` at commit `4ceeca7` were checked twice:
once as bytes, once as behaviour. This file records both, because "we copied it"
is not evidence and "the tests pass" is not the same claim.

## Check 1, bytes

Every adopted file was hashed in the source repository and in this one, and the
hashes match. The source blob hashes are recorded in PROVENANCE.md.

    core/placement.py       IDENTICAL to scripts/placement-engine.py
    core/conformal.py       IDENTICAL to src/solar_conformal.py
    core/limits.py          IDENTICAL to scripts/lead-limits-matrix.py
    tools/falsify_precision.py  IDENTICAL to scripts/falsify-precision-claim.py
    tools/textrules.py      IDENTICAL to scripts/textrules.py
    tests/test_conformal.py IDENTICAL to tests/test_solar_conformal.py

## Check 2, behaviour

Both copies were loaded side by side in one process, under different module
names, and called with identical inputs. Every comparison must return the same
value. This is the check that catches a copy that arrived with a different
constant, a shadowed helper, or a stale import.

    core/placement.py
      solar_declination(1, 80, 172, 355)                    identical
      solar_position(26.9124 and 19.0 lat, three days/hours) identical
      incidence_cos(26.9124, 172, 12, 25, 180)              identical
      daily_tilted_insolation(26.9124, 172, 25, 180, ...)   identical
      yield_surface(26.9124, 5.4355, 4.8989, 2.0225)        identical
      gcr_at_tilt(25.0)                                     identical
      row_pitch(25.0, 0.4)                                  identical
      cfa(3.0) and cfa(5.0)                                 identical
      economics at 3, 100 and 250 kW, both segments          identical
      ascii_map on an 8 by 8 grid                           identical

    core/conformal.py
      nonconformity(p, y)                                   identical
      conformal_calibrate at alpha 0.05 and 0.10            identical
      conformal_calibrate with n below the quantile         both return inf
      conformal_gate, with and without sigma_thr            identical
      three_way_gate on a real calibration set              identical
      deployable_gate                                       identical
      metrics_panel, excluding the provenance block         identical
      export then load round trip                           identical

      The provenance block is excluded from the comparison on purpose: it carries
      the git sha and today's date, which are expected to differ between two
      repositories. Everything else in the panel matches.

    core/limits.py
      funnel_product on every tier that exists               identical
      value_of_deal at 3 and 100 kW                          identical
      max_net_per_dispatch at 2.1 percent and 1200 per visit  identical

## Check 3, what the differential found wrong with the adoption

One real defect, and it is not a copying error. It is a property the adopted file
had all along:

    core/limits.py runs as a script when it is imported. It has no
    `if __name__ == "__main__":` guard, and at line 27 it calls `os.makedirs(OUT)`
    at module level, then writes a CSV and prints a 48-row table. So
    `import core.limits` creates a directory, writes a file, and prints to stdout.

    Measured: loading it created `results/limits/lead-limits-matrix.csv` in this
    repository, and rewrote the same file in `~/hackx-solar`. That rewrite was
    byte-identical to the committed version, so nothing was damaged, but the
    behaviour is wrong for a module that ARCHITECTURE.md places in `core`, where
    the rule is no IO.

    Fix owed: wrap the report body in a function and guard it. Recorded as d9 and
    queued as t11. `core/placement.py` is already guarded correctly;
    `core/conformal.py` has no module-level side effect, only an unneeded absence
    of a guard.

## Check 4, the constants that now exist twice

Found while writing brief 0002, confirmed by reading the values:

    performance ratio   0.80 in core/placement.py, 0.86 in the base engines
    cost per kW         64000 in core/placement.py, 55000 in the base default
    specific yield      1500 in core/limits.py, labelled ASSUMPTION, against
                        1418.63 which the base provider now returns at Jaipur

Brief 0002 asks the delegate to tabulate these in docs/CONSTANTS-AUDIT.md without
changing any value. The decision on which value wins belongs to the reviewer,
because each one moves a number a customer would see.

## Reproducing any of this

The differential is a single script, run from a shell with numpy available, that
loads six modules by path and compares return values. It is deliberately not kept
in this repository: it points at the source repository, which is not a dependency
of this one, and a check that cannot run here is not a check. To reproduce, load
both files with `importlib.util.spec_from_file_location` and compare.
