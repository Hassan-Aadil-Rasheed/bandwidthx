import unittest
from unittest.mock import patch

from bandwidthx.payments import (
    hedera_testnet_supported,
    check_merchant,
    validate_public_address,
    lookup_testnet_account,
)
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

    def test_public_address_validation_rejects_private_keys(self):
        self.assertEqual(validate_public_address(" 0.0.12345 "), "0.0.12345")
        evm = "0x1234567890abcdef1234567890ABCDEF12345678"
        self.assertEqual(validate_public_address(evm), evm)
        self.assertEqual(validate_public_address("", allow_empty=True), "")
        for bad in ("0.0.0", "0x" + "a" * 64, "a" * 64, "seed phrase words"):
            with self.assertRaises(ValueError):
                validate_public_address(bad)

    def test_mirror_node_lookup_is_read_only_and_parses_balance(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, _limit):
                return b'{"account":"0.0.12345","evm_address":"0x1234567890abcdef1234567890abcdef12345678","balance":{"balance":250000000}}'

        with patch("bandwidthx.payments.urlopen", return_value=Response()) as opened:
            result = lookup_testnet_account("0.0.12345")
        self.assertTrue(result["reachable"])
        self.assertTrue(result["found"])
        self.assertEqual(result["hbar_balance"], 2.5)
        self.assertIn("hashscan.io/testnet/account/0.0.12345", result["hashscan_url"])
        self.assertIn("testnet.mirrornode.hedera.com/api/v1/accounts/0.0.12345", opened.call_args.args[0].full_url)
        with self.assertRaises(ValueError):
            lookup_testnet_account("0.0.12345", base_url="https://example.com")


if __name__ == "__main__":
    unittest.main()
