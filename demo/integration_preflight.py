"""Read-only checks for the future router, open-source tools, and Hedera integrations."""

import json
from pathlib import Path
import shutil
import sys

from bandwidthx.payments import check_facilitator, check_merchant


ROOT = Path(__file__).resolve().parent.parent


def tool_inventory() -> dict:
    """Check read-only availability of open-source network and x402 tools."""
    return {
        "python": sys.version.split()[0],
        "node": shutil.which("node") is not None,
        "iperf3": shutil.which("iperf3") is not None,
        "tshark": shutil.which("tshark") is not None,
        "ssh": shutil.which("ssh") is not None,
        "wsl": shutil.which("wsl") is not None,
        "docker": shutil.which("docker") is not None,
        "x402_hedera_installed": (ROOT / "payments" / "node_modules" / "@x402" / "hedera").is_dir(),
    }


if __name__ == "__main__":
    print(json.dumps({
        "router": "not configured; no router commands run",
        "open_source_tools": tool_inventory(),
        "hedera_facilitator": check_facilitator(),
        "x402_merchant": check_merchant(),
    }, indent=2))
