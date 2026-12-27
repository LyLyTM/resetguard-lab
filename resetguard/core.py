"""Exact small model of preparing a context reset ahead of demand.

Inspired only by the abstract of ResetGuard (arXiv:2612.38133).  This lab
does not reproduce the paper's system or numbers; it formalises the
mechanism -- Exact feature reuse, Early preparation of a deterministic
reset prefix in isolated future KV state, resumption between blocks, and
activation only for a complete plan matching the reset request -- in exact
rational arithmetic (``Fraction``, standard library only).

Time is discrete ticks.  One worker serves a live decision every ``period``
ticks; the live decision itself needs ``live`` ticks, leaving
``slack = period - live`` idle ticks per period.  A reset needs ``reset``
blocks of reconstruction (one tick each).  Exact reuse by observation
identity saves ``exact_reuse`` blocks, so the work that remains is
``remaining = reset - exact_reuse``.  Early preparation may spend slack
ticks in the periods before the reset building the predicted prefix.

Activation semantics matter and both are modelled:

* ``all_or_nothing`` (the abstract's rule): only a *complete* prepared
  plan matching the request activates; a partial plan is discarded and
  the remaining work is done at reset time.
* ``partial`` (counterfactual): prepared blocks are credited and only
  the unprepared remainder is done at reset time.

A prediction matches with probability ``q``; with a per-period change
hazard ``p``, a prediction made ``lead`` periods ahead matches with
``q = (1 - p) ** lead``.  Costs combine a late penalty per late decision,
an excess penalty per tick past the deadline, and a preparation cost per
tick spent preparing (opportunity/energy), all exact ``Fraction``.
"""

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import ceil


@dataclass(frozen=True)
class Scenario:
    period: int = 8        # decision period / deadline, ticks
    live: int = 5          # live decision work, ticks
    reset: int = 18        # reset prefix blocks, one tick each
    exact_reuse: int = 6   # blocks saved by Exact identity reuse
    activation: int = 0    # ticks to activate a complete prepared plan

    @property
    def slack(self) -> int:
        return self.period - self.live

    @property
    def remaining(self) -> int:
        return self.reset - self.exact_reuse


CANON = Scenario()


def latency_full(sc: Scenario = CANON) -> int:
    """Reset-period latency with full recomputation (no Exact, no Early)."""
    return sc.live + sc.reset


def latency_exact(sc: Scenario = CANON) -> int:
    """Reset-period latency with Exact reuse only."""
    return sc.live + sc.remaining


def prepared_blocks(sc: Scenario, lead: int, per_period: int | None = None) -> int:
    """Blocks prepared using ``lead`` periods of slack (capped at need)."""
    cap = sc.slack if per_period is None else per_period
    return min(sc.remaining, lead * cap)


def lead_needed(sc: Scenario = CANON, per_period: int | None = None) -> int | None:
    """Smallest lead whose slack capacity completes the plan, or None."""
    cap = sc.slack if per_period is None else per_period
    if sc.remaining <= 0:
        return 0
    if cap <= 0:
        return None
    return ceil(sc.remaining / cap)


def latency_early(
    sc: Scenario = CANON,
    lead: int = 0,
    match: bool = True,
    semantics: str = "all_or_nothing",
    per_period: int | None = None,
    mismatch_loses_exact: bool = False,
) -> int:
    """Reset-period latency for Early preparation with the given lead."""
    prep = prepared_blocks(sc, lead, per_period)
    if match and prep >= sc.remaining:
        return sc.live + sc.activation
    if match and semantics == "partial":
        return sc.live + (sc.remaining - prep)
    if not match and mismatch_loses_exact:
        return sc.live + sc.reset
    return sc.live + sc.remaining


def is_late(sc: Scenario, latency: int) -> bool:
    return latency > sc.period


def excess(sc: Scenario, latency: int) -> int:
    return max(0, latency - sc.period)


def outcome_cost(
    sc: Scenario,
    latency: int,
    late_penalty: Fraction = Fraction(10),
    excess_penalty: Fraction = Fraction(1),
) -> Fraction:
    return late_penalty * is_late(sc, latency) + excess_penalty * excess(sc, latency)


def expected_cost_early(
    sc: Scenario = CANON,
    lead: int = 0,
    q: Fraction = Fraction(1),
    semantics: str = "all_or_nothing",
    prep_cost: Fraction = Fraction(1, 4),
    late_penalty: Fraction = Fraction(10),
    excess_penalty: Fraction = Fraction(1),
    per_period: int | None = None,
) -> Fraction:
    """Expected total cost: outcome cost plus preparation spend."""
    prep = prepared_blocks(sc, lead, per_period)
    c_match = outcome_cost(
        sc, latency_early(sc, lead, True, semantics, per_period),
        late_penalty, excess_penalty)
    c_miss = outcome_cost(
        sc, latency_early(sc, lead, False, semantics, per_period),
        late_penalty, excess_penalty)
    return q * c_match + (1 - q) * c_miss + prep_cost * prep


def expected_waste(
    sc: Scenario = CANON, lead: int = 0, q: Fraction = Fraction(1),
    semantics: str = "all_or_nothing",
) -> Fraction:
    """Expected prepared ticks that end up discarded."""
    prep = prepared_blocks(sc, lead)
    if semantics == "partial":
        return (1 - q) * prep
    activated = prep >= sc.remaining
    return prep * (1 - q) if activated else Fraction(prep)


def match_prob(lead: int, hazard: Fraction) -> Fraction:
    """Prediction made ``lead`` periods ahead survives each period."""
    return (1 - hazard) ** lead


def best_lead(
    sc: Scenario = CANON,
    hazard: Fraction = Fraction(1, 10),
    max_lead: int = 12,
    **kw,
) -> tuple[int, Fraction]:
    """Lead minimising expected cost under a per-period change hazard."""
    best = None
    for lead in range(max_lead + 1):
        cost = expected_cost_early(sc, lead, match_prob(lead, hazard), **kw)
        if best is None or cost < best[1]:
            best = (lead, cost)
    return best


def q_threshold(
    sc: Scenario = CANON,
    lead: int | None = None,
    prep_cost: Fraction = Fraction(1, 4),
    late_penalty: Fraction = Fraction(10),
    excess_penalty: Fraction = Fraction(1),
) -> Fraction | None:
    """Match probability above which Early (complete plan) beats Exact-only.

    Exact linear solve: cost_early(q) is affine in q.  Returns None when
    Early cannot beat Exact-only for any q in [0, 1].
    """
    if lead is None:
        lead = lead_needed(sc)
        if lead is None:
            return None
    prep = prepared_blocks(sc, lead)
    if prep < sc.remaining:
        return None  # incomplete plan never activates: pure waste
    c_exact = outcome_cost(sc, latency_exact(sc), late_penalty, excess_penalty)
    c_match = outcome_cost(sc, sc.live + sc.activation, late_penalty, excess_penalty)
    c_miss = c_exact
    # q*c_match + (1-q)*c_miss + prep_cost*prep < c_exact
    gain = c_miss - c_match
    if gain <= 0:
        return None
    return prep_cost * prep / gain


def mean_latency(sc: Scenario, cycle: int, mode: str = "exact") -> Fraction:
    """Mean decision latency over a cycle with one reset per ``cycle``."""
    if mode == "full":
        extra = sc.reset
    elif mode == "exact":
        extra = sc.remaining
    elif mode == "early":
        extra = sc.activation
    else:
        raise ValueError(mode)
    return Fraction(sc.live) + Fraction(extra, cycle)


def usable_slack(slack: int, block: int) -> int:
    """Slack usable per period when preparation blocks are atomic.

    Preparation resumes between blocks, so a block of ``block`` ticks
    must fit inside one period's slack; leftover fragments are wasted.
    """
    if block <= 0:
        raise ValueError(block)
    return (slack // block) * block


def capacity_with_overhead(slack: int, overhead: int) -> int:
    """Per-period preparation capacity after a resume overhead."""
    return max(0, slack - overhead)


def exact_reuse_needed(sc: Scenario, lead: int) -> int:
    """Exact-reuse blocks needed so ``lead`` periods of slack suffice."""
    return max(0, sc.reset - lead * sc.slack)


# --------------------------------------------------------------------------
# Optimal preparation scheduling by exact DP.
#
# State: (periods left before the reset, blocks already prepared for the
# current prediction).  Each period the worker chooses how many ticks to
# prepare, 0..slack+borrow_max; preparing beyond slack delays that live
# decision past its deadline (a late cost).  Between periods the request
# changes with probability ``hazard``, invalidating prepared blocks (a new
# prediction is then known and preparation can restart).  At the reset, a
# complete surviving plan activates; anything else pays the Exact-only
# outcome.  Preparation ticks cost ``prep_cost`` each.
# --------------------------------------------------------------------------

def dp_optimal_cost(
    sc: Scenario = CANON,
    horizon: int = 8,
    hazard: Fraction = Fraction(1, 10),
    prep_cost: Fraction = Fraction(1, 4),
    late_penalty: Fraction = Fraction(10),
    excess_penalty: Fraction = Fraction(1),
    borrow_max: int = 0,
) -> Fraction:
    terminal_miss = outcome_cost(sc, latency_exact(sc), late_penalty, excess_penalty)
    terminal_hit = outcome_cost(
        sc, sc.live + sc.activation, late_penalty, excess_penalty)

    @lru_cache(maxsize=None)
    def value(periods_left: int, prepared: int) -> Fraction:
        if periods_left == 0:
            return terminal_hit if prepared >= sc.remaining else terminal_miss
        best = None
        max_prep = min(sc.remaining - prepared, sc.slack + borrow_max)
        for y in range(max_prep + 1):
            cost = prep_cost * y
            if y > sc.slack:
                cost += late_penalty  # this live decision misses its deadline
            nxt = prepared + y
            cost += (1 - hazard) * value(periods_left - 1, nxt)
            cost += hazard * value(periods_left - 1, 0)
            if best is None or cost < best:
                best = cost
        return best

    return value(horizon, 0)


def fixed_lead_cost_dp_world(
    sc: Scenario = CANON,
    horizon: int = 8,
    lead: int = 4,
    hazard: Fraction = Fraction(1, 10),
    prep_cost: Fraction = Fraction(1, 4),
    late_penalty: Fraction = Fraction(10),
    excess_penalty: Fraction = Fraction(1),
) -> Fraction:
    """Cost of the fixed-lead policy inside the same hazard world as the DP.

    The policy idles until ``lead`` periods remain, then prepares a full
    slack of ticks every period (restarting after a change) until the
    plan is complete.  Evaluated by exact recursion over the same state.
    """
    terminal_miss = outcome_cost(sc, latency_exact(sc), late_penalty, excess_penalty)
    terminal_hit = outcome_cost(
        sc, sc.live + sc.activation, late_penalty, excess_penalty)

    @lru_cache(maxsize=None)
    def value(periods_left: int, prepared: int) -> Fraction:
        if periods_left == 0:
            return terminal_hit if prepared >= sc.remaining else terminal_miss
        y = 0
        if periods_left <= lead and prepared < sc.remaining:
            y = min(sc.slack, sc.remaining - prepared)
        cost = prep_cost * y
        nxt = prepared + y
        cost += (1 - hazard) * value(periods_left - 1, nxt)
        cost += hazard * value(periods_left - 1, 0)
        return cost

    return value(horizon, 0)


# --------------------------------------------------------------------------
# Two resets sharing one slack pool (contention under all-or-nothing).
# --------------------------------------------------------------------------

def two_reset_best(capacity: int, need_a: int, need_b: int) -> tuple[int, int, int]:
    """Allocate a total preparation ``capacity`` between two resets.

    Returns (activated_count, alloc_a, alloc_b) maximising activations;
    ties break toward the smaller total allocation (less waste).
    """
    best = None
    for a in range(min(capacity, need_a) + 1):
        for b in range(min(capacity - a, need_b) + 1):
            act = (a >= need_a) + (b >= need_b)
            key = (act, -(a + b))
            if best is None or key > best[0]:
                best = (key, a, b)
    return best[0][0], best[1], best[2]


def two_reset_equal_split(capacity: int, need_a: int, need_b: int) -> int:
    """Activations under a naive equal split of the slack pool."""
    a = min(need_a, capacity // 2)
    b = min(need_b, capacity - capacity // 2)
    return (a >= need_a) + (b >= need_b)
