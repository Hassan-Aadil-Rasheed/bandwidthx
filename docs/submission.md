# ETHGlobal Agentic Markets — Submission & Due-Process Guide

This checklist documents the exact eligibility, disclosures, open-source stack, and verification state for submitting **BandwidthX** to **ETHGlobal Agentic Markets** (deadline listed in [resources.md](resources.md): 6 December 2026, 12:00 pm EST / 10:30 pm IST).

## 1. Track Fit & Honest Eligibility

| Track / Prize | Status | What is verified today | What is still required to qualify |
| --- | --- | --- | --- |
| **Classic ("From Scratch")** | Eligible | Git history starts `2026-12-06`; Python auction, loopback lab, LAN phone test, SQLite hash-chained ledger, and web UI were built during the event. | Push a public GitHub repository, record a 2–4 minute demo video, and include the AI/design-spec disclosure below. |
| **Hedera — Most Profitable Agent** | Partial / pre-settlement | `@x402/hedera` v2.33.0 resource server (`payments/server.mjs`), `hedera:testnet` facilitator preflight (`bandwidthx/payments.py`), fail-closed `settlement_readiness()`, and SHA-256 hash-chained `audit_events` + `/api/ledger`. | Eligible 18+ account holder must configure Hedera testnet seller & buyer accounts, execute real counterparty x402 payment + at least one agent input spend, and verify router delivery. |
| **Built on Hedera (Continuity)** | **Do not claim** | — | Requires a project that already existed on Hedera before the event; BandwidthX started during this hackathon. |
| **ENS / Uniswap** | **Do not claim** | ENSIP-25 docs referenced in `docs/resources.md` only. | Not implemented; do not select unless a working, verifiable integration is completed before submission. |

## 2. Open-Source Tools Utilized & Integration Map

### Currently active in the repository
- **Python 3.11+ standard library** (`http.server`, `sqlite3`, `socketserver`, `hmac`, `hashlib`): deterministic auction engine, HMAC-signed agent bids with replay nonces, loopback TCP traffic lab, LAN phone transfer host, and tamper-evident SQLite audit chain.
- **Node.js + Express 5 + `@x402/core`, `@x402/express`, `@x402/hedera` (v2.33.0)** (`payments/`): fail-closed x402 testnet merchant endpoint (`503` when no seller account is set, `402` payment challenge when configured).
- **OpenWrt / Linux `tc` HTB plan generator** (`bandwidthx/openwrt.py`, `demo/router_plan.py`): generates bounded, validated `tc class change` and `tc -s class show` commands without touching unverified hardware.
- **Windows Host Telemetry (`Get-NetAdapterStatistics`, `Get-NetRoute`, `Get-NetNeighbor`)**: reads live adapter byte/packet rates and local neighbor cache passively.

### Recommended open-source tools for the next phase
Run `python -m demo.integration_preflight` to inspect local availability read-only:
- **OpenWrt SQM (`sqm-scripts`, `tc-full`)** on a supported gateway behind the ZTE ZXHN F670L ONT for real multi-device enforcement.
- **iPerf3** for active throughput, jitter, and packet-loss measurement across the controlled gateway.
- **Wireshark `tshark` + Npcap** (or elevated Windows `PktMon`) before enabling per-packet dots on the live network canvas.
- **`@hashgraph/hedera-agent-kit` (v4)** for agent-owned Hedera wallet, spending policies, and Hedera Consensus Service (HCS) audit receipts.

## 3. Required Disclosures (Copy for Submission Form)

- **Design specification disclosure:** The system architecture started from an external design blueprint (`BandwidthX_Project_Blueprint (1).pdf`); all repository code and documentation were written during the hackathon starting 6 December 2026.
- **AI-assisted code attribution:** Code, tests, and documentation in this repository were developed with AI coding assistance and verified locally against automated Python (`unittest`) and Node (`node --test`) test suites.
- **Current scope honesty:** Do not claim live Wi-Fi router shaping, per-packet capture, or completed Hedera testnet settlements unless those tests are genuinely completed and verified before submission.

## 4. Pre-Submission Checklist

1. **Secrets & privacy:** Confirm `data/` (`agent_keys.json`, `bandwidthx.sqlite3`), `.env`, `payments/node_modules/`, and any ZTE router label photos are excluded (`.gitignore` already ignores `data/`, `.env`, `payments/node_modules/`).
2. **Age & terms compliance:** Hedera's Terms of Use require account holders to be 18 or the age of majority; ETHGlobal rules require parent/guardian consent and signed agreement if a participant is under 18.
3. **Verify clean test run:**
   - `python -m unittest discover -s tests -v`
   - `cd payments && npm test`
   - `python -m demo.integration_preflight`
4. **Demo video (2–4 minutes):**
   - Show the landing page (`/`) and live dashboard (`/app/network`), pointing out real Windows adapter counters and why packet dots remain off without packet capture.
   - Run an auction round + **Measure lab traffic** on `/app/market` and show the 10-second lease return to baseline.
   - Show `/app/payments` and `/api/ledger` (per-GB usage quote, fail-closed `0` eligible/settled leases, verified SHA-256 audit chain, and `payments/server.mjs` x402 preflight).
   - State the hardware/account next steps transparently (supported OpenWrt gateway + adult-owned Hedera testnet accounts).
