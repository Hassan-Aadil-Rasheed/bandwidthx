import tempfile
import unittest
from pathlib import Path

from bandwidthx.controller import DryRunController
from bandwidthx.service import MarketService
from bandwidthx.store import AuditStore


class StoreTests(unittest.TestCase):
    def test_round_and_lease_history_survive_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit.sqlite3"
            store = AuditStore(path)
            market = MarketService(controller=DryRunController(), store=store)
            result = market.clear_round(meeting_active=True, meeting_price=6, download_price=2)
            self.assertEqual(len(result["lease_ids"]), 2)
            self.assertTrue(store.audit_integrity())
            store.close()

            reopened = AuditStore(path)
            history = reopened.history()
            self.assertEqual(len(history["rounds"]), 1)
            self.assertEqual(len(history["leases"]), 2)
            self.assertEqual(sum(lease["accepted_cost"] for lease in history["leases"]), 24)
            self.assertTrue(all(lease["settlement_status"] == "pending_verification"
                                for lease in history["leases"]))
            self.assertTrue(reopened.audit_integrity())
            reopened.close()

    def test_expiry_updates_service_status_without_settlement_claim(self):
        now = [0.0]
        store = AuditStore()
        market = MarketService(clock=lambda: now[0], store=store)
        market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
        now[0] = 10.0
        self.assertTrue(market.expire_leases())
        lease = store.history()["leases"][0]
        self.assertEqual(lease["service_status"], "expired")
        self.assertEqual(lease["settlement_status"], "pending_verification")
        store.close()

    def test_per_gb_quote_uses_verified_premium_bytes_and_saved_price(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit.sqlite3"
            store = AuditStore(path)
            market = MarketService(store=store)
            self.assertEqual(store.set_price_per_gb(3), 3)
            observed = market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
            lease_id = observed["lease_ids"]["download"]
            store.record_measurement(session_id=observed["session_id"], round_number=1,
                lease_id=lease_id, agent_id="download", allocated_mbps=8,
                buyer_mbps=8, seller_mbps=8, buyer_bytes=500_000_000,
                seller_bytes=500_000_000, verification_status="lab_verified")
            self.assertEqual(store.history()["usage"]["quoted_millicredits"], 1500)
            store.close()
            reopened = AuditStore(path)
            self.assertEqual(reopened.price_per_gb(), 3)
            self.assertTrue(reopened.audit_integrity())
            reopened.set_wallet_accounts(buyer_account="0.0.111", seller_account="0.0.222")
            reopened.close()

            reopened_wallet = AuditStore(path)
            self.assertEqual(reopened_wallet.wallet_accounts(), {
                "buyer_account": "0.0.111",
                "seller_account": "0.0.222",
            })
            reopened_wallet.close()

    def test_lab_verification_cannot_enter_payment_batch(self):
        store = AuditStore()
        market = MarketService(store=store)
        observed = market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
        store.record_measurement(session_id=observed["session_id"], round_number=1,
            lease_id=observed["lease_ids"]["download"], agent_id="download", allocated_mbps=8,
            buyer_mbps=8, seller_mbps=8, buyer_bytes=1000, seller_bytes=1000,
            verification_status="lab_verified")
        readiness = store.settlement_readiness()
        self.assertEqual(readiness["total_leases"], 1)
        self.assertEqual(readiness["eligible_leases"], 0)
        self.assertEqual(readiness["settled_leases"], 0)
        self.assertFalse(readiness["batching_active"])
        ledger = store.ledger_summary()
        self.assertTrue(ledger["audit_chain_valid"])
        self.assertGreaterEqual(ledger["audit_event_count"], 2)
        self.assertEqual(ledger["settled_revenue_tinybars"], 0)
        self.assertEqual(ledger["operating_costs_tinybars"], 0)
        self.assertFalse(ledger["counterparty_verified"])
        store.close()


if __name__ == "__main__":
    unittest.main()
