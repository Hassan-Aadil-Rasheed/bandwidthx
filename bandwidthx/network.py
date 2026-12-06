"""Observations from this computer's Windows network cache.

The neighbor table is passive evidence, not a router client list. It cannot
prove that a peer is currently connected to Wi-Fi or belongs to this user.
A user-started scan pings each address on the local /24 once so Windows
resolves every device that answers ARP, then reads the same table again.

Device types (phone, computer, TV) are best-effort guesses from the name a
device announces, two well-known service ports, ping TTL, and whether its Wi-Fi
address is randomized. Each guess carries the evidence it rests on. MAC
addresses are read locally to spot randomized addresses and never returned.
"""

import concurrent.futures
import ipaddress
import json
import socket
import struct
import subprocess
import sys
import threading
import time


WINDOWS_QUERY = r"""
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
    Sort-Object RouteMetric,InterfaceMetric | Select-Object -First 1
if ($null -eq $route) { throw 'No IPv4 default route' }
$self = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.IPAddress -notmatch '^169\.254\.' } | Select-Object -First 1
$peers = @(Get-NetNeighbor -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.State -in 'Reachable','Stale','Delay','Probe' } |
    ForEach-Object { [pscustomobject]@{ ip = $_.IPAddress; state = [string]$_.State;
                                        private = ($_.LinkLayerAddress -match '^.[26AE]') } })
[pscustomobject]@{ gateway = $route.NextHop; self = $self.IPAddress; prefix = $self.PrefixLength; peers = $peers } |
    ConvertTo-Json -Compress -Depth 3
"""

# Pings run in parallel with a short timeout; devices that ignore ping still
# answer ARP, which is what puts them in the neighbor table. Host names come
# from reverse DNS (usually the router's DHCP names) and may be missing.
SCAN_QUERY = r"""
$targets = @(__TARGETS__)
$pings = foreach ($target in $targets) { (New-Object System.Net.NetworkInformation.Ping).SendPingAsync($target, 600) }
try { [System.Threading.Tasks.Task]::WaitAll([System.Threading.Tasks.Task[]]$pings) } catch {}
$ttl = @{}
foreach ($ping in $pings) {
    if ($ping.Status -eq 'RanToCompletion' -and $ping.Result.Status -eq 'Success') {
        $ttl[$ping.Result.Address.IPAddressToString] = if ($ping.Result.Options) { $ping.Result.Options.Ttl } else { 0 }
    }
}
Start-Sleep -Milliseconds 400
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
    Sort-Object RouteMetric,InterfaceMetric | Select-Object -First 1
$neighbors = @(Get-NetNeighbor -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.State -in 'Reachable','Stale','Delay','Probe' })
$private = @{}
foreach ($n in $neighbors) { $private[$n.IPAddress] = ($n.LinkLayerAddress -match '^.[26AE]') }
$all = @(@($neighbors | ForEach-Object { $_.IPAddress }) + @($ttl.Keys) | Sort-Object -Unique)
$lookups = @{}
foreach ($ip in $all) { $lookups[$ip] = [System.Net.Dns]::GetHostEntryAsync($ip) }
try { [System.Threading.Tasks.Task]::WaitAll([System.Threading.Tasks.Task[]]@($lookups.Values), 2500) | Out-Null } catch {}
$peers = foreach ($ip in $all) {
    $task = $lookups[$ip]
    $name = if ($task.Status -eq 'RanToCompletion') { $task.Result.HostName } else { $null }
    [pscustomobject]@{ ip = $ip; state = if ($ttl.ContainsKey($ip)) { 'Replied' } else { 'Resolved' };
                       name = $name; private = $private[$ip]; ttl = $ttl[$ip] }
}
[pscustomobject]@{ peers = @($peers) } | ConvertTo-Json -Compress -Depth 3
"""

STATUS = {
    "Reachable": "reachable now",
    "Delay": "reachable now",
    "Probe": "seen recently",
    "Stale": "seen recently",
    "Replied": "answered scan",
    "Resolved": "answered scan (ping blocked)",
}
SCAN_MEMORY_SECONDS = 15 * 60
DEFAULT_NAMES = {"phone": "Phone", "computer": "Laptop / PC", "tv": "TV / media", "unknown": "LAN device"}
IPHONE_SYNC_PORT = 62078   # lockdownd on iPhone and iPad
SMB_PORT = 445             # Windows file sharing, also macOS when enabled

PHONE_HINTS = ("iphone", "ipad", "android", "galaxy", "pixel", "redmi", "xiaomi", "oneplus",
               "oppo", "vivo", "realme", "poco", "huawei", "honor", "motorola", "moto-", "nokia")
COMPUTER_HINTS = ("macbook", "imac", "mac-mini", "macmini", "laptop", "desktop", "thinkpad",
                  "surface", "-pc", "windows", "ubuntu", "workstation", "notebook")
TV_HINTS = ("chromecast", "roku", "firetv", "fire-tv", "bravia", "appletv", "apple-tv",
            "androidtv", "android-tv", "smarttv", "webos")


def _host_name(value: object) -> str | None:
    """Keep a short, printable LAN host name; drop IP-shaped or odd values."""
    if not isinstance(value, str):
        return None
    name = value.strip().rstrip(".")
    for suffix in (".lan", ".local", ".home", ".localdomain"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    if not name or len(name) > 63 or not all(c.isalnum() or c in "-_." for c in name):
        return None
    try:
        ipaddress.ip_address(name)
        return None
    except ValueError:
        return name


def classify(info: dict) -> dict:
    """Best-effort device type with the evidence behind it."""
    name = (info.get("name") or "").lower()
    tokens = set(name.replace("_", "-").replace(".", "-").split("-"))
    ports = set(info.get("ports") or [])
    ttl = info.get("ttl")
    if name and (any(hint in name for hint in TV_HINTS) or "tv" in tokens):
        return {"device_type": "tv", "type_basis": "announced name", "type_confident": True}
    if name and any(hint in name for hint in PHONE_HINTS):
        return {"device_type": "phone", "type_basis": "announced name", "type_confident": True}
    if name and any(hint in name for hint in COMPUTER_HINTS):
        return {"device_type": "computer", "type_basis": "announced name", "type_confident": True}
    if IPHONE_SYNC_PORT in ports:
        return {"device_type": "phone", "type_basis": "iPhone/iPad sync service", "type_confident": True}
    if SMB_PORT in ports:
        return {"device_type": "computer", "type_basis": "file-sharing service", "type_confident": True}
    if isinstance(ttl, int) and 64 < ttl <= 128:
        return {"device_type": "computer", "type_basis": "Windows ping signature", "type_confident": False}
    if info.get("private"):
        return {"device_type": "phone", "type_basis": "private Wi-Fi address, typical of phones",
                "type_confident": False}
    return {"device_type": "unknown", "type_basis": "no identifying signal", "type_confident": False}


def scan_targets(own: str | None, prefix: object) -> list[str]:
    """Hosts to probe: this computer's subnet, never wider than a /24."""
    if not own or not isinstance(prefix, int):
        return []
    network = ipaddress.ip_network(f"{own}/{max(24, min(30, prefix))}", strict=False)
    return [str(host) for host in network.hosts() if str(host) != own and _private_ipv4(str(host))]


def _private_ipv4(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    if (address.version != 4 or not address.is_private or address.is_loopback
            or address.is_link_local or address.is_unspecified or address.is_multicast
            or address.is_reserved):
        return None
    return str(address)


def _read_dns_name(data: bytes, offset: int) -> tuple[str, int]:
    labels, end, hops = [], None, 0
    while True:
        if offset >= len(data) or hops > 16:
            raise ValueError("bad DNS name")
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:
            if end is None:
                end = offset + 2
            offset = ((length & 0x3F) << 8) | data[offset + 1]
            hops += 1
            continue
        labels.append(data[offset + 1:offset + 1 + length].decode("utf-8", "replace"))
        offset += 1 + length
    return ".".join(labels), end if end is not None else offset


def mdns_name(ip: str, timeout: float = 0.8) -> str | None:
    """Ask a device directly (unicast mDNS) for the name it announces."""
    reverse = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    query = (struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0)
             + b"".join(bytes([len(part)]) + part.encode() for part in reverse.split("."))
             + b"\0" + struct.pack(">HH", 12, 0x8001))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        try:
            sock.sendto(query, (ip, 5353))
            data, source = sock.recvfrom(4096)
        except OSError:
            return None
    if source[0] != ip or len(data) < 12:
        return None
    try:
        questions, answers = struct.unpack(">HH", data[4:8])
        offset = 12
        for _ in range(questions):
            offset = _read_dns_name(data, offset)[1] + 4
        for _ in range(answers):
            offset = _read_dns_name(data, offset)[1]
            rtype, _, _, length = struct.unpack(">HHIH", data[offset:offset + 10])
            offset += 10
            if rtype == 12:
                return _read_dns_name(data, offset)[0]
            offset += length
    except (ValueError, struct.error, IndexError):
        return None
    return None


def _port_open(ip: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_devices(ips: list[str]) -> dict[str, dict]:
    """Announced name plus two service ports, for devices the scan found."""
    def probe(ip):
        return ip, {"mdns": mdns_name(ip),
                    "ports": [port for port in (IPHONE_SYNC_PORT, SMB_PORT) if _port_open(ip, port)]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        return dict(pool.map(probe, ips))


def format_observation(raw: dict) -> dict:
    """Normalize OS output and omit MAC addresses, SSIDs, and public IPs."""
    own = _private_ipv4(raw.get("self"))
    gateway = _private_ipv4(raw.get("gateway"))
    peers = raw.get("peers", [])
    if not isinstance(peers, list):
        peers = [peers]
    observed: dict[str, dict] = {}
    for peer in peers:
        entry = peer if isinstance(peer, dict) else {"ip": peer, "state": "Reachable"}
        ip = _private_ipv4(entry.get("ip"))
        if ip and ip not in observed:
            observed[ip] = {"state": entry.get("state"), "name": _host_name(entry.get("name")),
                            "private": entry.get("private") is True,
                            "ttl": entry.get("ttl") if isinstance(entry.get("ttl"), int) else None,
                            "ports": [p for p in entry.get("ports") or [] if isinstance(p, int)]}
    devices = []
    if own:
        devices.append({"name": "This computer", "address": own, "status": "local address",
                        "kind": "self", "device_type": "computer", "type_basis": "this machine",
                        "type_confident": True})
    if gateway:
        devices.append({"name": "Internet gateway", "address": gateway,
                        "status": STATUS.get(observed.get(gateway, {}).get("state"), "default route"),
                        "kind": "gateway", "device_type": "router", "type_basis": "default route",
                        "type_confident": True})
    for address in sorted(observed, key=ipaddress.ip_address):
        if address not in {own, gateway}:
            info = observed[address]
            guess = classify(info)
            devices.append({"name": info["name"] or DEFAULT_NAMES[guess["device_type"]],
                            "address": address, "status": STATUS.get(info["state"], "seen recently"),
                            "kind": "neighbor", **guess})
    return {"devices": devices, "source": "windows_neighbor_cache",
            "complete_client_list": False}


class LocalNetworkObserver:
    def __init__(self, clock=time.monotonic, runner=subprocess.run, ttl_seconds=10,
                 prober=probe_devices):
        self.clock = clock
        self.runner = runner
        self.prober = prober
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._cached = None
        self._checked_at = float("-inf")
        self._raw = None
        self._scanned: dict[str, tuple[float, dict]] = {}
        self._scan_lock = threading.Lock()
        self.last_scan = None

    def _run(self, script: str, timeout: float) -> dict:
        result = self.runner(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=timeout, check=True,
        )
        raw = json.loads(result.stdout)
        if not isinstance(raw, dict):
            raise ValueError("network query did not return an object")
        return raw

    def _merge_scanned(self, raw: dict, now: float) -> dict:
        """Add devices found by a recent scan that the cache has since dropped."""
        self._scanned = {ip: item for ip, item in self._scanned.items()
                         if now - item[0] < SCAN_MEMORY_SECONDS}
        peers = raw.get("peers") or []
        peers = list(peers) if isinstance(peers, list) else [peers]
        present = set()
        merged = []
        for peer in peers:
            entry = dict(peer) if isinstance(peer, dict) else {"ip": peer, "state": "Reachable"}
            scanned = self._scanned.get(entry.get("ip"))
            if scanned:
                found_at, info = scanned
                for key in ("name", "ttl", "ports"):
                    if entry.get(key) is None:
                        entry[key] = info.get(key)
                entry["private"] = entry.get("private") or info.get("private")
                # Just after a scan the cache is still verifying; the scan's answer is fresher.
                if now - found_at < 120 and entry.get("state") != "Reachable":
                    entry["state"] = info.get("state")
            present.add(entry.get("ip"))
            merged.append(entry)
        merged += [item[1] for ip, item in self._scanned.items() if ip not in present]
        return {**raw, "peers": merged}

    def scan(self) -> dict:
        """Ping the local subnet once, then return the refreshed observation."""
        if sys.platform != "win32":
            return {"devices": [], "source": "unsupported_host", "complete_client_list": False}
        if not self._scan_lock.acquire(blocking=False):
            raise RuntimeError("a scan is already running")
        try:
            base = self._raw or self._run(WINDOWS_QUERY, 6)
            own = _private_ipv4(base.get("self"))
            gateway = _private_ipv4(base.get("gateway"))
            targets = scan_targets(own, base.get("prefix"))
            if not targets:
                raise ValueError("no private IPv4 subnet to scan")
            script = SCAN_QUERY.replace("__TARGETS__", ",".join(f"'{ip}'" for ip in targets))
            found = self._run(script, 25).get("peers") or []
            found = found if isinstance(found, list) else [found]
            peers = {}
            for peer in found:
                ip = _private_ipv4(peer.get("ip")) if isinstance(peer, dict) else None
                if ip and ip in targets:
                    peers[ip] = peer
            probes = self.prober([ip for ip in peers if ip != gateway]) if peers else {}
            now = self.clock()
            for ip, peer in peers.items():
                probe = probes.get(ip, {})
                self._scanned[ip] = (now, {
                    "ip": ip, "state": peer.get("state"),
                    "name": _host_name(probe.get("mdns")) or _host_name(peer.get("name")),
                    "private": peer.get("private") is True,
                    "ttl": peer.get("ttl") if isinstance(peer.get("ttl"), int) else None,
                    "ports": probe.get("ports") or []})
            self.last_scan = {"probed": len(targets), "found": len(self._scanned)}
            with self._lock:
                self._checked_at = float("-inf")
            return self.snapshot()
        finally:
            self._scan_lock.release()

    def snapshot(self) -> dict:
        with self._lock:
            now = self.clock()
            if self._cached is not None and now - self._checked_at < self.ttl_seconds:
                return self._cached
            self._checked_at = now
            if sys.platform != "win32":
                self._cached = {"devices": [], "source": "unsupported_host",
                                "complete_client_list": False}
                return self._cached
            try:
                self._raw = self._run(WINDOWS_QUERY, 6)
                self._cached = format_observation(self._merge_scanned(self._raw, now))
            except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
                self._cached = {"devices": [], "source": "observation_unavailable",
                                "complete_client_list": False}
            return self._cached
