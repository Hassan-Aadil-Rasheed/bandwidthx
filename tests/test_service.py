import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from bandwidthx.server import MarketHTTPServer
from bandwidthx.service import MarketService
from bandwidthx.controller import DryRunController
from bandwidthx.lab import Measurement


class ServiceTests(unittest.TestCase):
    def test_round_uses_engine_and_budget(self):
        market = MarketService()
        first = market.snapshot()
        self.assertEqual(first["allocations"]["meeting"]["total_mbps"], 2)
        second = market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
        self.assertEqual(second["round_number"], 1)
        self.assertEqual(second["allocations"]["meeting"]["total_mbps"], 2)
        self.assertEqual(second["allocations"]["download"]["total_mbps"], 8)
        self.assertEqual(second["spent"]["download"], 12)
        self.assertEqual(market.reset()["round_number"], 0)

    def test_invalid_prices_leave_state_unchanged(self):
        market = MarketService()
        with self.assertRaisesRegex(ValueError, "prices"):
            market.clear_round(meeting_active=True, meeting_price=True, download_price=2)
        self.assertEqual(market.snapshot()["round_number"], 0)

    def test_lease_expiry_restores_baseline_without_a_new_bid(self):
        now = [100.0]
        controller = DryRunController()
        market = MarketService(clock=lambda: now[0], controller=controller)
        initial_restores = controller.restore_count
        active = market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
        self.assertEqual(active["lease_status"], "active")
        self.assertEqual(active["allocations"]["download"]["total_mbps"], 8)
        now[0] = 109.9
        self.assertFalse(market.expire_leases())
        now[0] = 110.0
        self.assertTrue(market.expire_leases())
        self.assertEqual(controller.restore_count, initial_restores + 1)
        expired = market.snapshot()
        self.assertEqual(expired["lease_status"], "expired")
        self.assertEqual([a["total_mbps"] for a in expired["allocations"].values()], [2, 2])
        self.assertEqual(expired["spent"]["download"], 12)
        self.assertFalse(market.expire_leases())

    def test_lab_verification_records_sender_and_receiver(self):
        market = MarketService()
        observed = market.clear_round(meeting_active=False, meeting_price=6, download_price=2)
        value = Measurement("download", 1_500_000, 1.5, 8.0, 1_500_000, 8.0)
        statuses = market.record_lab_measurements(observed, {"download": value})
        self.assertEqual(statuses["download"], "lab_verified")
        history = market.store.history()
        self.assertEqual(history["leases"][0]["verification_status"], "lab_verified")
        self.assertEqual(history["leases"][0]["settlement_status"], "pending_verification")
        self.assertTrue(market.store.audit_integrity())


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = MarketHTTPServer(("127.0.0.1", 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request_json(self, path, data=None, origin=None):
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if origin:
            headers["Origin"] = origin
        request = Request(self.base + path, data=json.dumps(data).encode() if data is not None else None,
                          headers=headers)
        with urlopen(request) as response:
            return json.load(response)

    def test_page_and_api_round(self):
        with urlopen(self.base + "/") as response:
            landing = response.read()
            self.assertIn(b"governs itself", landing)
            self.assertIn(b"Use. Pay. Govern.", landing)
            self.assertIn(b'href="/landing-v2.css"', landing)
            self.assertNotIn(b"NETWORK INTELLIGENCE", landing)
        for route in ("/app", "/app/network", "/app/devices", "/app/market",
                      "/app/payments", "/app/guardrails"):
            with urlopen(self.base + route) as response:
                page = response.read()
                self.assertIn(b"Network operations", page)
                self.assertIn(b'href="/styles.css"', page)
                self.assertIn(b'href="/studio-theme.css"', page)
                self.assertIn(b'href="/dashboard.css"', page)
                self.assertIn(b'src="/app.js"', page)
                self.assertIn(b'src="/network-canvas.js"', page)
        with urlopen(self.base + "/network-canvas.js") as response:
            self.assertIn(b"class NetworkCanvas", response.read())
        for asset in ("/gate-canvas.js", "/landing-v2.css", "/landing-flow.css", "/studio-theme.css", "/dashboard.css"):
            with urlopen(self.base + asset) as response:
                self.assertEqual(response.status, 200)
        result = self.request_json("/api/round", {"meeting_active": False,
                                                  "meeting_price": 6, "download_price": 2})
        self.assertEqual(result["allocations"]["download"]["total_mbps"], 8)
        self.assertEqual(self.request_json("/api/state")["round_number"], result["round_number"])
        self.assertGreaterEqual(len(self.request_json("/api/history")["leases"]), 1)

    def test_telemetry_endpoint_is_limited_to_host_counters(self):
        class StubTelemetry:
            def snapshot(self):
                return {"available": True, "scope": "this_computer_only",
                        "source": "windows_adapter_counters", "rx_mbps": 1.2}
        original = self.server.telemetry
        self.server.telemetry = StubTelemetry()
        try:
            data = self.request_json("/api/telemetry")
            self.assertEqual(data["scope"], "this_computer_only")
            self.assertEqual(data["rx_mbps"], 1.2)
        finally:
            self.server.telemetry = original

    def test_measured_lab_traffic_tracks_allocation(self):
        self.request_json("/api/reset", {})
        baseline = self.request_json("/api/measurements")["measurements"]
        self.assertGreater(baseline["download"]["throughput_mbps"], 1.4)
        result = self.request_json("/api/round", {"meeting_active": False,
                                                  "meeting_price": 6, "download_price": 2})
        self.assertEqual(result["allocations"]["download"]["total_mbps"], 8)
        premium = self.request_json("/api/measurements")["measurements"]
        self.assertGreater(premium["download"]["throughput_mbps"],
                           baseline["download"]["throughput_mbps"] * 2)
        self.request_json("/api/reset", {})

    def test_invalid_body_and_cross_origin_are_rejected(self):
        with self.assertRaises(HTTPError) as invalid:
            self.request_json("/api/round", {"meeting_active": "false",
                                             "meeting_price": 6, "download_price": 2})
        self.assertEqual(invalid.exception.code, 400)
        with self.assertRaises(HTTPError) as forbidden:
            self.request_json("/api/reset", {}, origin="https://example.com")
        self.assertEqual(forbidden.exception.code, 403)

    def test_signed_agent_bids_and_replay_rejection(self):
        self.request_json("/api/reset", {})
        bids = {
            "meeting": {"seller_id": "test-gateway", "requested_extra_mbps": 3,
                        "bid_per_mbps": 6, "max_total_bid": 18, "lease_seconds": 10},
            "download": {"seller_id": "test-gateway", "requested_extra_mbps": 6,
                         "bid_per_mbps": 2, "max_total_bid": 12, "lease_seconds": 10},
        }
        for agent_id, bid in bids.items():
            body = json.dumps(bid, separators=(",", ":")).encode()
            headers = {"Content-Type": "application/json"}
            headers.update(self.server.auth.sign(agent_id, "POST", "/api/agent/bid", body))
            request = Request(self.base + "/api/agent/bid", data=body, headers=headers)
            with urlopen(request) as response:
                self.assertTrue(json.load(response)["accepted_for_review"])
            with self.assertRaises(HTTPError) as replay:
                urlopen(request)
            self.assertEqual(replay.exception.code, 401)
        cleared = self.request_json("/api/round", {"source": "signed_agents"})
        self.assertEqual(cleared["allocations"]["meeting"]["total_mbps"], 5)
        self.assertEqual(cleared["allocations"]["download"]["total_mbps"], 5)
        self.request_json("/api/reset", {})

    def test_automatic_round_uses_lab_measurements(self):
        self.request_json("/api/reset", {})
        result = self.request_json("/api/auto/round", {"meeting_active": True})
        self.assertEqual(result["allocations"]["meeting"]["total_mbps"], 5)
        self.assertEqual(result["allocations"]["download"]["total_mbps"], 5)
        self.assertIn("measured throughput", result["decision_reasons"]["meeting"])
        self.request_json("/api/reset", {})

    def test_devices_and_pricing_endpoints_label_demo_status(self):
        devices = self.request_json("/api/devices")
        self.assertFalse(devices["router_clients_available"])
        self.assertFalse(devices["complete_client_list"])
        self.assertIn("Meeting agent", [device["name"] for device in devices["devices"]])
        price = self.request_json("/api/pricing", {"price_per_gb": 4})
        self.assertEqual(price["price_per_gb"], 4)
        self.assertEqual(price["payment_status"], "demo_only")
        self.assertEqual(self.request_json("/api/pricing")["price_per_gb"], 4)
        with self.assertRaises(HTTPError) as invalid:
            self.request_json("/api/pricing", {"price_per_gb": -1})
        self.assertEqual(invalid.exception.code, 400)

    def test_device_scan_runs_on_post_and_rejects_cross_origin(self):
        class StubNetwork:
            last_scan = None

            def scan(self):
                self.last_scan = {"probed": 253, "found": 1}
                return {"devices": [{"name": "LAN device", "address": "192.168.1.20",
                                     "status": "answered scan", "kind": "neighbor"}],
                        "source": "windows_neighbor_cache", "complete_client_list": False}

        original = self.server.network
        self.server.network = StubNetwork()
        try:
            result = self.request_json("/api/devices/scan", {})
            self.assertEqual(result["last_scan"], {"probed": 253, "found": 1})
            self.assertIn("192.168.1.20", [device.get("address") for device in result["devices"]])
            with self.assertRaises(HTTPError) as blocked:
                self.request_json("/api/devices/scan", {}, origin="https://evil.example")
            self.assertEqual(blocked.exception.code, 403)
        finally:
            self.server.network = original

    def test_ledger_and_settlements_expose_verified_pre_settlement_state(self):
        self.request_json("/api/reset", {})
        self.request_json("/api/round", {"meeting_active": True, "meeting_price": 6, "download_price": 2})
        settlements = self.request_json("/api/settlements")
        self.assertTrue(settlements["audit_chain_valid"])
        self.assertEqual(settlements["eligible_leases"], 0)
        self.assertEqual(settlements["settled_revenue_tinybars"], 0)
        ledger = self.request_json("/api/ledger")
        self.assertTrue(ledger["audit_chain_valid"])
        self.assertGreaterEqual(ledger["accepted_obligation_credits"], 24)
        self.assertFalse(ledger["counterparty_verified"])
        self.request_json("/api/reset", {})

    def test_wallet_endpoints_store_public_ids_and_reject_invalid_values(self):
        initial = self.request_json("/api/wallet")
        self.assertFalse(initial["private_keys_accepted"])
        self.assertEqual(initial["chain"]["chain_id"], 296)
        saved = self.request_json("/api/wallet", {
            "buyer_account": "0.0.1001",
            "seller_account": "0x1234567890abcdef1234567890abcdef12345678",
        })
        self.assertEqual(saved["accounts"]["buyer_account"], "0.0.1001")
        self.assertEqual(self.request_json("/api/wallet")["accounts"]["seller_account"],
                         "0x1234567890abcdef1234567890abcdef12345678")
        with self.assertRaises(HTTPError) as bad_save:
            self.request_json("/api/wallet", {
                "buyer_account": "0x" + "f" * 64,
                "seller_account": "",
            })
        self.assertEqual(bad_save.exception.code, 400)
        with self.assertRaises(HTTPError) as bad_lookup:
            self.request_json("/api/wallet/lookup?account=not-valid")
        self.assertEqual(bad_lookup.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
