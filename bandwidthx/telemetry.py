"""Read-only counters for this computer's current Windows network adapter.

These counters aggregate traffic to and from the host. They do not reveal
packets on other clients or prove throughput through a router.
"""

from datetime import datetime, timezone
import json
import subprocess
import sys
import threading
import time


WINDOWS_COUNTER_QUERY = r"""
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
    Sort-Object RouteMetric,InterfaceMetric | Select-Object -First 1
if ($null -eq $route) { throw 'No IPv4 default route' }
$adapter = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop
$stats = Get-NetAdapterStatistics -Name $adapter.Name -ErrorAction Stop
[pscustomobject]@{
    interface = $adapter.Name
    rx_bytes = [long]$stats.ReceivedBytes
    tx_bytes = [long]$stats.SentBytes
    rx_packets = [long]$stats.ReceivedUnicastPackets
    tx_packets = [long]$stats.SentUnicastPackets
    rx_discards = [long]$stats.ReceivedDiscardedPackets
    tx_discards = [long]$stats.OutboundDiscardedPackets
} | ConvertTo-Json -Compress
"""

COUNTERS = ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets", "rx_discards", "tx_discards")


def parse_counters(raw: dict) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("interface"), str):
        raise ValueError("invalid adapter counters")
    values = {"interface": raw["interface"][:80]}
    for name in COUNTERS:
        value = raw.get(name)
        if type(value) is not int or value < 0:
            raise ValueError(f"invalid {name}")
        values[name] = value
    return values


class HostTelemetry:
    def __init__(self, clock=time.monotonic, runner=subprocess.run, ttl_seconds=2):
        self.clock = clock
        self.runner = runner
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._last_raw: dict | None = None
        self._last_at: float | None = None
        self._cached: dict | None = None

    def snapshot(self) -> dict:
        with self._lock:
            now = self.clock()
            if self._cached is not None and self._last_at is not None and now - self._last_at < self.ttl_seconds:
                return self._cached
            if sys.platform != "win32":
                self._cached = {"available": False, "scope": "this_computer_only",
                                "source": "unsupported_host"}
                self._last_at = now
                return self._cached
            try:
                result = self.runner(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_COUNTER_QUERY],
                    capture_output=True, text=True, timeout=8, check=True,
                )
                raw = parse_counters(json.loads(result.stdout))
                measured_at = self.clock()
                elapsed = measured_at - self._last_at if self._last_at is not None else 0
                def rate(name: str) -> float:
                    if not self._last_raw or elapsed <= 0 or raw["interface"] != self._last_raw["interface"]:
                        return 0.0
                    return max(0, raw[name] - self._last_raw[name]) / elapsed
                self._cached = {"available": True, "scope": "this_computer_only",
                                "source": "windows_adapter_counters", "interface": raw["interface"],
                                "sampled_at": datetime.now(timezone.utc).isoformat(),
                                "rx_mbps": round(rate("rx_bytes") * 8 / 1_000_000, 3),
                                "tx_mbps": round(rate("tx_bytes") * 8 / 1_000_000, 3),
                                "rx_packets_per_second": round(rate("rx_packets"), 1),
                                "tx_packets_per_second": round(rate("tx_packets"), 1),
                                "rx_bytes_total": raw["rx_bytes"],
                                "tx_bytes_total": raw["tx_bytes"],
                                "rx_packets_total": raw["rx_packets"],
                                "tx_packets_total": raw["tx_packets"],
                                "discarded_packets_total": raw["rx_discards"] + raw["tx_discards"]}
                self._last_raw = raw
                self._last_at = measured_at
            except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
                self._cached = {"available": False, "scope": "this_computer_only",
                                "source": "observation_unavailable"}
                self._last_raw = None
                self._last_at = self.clock()
            return self._cached
