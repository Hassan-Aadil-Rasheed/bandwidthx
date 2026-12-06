import unittest

from bandwidthx.openwrt import OpenWrtPlan, RouterClient
from bandwidthx.service import MarketService


class OpenWrtPlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = OpenWrtPlan("br-lan", "1:1", 10, (
            RouterClient("meeting", "192.168.50.10", "1:10"),
            RouterClient("download", "192.168.50.11", "1:20"),
        ))

    def test_active_and_baseline_commands_are_bounded(self):
        market = MarketService()
        market.clear_round(meeting_active=True, meeting_price=6, download_price=2)
        allocations = tuple(market.controller.last_requested)
        self.assertIn("rate 5mbit ceil 5mbit", self.plan.commands(allocations)[0])
        self.assertIn("rate 2mbit ceil 2mbit", self.plan.commands(allocations, baseline=True)[0])
        self.assertEqual(len(self.plan.observation_commands()), 3)

    def test_rejects_unregistered_and_unsafe_values(self):
        with self.assertRaises(ValueError):
            RouterClient("meeting", "8.8.8.8", "1:10")
        with self.assertRaises(ValueError):
            OpenWrtPlan("br-lan;reboot", "1:1", 10, self.plan.clients)
        market = MarketService()
        allocation = tuple(market.controller.last_requested)
        with self.assertRaises(ValueError):
            self.plan.commands(allocation)


if __name__ == "__main__":
    unittest.main()
