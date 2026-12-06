"""Measure real loopback traffic under the blueprint's auction decisions."""

from bandwidthx import AgentPolicy, Bid, clear_auction
from bandwidthx.lab import LabController, TrafficLab


def policies() -> list[AgentPolicy]:
    return [AgentPolicy(agent, 2, 6, 100, 0, 20, 30, "lab-gateway")
            for agent in ("meeting", "download")]


def print_stage(label: str, lab: TrafficLab) -> None:
    measurements = lab.measure_both(seconds=2)
    rates = lab.controller.rates()
    print(f"\n{label}")
    for agent in ("meeting", "download"):
        result = measurements[agent]
        print(f"  {agent}: allocated {rates[agent]} Mbps; measured {result.throughput_mbps:.2f} Mbps")


def main() -> None:
    controller = LabController()
    with TrafficLab(controller) as lab:
        print_stage("Baseline", lab)
        first = clear_auction(
            round_number=0, capacity_mbps=10, policies=policies(),
            bids=[Bid("meeting", "lab-gateway", 3, 6, 18, 10),
                  Bid("download", "lab-gateway", 6, 2, 12, 10)],
        )
        controller.apply(first.allocations)
        print_stage("Both agents bid", lab)
        second = clear_auction(
            round_number=1, capacity_mbps=10, policies=policies(),
            bids=[Bid("download", "lab-gateway", 6, 2, 12, 10)],
        )
        controller.apply(second.allocations)
        print_stage("Meeting stops bidding", lab)
        controller.restore_baseline()
        print_stage("Lease restored to baseline", lab)
    print("\nMeasured bytes crossed only the local loopback traffic server, not a router.")


if __name__ == "__main__":
    main()
