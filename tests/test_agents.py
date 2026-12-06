import unittest

from bandwidthx.agents import decide


class AgentDecisionTests(unittest.TestCase):
    def test_meeting_bid_responds_to_measured_quality(self):
        congested = decide("meeting", 2.0, meeting_active=True)
        healthy = decide("meeting", 5.0, meeting_active=True)
        self.assertEqual(congested.bid.bid_per_mbps, 6)
        self.assertEqual(healthy.bid.bid_per_mbps, 4)
        self.assertIsNone(decide("meeting", 2.0, meeting_active=False).bid)

    def test_download_stops_when_demand_is_met(self):
        self.assertIsNotNone(decide("download", 2.0, meeting_active=False).bid)
        self.assertIsNone(decide("download", 8.0, meeting_active=False).bid)


if __name__ == "__main__":
    unittest.main()
