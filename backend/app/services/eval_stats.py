"""Small-sample statistics for the held-out evaluation.

Exact or closed-form methods only: they need no random seed, so re-analysing a stored run always
gives the same numbers. The tests treat held-out scenes as independent samples of a scene family.
"""

from __future__ import annotations

from math import sqrt

from scipy.stats import binomtest

CONFIDENCE = 0.95
_Z = 1.959963984540054  # two-sided 95 % normal quantile

METHODS = {
    "confidence": CONFIDENCE,
    "success_interval": "Wilson score interval per variant",
    "success_test": "exact two-sided McNemar test on scenes where only one of the two variants succeeded",
    "effort_test": "exact two-sided sign test on kinematic evaluations over scenes both solved, ties dropped",
    "caveat": "p-values are not corrected for multiple comparisons; a large p-value is not evidence of equality",
}


def wilson_interval(successes: int, n: int) -> list[float] | None:
    """95 % Wilson score interval for a proportion; None without observations."""
    if not 0 <= successes <= n:
        raise ValueError(f"successes must be within 0..{n}, got {successes}")
    if n == 0:
        return None
    p, z2 = successes / n, _Z**2
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = _Z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    # The bounds are exactly 0 and 1 at the extremes; avoid reporting rounding residue there.
    return [0.0 if successes == 0 else centre - half, 1.0 if successes == n else centre + half]


def exact_paired_p(wins: int, losses: int) -> float | None:
    """Two-sided exact binomial p-value that wins and losses are equally likely.

    This is McNemar's exact test for discordant successes and the sign test for paired differences.
    None when every pair is tied: such data cannot be tested, which is not the same as p = 1.
    """
    if wins < 0 or losses < 0:
        raise ValueError("wins and losses must be non-negative")
    if wins + losses == 0:
        return None
    return float(binomtest(wins, wins + losses, 0.5).pvalue)
