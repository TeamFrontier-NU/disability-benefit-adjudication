"""The built-in evaluation: random assignment inside the product, and the statistics the oversight page shows.

Two random draws, both from a hash of the case id (so they are reproducible and cannot be picked by anyone):

1. Blind review (default 10% of cases). The examiner decides with the AI panel hidden, then the AI result is
   shown and both answers are kept. Comparing blind cases with assisted cases is a running randomized
   experiment: the same human-only vs. human + AI comparison as our participant study, on real workload.
2. Second-examiner audit (default 20% of signed fast-track decisions). A second examiner checks the decision.
   The share they agree with estimates the fast track's precision; the claim is that it stays at or above 95%.
"""
from __future__ import annotations

import hashlib
import math
import statistics

from fasttrack.metrics import wilson


def _u(salt: str, key: str) -> float:
    return int(hashlib.sha256(f"{salt}|{key}".encode()).hexdigest()[:12], 16) / 16 ** 12


def arm_for(case_id: str, salt: str, blind_share: float) -> str:
    return "blind" if _u(salt, "arm|" + case_id) < blind_share else "assisted"


def picked_for_audit(decision_id: int, salt: str, audit_share: float) -> bool:
    return _u(salt, f"audit|{decision_id}") < audit_share


def newcombe(k1, n1, k2, n2, z=1.96):
    """Difference p1 - p2 with Newcombe's hybrid score interval (method 10)."""
    if not n1 or not n2:
        return (float("nan"),) * 3
    p1, l1, u1 = wilson(k1, n1, z)
    p2, l2, u2 = wilson(k2, n2, z)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def log_time_ratio(a: list[float], b: list[float]):
    """Ratio of geometric mean times a/b with a Welch 95% interval. None if too few observations."""
    a = [math.log(x) for x in a if x and x > 0]
    b = [math.log(x) for x in b if x and x > 0]
    if len(a) < 2 or len(b) < 2:
        return None
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    df = (va / len(a) + vb / len(b)) ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
    t = _t975(df)
    d = ma - mb
    return math.exp(d), math.exp(d - t * se), math.exp(d + t * se)


def _t975(df: float) -> float:
    table = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23,
             12: 2.18, 15: 2.13, 20: 2.09, 25: 2.06, 30: 2.04, 40: 2.02, 60: 2.00, 120: 1.98}
    for k in sorted(table):
        if df <= k:
            return table[k]
    return 1.96


def pct(x):
    return "n/a" if x != x else f"{x:.0%}"


def ci_text(k, n):
    if not n:
        return "no data yet"
    p, lo, hi = wilson(k, n)
    return f"{k}/{n} = {p:.0%} (95% CI {lo:.0%} to {hi:.0%})"
