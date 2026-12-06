import unittest

from bandwidthx import AgentPolicy, Bid, clear_auction


def policy(agent: str, **overrides) -> AgentPolicy:
    data = dict(agent_id=agent, baseline_mbps=2, max_extra_mbps=6,
                session_budget=100, spent_or_reserved=0, max_round_cost=20,
                max_lease_seconds=30, permitted_seller="gateway")
    data.update(overrides)
    return AgentPolicy(**data)


def bid(agent: str, price: int, demand: int = 6, **overrides) -> Bid:
    data = dict(agent_id=agent, seller_id="gateway", requested_extra_mbps=demand,
                bid_per_mbps=price, max_total_bid=demand * price, lease_seconds=10)
    data.update(overrides)
    return Bid(**data)


class AuctionTests(unittest.TestCase):
    def test_blueprint_example(self):
        result = clear_auction(round_number=0, capacity_mbps=10,
                               policies=[policy("meeting"), policy("download")],
                               bids=[bid("meeting", 6, 3), bid("download", 2)])
        allocations = {a.agent_id: a for a in result.allocations}
        self.assertEqual((allocations["meeting"].total_mbps, allocations["meeting"].accepted_cost), (5, 18))
        self.assertEqual((allocations["download"].total_mbps, allocations["download"].accepted_cost), (5, 6))
        self.assertEqual(result.unused_mbps, 0)

    def test_baseline_survives_no_bid_or_no_budget(self):
        result = clear_auction(round_number=0, capacity_mbps=4,
                               policies=[policy("a", session_budget=0), policy("b")],
                               bids=[bid("a", 2), bid("b", 2)])
        self.assertEqual([a.total_mbps for a in result.allocations], [2, 2])
        self.assertTrue(any(reason == "insufficient authorized test credits" for _, reason in result.rejected))

    def test_budget_and_round_cost_limit_partial_purchase(self):
        result = clear_auction(round_number=0, capacity_mbps=10,
                               policies=[policy("a", session_budget=15, spent_or_reserved=9, max_round_cost=12)],
                               bids=[bid("a", 3)])
        self.assertEqual(result.allocations[0].extra_mbps, 2)
        self.assertEqual(result.allocations[0].accepted_cost, 6)

    def test_invalid_bid_rejected(self):
        result = clear_auction(round_number=0, capacity_mbps=10,
                               policies=[policy("a")],
                               bids=[bid("a", 2, seller_id="other")])
        self.assertEqual(result.allocations[0].extra_mbps, 0)
        self.assertEqual(result.rejected[0][1], "seller not permitted")

    def test_duplicate_bid_cannot_override_first_bid(self):
        result = clear_auction(round_number=0, capacity_mbps=10,
                               policies=[policy("a")], bids=[bid("a", 2), bid("a", 9)])
        self.assertEqual(result.allocations[0].extra_mbps, 0)
        self.assertEqual(result.rejected[0][1], "duplicate bid in round")

    def test_tie_priority_rotates(self):
        results = [clear_auction(round_number=n, capacity_mbps=5,
                                 policies=[policy("a"), policy("b")],
                                 bids=[bid("a", 2), bid("b", 2)]) for n in (0, 1)]
        winners = [next(a.agent_id for a in r.allocations if a.extra_mbps) for r in results]
        self.assertEqual(winners, ["a", "b"])

    def test_capacity_below_baseline_fails(self):
        with self.assertRaisesRegex(ValueError, "baseline"):
            clear_auction(round_number=0, capacity_mbps=3,
                          policies=[policy("a"), policy("b")], bids=[])


if __name__ == "__main__":
    unittest.main()
