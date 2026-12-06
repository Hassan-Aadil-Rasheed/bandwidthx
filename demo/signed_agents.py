"""Submit signed example bids from separate local buyer agents."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from bandwidthx.auth import AgentAuth


EXAMPLE_BIDS = {
    "meeting": {"seller_id": "test-gateway", "requested_extra_mbps": 3,
                "bid_per_mbps": 6, "max_total_bid": 18, "lease_seconds": 10},
    "download": {"seller_id": "test-gateway", "requested_extra_mbps": 6,
                 "bid_per_mbps": 2, "max_total_bid": 12, "lease_seconds": 10},
}


def submit(url: str, path: str, data: dict, auth: AgentAuth | None = None,
           agent_id: str | None = None) -> dict:
    body = json.dumps(data, separators=(",", ":")).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if auth and agent_id:
        headers.update(auth.sign(agent_id, "POST", path, body))
    request = Request(url.rstrip("/") + path, data=body, headers=headers)
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local signed buyer-agent demo")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--keys", default="data/agent_keys.json")
    parser.add_argument("--agent", choices=["both", "meeting", "download", "none"], default="both")
    parser.add_argument("--clear", action="store_true", help="clear pending signed bids")
    args = parser.parse_args()
    path = Path(args.keys)
    if not path.exists():
        parser.error(f"key file is missing: {path}; start the server first")
    auth = AgentAuth(path)
    agents = ("meeting", "download") if args.agent == "both" else (() if args.agent == "none" else (args.agent,))
    for agent_id in agents:
        result = submit(args.url, "/api/agent/bid", EXAMPLE_BIDS[agent_id], auth, agent_id)
        print(f"{agent_id}: signed bid accepted for review ({result['pending_agents']})")
    if args.clear:
        result = submit(args.url, "/api/round", {"source": "signed_agents"})
        for agent_id, allocation in result["allocations"].items():
            print(f"{agent_id}: {allocation['total_mbps']} Mbps, {allocation['accepted_cost']} test credits")


if __name__ == "__main__":
    main()
