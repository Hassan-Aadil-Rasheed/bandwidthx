import unittest
from unittest.mock import patch

from bandwidthx.payments import hedera_testnet_supported, check_merchant
from demo.integration_preflight import tool_inventory


class PaymentPreflightTests(unittest.TestCase):
    def test_requires_v2_exact_on_hedera_testnet(self):
        self.assertTrue(hedera_testnet_supported({"kinds": [
            {"x402Version": 2, "scheme": "exact", "network": "hedera:testnet"}]}))
        self.assertFalse(hedera_testnet_supported({"kinds": [
            {"x402Version": 1, "scheme": "exact", "network": "hedera:testnet"}]}))
        self.assertFalse(hedera_testnet_supported({"kinds": []}))

    def test_merchant_health_is_read_only_and_requires_testnet(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, _limit):
                return b'{"status":"ok","network":"hedera:testnet","protocol":"x402","seller_configured":false,"lease_payments_enabled":false}'

        with patch("bandwidthx.payments.urlopen", return_value=Response()) as opened:
            result = check_merchant()
        self.assertTrue(result["reachable"])
        self.assertFalse(result["lease_payments_enabled"])
        self.assertEqual(opened.call_args.args[0], "http://127.0.0.1:4021/health")
        with self.assertRaises(ValueError):
            check_merchant("http://example.com")

    def test_tool_inventory_reports_booleans_without_executing(self):
        tools = tool_inventory()
        self.assertIn("python", tools)
        self.assertIsInstance(tools["x402_hedera_installed"], bool)
        self.assertIsInstance(tools["tshark"], bool)


if __name__ == "__main__":
    unittest.main()
