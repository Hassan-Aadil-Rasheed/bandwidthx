import base64
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from bandwidthx.gate import MB, WifiGate, allocate, classify_host
from bandwidthx.store import AuditStore


class Origin(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        size = int(self.path.rsplit("/", 1)[-1])
        self.send_response(200)
        self.send_header("Content-Length", str(size))
        self.end_headers()
        chunk = b"x" * 65536
        sent = 0
        while sent < size:
            piece = chunk[: size - sent]
            self.wfile.write(piece)
            sent += len(piece)


class GateRulesTests(unittest.TestCase):
    def test_classifies_hosts_by_task(self):
        self.assertEqual(classify_host("ethglobal.com"), "submission")
        self.assertEqual(classify_host("rr3---sn-a5m.googlevideo.com"), "streaming")
        self.assertEqual(classify_host("meet.google.com"), "call")
        self.assertEqual(classify_host("store.steampowered.com"), "gaming")
        self.assertEqual(classify_host("example.org"), "browsing")
        self.assertEqual(classify_host("notyoutube.com"), "browsing")

    def test_allocation_favours_submission_and_returns_unused_share(self):
        rates = allocate(10, [{"id": "upload", "weight": 10, "demand": float("inf")},
                              {"id": "video", "weight": 1, "demand": float("inf")}])
        self.assertAlmostEqual(rates["upload"], 10 * 10 / 11)
        self.assertAlmostEqual(rates["video"], 10 / 11)
        idle = allocate(10, [{"id": "upload", "weight": 10, "demand": 1.0},
                             {"id": "video", "weight": 1, "demand": float("inf")}])
        self.assertAlmostEqual(idle["video"], 9.0)


class GateProxyTests(unittest.TestCase):
    def setUp(self):
        self.origin = ThreadingHTTPServer(("127.0.0.1", 0), Origin)
        threading.Thread(target=self.origin.serve_forever, daemon=True).start()
        self.store = AuditStore()
        self.gate = WifiGate(store=self.store, capacity_mbps=4, wallet_millicredits=20, allow_private=True)
        self.gate.start("127.0.0.1", 0)
        proxy = f"http://127.0.0.1:{self.gate.port}"
        self.opener = build_opener(ProxyHandler({"http": proxy}))

    def tearDown(self):
        self.gate.stop()
        self.origin.shutdown()
        self.origin.server_close()
        self.store.close()

    def fetch(self, size):
        url = f"http://127.0.0.1:{self.origin.server_address[1]}/{size}"
        with self.opener.open(url, timeout=30) as response:
            return response.read()

    def test_meters_throttles_and_pays_through_x402(self):
        started = time.monotonic()
        body = self.fetch(2 * MB)
        elapsed = time.monotonic() - started
        self.assertEqual(len(body), 2 * MB)
        self.assertGreater(elapsed, 2.5)  # 16 Mbit at a 4 Mbps cap takes about 4 s
        snapshot = self.gate.snapshot()
        client = snapshot["clients"][0]
        self.assertGreaterEqual(client["bytes_total"], 2 * MB)
        self.assertGreaterEqual(client["payments"], 3)
        self.assertEqual(client["paid_millicredits"], client["payments"] * self.store.price_per_gb())
        self.assertEqual(len(snapshot["feed"]), client["payments"])
        self.assertTrue(self.store.audit_integrity())
        self.assertFalse(snapshot["onchain_settlement"])

    def test_empty_wallet_gets_http_402(self):
        self.fetch(1000)
        ip = self.gate.snapshot()["clients"][0]["ip"]
        self.gate.update_client(ip, empty=True)
        self.gate.clients[ip].allowance = 0
        with self.assertRaises(HTTPError) as blocked:
            self.fetch(1000)
        self.assertEqual(blocked.exception.code, 402)
        self.gate.update_client(ip, top_up=50)
        self.assertEqual(len(self.fetch(1000)), 1000)

    def test_merchant_rejects_replayed_and_forged_payments(self):
        self.fetch(1000)
        ip = self.gate.snapshot()["clients"][0]["ip"]
        url = f"{self.gate.merchant_url}/x402/data?device={ip}"
        with self.assertRaises(HTTPError) as challenge:
            urlopen(url)
        self.assertEqual(challenge.exception.code, 402)
        required = json.loads(base64.b64decode(challenge.exception.headers["PAYMENT-REQUIRED"]))
        self.assertEqual(required["x402Version"], 2)
        forged = base64.b64encode(json.dumps({"payload": {
            "from": ip, "amount": required["accepts"][0]["amount"], "nonce": "n",
            "validBefore": time.time() + 60, "signature": "00"}}).encode()).decode()
        with self.assertRaises(HTTPError) as rejected:
            urlopen(Request(url, headers={"PAYMENT-SIGNATURE": forged}))
        self.assertEqual(rejected.exception.code, 402)

    def test_declared_priority_moves_all_device_traffic(self):
        self.fetch(1000)
        ip = self.gate.snapshot()["clients"][0]["ip"]
        self.gate.update_client(ip, priority="submission")
        self.fetch(1000)
        self.assertEqual(self.gate.snapshot()["clients"][0]["priority"], "submission")
        with self.assertRaises(ValueError):
            self.gate.update_client(ip, priority="vip")


class PriorityAgentTests(unittest.TestCase):
    def test_agent_reranks_devices_and_funds_its_relayer_from_revenue(self):
        store = AuditStore()
        gate = WifiGate(store=store)
        streamer, uploader = gate.client("192.168.1.20"), gate.client("192.168.1.30")
        streamer.window_tasks["streaming"] = 9 * MB
        streamer.window_tasks["browsing"] = MB
        uploader.window_tasks["submission"] = 4 * MB
        streamer.paid, uploader.paid = 400, 200
        agent = gate.priority_agent
        agent.relayer.tokens = agent.relayer.low_water  # force a top-up this run
        decision = agent.run()
        self.assertEqual(decision["status"], "ran")
        self.assertEqual(streamer.multiplier, 0.5)
        self.assertEqual(uploader.multiplier, 1.5)
        self.assertEqual(decision["fee_millicredits"], 150)  # 25% of 600
        self.assertGreater(decision["funded_tokens"], 0)
        self.assertEqual(agent.spent, agent.TOP_UP)
        self.assertEqual(agent.snapshot()["net_millicredits"], 150 - agent.TOP_UP)
        self.assertEqual(agent.run()["fee_millicredits"], 0)  # revenue is not double counted
        self.assertTrue(store.audit_integrity())
        store.close()

    def test_agent_skips_when_it_cannot_buy_tokens(self):
        gate = WifiGate()
        gate.client("192.168.1.20").window_tasks["browsing"] = MB
        agent = gate.priority_agent
        agent.relayer.tokens = 0
        self.assertEqual(agent.run()["status"], "skipped: no API tokens")
        self.assertEqual(agent.relayer.alerts[0]["kind"], "empty")
        with self.assertRaises(ValueError):
            agent.set_interval(7)

    def test_empty_window_is_free_and_explained(self):
        gate = WifiGate()
        agent = gate.priority_agent
        before = agent.relayer.tokens
        decision = agent.run()
        self.assertEqual(decision["status"], "idle: the gate is off")
        self.assertEqual(decision["tokens"], 0)
        self.assertEqual(agent.relayer.tokens, before)
