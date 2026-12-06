"""Run the blueprint's illustrative two-agent auction scenario."""

from dataclasses import replace

from bandwidthx import AgentPolicy, Bid, clear_auction


def show(label: str, result) -> None:
    print(f"\n{label}")
    for allocation in result.allocations:
        print(
            f"  {allocation.agent_id}: {allocation.total_mbps} Mbps "
            f"({allocation.baseline_mbps} baseline + {allocation.extra_mbps} extra), "
            f"{allocation.accepted_cost} test credits"
        )
    print(f"  Accepted obligations: {sum(a.accepted_cost for a in result.allocations)} test credits")
    print(f"  Unused capacity: {result.unused_mbps} Mbps")


def main() -> None:
    meeting = AgentPolicy("meeting", 2, 5, 100, 0, 20, 30, "test-gateway")
    download = AgentPolicy("download", 2, 6, 100, 0, 20, 30, "test-gateway")
    meeting_bid = Bid("meeting", "test-gateway", 3, 6, 18, 10)
    download_bid = Bid("download", "test-gateway", 6, 2, 12, 10)

    first = clear_auction(
        round_number=0, capacity_mbps=10,
        policies=[meeting, download], bids=[meeting_bid, download_bid],
    )
    show("Round 1: meeting and download compete", first)

    committed = {a.agent_id: a.accepted_cost for a in first.allocations}
    second = clear_auction(
        round_number=1, capacity_mbps=10,
        policies=[replace(meeting, spent_or_reserved=committed["meeting"]),
                  replace(download, spent_or_reserved=committed["download"])],
        bids=[download_bid],
    )
    show("Round 2: meeting stops bidding", second)
    print("\nSimulation only: no traffic was shaped or measured, and no payment was made.")


if __name__ == "__main__":
    main()
