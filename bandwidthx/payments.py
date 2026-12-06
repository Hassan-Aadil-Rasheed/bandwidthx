"""Read-only Hedera x402 facilitator capability and testnet account checks.

Checking /supported or the Hedera Mirror Node does not sign, verify, settle,
or submit a payment. Private keys are never accepted or stored here.
"""

import json
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen


FACILITATOR_URL = "https://x402.org/facilitator"
MERCHANT_URL = "http://127.0.0.1:4021"
MIRROR_NODE_ACCOUNTS_URL = "https://testnet.mirrornode.hedera.com/api/v1/accounts"
HEDERA_TESTNET_CHAIN = {
    "name": "Hedera Testnet",
    "chain_id": 296,
    "chain_id_hex": "0x128",
    "rpc_url": "https://testnet.hashio.io/api",
    "explorer_url": "https://hashscan.io/testnet",
    "currency_symbol": "HBAR",
}

HEDERA_ACCOUNT_RE = re.compile(r"^0\.0\.[1-9][0-9]*$")
EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def validate_public_address(value: object, *, allow_empty: bool = False) -> str:
    """Validate a public Hedera account ID (0.0.x) or EVM address (0x...)."""
    if not isinstance(value, str):
        raise ValueError("account must be a string")
    cleaned = value.strip()
    if not cleaned:
        if allow_empty:
            return ""
        raise ValueError("account must be a Hedera ID (0.0.x) or EVM address (0x...)")
    if HEDERA_ACCOUNT_RE.fullmatch(cleaned) or EVM_ADDRESS_RE.fullmatch(cleaned):
        return cleaned
    raise ValueError("enter only a public Hedera ID (0.0.x) or EVM address (0x...)")


def lookup_testnet_account(account: str, *, base_url: str = MIRROR_NODE_ACCOUNTS_URL,
                           timeout: float = 5) -> dict:
    """Read public account info from Hedera Testnet Mirror Node; never sign."""
    if base_url != MIRROR_NODE_ACCOUNTS_URL:
        raise ValueError("only the configured Hedera Testnet Mirror Node is permitted")
    normalized = validate_public_address(account)
    url = f"{base_url}/{normalized}"
    try:
        request = Request(url, headers={
            "User-Agent": "BandwidthX/0.1 (read-only testnet lookup)",
            "Accept": "application/json",
        })
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("mirror node request failed")
            payload = json.loads(response.read(65_536))
        account_id = payload.get("account") or normalized
        tinybars = payload.get("balance", {}).get("balance")
        if type(tinybars) is not int or tinybars < 0:
            tinybars = 0
        return {
            "reachable": True,
            "found": True,
            "query": normalized,
            "account_id": account_id,
            "evm_address": payload.get("evm_address") or "",
            "tinybars": tinybars,
            "hbar_balance": round(tinybars / 100_000_000, 4),
            "hashscan_url": f"https://hashscan.io/testnet/account/{account_id}",
        }
    except HTTPError as exc:
        if exc.code == 404:
            return {
                "reachable": True,
                "found": False,
                "query": normalized,
                "error": "Account not found on Hedera Testnet",
            }
        return {"reachable": False, "found": False, "query": normalized, "error": str(exc)}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"reachable": False, "found": False, "query": normalized, "error": str(exc)}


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
