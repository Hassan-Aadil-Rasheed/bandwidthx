"""Pure, deterministic one-round bandwidth auction.

All rates are whole Mbps and all prices are integer test credits per Mbps.
The caller is responsible for identity authentication and for persisting/reserving
accepted obligations between rounds. This module never controls a network.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentPolicy:
    agent_id: str
    baseline_mbps: int
    max_extra_mbps: int
    session_budget: int
    spent_or_reserved: int
    max_round_cost: int
    max_lease_seconds: int
    permitted_seller: str


@dataclass(frozen=True)
class Bid:
    agent_id: str
    seller_id: str
    requested_extra_mbps: int
    bid_per_mbps: int
    max_total_bid: int
    lease_seconds: int


@dataclass(frozen=True)
class Allocation:
    agent_id: str
    baseline_mbps: int
    extra_mbps: int
    total_mbps: int
    accepted_cost: int
    lease_seconds: int


@dataclass(frozen=True)
class AuctionResult:
    round_number: int
    allocations: tuple[Allocation, ...]
    rejected: tuple[tuple[str, str], ...]
    unused_mbps: int


def _nonnegative_int(value: int) -> bool:
    return type(value) is int and value >= 0


def clear_auction(
    *,
    round_number: int,
    capacity_mbps: int,
    policies: list[AgentPolicy],
    bids: list[Bid],
) -> AuctionResult:
    """Reserve baselines, then allocate paid 1 Mbps units by bid price.

    Invalid bids are rejected in full. A valid bid can receive fewer units than
    requested if capacity runs out. Identical prices rotate priority each round.
    """
    if not _nonnegative_int(round_number) or not _nonnegative_int(capacity_mbps):
        raise ValueError("round number and capacity must be nonnegative integers")

    by_id: dict[str, AgentPolicy] = {}
    for policy in policies:
        if not policy.agent_id or policy.agent_id in by_id:
            raise ValueError("policy agent IDs must be unique and nonempty")
        numeric = (
            policy.baseline_mbps,
            policy.max_extra_mbps,
            policy.session_budget,
            policy.spent_or_reserved,
            policy.max_round_cost,
            policy.max_lease_seconds,
        )
        if not all(_nonnegative_int(n) for n in numeric):
            raise ValueError("policy limits must be nonnegative integers")
        if policy.spent_or_reserved > policy.session_budget:
            raise ValueError("reserved funds exceed session budget")
        if not policy.permitted_seller:
            raise ValueError("permitted seller is required")
        by_id[policy.agent_id] = policy

    baseline_total = sum(p.baseline_mbps for p in policies)
    if baseline_total > capacity_mbps:
        raise ValueError("capacity cannot cover admitted baselines")

    rejected: list[tuple[str, str]] = []
    valid: dict[str, tuple[Bid, int]] = {}
    seen: set[str] = set()
    for bid in bids:
        if bid.agent_id in seen:
            rejected.append((bid.agent_id, "duplicate bid in round"))
            valid.pop(bid.agent_id, None)
            continue
        seen.add(bid.agent_id)
        policy = by_id.get(bid.agent_id)
        if policy is None:
            rejected.append((bid.agent_id, "unregistered agent"))
        elif bid.seller_id != policy.permitted_seller:
            rejected.append((bid.agent_id, "seller not permitted"))
        elif not all(_nonnegative_int(n) for n in (bid.requested_extra_mbps, bid.bid_per_mbps, bid.max_total_bid, bid.lease_seconds)):
            rejected.append((bid.agent_id, "bid values must be nonnegative integers"))
        elif bid.requested_extra_mbps == 0 or bid.bid_per_mbps == 0:
            rejected.append((bid.agent_id, "demand and price must be positive"))
        elif bid.lease_seconds == 0 or bid.lease_seconds > policy.max_lease_seconds:
            rejected.append((bid.agent_id, "lease exceeds policy"))
        elif bid.requested_extra_mbps > policy.max_extra_mbps:
            rejected.append((bid.agent_id, "demand exceeds extra bandwidth cap"))
        else:
            affordable = min(
                bid.requested_extra_mbps,
                bid.max_total_bid // bid.bid_per_mbps,
                policy.max_round_cost // bid.bid_per_mbps,
                (policy.session_budget - policy.spent_or_reserved) // bid.bid_per_mbps,
            )
            if affordable == 0:
                rejected.append((bid.agent_id, "insufficient authorized test credits"))
            else:
                valid[bid.agent_id] = (bid, affordable)

    ids = sorted(by_id)
    rotated = ids[round_number % len(ids):] + ids[:round_number % len(ids)] if ids else []
    priority = {agent_id: i for i, agent_id in enumerate(rotated)}
    units = [
        (bid.bid_per_mbps, priority[agent_id], agent_id)
        for agent_id, (bid, affordable) in valid.items()
        for _ in range(affordable)
    ]
    units.sort(key=lambda unit: (-unit[0], unit[1]))
    available = capacity_mbps - baseline_total
    awarded = {agent_id: 0 for agent_id in by_id}
    for _, _, agent_id in units[:available]:
        awarded[agent_id] += 1

    allocations = tuple(
        Allocation(
            agent_id=agent_id,
            baseline_mbps=policy.baseline_mbps,
            extra_mbps=awarded[agent_id],
            total_mbps=policy.baseline_mbps + awarded[agent_id],
            accepted_cost=awarded[agent_id] * valid[agent_id][0].bid_per_mbps if agent_id in valid else 0,
            lease_seconds=valid[agent_id][0].lease_seconds if awarded[agent_id] else 0,
        )
        for agent_id, policy in sorted(by_id.items())
    )
    return AuctionResult(round_number, allocations, tuple(rejected), available - sum(awarded.values()))
