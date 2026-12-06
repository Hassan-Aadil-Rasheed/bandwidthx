"""Read-only Hedera x402 facilitator capability check.

Checking /supported does not sign, verify, settle, or submit a payment.
"""

import json
from urllib.request import Request, urlopen


FACILITATOR_URL = "https://x402.org/facilitator"
MERCHANT_URL = "http://127.0.0.1:4021"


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


def check_merchant(url: str = MERCHANT_URL, *, timeout: float = 2) -> dict:
    """Read the loopback x402 service's health; never initiate a payment."""
    if url != MERCHANT_URL:
        raise ValueError("only the configured loopback merchant is permitted")
    try:
        with urlopen(url + "/health", timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("merchant health request failed")
            payload = json.loads(response.read(16_384))
        if payload.get("status") != "ok" or payload.get("network") != "hedera:testnet" or payload.get("protocol") != "x402":
            raise ValueError("unexpected merchant health response")
        return {"reachable": True,
                "seller_configured": payload.get("seller_configured") is True,
                "lease_payments_enabled": payload.get("lease_payments_enabled") is True}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"reachable": False, "seller_configured": False,
                "lease_payments_enabled": False, "error": str(exc)}
