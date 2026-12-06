"""Deterministic buyer decisions from measured demand and user activity."""

from dataclasses import dataclass

from .auction import Bid


@dataclass(frozen=True)
class BuyerDecision:
    bid: Bid | None
    reason: str


def decide(agent_id: str, measured_mbps: float, *, meeting_active: bool) -> BuyerDecision:
    if measured_mbps < 0:
        raise ValueError("measured throughput must be nonnegative")
    if agent_id == "meeting":
        if not meeting_active:
            return BuyerDecision(None, "Meeting ended; retain baseline without premium purchase")
        # Keep a minimum premium bid while active to avoid changing priority
        # every time the previous lease improves throughput.
        price = 6 if measured_mbps < 4 else 4
        return BuyerDecision(
            Bid("meeting", "test-gateway", 3, price, 3 * price, 10),
            "Meeting is active; bid more when measured throughput is below 4 Mbps"
            if price == 6 else "Meeting is active; renew capacity at the lower authorized bid",
        )
    if agent_id == "download":
        if measured_mbps >= 7.5:
            return BuyerDecision(None, "Download already has enough measured throughput")
        return BuyerDecision(
            Bid("download", "test-gateway", 6, 2, 12, 10),
            "File transfer can use more measured throughput within its budget",
        )
    raise ValueError("unknown buyer agent")
