import unittest
from fractions import Fraction

from resetguard.core import (
    CANON, Scenario, best_lead, capacity_with_overhead, dp_optimal_cost,
    exact_reuse_needed, expected_cost_early, expected_waste,
    fixed_lead_cost_dp_world, is_late, latency_early, latency_exact,
    latency_full, lead_needed, match_prob, mean_latency, outcome_cost,
    prepared_blocks, q_threshold, two_reset_best, two_reset_equal_split,
    usable_slack,
)


class TestCanonical(unittest.TestCase):
    def test_slack_and_remaining(self):
        self.assertEqual(CANON.slack, 3)
        self.assertEqual(CANON.remaining, 12)
        self.assertEqual(lead_needed(CANON), 4)

    def test_latencies(self):
        self.assertEqual(latency_full(CANON), 23)
        self.assertEqual(latency_exact(CANON), 17)
        self.assertEqual(latency_early(CANON, 4, True), 5)
        self.assertEqual(latency_early(CANON, 4, False), 17)

    def test_average_met_tail_stalls(self):
        # Mean over an 8-decision cycle is inside the period, tail is not.
        self.assertEqual(mean_latency(CANON, 8), Fraction(13, 2))
        self.assertLess(mean_latency(CANON, 8), CANON.period)
        self.assertTrue(is_late(CANON, latency_exact(CANON)))

    def test_all_or_nothing_cliff(self):
        for lead in range(4):
            self.assertEqual(latency_early(CANON, lead, True), 17)
        self.assertEqual(latency_early(CANON, 4, True), 5)
        # Partial credit would improve gradually instead.
        self.assertEqual(
            [latency_early(CANON, lead, True, "partial") for lead in range(5)],
            [17, 14, 11, 8, 5])

    def test_incomplete_plan_is_pure_waste(self):
        self.assertEqual(expected_waste(CANON, 3, Fraction(1)), 9)
        self.assertGreater(expected_cost_early(CANON, 3, Fraction(1)),
                           outcome_cost(CANON, latency_exact(CANON)))

    def test_extra_lead_beyond_complete_is_free_but_useless(self):
        self.assertEqual(prepared_blocks(CANON, 7), 12)
        self.assertEqual(latency_early(CANON, 7, True), 5)


class TestProbability(unittest.TestCase):
    def test_q_threshold_exact(self):
        # prep 12 ticks * 1/4 = 3; gain on match = 19 - 0 = 19.
        self.assertEqual(q_threshold(CANON), Fraction(3, 19))

    def test_expected_cost_endpoints(self):
        self.assertEqual(expected_cost_early(CANON, 4, Fraction(1)), 3)
        self.assertEqual(expected_cost_early(CANON, 4, Fraction(0)), 22)
        self.assertEqual(expected_waste(CANON, 4, Fraction(1, 2)), 6)

    def test_match_prob_hazard(self):
        self.assertEqual(match_prob(4, Fraction(1, 10)), Fraction(6561, 10000))
        self.assertEqual(match_prob(0, Fraction(1, 2)), 1)

    def test_best_lead_is_minimum_complete_lead(self):
        for hazard in (Fraction(1, 20), Fraction(1, 10), Fraction(1, 5)):
            lead, _ = best_lead(CANON, hazard, max_lead=12)
            self.assertEqual(lead, 4)

    def test_high_hazard_abandons_early(self):
        lead, cost = best_lead(CANON, Fraction(1, 2), max_lead=12)
        self.assertEqual(lead, 0)
        self.assertEqual(cost, outcome_cost(CANON, latency_exact(CANON)))

    def test_incomplete_lead_has_no_q_threshold(self):
        self.assertIsNone(q_threshold(CANON, lead=3))


class TestThresholds(unittest.TestCase):
    def test_exact_reuse_needed(self):
        self.assertEqual([exact_reuse_needed(CANON, lead) for lead in range(7)],
                         [18, 15, 12, 9, 6, 3, 0])

    def test_no_slack_no_early(self):
        sc = Scenario(live=8)
        self.assertIsNone(lead_needed(sc))

    def test_block_granularity_fragments_slack(self):
        self.assertEqual(usable_slack(3, 2), 2)
        self.assertEqual(lead_needed(CANON, usable_slack(3, 2)), 6)
        self.assertEqual(usable_slack(3, 4), 0)
        self.assertIsNone(lead_needed(CANON, usable_slack(3, 4)))

    def test_resume_overhead(self):
        self.assertEqual(capacity_with_overhead(3, 1), 2)
        self.assertEqual(lead_needed(CANON, capacity_with_overhead(3, 2)), 12)
        self.assertIsNone(lead_needed(CANON, capacity_with_overhead(3, 3)))

    def test_activation_cost_can_reintroduce_lateness(self):
        sc = Scenario(activation=3)
        self.assertFalse(is_late(sc, latency_early(sc, 4, True)))
        sc = Scenario(activation=4)
        self.assertTrue(is_late(sc, latency_early(sc, 4, True)))

    def test_mismatch_losing_exact_is_worse(self):
        self.assertEqual(
            latency_early(CANON, 4, False, mismatch_loses_exact=True), 23)


class TestDP(unittest.TestCase):
    def test_dp_no_hazard_matches_fixed_lead(self):
        dp = dp_optimal_cost(CANON, horizon=8, hazard=Fraction(0))
        self.assertEqual(dp, 3)
        self.assertEqual(
            fixed_lead_cost_dp_world(CANON, 8, 4, Fraction(0)), 3)

    def test_dp_beats_best_fixed_lead_under_hazard(self):
        for hazard in (Fraction(1, 20), Fraction(1, 10), Fraction(1, 5)):
            dp = dp_optimal_cost(CANON, horizon=8, hazard=hazard)
            fixed = min(fixed_lead_cost_dp_world(CANON, 8, lead, hazard)
                        for lead in range(9))
            self.assertLess(dp, fixed)

    def test_dp_never_worse_than_exact_only(self):
        for hazard in (Fraction(0), Fraction(1, 3), Fraction(1, 2)):
            dp = dp_optimal_cost(CANON, horizon=8, hazard=hazard)
            self.assertLessEqual(dp, outcome_cost(CANON, latency_exact(CANON)))

    def test_short_horizon_cannot_complete_without_borrowing(self):
        dp = dp_optimal_cost(CANON, horizon=3, hazard=Fraction(1, 10))
        self.assertEqual(dp, outcome_cost(CANON, latency_exact(CANON)))

    def test_borrowing_can_pay(self):
        no_borrow = dp_optimal_cost(CANON, horizon=3, hazard=Fraction(1, 10))
        borrow = dp_optimal_cost(CANON, horizon=3, hazard=Fraction(1, 10),
                                 borrow_max=3)
        self.assertLess(borrow, no_borrow)


class TestTwoResets(unittest.TestCase):
    def test_equal_split_activates_neither(self):
        self.assertEqual(two_reset_equal_split(12, 8, 8), 0)
        best, a, b = two_reset_best(12, 8, 8)
        self.assertEqual(best, 1)
        self.assertEqual(sorted((a, b)), [0, 8])

    def test_enough_capacity_activates_both(self):
        self.assertEqual(two_reset_best(16, 8, 8)[0], 2)
        self.assertEqual(two_reset_equal_split(16, 8, 8), 2)

    def test_census_equal_split_often_worse(self):
        total = worse = 0
        for capacity in range(25):
            for need_a in range(1, 13):
                for need_b in range(1, 13):
                    total += 1
                    if two_reset_equal_split(capacity, need_a, need_b) < \
                            two_reset_best(capacity, need_a, need_b)[0]:
                        worse += 1
        self.assertEqual((worse, total), (1078, 3600))


if __name__ == "__main__":
    unittest.main()
