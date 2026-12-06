"""Generate bounded OpenWrt tc class updates for an already configured gateway.

This module never connects to a router. An operator must first create and
verify the HTB root, classes, filters, and the actual routed traffic path.
"""

from dataclasses import dataclass
import ipaddress
import re

from .auction import Allocation


INTERFACE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,14}$")
CLASS_ID = re.compile(r"^[0-9a-fA-F]{1,4}:[0-9a-fA-F]{1,4}$")


@dataclass(frozen=True)
class RouterClient:
    agent_id: str
    ipv4: str
    class_id: str

    def __post_init__(self) -> None:
        address = ipaddress.ip_address(self.ipv4)
        if (address.version != 4 or not address.is_private or address.is_loopback
                or address.is_link_local or address.is_unspecified or address.is_multicast):
            raise ValueError("client address must be private IPv4")
        if not CLASS_ID.fullmatch(self.class_id):
            raise ValueError("invalid tc class ID")


@dataclass(frozen=True)
class OpenWrtPlan:
    interface: str
    parent_class: str
    capacity_mbps: int
    clients: tuple[RouterClient, ...]

    def __post_init__(self) -> None:
        if not INTERFACE.fullmatch(self.interface):
            raise ValueError("invalid interface name")
        if not CLASS_ID.fullmatch(self.parent_class):
            raise ValueError("invalid parent class ID")
        if type(self.capacity_mbps) is not int or not 1 <= self.capacity_mbps <= 1000:
            raise ValueError("capacity must be 1–1000 Mbps")
        if not self.clients or len({c.agent_id for c in self.clients}) != len(self.clients):
            raise ValueError("client agent IDs must be unique")
        if len({c.ipv4 for c in self.clients}) != len(self.clients):
            raise ValueError("client addresses must be unique")
        if len({c.class_id for c in self.clients}) != len(self.clients):
            raise ValueError("client class IDs must be unique")
        if self.parent_class in {c.class_id for c in self.clients}:
            raise ValueError("parent class cannot be a client class")
        if any(c.class_id.split(":")[0].lower() != self.parent_class.split(":")[0].lower()
               for c in self.clients):
            raise ValueError("client classes must share the parent major handle")

    def commands(self, allocations: tuple[Allocation, ...], *, baseline: bool = False) -> tuple[str, ...]:
        by_agent = {allocation.agent_id: allocation for allocation in allocations}
        if set(by_agent) != {client.agent_id for client in self.clients}:
            raise ValueError("allocations must match registered clients")
        rates = {}
        for client in self.clients:
            allocation = by_agent[client.agent_id]
            rate = allocation.baseline_mbps if baseline else allocation.total_mbps
            if type(rate) is not int or rate < allocation.baseline_mbps or rate < 1:
                raise ValueError("invalid allocation rate")
            rates[client.agent_id] = rate
        if sum(rates.values()) > self.capacity_mbps:
            raise ValueError("allocations exceed router capacity")
        return tuple(
            f"tc class change dev {self.interface} parent {self.parent_class} "
            f"classid {client.class_id} htb rate {rates[client.agent_id]}mbit "
            f"ceil {rates[client.agent_id]}mbit"
            for client in self.clients
        )

    def observation_commands(self) -> tuple[str, ...]:
        return (f"tc -s class show dev {self.interface}",
                *(f"ip -4 neigh show {client.ipv4} dev {self.interface}" for client in self.clients))
