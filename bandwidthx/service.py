"""In-memory market state for the local dashboard demo.

This uses the same auction engine as the tests. It records accepted test-credit
obligations in memory; restarting the process resets the demo.
"""

from dataclasses import asdict
from threading import Lock
from time import monotonic
from typing import Callable
from uuid import uuid4

from .auction import AgentPolicy, Bid, clear_auction
from .controller import DryRunController, NetworkController
from .store import AuditStore
from .lab import Measurement
from .agents import decide


class MarketService:
    def __init__(self, *, clock: Callable[[], float] = monotonic,
                 controller: NetworkController | None = None,
                 store: AuditStore | None = None) -> None:
        self._lock = Lock()
        self._clock = clock
        self.controller = controller if controller is not None else DryRunController()
        self.store = store if store is not None else AuditStore()
        self.reset()

    def reset(self) -> dict:
        with self._lock:
            if hasattr(self, "lease_ids"):
                self.store.mark_expired(self.lease_ids)
            self.controller.restore_baseline()
            self.session_id = uuid4().hex
            self.lease_ids: dict[str, str] = {}
            self.pending_bids: dict[str, Bid] = {}
            self.round_number = 0
            self.spent = {"meeting": 0, "download": 0}
            self.meeting_active = True
            self.prices = {"meeting": 6, "download": 2}
            self.allocations = {
                "meeting": {"agent_id": "meeting", "baseline_mbps": 2, "extra_mbps": 0,
                            "total_mbps": 2, "accepted_cost": 0, "lease_seconds": 0},
                "download": {"agent_id": "download", "baseline_mbps": 2, "extra_mbps": 0,
                             "total_mbps": 2, "accepted_cost": 0, "lease_seconds": 0},
            }
            self.rejected = []
            self.decision_reasons: dict[str, str] = {}
            self.lease_status = "baseline"
            self.lease_expires_at = None
            return self._snapshot()

    def snapshot(self) -> dict:
        with self._lock:
            self._expire_locked()
            return self._snapshot()

    def expire_leases(self) -> bool:
        """Restore baseline once the active lease has elapsed."""
        with self._lock:
            return self._expire_locked()

    def _expire_locked(self) -> bool:
        if self.lease_status != "active" or self.lease_expires_at is None:
            return False
        if self._clock() < self.lease_expires_at:
            return False
        self.controller.restore_baseline()
        self.store.mark_expired(self.lease_ids)
        self.allocations = {
            agent_id: {**allocation, "extra_mbps": 0,
                       "total_mbps": allocation["baseline_mbps"],
                       "accepted_cost": 0, "lease_seconds": 0}
            for agent_id, allocation in self.allocations.items()
        }
        self.lease_status = "expired"
        self.lease_expires_at = None
        self.lease_ids = {}
        return True

    def _snapshot(self) -> dict:
        return {
            "mode": "simulation",
            "session_id": self.session_id,
            "round_number": self.round_number,
            "capacity_mbps": 10,
            "meeting_active": self.meeting_active,
            "prices": self.prices.copy(),
            "allocations": {k: v.copy() for k, v in self.allocations.items()},
            "spent": self.spent.copy(),
            "rejected": list(self.rejected),
            "decision_reasons": self.decision_reasons.copy(),
            "lease_ids": self.lease_ids.copy(),
            "pending_agents": sorted(self.pending_bids),
            "lease_status": self.lease_status,
            "lease_seconds_remaining": max(0, int(self.lease_expires_at - self._clock()))
            if self.lease_expires_at is not None else 0,
            "unused_mbps": 10 - sum(a["total_mbps"] for a in self.allocations.values()),
        }

    def clear_round(self, *, meeting_active: bool, meeting_price: int, download_price: int) -> dict:
        if type(meeting_active) is not bool:
            raise ValueError("meeting_active must be a boolean")
        if any(type(price) is not int or price < 1 or price > 8
               for price in (meeting_price, download_price)):
            raise ValueError("prices must be whole numbers from 1 to 8")
        with self._lock:
            bids = [Bid("download", "test-gateway", 6, download_price, 6 * download_price, 10)]
            if meeting_active:
                bids.append(Bid("meeting", "test-gateway", 3, meeting_price, 3 * meeting_price, 10))
            return self._run_round_locked(bids, meeting_active,
                                          {"meeting": meeting_price, "download": download_price})

    def submit_signed_bid(self, agent_id: str, data: dict) -> dict:
        expected = {"seller_id", "requested_extra_mbps", "bid_per_mbps",
                    "max_total_bid", "lease_seconds"}
        if agent_id not in ("meeting", "download") or set(data) != expected:
            raise ValueError("invalid agent bid fields")
        numeric = [data[key] for key in expected if key != "seller_id"]
        if any(type(value) is not int or value < 0 for value in numeric):
            raise ValueError("bid numbers must be nonnegative whole numbers")
        bid = Bid(agent_id=agent_id, **data)
        with self._lock:
            if agent_id in self.pending_bids:
                raise ValueError("agent already submitted a bid for this round")
            self.pending_bids[agent_id] = bid
            return {"accepted_for_review": True, "agent_id": agent_id,
                    "pending_agents": sorted(self.pending_bids)}

    def clear_signed_round(self) -> dict:
        with self._lock:
            if not self.pending_bids:
                raise ValueError("no signed agent bids pending")
            bids = list(self.pending_bids.values())
            prices = self.prices.copy()
            for bid in bids:
                prices[bid.agent_id] = bid.bid_per_mbps
            return self._run_round_locked(bids, "meeting" in self.pending_bids, prices)

    def clear_auto_round(self, *, meeting_active: bool,
                         measurements: dict[str, Measurement]) -> dict:
        if type(meeting_active) is not bool:
            raise ValueError("meeting_active must be a boolean")
        if set(measurements) != {"meeting", "download"}:
            raise ValueError("both buyer measurements are required")
        decisions = {
            agent_id: decide(agent_id, measurements[agent_id].throughput_mbps,
                             meeting_active=meeting_active)
            for agent_id in ("meeting", "download")
        }
        bids = [decision.bid for decision in decisions.values() if decision.bid is not None]
        prices = self.prices.copy()
        for bid in bids:
            prices[bid.agent_id] = bid.bid_per_mbps
        with self._lock:
            result = self._run_round_locked(bids, meeting_active, prices)
            self.decision_reasons = {agent: decision.reason for agent, decision in decisions.items()}
            return {**result, "decision_reasons": self.decision_reasons.copy()}

    def _run_round_locked(self, bids: list[Bid], meeting_active: bool,
                          prices: dict[str, int]) -> dict:
        self._expire_locked()
        policies = [
            AgentPolicy("meeting", 2, 5, 100, self.spent["meeting"], 20, 30, "test-gateway"),
            AgentPolicy("download", 2, 6, 100, self.spent["download"], 20, 30, "test-gateway"),
        ]
        result = clear_auction(
            round_number=self.round_number, capacity_mbps=10,
            policies=policies, bids=bids,
        )
        self.controller.apply(result.allocations)
        try:
            new_lease_ids = self.store.record_round(self.session_id, result)
            self.store.mark_expired(self.lease_ids)
        except Exception:
            self.controller.restore_baseline()
            raise
        self.round_number += 1
        self.meeting_active = meeting_active
        self.prices = prices
        self.allocations = {a.agent_id: asdict(a) for a in result.allocations}
        self.rejected = list(result.rejected)
        self.decision_reasons = {}
        self.lease_ids = new_lease_ids
        self.lease_status = "active" if any(a.extra_mbps for a in result.allocations) else "baseline"
        self.lease_expires_at = self._clock() + 10 if self.lease_status == "active" else None
        for allocation in result.allocations:
            self.spent[allocation.agent_id] += allocation.accepted_cost
        self.pending_bids.clear()
        return self._snapshot()

    def record_lab_measurements(self, observed: dict,
                                values: dict[str, Measurement]) -> dict[str, str]:
        """Record distinct sender/receiver observations for the local lab only."""
        statuses: dict[str, str] = {}
        with self._lock:
            self._expire_locked()
            same_lease = (self.session_id == observed["session_id"]
                          and self.round_number == observed["round_number"]
                          and self.lease_ids == observed["lease_ids"]
                          and self.lease_status == "active")
            for agent_id, value in values.items():
                lease_id = observed["lease_ids"].get(agent_id)
                allocated = observed["allocations"][agent_id]["total_mbps"]
                if lease_id is None:
                    status = "baseline_measured"
                elif not same_lease:
                    status = "outside_active_lease"
                elif (value.throughput_mbps >= allocated * 0.8
                      and value.seller_throughput_mbps >= allocated * 0.8
                      and value.seller_throughput_mbps <= value.throughput_mbps * 1.2
                      and value.throughput_mbps <= value.seller_throughput_mbps * 1.2):
                    status = "lab_verified"
                else:
                    status = "lab_delivery_shortfall"
                self.store.record_measurement(
                    session_id=observed["session_id"],
                    round_number=observed["round_number"],
                    lease_id=lease_id, agent_id=agent_id, allocated_mbps=allocated,
                    buyer_mbps=value.throughput_mbps,
                    seller_mbps=value.seller_throughput_mbps,
                    buyer_bytes=value.received_bytes,
                    seller_bytes=value.seller_sent_bytes,
                    verification_status=status,
                )
                statuses[agent_id] = status
        return statuses
