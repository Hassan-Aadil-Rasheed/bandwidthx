"""A bounded, one- or two-client Wi-Fi throughput test hosted by this laptop.

This is independent of the auction API. It never changes router settings or
accepts payment. Results are held in memory and identify phones only as A/B.
"""

import argparse
import ipaddress
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bandwidthx.network import LocalNetworkObserver


WEBSITE = Path(__file__).resolve().parent.parent / "website"
DATA_BYTES = 32 * 1024 * 1024
CHUNK = b"X" * 65536


class PhoneLabServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], token: str | None = None,
                 clients: tuple[str, ...] = ("a", "b")):
        if clients not in (("a",), ("a", "b")):
            raise ValueError("clients must be phone A or phones A and B")
        super().__init__(address, PhoneLabHandler)
        self.token = token or secrets.token_urlsafe(18)
        self.clients = clients
        self.lock = threading.Lock()
        self.run_id = 1
        self.ready: set[str] = set()
        self.start_at: float | None = None
        self.sent: dict[str, dict] = {}
        self.results: dict[str, dict] = {}

    @property
    def base(self) -> str:
        return f"/s/{self.token}"

    def snapshot(self) -> dict:
        with self.lock:
            return {"run_id": self.run_id, "ready": sorted(self.ready),
                    "required_clients": list(self.clients),
                    "start_in_ms": None if self.start_at is None else
                    max(0, round((self.start_at - time.monotonic()) * 1000)),
                    "data_bytes": DATA_BYTES,
                    "sent": {key: value.copy() for key, value in self.sent.items()},
                    "results": {key: value.copy() for key, value in self.results.items()},
                    "router_controlled": False, "payment_enabled": False}


class PhoneLabHandler(BaseHTTPRequestHandler):
    server: PhoneLabServer

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, separators=(",", ":")).encode(), "application/json")

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        prefix = self.server.base
        if not parsed.path.startswith(prefix + "/"):
            self._json(404, {"error": "not found"})
            return
        route = parsed.path[len(prefix):]
        if route in (f"/{client}" for client in self.server.clients):
            page = (WEBSITE / "phone-test.html").read_bytes()
            self._send(200, page, "text/html; charset=utf-8")
        elif route == "/status":
            page = (WEBSITE / "phone-host.html").read_bytes()
            self._send(200, page, "text/html; charset=utf-8")
        elif route == "/phone-lab.js":
            self._send(200, (WEBSITE / "phone-lab.js").read_bytes(), "text/javascript; charset=utf-8")
        elif route == "/api/state":
            self._json(200, self.server.snapshot())
        elif route == "/api/data":
            query = parse_qs(parsed.query)
            client = query.get("client", [None])[0]
            run_id = query.get("run", [None])[0]
            with self.server.lock:
                allowed = (client in self.server.clients and run_id == str(self.server.run_id)
                           and self.server.ready == set(self.server.clients)
                           and self.server.start_at is not None
                           and time.monotonic() >= self.server.start_at - 0.5
                           and client not in self.server.sent)
                if allowed:
                    self.server.sent[client] = {"bytes": 0, "server_seconds": 0}
            if not allowed:
                self._json(409, {"error": "test is not ready or this client already transferred"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(DATA_BYTES))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            started = time.monotonic()
            sent = 0
            try:
                for _ in range(DATA_BYTES // len(CHUNK)):
                    self.wfile.write(CHUNK)
                    sent += len(CHUNK)
            except (BrokenPipeError, ConnectionResetError):
                pass
            with self.server.lock:
                self.server.sent[client] = {
                    "bytes": sent, "server_seconds": round(time.monotonic() - started, 3)}
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        if not parsed.path.startswith(self.server.base + "/api/"):
            self._json(404, {"error": "not found"})
            return
        route = parsed.path[len(self.server.base):]
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 512 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("invalid request")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("expected object")
            with self.server.lock:
                if route == "/api/ready":
                    if set(data) != {"client"} or data["client"] not in self.server.clients:
                        raise ValueError("client is not part of this test")
                    if self.server.start_at is not None:
                        raise ValueError("test already started")
                    self.server.ready.add(data["client"])
                    if self.server.ready == set(self.server.clients):
                        self.server.start_at = time.monotonic() + 3
                    response = {"ready": sorted(self.server.ready), "run_id": self.server.run_id}
                elif route == "/api/result":
                    if set(data) != {"client", "run_id", "bytes", "duration_ms"}:
                        raise ValueError("invalid result")
                    client = data["client"]
                    measured = self.server.sent.get(client)
                    duration = data["duration_ms"]
                    if (client not in self.server.clients or type(data["run_id"]) is not int
                            or data["run_id"] != self.server.run_id
                            or type(data["bytes"]) is not int or data["bytes"] != DATA_BYTES
                            or type(duration) is not int or not 1 <= duration <= 120_000
                            or measured is None or measured["bytes"] != DATA_BYTES
                            or client in self.server.results):
                        raise ValueError("result does not match a completed transfer")
                    self.server.results[client] = {
                        "bytes": DATA_BYTES, "client_seconds": round(duration / 1000, 3),
                        "client_mbps": round(DATA_BYTES * 8 / (duration / 1000) / 1_000_000, 2)}
                    response = self.server.results[client]
                elif route == "/api/reset":
                    if data:
                        raise ValueError("reset takes no fields")
                    if self.client_address[0] != self.server.server_address[0]:
                        raise ValueError("only the laptop host can reset the round")
                    self.server.run_id += 1
                    self.server.ready.clear()
                    self.server.start_at = None
                    self.server.sent.clear()
                    self.server.results.clear()
                    response = {"run_id": self.server.run_id}
                else:
                    self._json(404, {"error": "not found"})
                    return
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, response)


def private_bind_address(value: str) -> str:
    address = ipaddress.ip_address(value)
    if (address.version != 4 or not address.is_private or address.is_loopback
            or address.is_link_local or address.is_multicast or address.is_reserved
            or address.is_unspecified):
        raise ValueError("bind address must be this computer's private IPv4 Wi-Fi address")
    return str(address)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a bounded one- or two-phone LAN traffic test")
    parser.add_argument("--bind", help="private IPv4 address of this computer's Wi-Fi adapter")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--clients", type=int, choices=(1, 2), default=2)
    parser.add_argument("--token", help="reuse an existing private test link when restarting")
    args = parser.parse_args()
    observed = LocalNetworkObserver().snapshot()
    own = next((d["address"] for d in observed["devices"] if d["kind"] == "self"), None)
    address = private_bind_address(args.bind or own or "")
    if address != own:
        parser.error("bind address must match this computer's observed Wi-Fi address")
    if args.token and (not 16 <= len(args.token) <= 64 or
                       any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
                           for char in args.token)):
        parser.error("token must be 16-64 URL-safe characters")
    clients = ("a",) if args.clients == 1 else ("a", "b")
    with PhoneLabServer((address, args.port), token=args.token, clients=clients) as server:
        base = f"http://{address}:{server.server_port}{server.base}"
        print(f"Host results: {base}/status", flush=True)
        print(f"Phone A: {base}/a", flush=True)
        if args.clients == 2:
            print(f"Phone B: {base}/b", flush=True)
        print("32 MiB per phone; no router control or payment", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
