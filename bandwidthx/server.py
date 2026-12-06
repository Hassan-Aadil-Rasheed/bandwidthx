"""Local-only HTTP API and static website server for the prototype.

This server deliberately binds to loopback. It has no device authentication and
must not be exposed to a network or connected to a traffic controller.
"""

import argparse
import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .service import MarketService
from .lab import LabController, TrafficLab
from .store import AuditStore
from .auth import AgentAuth, AuthError
from .payments import (
    HEDERA_TESTNET_CHAIN,
    check_facilitator,
    check_merchant,
    lookup_testnet_account,
    validate_public_address,
)
from .network import LocalNetworkObserver
from .telemetry import HostTelemetry
from .gate import WifiGate


WEBSITE = Path(__file__).resolve().parent.parent / "website"
ASSETS = {
    "/": ("landing.html", "text/html; charset=utf-8"),
    "/app": ("index.html", "text/html; charset=utf-8"),
    "/app/": ("index.html", "text/html; charset=utf-8"),
    "/app/network": ("index.html", "text/html; charset=utf-8"),
    "/app/devices": ("index.html", "text/html; charset=utf-8"),
    "/app/market": ("index.html", "text/html; charset=utf-8"),
    "/app/payments": ("index.html", "text/html; charset=utf-8"),
    "/app/guardrails": ("index.html", "text/html; charset=utf-8"),
    "/app/wifi": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/studio-theme.css": ("studio-theme.css", "text/css; charset=utf-8"),
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/network-canvas.js": ("network-canvas.js", "text/javascript; charset=utf-8"),
    "/gate-canvas.js": ("gate-canvas.js", "text/javascript; charset=utf-8"),
    "/landing.css": ("landing.css", "text/css; charset=utf-8"),
    "/landing-v2.css": ("landing-v2.css", "text/css; charset=utf-8"),
    "/landing-flow.css": ("landing-flow.css", "text/css; charset=utf-8"),
}


def _init_state(target, store_path: str | Path, key_path: str | Path | None) -> None:
    target.lab_controller = LabController()
    target.lab = TrafficLab(target.lab_controller)
    target.lab.__enter__()
    target.store = AuditStore(store_path)
    target.auth = AgentAuth(key_path, nonce_store=target.store)
    target.market = MarketService(controller=target.lab_controller, store=target.store)
    target.network = LocalNetworkObserver()
    target.telemetry = HostTelemetry()
    # The gate reads only the cached device list so billing never waits on PowerShell.
    target.gate = WifiGate(store=target.store, devices=lambda: {
        device.get("address"): device
        for device in (target.network._cached or {}).get("devices", []) if device.get("address")})


class HostedState:
    """Shared state for the hosted (serverless) demo.

    The hosted copy has no laptop adapter, neighbor cache or persistent disk, so
    telemetry reports unavailable and SQLite lives in the function's /tmp.
    """

    hosted = True
    server_port = None

    def __init__(self, store_path: str | Path = "/tmp/bandwidthx.sqlite3",
                 key_path: str | Path | None = "/tmp/agent_keys.json"):
        _init_state(self, store_path, key_path)


class MarketHTTPServer(ThreadingHTTPServer):
    hosted = False

    def __init__(self, address: tuple[str, int], store_path: str | Path = ":memory:",
                 key_path: str | Path | None = None):
        super().__init__(address, MarketHandler)
        _init_state(self, store_path, key_path)

    def service_actions(self) -> None:
        self.market.expire_leases()

    def server_close(self) -> None:
        self.gate.stop()
        self.lab.__exit__(None, None, None)
        self.store.close()
        super().server_close()


class MarketHandler(BaseHTTPRequestHandler):
    server: MarketHTTPServer

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, separators=(",", ":")).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _origin_allowed(self, origin: str | None) -> bool:
        if not origin:
            return True
        if self.server.hosted:
            host = self.headers.get("Host", "")
            return origin in (f"https://{host}", f"http://{host}")
        port = self.server.server_port
        return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _devices(self, observed: dict) -> dict:
        snapshot = self.server.market.snapshot()
        return {"devices": observed["devices"] + [
            {"name": "Meeting agent", "status": "signed bid received" if "meeting" in snapshot["pending_agents"] else "virtual test agent", "kind": "virtual"},
            {"name": "Download agent", "status": "signed bid received" if "download" in snapshot["pending_agents"] else "virtual test agent", "kind": "virtual"},
        ], "router_clients_available": False, "observation_source": observed["source"],
            "complete_client_list": False, "last_scan": self.server.network.last_scan}

    def do_GET(self) -> None:
        if self.server.hosted:
            self.server.market.expire_leases()
        path = urlsplit(self.path).path
        if path == "/api/state":
            self._json(200, self.server.market.snapshot())
        elif path == "/api/measurements":
            observed = self.server.market.snapshot()
            values = self.server.lab.measure_both(seconds=1.5)
            verification = self.server.market.record_lab_measurements(observed, values)
            self._json(200, {"source": "isolated_loopback_lab", "verification": verification,
                             "measurements": {
                agent: {"throughput_mbps": round(value.throughput_mbps, 2),
                        "seller_throughput_mbps": round(value.seller_throughput_mbps, 2),
                        "received_bytes": value.received_bytes,
                        "duration_seconds": round(value.duration_seconds, 3)}
                for agent, value in values.items()}})
        elif path == "/api/history":
            self._json(200, self.server.store.history())
        elif path == "/api/pricing":
            self._json(200, {"price_per_gb": self.server.store.price_per_gb(),
                             "unit": "test_credits", "payment_status": "demo_only"})
        elif path == "/api/devices":
            self._json(200, self._devices(self.server.network.snapshot()))
        elif path == "/api/telemetry":
            self._json(200, self.server.telemetry.snapshot())
        elif path == "/api/integrations":
            self._json(200, {
                "router_connected": False, "hedera_facilitator": check_facilitator(),
                "x402_merchant": check_merchant(),
                "payment_enabled": False, "settled_transactions": 0})
        elif path == "/api/settlements":
            self._json(200, {**self.server.store.settlement_readiness(),
                             **self.server.store.ledger_summary()})
        elif path == "/api/ledger":
            self._json(200, {**self.server.store.ledger_summary(),
                             "settlement": self.server.store.settlement_readiness()})
        elif path == "/api/wallet":
            self._json(200, {
                "accounts": self.server.store.wallet_accounts(),
                "chain": HEDERA_TESTNET_CHAIN,
                "merchant": check_merchant(),
                "private_keys_accepted": False,
            })
        elif path == "/api/wallet/lookup":
            query = parse_qs(urlsplit(self.path).query)
            raw_account = query.get("account", [""])[0]
            try:
                self._json(200, lookup_testnet_account(raw_account))
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
        elif path == "/api/gate":
            self._json(200, self.server.gate.snapshot())
        elif path == "/api/health":
            self._json(200, {"status": "ok", "mode": "simulation",
                             "hosted": bool(self.server.hosted)})
        elif path in ASSETS:
            filename, content_type = ASSETS[path]
            self._send(200, (WEBSITE / filename).read_bytes(), content_type)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in ("/api/round", "/api/reset", "/api/agent/bid", "/api/auto/round", "/api/pricing", "/api/wallet", "/api/devices/scan", "/api/gate"):
            self._json(404, {"error": "not found"})
            return
        # Browser calls must be same-origin. This is a local demo safeguard,
        # not device authentication; real agents will need signed requests.
        if self.server.hosted:
            self.server.market.expire_leases()
            if path in ("/api/agent/bid", "/api/wallet", "/api/devices/scan", "/api/gate"):
                self._json(403, {"error": "disabled in the hosted demo; run the app locally"})
                return
        origin = self.headers.get("Origin")
        if path != "/api/agent/bid" and not self._origin_allowed(origin):
            self._json(403, {"error": "origin not permitted"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 16_384:
                raise ValueError("request body too large")
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("expected application/json")
            body = self.rfile.read(length)
            if path == "/api/agent/bid":
                agent_id = self.server.auth.verify("POST", path, body, self.headers)
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            if path == "/api/agent/bid":
                result = self.server.market.submit_signed_bid(agent_id, data)
            elif path == "/api/pricing":
                if set(data) != {"price_per_gb"}:
                    raise ValueError("pricing requires price_per_gb")
                result = {"price_per_gb": self.server.store.set_price_per_gb(data["price_per_gb"]),
                          "unit": "test_credits", "payment_status": "demo_only"}
            elif path == "/api/wallet":
                if set(data) != {"buyer_account", "seller_account"}:
                    raise ValueError("wallet requires buyer_account and seller_account")
                buyer = validate_public_address(data["buyer_account"], allow_empty=True)
                seller = validate_public_address(data["seller_account"], allow_empty=True)
                result = {
                    "accounts": self.server.store.set_wallet_accounts(
                        buyer_account=buyer, seller_account=seller
                    ),
                    "private_keys_accepted": False,
                }
            elif path == "/api/auto/round":
                if set(data) != {"meeting_active"}:
                    raise ValueError("automatic round requires meeting_active")
                measurements = self.server.lab.measure_both(seconds=1.5)
                result = self.server.market.clear_auto_round(
                    meeting_active=data["meeting_active"], measurements=measurements
                )
            elif path == "/api/gate":
                gate = self.server.gate
                action = data.get("action")
                if action == "start":
                    try:
                        gate.start(port=8888)
                    except OSError as exc:
                        self._json(503, {"error": f"could not open proxy port 8888: {exc}"})
                        return
                elif action == "stop":
                    gate.stop()
                elif action == "capacity":
                    gate.set_capacity(data.get("capacity_mbps"))
                elif action == "agent_interval":
                    gate.priority_agent.set_interval(data.get("interval_seconds"))
                elif action == "agent_run":
                    gate.priority_agent.run()
                elif action == "client":
                    gate.update_client(
                        str(data.get("ip", "")),
                        top_up=data.get("top_up"), empty=data.get("empty") is True,
                        priority=data["priority"] if "priority" in data else "unchanged")
                else:
                    raise ValueError("action must be start, stop, capacity, client, agent_interval or agent_run")
                result = gate.snapshot()
            elif path == "/api/devices/scan":
                if data:
                    raise ValueError("scan takes no fields")
                try:
                    result = self._devices(self.server.network.scan())
                except RuntimeError as exc:
                    self._json(409, {"error": str(exc)})
                    return
                except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
                    self._json(503, {"error": "network scan unavailable"})
                    return
            elif path == "/api/reset":
                if data:
                    raise ValueError("reset takes no fields")
                result = self.server.market.reset()
            else:
                if data == {"source": "signed_agents"}:
                    result = self.server.market.clear_signed_round()
                elif set(data) != {"meeting_active", "meeting_price", "download_price"}:
                    raise ValueError("round requires meeting_active, meeting_price, download_price")
                else:
                    result = self.server.market.clear_round(**data)
        except AuthError as exc:
            self._json(401, {"error": str(exc)})
            return
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local BandwidthX prototype")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--database", default="data/bandwidthx.sqlite3",
                        help="SQLite audit history path")
    parser.add_argument("--agent-keys", default="data/agent_keys.json",
                        help="local agent HMAC key file path")
    args = parser.parse_args()
    with MarketHTTPServer(("127.0.0.1", args.port), args.database, args.agent_keys) as server:
        print(f"BandwidthX local demo: http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
