"""Pay-as-you-go Wi-Fi gate: a metering, throttling proxy with x402 payments.

Phones on the same Wi-Fi set this laptop as their HTTP proxy. Every byte they
send or receive through it is counted, throttled by task priority, and paid
for one megabyte at a time through an x402 exchange:

1. When a device's prepaid allowance runs low, its wallet agent asks the
   gate's merchant endpoint for data and receives HTTP 402 with a
   PAYMENT-REQUIRED header (x402 v2 payment requirements).
2. The agent signs a payment payload with the device's wallet key and retries
   with a PAYMENT-SIGNATURE header.
3. The merchant verifies the signature, nonce and balance, debits the wallet,
   credits one megabyte, returns PAYMENT-RESPONSE with a receipt hash, and
   appends the receipt to the hash-chained audit log.

Payments settle in test credits ("bandwidthx:demo-credits"), verified by the
gate itself. They are not Hedera transactions; on-chain settlement stays off
until an eligible account holder configures testnet accounts.

A priority agent reviews each device's traffic on a fixed interval and raises or
lowers its weight. It keeps a share of x402 revenue, and spends it buying API
token allowance from a relayer that alerts when the allowance runs low, so it
pays its own running costs. Token use is metered by the relayer; the decision
policy itself is a deterministic local rule, not a hosted model call.

Throttling applies only to traffic sent through this proxy. HTTPS is relayed
as an opaque tunnel: the gate sees the destination host name and byte counts,
never page contents.
"""

import base64
import collections
import hashlib
import hmac
import html
import ipaddress
import json
import secrets
import socket
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError


MB = 1_000_000
NETWORK = "bandwidthx:demo-credits"
PORTAL_HOST = "bandwidthx.gate"
ALLOWED_PORTS = {80, 443}
TASKS = {
    # task: (weight, label)
    "submission": (10.0, "Hackathon submission"),
    "call": (6.0, "Video call"),
    "browsing": (3.0, "Browsing"),
    "gaming": (1.5, "Gaming"),
    "streaming": (1.0, "Video streaming"),
}
TASK_HOSTS = {
    "submission": ("ethglobal.com", "github.com", "githubusercontent.com", "githubassets.com",
                   "mux.com", "devfolio.co", "hashscan.io", "hedera.com", "x402.org", "vercel.app"),
    "call": ("meet.google.com", "zoom.us", "zoom.com", "teams.microsoft.com", "whatsapp.net",
             "whatsapp.com", "webex.com", "discord.media"),
    "streaming": ("youtube.com", "googlevideo.com", "ytimg.com", "youtu.be", "netflix.com",
                  "nflxvideo.net", "hotstar.com", "jiocinema.com", "primevideo.com", "twitch.tv",
                  "ttvnw.net", "spotify.com", "scdn.co", "instagram.com", "cdninstagram.com",
                  "tiktok.com", "tiktokcdn.com", "fbcdn.net"),
    "gaming": ("steampowered.com", "steamcontent.com", "steamserver.net", "epicgames.com",
               "riotgames.com", "roblox.com", "rbxcdn.com", "pubg.com", "xboxlive.com",
               "playstation.net", "battle.net", "ea.com", "activision.com", "supercell.com"),
}
MIN_RATE_MBPS = 0.15


def classify_host(host: str) -> str:
    host = (host or "").lower().rstrip(".")
    for task, suffixes in TASK_HOSTS.items():
        if any(host == suffix or host.endswith("." + suffix) for suffix in suffixes):
            return task
    return "browsing"


def allocate(capacity_mbps: float, groups: list[dict]) -> dict:
    """Weighted water-filling: share capacity by weight, capped by demand."""
    rates = {}
    remaining = [g for g in groups]
    left = capacity_mbps
    while remaining and left > 1e-9:
        total = sum(g["weight"] for g in remaining)
        satisfied = [g for g in remaining if g["demand"] <= left * g["weight"] / total]
        if not satisfied:
            for g in remaining:
                rates[g["id"]] = left * g["weight"] / total
            left = 0
            break
        for g in satisfied:
            rates[g["id"]] = g["demand"]
            left -= g["demand"]
            remaining.remove(g)
    for g in groups:
        rates[g["id"]] = max(MIN_RATE_MBPS, rates.get(g["id"], MIN_RATE_MBPS))
    return rates


class TokenBucket:
    def __init__(self, rate_mbps: float):
        self._lock = threading.Lock()
        self.set_rate(rate_mbps)
        self._tokens = self._burst
        self._stamp = time.monotonic()
        self.throttled_at = 0.0

    def set_rate(self, rate_mbps: float) -> None:
        with getattr(self, "_lock", threading.Lock()):
            self.rate = max(MIN_RATE_MBPS, rate_mbps) * MB / 8  # bytes per second
            self._burst = max(16_384, self.rate * 0.2)

    def consume(self, amount: int, stop: threading.Event | None = None) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                self._tokens = min(self._burst, self._tokens + (now - self._stamp) * self.rate)
                self._stamp = now
                if self._tokens >= amount or self._tokens >= self._burst:
                    self._tokens -= amount
                    return
                wait = (min(amount, self._burst) - self._tokens) / self.rate
                self.throttled_at = now
            if stop is not None and stop.is_set():
                return
            time.sleep(min(wait, 0.25))


class Flow:
    """All of one device's connections for one task share a pair of buckets."""

    def __init__(self, client: "Client", task: str):
        self.client = client
        self.task = task
        self.down = TokenBucket(1)
        self.up = TokenBucket(1)
        self.connections = 0
        self.window_bytes = 0
        self.throughput_mbps = 0.0
        self.allocated_mbps = 1.0
        self.hosts = collections.deque(maxlen=4)
        self.last_active = time.monotonic()


class Client:
    def __init__(self, ip: str, wallet_millicredits: int):
        self.ip = ip
        self.key = secrets.token_bytes(32)
        self.wallet = wallet_millicredits
        self.allowance = 0
        self.bytes_total = 0
        self.paid = 0
        self.payments = 0
        self.priority = None
        self.flows: dict[str, Flow] = {}
        self.pay_lock = threading.Lock()
        self.blocked = False
        self.multiplier = 1.0
        self.verdict = "not checked yet"
        self.window_tasks: dict[str, int] = collections.Counter()


class Relayer:
    """Sells API token allowance for credits and alerts when it runs low."""

    def __init__(self, tokens: int = 3_500, price_per_1k: int = 2, low_water: int = 2_500):
        self.tokens = tokens
        self.price_per_1k = price_per_1k      # millicredits per 1,000 tokens
        self.low_water = low_water
        self.funded_millicredits = 0
        self.tokens_sold = 0
        self.alerts = collections.deque(maxlen=12)

    def consume(self, tokens: int) -> bool:
        if self.tokens < tokens:
            self.alerts.appendleft({"time": time.time(), "kind": "empty",
                                    "text": f"Allowance empty: {self.tokens} tokens left, {tokens} needed"})
            return False
        self.tokens -= tokens
        if self.tokens < self.low_water:
            self.alerts.appendleft({"time": time.time(), "kind": "low",
                                    "text": f"Low allowance: {self.tokens:,} tokens left"})
        return True

    def fund(self, millicredits: int) -> int:
        tokens = millicredits * 1000 // self.price_per_1k
        self.tokens += tokens
        self.tokens_sold += tokens
        self.funded_millicredits += millicredits
        self.alerts.appendleft({"time": time.time(), "kind": "funded",
                                "text": f"Funded {millicredits / 1000:.3f} credits → +{tokens:,} tokens"})
        return tokens


class PriorityAgent:
    """Re-ranks devices every interval and pays its own way from x402 revenue."""

    FEE_SHARE = 0.25            # share of each window's x402 revenue kept by the agent
    BASE_TOKENS = 300           # tokens per review run
    TOKENS_PER_DEVICE = 150     # plus this many per device reviewed
    TOP_UP = 10                 # millicredits sent to the relayer per top-up

    def __init__(self, gate: "WifiGate", interval: int = 60):
        self.gate = gate
        self.interval = interval
        self.relayer = Relayer()
        self.wallet = 0
        self.revenue = 0
        self.spent = 0
        self.runs = 0
        self.last_run = None
        self.next_run = time.time() + interval
        self.decisions = collections.deque(maxlen=20)
        self._billed_payments = 0

    def due(self) -> bool:
        return time.time() >= self.next_run

    def run(self) -> dict:
        gate = self.gate
        with gate.lock:
            paid = sum(c.paid for c in gate.clients.values())
            fee = int((paid - self._billed_payments) * self.FEE_SHARE)
            self._billed_payments = paid
            self.wallet += fee
            self.revenue += fee
            reviewed = [c for c in gate.clients.values() if sum(c.window_tasks.values())]
            # An empty window costs nothing: there is nothing to decide.
            tokens = self.BASE_TOKENS + self.TOKENS_PER_DEVICE * len(reviewed) if reviewed else 0
            funded = 0
            if reviewed and self.relayer.tokens - tokens < self.relayer.low_water and self.wallet >= self.TOP_UP:
                self.wallet -= self.TOP_UP
                self.spent += self.TOP_UP
                funded = self.relayer.fund(self.TOP_UP)
            changes = []
            if not reviewed:
                status = ("idle: no traffic through the gate in this window" if gate.running
                          else "idle: the gate is off")
            elif self.relayer.consume(tokens):
                for client in reviewed:
                    total = sum(client.window_tasks.values())
                    urgent = (client.window_tasks["submission"] + client.window_tasks["call"]) / total
                    heavy = (client.window_tasks["streaming"] + client.window_tasks["gaming"]) / total
                    name = gate._device_label(client.ip)[0]
                    if urgent >= 0.3:
                        multiplier, verdict = 1.5, f"sped up: {urgent:.0%} submissions or calls"
                    elif heavy >= 0.6:
                        multiplier, verdict = 0.5, f"slowed: {heavy:.0%} streaming or games"
                    else:
                        multiplier, verdict = 1.0, "normal: mixed use"
                    if multiplier != client.multiplier:
                        changes.append(f"{name} (.{client.ip.rsplit('.', 1)[-1]}) {'back to normal' if multiplier == 1 else 'sped up' if multiplier > 1 else 'slowed'}")
                    client.multiplier, client.verdict = multiplier, verdict
                    client.window_tasks.clear()
                status = "ran"
            else:
                status = "skipped: no API tokens"
            self.runs += 1
            self.last_run = time.time()
            self.next_run = self.last_run + self.interval
            decision = {"time": self.last_run, "status": status, "reviewed": len(reviewed),
                        "tokens": tokens, "fee_millicredits": fee, "funded_tokens": funded,
                        "changes": changes, "wallet_millicredits": self.wallet}
            self.decisions.appendleft(decision)
        if gate.store:
            gate.store.record_audit_event({"type": "priority_agent_run", **decision})
        return decision

    def set_interval(self, seconds: int) -> None:
        if seconds not in (15, 60, 300):
            raise ValueError("interval must be 15, 60 or 300 seconds")
        self.interval = seconds
        self.next_run = min(self.next_run, time.time() + seconds)

    def snapshot(self) -> dict:
        r = self.relayer
        return {"interval_seconds": self.interval, "runs": self.runs, "last_run": self.last_run,
                "next_run_in": max(0, round(self.next_run - time.time())),
                "wallet_millicredits": self.wallet, "revenue_millicredits": self.revenue,
                "spent_millicredits": self.spent, "net_millicredits": self.revenue - self.spent,
                "fee_share": self.FEE_SHARE, "decisions": list(self.decisions)[:8],
                "relayer": {"tokens": r.tokens, "low_water": r.low_water, "price_per_1k": r.price_per_1k,
                            "funded_millicredits": r.funded_millicredits, "tokens_sold": r.tokens_sold,
                            "alerts": list(r.alerts)[:6]}}


class WalletAgent:
    """The device's x402 client: answers a 402 challenge with a signed payment."""

    def __init__(self, gate: "WifiGate"):
        self.gate = gate

    def buy(self, client: Client) -> bool:
        url = f"{self.gate.merchant_url}/x402/data?device={client.ip}"
        try:
            urlopen(Request(url), timeout=5)
            return True  # never expected: the merchant always challenges first
        except HTTPError as challenge:
            if challenge.code != 402:
                return False
            required = json.loads(base64.b64decode(challenge.headers["PAYMENT-REQUIRED"]))
        except OSError:
            return False
        offer = required["accepts"][0]
        payload = {"from": client.ip, "to": offer["payTo"], "amount": offer["amount"],
                   "nonce": secrets.token_hex(12), "validBefore": int(time.time()) + 60}
        signature = hmac.new(client.key, _canonical(payload).encode(), hashlib.sha256).hexdigest()
        header = base64.b64encode(_canonical({
            "x402Version": 2, "accepted": offer, "payload": {**payload, "signature": signature},
        }).encode()).decode()
        try:
            with urlopen(Request(url, headers={"PAYMENT-SIGNATURE": header}), timeout=5) as response:
                return response.status == 200
        except OSError:
            return False


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class WifiGate:
    def __init__(self, store=None, devices=None, capacity_mbps: float = 8.0,
                 wallet_millicredits: int = 100, allow_private: bool = False):
        self.store = store
        self.devices = devices or (lambda: {})
        self.capacity_mbps = capacity_mbps
        self.start_wallet = wallet_millicredits
        self.allow_private = allow_private
        self.clients: dict[str, Client] = {}
        self.feed = collections.deque(maxlen=60)
        self.nonces: set[str] = set()
        self.lock = threading.RLock()
        self.agent = WalletAgent(self)
        self.priority_agent = PriorityAgent(self)
        self.proxy = None
        self.merchant = None
        self.stop_event = threading.Event()
        self.started_at = None
        self.lan_ip = None
        self.port = None

    # -- pricing -------------------------------------------------------------
    def price_per_mb(self) -> int:
        """Millicredits per MB, from the dashboard's per-GB tariff."""
        return int(self.store.price_per_gb()) if self.store else 2

    # -- lifecycle -----------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.proxy is not None

    def start(self, host: str = "0.0.0.0", port: int = 8888) -> None:
        with self.lock:
            if self.running:
                return
            self.stop_event.clear()
            self.merchant = ThreadingHTTPServer(("127.0.0.1", 0), _merchant_handler(self))
            threading.Thread(target=self.merchant.serve_forever, daemon=True).start()
            self.proxy = _ProxyServer((host, port), _ProxyHandler, self)
            self.port = self.proxy.server_address[1]
            self.lan_ip = _lan_ip()
            threading.Thread(target=self.proxy.serve_forever, daemon=True).start()
            threading.Thread(target=self._allocator, daemon=True).start()
            self.started_at = time.time()
            self.priority_agent.next_run = time.time() + self.priority_agent.interval

    def stop(self) -> None:
        with self.lock:
            self.stop_event.set()
            for server in (self.proxy, self.merchant):
                if server:
                    server.shutdown()
                    server.server_close()
            self.proxy = self.merchant = None

    @property
    def merchant_url(self) -> str:
        return f"http://127.0.0.1:{self.merchant.server_address[1]}"

    # -- clients, flows, billing --------------------------------------------
    def client(self, ip: str) -> Client:
        with self.lock:
            if ip not in self.clients:
                self.clients[ip] = Client(ip, self.start_wallet)
            return self.clients[ip]

    def flow(self, client: Client, host: str) -> Flow:
        task = client.priority or classify_host(host)
        with self.lock:
            flow = client.flows.get(task)
            if flow is None:
                flow = client.flows[task] = Flow(client, task)
                rate = self.capacity_mbps / max(1, self._active_flow_count())
                flow.down.set_rate(rate)
                flow.up.set_rate(rate)
                flow.allocated_mbps = rate
            if host not in flow.hosts:
                flow.hosts.append(host)
            flow.connections += 1
            flow.last_active = time.monotonic()
            return flow

    def _active_flow_count(self) -> int:
        return sum(1 for c in self.clients.values() for f in c.flows.values() if f.connections) + 1

    def ensure_paid(self, client: Client, upcoming: int = 1) -> bool:
        """Top up the allowance through x402 when it runs low."""
        if client.allowance >= upcoming + 256_000:
            return True
        with client.pay_lock:
            while client.allowance < upcoming + 256_000:
                if not self.agent.buy(client):
                    client.blocked = client.allowance < upcoming
                    return not client.blocked
            client.blocked = False
            return True

    def charge(self, flow: Flow, amount: int) -> bool:
        client = flow.client
        if not self.ensure_paid(client, amount):
            return False
        with self.lock:
            client.allowance -= amount
            client.bytes_total += amount
            client.window_tasks[flow.task] += amount
            flow.window_bytes += amount
            flow.last_active = time.monotonic()
        return True

    def settle(self, device: str, header: str) -> tuple[int, dict, dict]:
        """Merchant side of x402: verify a payment and credit one megabyte."""
        client = self.clients.get(device)
        if client is None:
            return 400, {}, {"error": "unknown device"}
        try:
            message = json.loads(base64.b64decode(header))
            payload = dict(message["payload"])
            signature = payload.pop("signature")
        except (ValueError, KeyError, TypeError):
            return 400, {}, {"error": "malformed payment"}
        price = self.price_per_mb()
        expected = hmac.new(client.key, _canonical(payload).encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, str(signature)):
            return 402, {}, {"error": "bad signature"}
        if payload.get("from") != device or int(payload.get("amount", -1)) != price:
            return 402, {}, {"error": "payment does not match the offer"}
        if payload.get("validBefore", 0) < time.time():
            return 402, {}, {"error": "payment expired"}
        with self.lock:
            if payload["nonce"] in self.nonces:
                return 402, {}, {"error": "nonce already used"}
            if client.wallet < price:
                return 402, {}, {"error": "insufficient wallet balance"}
            self.nonces.add(payload["nonce"])
            client.wallet -= price
            client.allowance += MB
            client.paid += price
            client.payments += 1
            receipt = hashlib.sha256(_canonical(message).encode()).hexdigest()
            name, device_type = self._device_label(device)
            entry = {"time": time.time(), "device": device, "name": name, "device_type": device_type,
                     "amount_millicredits": price, "bytes": MB, "receipt": receipt,
                     "network": NETWORK, "payments": client.payments}
            self.feed.appendleft(entry)
        if self.store:
            self.store.record_audit_event({"type": "x402_payment", **entry})
        response = {"success": True, "transaction": receipt, "network": NETWORK, "payer": device}
        return 200, response, {"credited_bytes": MB, "receipt": receipt}

    def _device_label(self, ip: str) -> tuple[str, str]:
        try:
            info = self.devices().get(ip) or {}
        except Exception:  # device lookup is cosmetic; never break billing
            info = {}
        return info.get("name") or ip, info.get("device_type") or "unknown"

    # -- allocation ----------------------------------------------------------
    def _allocator(self) -> None:
        interval = 0.5
        while not self.stop_event.wait(interval):
            with self.lock:
                now = time.monotonic()
                groups, flows = [], {}
                for client in self.clients.values():
                    for task, flow in list(client.flows.items()):
                        flow.throughput_mbps = flow.window_bytes * 8 / MB / interval
                        flow.window_bytes = 0
                        if not flow.connections and now - flow.last_active > 5:
                            del client.flows[task]
                            continue
                        if not flow.connections:
                            continue
                        busy = max(flow.down.throttled_at, flow.up.throttled_at) > now - 1.0
                        demand = float("inf") if busy else flow.throughput_mbps * 1.5 + 0.3
                        key = f"{client.ip}|{task}"
                        groups.append({"id": key, "weight": TASKS[task][0] * client.multiplier, "demand": demand})
                        flows[key] = flow
                for key, rate in allocate(self.capacity_mbps, groups).items():
                    flows[key].allocated_mbps = rate
                    flows[key].down.set_rate(rate)
                    flows[key].up.set_rate(rate)
            if self.priority_agent.due():
                self.priority_agent.run()

    # -- dashboard -----------------------------------------------------------
    def set_capacity(self, mbps: float) -> None:
        if not isinstance(mbps, (int, float)) or not 1 <= mbps <= 200:
            raise ValueError("capacity_mbps must be from 1 to 200")
        self.capacity_mbps = float(mbps)

    def update_client(self, ip: str, *, top_up: int | None = None, empty: bool = False,
                      priority: str | None = "unchanged") -> None:
        client = self.clients.get(ip)
        if client is None:
            raise ValueError("unknown device")
        with self.lock:
            if top_up is not None:
                if type(top_up) is not int or not 1 <= top_up <= 10_000:
                    raise ValueError("top_up must be 1 to 10000 millicredits")
                client.wallet += top_up
                client.blocked = False
            if empty:
                client.wallet = 0
            if priority != "unchanged":
                if priority is not None and priority not in TASKS:
                    raise ValueError("unknown priority")
                client.priority = priority

    def snapshot(self) -> dict:
        with self.lock:
            clients = []
            for client in self.clients.values():
                name, device_type = self._device_label(client.ip)
                flows = sorted(client.flows.values(), key=lambda f: -TASKS[f.task][0])
                clients.append({
                    "ip": client.ip, "name": name, "device_type": device_type,
                    "priority": client.priority, "blocked": client.blocked,
                    "multiplier": client.multiplier, "verdict": client.verdict,
                    "wallet_millicredits": client.wallet, "paid_millicredits": client.paid,
                    "payments": client.payments, "bytes_total": client.bytes_total,
                    "allowance_bytes": max(0, client.allowance),
                    "throughput_mbps": round(sum(f.throughput_mbps for f in flows), 3),
                    "allocated_mbps": round(sum(f.allocated_mbps for f in flows if f.connections), 3),
                    "connections": sum(f.connections for f in flows),
                    "flows": [{"task": f.task, "label": TASKS[f.task][1], "connections": f.connections,
                               "allocated_mbps": round(f.allocated_mbps, 3),
                               "throughput_mbps": round(f.throughput_mbps, 3),
                               "hosts": list(f.hosts)} for f in flows],
                })
            clients.sort(key=lambda c: (-c["connections"], c["ip"]))
            return {
                "running": self.running, "lan_ip": self.lan_ip, "port": self.port,
                "capacity_mbps": self.capacity_mbps, "price_per_mb_millicredits": self.price_per_mb(),
                "network": NETWORK, "onchain_settlement": False,
                "payments_count": sum(c.payments for c in self.clients.values()),
                "payments_millicredits": sum(c.paid for c in self.clients.values()),
                "throughput_mbps": round(sum(c["throughput_mbps"] for c in clients), 3),
                "tasks": {task: {"weight": weight, "label": label} for task, (weight, label) in TASKS.items()},
                "clients": clients, "feed": list(self.feed)[:25],
                "agent": self.priority_agent.snapshot(),
            }


def _lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # no packet is sent for UDP connect
            return probe.getsockname()[0]
    except OSError:
        return None


def _merchant_handler(gate: WifiGate):
    class Merchant(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, status, body, headers=None):
            data = json.dumps(body).encode()
            self.send_response(status)
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parts = urlsplit(self.path)
            if parts.path != "/x402/data":
                self._reply(404, {"error": "not found"})
                return
            device = parse_qs(parts.query).get("device", [""])[0]
            signature = self.headers.get("PAYMENT-SIGNATURE")
            if not signature:
                required = {"x402Version": 2, "error": "payment required", "accepts": [{
                    "scheme": "exact", "network": NETWORK, "amount": str(gate.price_per_mb()),
                    "asset": "millicredit", "payTo": "bandwidthx-gate", "maxTimeoutSeconds": 60,
                    "resource": f"wifi://{device}/1MB", "description": "1 MB of metered Wi-Fi",
                }]}
                encoded = base64.b64encode(_canonical(required).encode()).decode()
                self._reply(402, required, {"PAYMENT-REQUIRED": encoded})
                return
            status, response, body = gate.settle(device, signature)
            headers = {"PAYMENT-RESPONSE": base64.b64encode(_canonical(response).encode()).decode()} if status == 200 else {}
            self._reply(status, body, headers)
    return Merchant


class _ProxyServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, gate: WifiGate):
        self.gate = gate
        super().__init__(address, handler)

    def verify_request(self, request, client_address) -> bool:
        address = ipaddress.ip_address(client_address[0])
        return address.is_loopback or address.is_private


def _public_destination(host: str, port: int, allow_private: bool) -> tuple[str, int]:
    if port not in ALLOWED_PORTS and not allow_private:
        raise PermissionError("only ports 80 and 443 are relayed")
    for family, _, _, _, sockaddr in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        address = ipaddress.ip_address(sockaddr[0])
        if allow_private or address.is_global:
            return sockaddr[0], port
    raise PermissionError("destination is not a public address")


class _ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self):
        gate: WifiGate = self.server.gate
        sock: socket.socket = self.request
        sock.settimeout(60)
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(8192)
            if not chunk or len(head) > 32_768:
                return
            head += chunk
        header_bytes, _, rest = head.partition(b"\r\n\r\n")
        lines = header_bytes.decode("latin-1").split("\r\n")
        try:
            method, target, version = lines[0].split(" ", 2)
        except ValueError:
            return
        client = gate.client(self.client_address[0])
        if method == "CONNECT":
            host, _, port = target.rpartition(":")
            host, port = host.strip("[]"), int(port or 443)
        else:
            parts = urlsplit(target)
            host, port = parts.hostname or "", parts.port or 80
            if host == PORTAL_HOST:
                self._portal(gate, client, method, parts, rest, lines)
                return
        if not gate.ensure_paid(client):
            self._simple(402, "Payment Required",
                         "Your BandwidthX wallet is empty. Ask the operator to top it up.")
            return
        try:
            address = _public_destination(host, port, gate.allow_private)
            upstream = socket.create_connection(address, timeout=10)
        except (OSError, PermissionError, ValueError) as error:
            self._simple(502, "Bad Gateway", f"Could not reach {html.escape(host)}: {html.escape(str(error))}")
            return
        flow = gate.flow(client, host)
        try:
            if method == "CONNECT":
                sock.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                first = rest
            else:
                parts = urlsplit(target)
                path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
                headers = [line for line in lines[1:] if not line.lower().startswith(("proxy-", "connection:"))]
                first = (f"{method} {path} {version}\r\n" + "\r\n".join(headers)
                         + "\r\nConnection: close\r\n\r\n").encode("latin-1") + rest
            if first:
                if not gate.charge(flow, len(first)):
                    return
                flow.up.consume(len(first), gate.stop_event)
                upstream.sendall(first)
            done = threading.Event()
            pump = threading.Thread(target=self._pump, args=(gate, flow, sock, upstream, flow.up, done), daemon=True)
            pump.start()
            self._pump(gate, flow, upstream, sock, flow.down, done)
            pump.join(timeout=2)
        finally:
            with gate.lock:
                flow.connections -= 1
            for s in (upstream, sock):
                try:
                    s.close()
                except OSError:
                    pass

    @staticmethod
    def _pump(gate, flow, source, target, bucket, done):
        try:
            source.settimeout(60)
            while not done.is_set() and not gate.stop_event.is_set():
                data = source.recv(16_384)
                if not data:
                    break
                bucket.consume(len(data), gate.stop_event)
                if not gate.charge(flow, len(data)):
                    break
                target.sendall(data)
        except OSError:
            pass
        finally:
            done.set()
            for s in (source, target):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _simple(self, status, reason, message):
        body = (f"<!doctype html><meta name=viewport content='width=device-width'><title>{reason}</title>"
                f"<body style='font-family:system-ui;padding:24px'><h2>BandwidthX Wi-Fi</h2><p>{message}</p>").encode()
        try:
            self.request.sendall(f"HTTP/1.1 {status} {reason}\r\nContent-Type: text/html; charset=utf-8\r\n"
                                 f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        except OSError:
            pass

    def _portal(self, gate, client, method, parts, rest, lines):
        """http://bandwidthx.gate/ shows the device its bill and lets it declare its task."""
        if method == "POST" and parts.path == "/priority":
            length = next((int(line.split(":", 1)[1]) for line in lines if line.lower().startswith("content-length:")), 0)
            body = rest
            while len(body) < min(length, 1024):
                more = self.request.recv(1024)
                if not more:
                    break
                body += more
            choice = parse_qs(body.decode("latin-1")).get("task", [""])[0]
            gate.update_client(client.ip, priority=choice if choice in TASKS else None)
        name, device_type = gate._device_label(client.ip)
        price = gate.price_per_mb()
        options = "".join(
            f"<button name=task value={task} style='display:block;width:100%;margin:6px 0;padding:12px;"
            f"border-radius:10px;border:1px solid #ccc;background:{'#6d5dfc;color:#fff' if client.priority == task else '#fff'}'>"
            f"{label}</button>" for task, (_, label) in TASKS.items())
        message = (f"<p><b>{html.escape(name)}</b> ({client.ip})</p>"
                   f"<p>Wallet: <b>{client.wallet / 1000:.3f}</b> test credits · {price / 1000:.3f} per MB, paid by x402</p>"
                   f"<p>Used {client.bytes_total / MB:.1f} MB · {client.payments} payments</p>"
                   f"<form method=post action='http://{PORTAL_HOST}/priority'><p>What are you doing right now?</p>{options}"
                   f"<button name=task value=auto style='margin-top:8px;padding:10px;border:0;background:none;color:#6d5dfc'>Let the gate decide</button></form>")
        self._simple(200, "OK", message)
