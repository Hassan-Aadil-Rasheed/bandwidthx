"""Print a candidate OpenWrt tc plan without contacting the router."""

import argparse

from bandwidthx.openwrt import OpenWrtPlan, RouterClient
from bandwidthx.service import MarketService


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", required=True,
                        help="verified LAN egress interface on the OpenWrt gateway")
    parser.add_argument("--meeting-ip", required=True, help="registered meeting client IPv4")
    parser.add_argument("--download-ip", required=True, help="registered download client IPv4")
    args = parser.parse_args()

    plan = OpenWrtPlan(args.interface, "1:1", 10, (
        RouterClient("meeting", args.meeting_ip, "1:10"),
        RouterClient("download", args.download_ip, "1:20"),
    ))
    market = MarketService()
    market.clear_round(meeting_active=True, meeting_price=6, download_price=2)
    allocations = market.controller.last_requested
    print("Candidate class updates (not executed):")
    for command in plan.commands(allocations):
        print(command)
    print("Baseline restoration (not executed):")
    for command in plan.commands(allocations, baseline=True):
        print(command)
    print("Read-only observations to validate on the gateway:")
    for command in plan.observation_commands():
        print(command)
    print("Requires preinstalled HTB classes and filters; this script changes no network state.")


if __name__ == "__main__":
    main()
