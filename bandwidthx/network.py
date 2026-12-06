"""Observations from this computer's Windows network cache.

The neighbor table is passive evidence, not a router client list. It cannot
prove that a peer is currently connected to Wi-Fi or belongs to this user.
A user-started scan pings each address on the local /24 once so Windows
resolves every device that answers ARP, then reads the same table again.
"""

import ipaddress
import json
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
    ForEach-Object { [pscustomobject]@{ ip = $_.IPAddress; state = [string]$_.State } })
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
$replied = @($pings | Where-Object { $_.Status -eq 'RanToCompletion' -and $_.Result.Status -eq 'Success' } |
    ForEach-Object { $_.Result.Address.IPAddressToString })
Start-Sleep -Milliseconds 400
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
    Sort-Object RouteMetric,InterfaceMetric | Select-Object -First 1
$found = @(Get-NetNeighbor -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.State -in 'Reachable','Stale','Delay','Probe' } | Select-Object -ExpandProperty IPAddress)
$all = @($found + $replied | Sort-Object -Unique)
$lookups = @{}
foreach ($ip in $all) { $lookups[$ip] = [System.Net.Dns]::GetHostEntryAsync($ip) }
try { [System.Threading.Tasks.Task]::WaitAll([System.Threading.Tasks.Task[]]@($lookups.Values), 2500) | Out-Null } catch {}
$peers = foreach ($ip in $all) {
    $task = $lookups[$ip]
    $name = if ($task.Status -eq 'RanToCompletion') { $task.Result.HostName } else { $null }
    [pscustomobject]@{ ip = $ip; state = if ($replied -contains $ip) { 'Replied' } else { 'Resolved' }; name = $name }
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
            observed[ip] = {"state": entry.get("state"), "name": _host_name(entry.get("name"))}
    devices = []
    if own:
        devices.append({"name": "This computer", "address": own,
                        "status": "local address", "kind": "self"})
    if gateway:
        devices.append({"name": "Internet gateway", "address": gateway,
                        "status": STATUS.get(observed.get(gateway, {}).get("state"), "default route"),
                        "kind": "gateway"})
    for address in sorted(observed, key=ipaddress.ip_address):
        if address not in {own, gateway}:
            info = observed[address]
            devices.append({"name": info["name"] or "LAN device", "address": address,
                            "status": STATUS.get(info["state"], "seen recently"), "kind": "neighbor"})
    return {"devices": devices, "source": "windows_neighbor_cache",
            "complete_client_list": False}


class LocalNetworkObserver:
    def __init__(self, clock=time.monotonic, runner=subprocess.run, ttl_seconds=10):
        self.clock = clock
        self.runner = runner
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
                entry.setdefault("name", scanned[1].get("name"))
                # Just after a scan the cache is still verifying; the scan's answer is fresher.
                if now - scanned[0] < 120 and entry.get("state") != "Reachable":
                    entry["state"] = scanned[1].get("state")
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
            targets = scan_targets(_private_ipv4(base.get("self")), base.get("prefix"))
            if not targets:
                raise ValueError("no private IPv4 subnet to scan")
            script = SCAN_QUERY.replace("__TARGETS__", ",".join(f"'{ip}'" for ip in targets))
            found = self._run(script, 25).get("peers") or []
            found = found if isinstance(found, list) else [found]
            now = self.clock()
            for peer in found:
                ip = _private_ipv4(peer.get("ip")) if isinstance(peer, dict) else None
                if ip:
                    self._scanned[ip] = (now, {"ip": ip, "state": peer.get("state"),
                                               "name": _host_name(peer.get("name"))})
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
