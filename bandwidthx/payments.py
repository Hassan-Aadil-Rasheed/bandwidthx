"""Read-only Hedera x402 facilitator capability check.

Checking /supported does not sign, verify, settle, or submit a payment.
"""

import json
from urllib.request import Request, urlopen


FACILITATOR_URL = "https://x402.org/facilitator"


def hedera_testnet_supported(capabilities: dict) -> bool:
    return any(
        kind.get("x402Version") == 2
        and kind.get("scheme") == "exact"
        and kind.get("network") == "hedera:testnet"
        for kind in capabilities.get("kinds", [])
        if isinstance(kind, dict)
    )


def check_facilitator(url: str = FACILITATOR_URL, *, timeout: float = 5) -> dict:
    if url != FACILITATOR_URL:
        raise ValueError("only the configured official facilitator is permitted")
    try:
        request = Request(url + "/supported", headers={
            "User-Agent": "BandwidthX/0.1 (testnet capability check)",
            "Accept": "application/json",
        })
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("facilitator capability request failed")
            payload = response.read(256_000)
        capabilities = json.loads(payload)
        return {"facilitator_url": url, "reachable": True,
                "hedera_testnet_supported": hedera_testnet_supported(capabilities),
                "payment_submitted": False}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"facilitator_url": url, "reachable": False,
                "hedera_testnet_supported": False, "payment_submitted": False,
                "error": str(exc)}
