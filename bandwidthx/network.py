"""Read-only observations from this computer's Windows network cache.

The neighbor table is passive evidence, not a router client list. It cannot
prove that a peer is currently connected to Wi-Fi or belongs to this user.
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
$selfIp = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.IPAddress -notmatch '^169\.254\.' } |
    Select-Object -First 1 -ExpandProperty IPAddress
$peers = @(Get-NetNeighbor -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
    Where-Object { $_.State -eq 'Reachable' } |
    Select-Object -ExpandProperty IPAddress)
[pscustomobject]@{ gateway = $route.NextHop; self = $selfIp; peers = $peers } |
    ConvertTo-Json -Compress
"""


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
    observed = sorted({ip for peer in peers if (ip := _private_ipv4(peer))})
    devices = []
    if own:
        devices.append({"name": "This computer", "address": own,
                        "status": "local address", "kind": "self"})
    if gateway:
        devices.append({"name": "Internet gateway", "address": gateway,
                        "status": "recently reachable" if gateway in observed else "default route",
                        "kind": "gateway"})
    for address in observed:
        if address not in {own, gateway}:
            devices.append({"name": "Observed LAN device", "address": address,
                            "status": "recently reachable from this computer", "kind": "neighbor"})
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
                result = self.runner(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_QUERY],
                    capture_output=True, text=True, timeout=6, check=True,
                )
                raw = json.loads(result.stdout)
                if not isinstance(raw, dict):
                    raise ValueError("network query did not return an object")
                self._cached = format_observation(raw)
            except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
                self._cached = {"devices": [], "source": "observation_unavailable",
                                "complete_client_list": False}
            return self._cached
