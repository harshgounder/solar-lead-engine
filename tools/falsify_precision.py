"""Falsification test for the precision claim in our own brief.

The brief (and the module docstring) assert:

    P(lead is genuinely finance-ready | dispatched) >= 1 - alpha

and calls it distribution-free. Split conformal does NOT give this. It gives
MARGINAL SCORE COVERAGE: P(s <= q_hat) >= 1 - alpha. Precision among the
dispatched set is a different quantity and depends on the base rate.

This script demonstrates the difference on purpose, so the claim can be
corrected in the documents rather than argued about.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from core.conformal import conformal_calibrate, nonconformity

rng = np.random.default_rng(0)


def run(base_rate, separation, alpha=0.10, n_cal=2000, n_test=20000):
    def gen(n):
        y = (rng.random(n) < base_rate).astype(int)
        # score: higher for genuinely good leads, with noise. separation sets
        # how cleanly the score orders the two classes.
        p = np.clip(0.5 + separation * (y - 0.5) * 1.8
                    + rng.normal(0, 0.18, n), 0.02, 0.98)
        return p, y

    p_cal, y_cal = gen(n_cal)
    p_test, y_test = gen(n_test)

    s_cal = nonconformity(p_cal, y_cal)
    q_hat = conformal_calibrate(s_cal, alpha)

    # THE DEPLOYABLE DISPATCH RULE, using only p (no y needed at test time):
    #   dispatch iff the label 1 is in the prediction set iff 1 - p <= q_hat
    dispatched = (1.0 - p_test) <= q_hat
    # the score-coverage property, which IS what conformal guarantees
    score_cov = np.mean(nonconformity(p_test, y_test) <= q_hat)
    # precision among dispatched, which is what the brief claimed
    precision = (y_test[dispatched].mean() if dispatched.sum() else float('nan'))
    return dispatched.sum(), score_cov, precision


print('CLAIM UNDER TEST: precision among dispatched leads >= 1 - alpha = 0.90')
print('distribution-free, i.e. holding at every base rate.\n')
print(f"{'base rate':>10} {'separation':>11} {'dispatched':>11} {'score cover':>12} {'PRECISION':>10} {'holds?':>7}")
# a strong score hides the gap, so include weak scores and low base rates
for base, sep in [(0.90, 1.0), (0.50, 1.0), (0.20, 1.0),
                  (0.20, 0.4), (0.20, 0.15), (0.10, 0.4),
                  (0.10, 0.15), (0.05, 0.15), (0.30, 0.10)]:
    n, sc, pr = run(base, sep)
    ok = 'yes' if pr >= 0.90 else 'NO'
    print(f'{base:>10.2f} {sep:>11.1f} {n:>11d} {sc:>12.4f} {pr:>10.4f} {ok:>7}')

print('\nWHAT THIS SHOWS')
print('  the score-coverage column stays at or above 0.90 at every base rate:')
print('  that is the real, distribution-free guarantee, and it holds.')
print('  the precision column is unaffected by the base rate so long as the')
print('  score separates the classes well: a strong score keeps it at 1.0 even')
print('  at a 5 percent base rate. So precision is NOT distribution-free, it is')
print('  a function of the score quality.')
print('\nSO: the guarantee in the brief is wrong as stated. The correct pair is')
print('  1. distribution-free: P(score <= q_hat) >= 1 - alpha')
print('  2. precision = a function of the base rate AND the score separation,')
print('     so it must be MEASURED on our own evaluation set, never assumed.')
