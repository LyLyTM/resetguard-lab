"""Ten exact tables for resetguard-lab.  Run: python3 -m benchmarks.run"""

from fractions import Fraction

from resetguard.core import (
    CANON, Scenario, best_lead, capacity_with_overhead, dp_optimal_cost,
    exact_reuse_needed, expected_cost_early, expected_waste,
    fixed_lead_cost_dp_world, is_late, latency_early, latency_exact,
    latency_full, lead_needed, match_prob, mean_latency, outcome_cost,
    prepared_blocks, q_threshold, two_reset_best, two_reset_equal_split,
    usable_slack,
)


def f(x) -> str:
    return f"{float(x):.4f}" if isinstance(x, Fraction) else str(x)


def table1() -> None:
    sc = CANON
    print("== 1. Canonical scenario: average budget met, tail stalls ==")
    print(f"period={sc.period} live={sc.live} slack={sc.slack} reset={sc.reset} "
          f"exact_reuse={sc.exact_reuse} remaining={sc.remaining} "
          f"lead_needed={lead_needed(sc)}")
    for name, lat in [("full recompute", latency_full(sc)),
                      ("exact only", latency_exact(sc)),
                      ("early complete+match", latency_early(sc, lead_needed(sc), True)),
                      ("early complete+mismatch", latency_early(sc, lead_needed(sc), False))]:
        print(f"  {name:26s} latency={lat:3d} late={is_late(sc, lat)}")
    for cycle in (4, 8, 16):
        print(f"  cycle={cycle:2d} mean exact={f(mean_latency(sc, cycle))} "
              f"mean full={f(mean_latency(sc, cycle, 'full'))} "
              f"tail exact={latency_exact(sc)} deadline={sc.period}")


def table2() -> None:
    sc = CANON
    print("== 2. Lead sweep: all-or-nothing cliff vs partial credit ==")
    for lead in range(0, 8):
        aon = latency_early(sc, lead, True, "all_or_nothing")
        part = latency_early(sc, lead, True, "partial")
        print(f"  lead={lead} prepared={prepared_blocks(sc, lead):2d} "
              f"all-or-nothing={aon:3d} partial={part:3d} "
              f"waste(q=1)={f(expected_waste(sc, lead, Fraction(1)))}")


def table3() -> None:
    sc = CANON
    print("== 3. Match probability q: expected cost and waste (lead=4) ==")
    exact = outcome_cost(sc, latency_exact(sc))
    print(f"  exact-only cost={f(exact)}  q_threshold={f(q_threshold(sc))}")
    for q in [Fraction(0), Fraction(1, 4), Fraction(1, 2),
              Fraction(3, 4), Fraction(9, 10), Fraction(1)]:
        print(f"  q={f(q)} cost={f(expected_cost_early(sc, 4, q))} "
              f"waste={f(expected_waste(sc, 4, q))}")


def table4() -> None:
    sc = CANON
    print("== 4. Hazard: longer lead = more capacity but staler prediction ==")
    for hazard in [Fraction(0), Fraction(1, 20), Fraction(1, 10),
                   Fraction(1, 5), Fraction(1, 3), Fraction(1, 2)]:
        lead, cost = best_lead(sc, hazard, max_lead=12)
        print(f"  hazard={f(hazard)} best_lead={lead} cost={f(cost)} "
              f"q(lead)={f(match_prob(lead, hazard))} "
              f"cost(lead=4)={f(expected_cost_early(sc, 4, match_prob(4, hazard)))} "
              f"cost(lead=8)={f(expected_cost_early(sc, 8, match_prob(8, hazard)))}")


def table5() -> None:
    print("== 5. Exact reuse and slack thresholds ==")
    for reuse in range(0, 19, 3):
        sc = Scenario(exact_reuse=reuse)
        print(f"  exact_reuse={reuse:2d} remaining={sc.remaining:2d} "
              f"exact_latency={latency_exact(sc):3d} lead_needed={lead_needed(sc)}")
    for lead in range(0, 7):
        print(f"  lead={lead} exact_reuse_needed={exact_reuse_needed(CANON, lead)}")
    for live in range(2, 9):
        sc = Scenario(live=live)
        print(f"  live={live} slack={sc.slack} lead_needed={lead_needed(sc)}")


def table6() -> None:
    sc = CANON
    print("== 6. Block granularity and resume overhead fragment slack ==")
    for block in range(1, 7):
        cap = usable_slack(sc.slack, block)
        print(f"  block={block} usable_slack/period={cap} "
              f"lead_needed={lead_needed(sc, cap)}")
    for overhead in range(0, 5):
        cap = capacity_with_overhead(sc.slack, overhead)
        print(f"  overhead={overhead} capacity/period={cap} "
              f"lead_needed={lead_needed(sc, cap)}")


def table7() -> None:
    sc = CANON
    print("== 7. DP optimal scheduling vs fixed lead (hazard world) ==")
    for hazard in [Fraction(0), Fraction(1, 20), Fraction(1, 10),
                   Fraction(1, 5), Fraction(1, 3)]:
        dp = dp_optimal_cost(sc, horizon=8, hazard=hazard)
        fixed = {lead: fixed_lead_cost_dp_world(sc, 8, lead, hazard)
                 for lead in range(0, 9)}
        best_fixed_lead = min(fixed, key=fixed.get)
        print(f"  hazard={f(hazard)} DP={f(dp)} exact-only={f(fixed[0])} "
              f"best_fixed lead={best_fixed_lead} cost={f(fixed[best_fixed_lead])} "
              f"fixed4={f(fixed[4])} fixed8={f(fixed[8])}")


def table8() -> None:
    sc = CANON
    print("== 8. Borrowing from live decisions (sacrifice to complete) ==")
    for horizon in (2, 3, 4, 8):
        row = []
        for borrow in (0, 1, 2, 3, 6):
            row.append(f"borrow<={borrow}:"
                       f"{f(dp_optimal_cost(sc, horizon, Fraction(1, 10), borrow_max=borrow))}")
        print(f"  horizon={horizon} " + " ".join(row))


def table9() -> None:
    print("== 9. Two resets, one slack pool: equal split vs concentration ==")
    total = equal_worse = 0
    for capacity in range(0, 25):
        for need_a in range(1, 13):
            for need_b in range(1, 13):
                total += 1
                best, a, b = two_reset_best(capacity, need_a, need_b)
                if two_reset_equal_split(capacity, need_a, need_b) < best:
                    equal_worse += 1
    print(f"  census {total} (capacity, need_a, need_b): equal split strictly "
          f"worse in {equal_worse} ({f(Fraction(equal_worse, total))})")
    for capacity, na, nb in [(12, 8, 8), (16, 8, 8), (12, 6, 10), (20, 12, 12)]:
        best, a, b = two_reset_best(capacity, na, nb)
        print(f"  capacity={capacity} needs=({na},{nb}) best={best} alloc=({a},{b}) "
              f"equal={two_reset_equal_split(capacity, na, nb)}")


def table10() -> None:
    print("== 10. Census: when does Early beat Exact-only? ==")
    total = early_wins = cliff = 0
    for period in (6, 8, 10):
        for live in range(2, period):
            for reset in (6, 12, 18, 24):
                for reuse in (0, reset // 3, 2 * reset // 3):
                    sc = Scenario(period=period, live=live, reset=reset,
                                  exact_reuse=reuse)
                    for hazard in [Fraction(0), Fraction(1, 10), Fraction(1, 4)]:
                        total += 1
                        lead, cost = best_lead(sc, hazard, max_lead=10)
                        exact = outcome_cost(sc, latency_exact(sc))
                        if cost < exact:
                            early_wins += 1
                        # cliff: one period short of complete is pure waste
                        need = lead_needed(sc)
                        if need and need >= 1:
                            short = expected_cost_early(
                                sc, need - 1, match_prob(need - 1, hazard))
                            if short > exact:
                                cliff += 1
    print(f"  census {total} scenarios: best-lead Early strictly beats "
          f"Exact-only in {early_wins} ({f(Fraction(early_wins, total))}); "
          f"one-period-short lead is strictly worse than Exact-only in "
          f"{cliff} ({f(Fraction(cliff, total))})")
    # activation cost sweep
    for act in range(0, 7):
        sc = Scenario(activation=act)
        print(f"  activation={act} early latency={latency_early(sc, 4, True)} "
              f"late={is_late(sc, latency_early(sc, 4, True))}")


if __name__ == "__main__":
    for table in (table1, table2, table3, table4, table5,
                  table6, table7, table8, table9, table10):
        table()
