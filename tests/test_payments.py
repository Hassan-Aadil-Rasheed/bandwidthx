import unittest

from bandwidthx.payments import hedera_testnet_supported


class PaymentPreflightTests(unittest.TestCase):
    def test_requires_v2_exact_on_hedera_testnet(self):
        self.assertTrue(hedera_testnet_supported({"kinds": [
            {"x402Version": 2, "scheme": "exact", "network": "hedera:testnet"}]}))
        self.assertFalse(hedera_testnet_supported({"kinds": [
            {"x402Version": 1, "scheme": "exact", "network": "hedera:testnet"}]}))
        self.assertFalse(hedera_testnet_supported({"kinds": []}))


if __name__ == "__main__":
    unittest.main()
