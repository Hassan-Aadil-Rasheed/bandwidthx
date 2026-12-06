import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bandwidthx.telemetry import HostTelemetry, parse_counters


class TelemetryTests(unittest.TestCase):
    def test_rates_cache_and_counter_reset(self):
        now = [100.0]
        samples = [
            {"interface": "Wi-Fi", "rx_bytes": 1_000_000, "tx_bytes": 100_000,
             "rx_packets": 100, "tx_packets": 20, "rx_discards": 1, "tx_discards": 2},
            {"interface": "Wi-Fi", "rx_bytes": 2_000_000, "tx_bytes": 600_000,
             "rx_packets": 150, "tx_packets": 40, "rx_discards": 1, "tx_discards": 2},
            {"interface": "Wi-Fi", "rx_bytes": 20, "tx_bytes": 10,
             "rx_packets": 2, "tx_packets": 1, "rx_discards": 0, "tx_discards": 0},
        ]
        calls = []

        def runner(*args, **kwargs):
            calls.append(1)
            return SimpleNamespace(stdout=json.dumps(samples[len(calls) - 1]))

        with patch("bandwidthx.telemetry.sys.platform", "win32"):
            telemetry = HostTelemetry(clock=lambda: now[0], runner=runner, ttl_seconds=2)
            first = telemetry.snapshot()
            self.assertEqual(first["rx_mbps"], 0)
            now[0] = 101
            self.assertIs(first, telemetry.snapshot())
            self.assertEqual(len(calls), 1)
            now[0] = 105
            second = telemetry.snapshot()
            self.assertEqual(second["rx_mbps"], 1.6)
            self.assertEqual(second["tx_mbps"], 0.8)
            self.assertEqual(second["rx_packets_per_second"], 10)
            self.assertEqual(second["discarded_packets_total"], 3)
            now[0] = 110
            reset = telemetry.snapshot()
            self.assertEqual(reset["rx_mbps"], 0)
            self.assertEqual(reset["rx_packets_per_second"], 0)

    def test_bad_counters_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_counters({"interface": "Wi-Fi", "rx_bytes": -1})


if __name__ == "__main__":
    unittest.main()
