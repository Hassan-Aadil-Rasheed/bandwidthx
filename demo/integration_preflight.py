"""Read-only checks for the future router and Hedera integrations."""

import json

from bandwidthx.payments import check_facilitator


if __name__ == "__main__":
    print(json.dumps({"router": "not configured; no router commands run",
                      "hedera": check_facilitator()}, indent=2))
