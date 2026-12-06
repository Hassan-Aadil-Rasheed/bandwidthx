# BandwidthX build status

## Working and checked locally

- Interactive topology canvas on the live network route: selectable/draggable nodes and zoom/Fit controls. It shows recently observed addresses but cannot attribute traffic to them or verify the route of individual packets. Packet-like animation is disabled until individual packet events can be captured.

- Deterministic multi-unit auction with baseline reservation, budget caps, and rotating tie priority.
- Local website and Python API, including manual and deterministic automatic rounds.
- Separate signed buyer-agent bids with timestamp and nonce replay checks.
- Real, rate-limited TCP test streams on loopback; measured sender and receiver throughput.
- A separate LAN traffic test server supports one or two phones and sends a capped 32 MiB stream to each client. One live phone completed a local Wi-Fi download at a client-reported 19.59 Mbps; the laptop recorded all 32 MiB sent. See [phone-test-results.md](phone-test-results.md). This measures Wi-Fi transport but does not enforce auction rates.
- Ten-second lease expiry and automatic return to baseline in the local traffic lab.
- SQLite lease, measurement, and hash-chained audit history. Settlement stays pending.
- On Windows, the website passively shows this computer, its default gateway, and reachable addresses in the local neighbor cache, distinct from virtual agents. This is not a complete Wi-Fi client list. A saved per-GB lab usage rate and quotes are shown without collecting payment.
- OpenWrt class-update plan and baseline restore commands can be generated offline; no router commands have run. A separate local Hedera x402 test service reports health; without an eligible account holder's seller ID its demo route returns HTTP 503, and with a test ID it returns HTTP 402. The website shows its status and a fail-closed settlement eligibility count. The official facilitator's testnet capability has been checked. No payment was submitted.

## Requires a controlled router test

- The laptop has no installed WSL distribution, Docker command, or iPerf3 command available for a local virtual-gateway acceptance test. The ZTE gateway's traffic-control interface remains unverified. The canvas does not substitute for gateway telemetry or enforcement.

- The supplied photo identifies a ZTE ZXHN F670L GPON ONT, not a TP-Link router. Confirm its firmware and traffic path, or put a separate OpenWrt-capable gateway behind it for isolated testing.
- Its local admin page responded to a read-only request, but no safe traffic-control API or admin access has been verified.
- Implement and validate a bounded per-client controller for that router, with rollback and an emergency stop.
- Measure throughput, latency, jitter, and loss for two real test clients before and after an allocation. The loopback lab currently measures throughput only.
- Authenticate remote agents over TLS before binding the API beyond loopback.

## Requires external setup

- Hedera testnet seller and buyer accounts, a funded buyer, an HCS topic if audit publication is chosen, plus verified router service before any bandwidth settlement transaction. The user must keep account keys private.
- The proposed 60-second settlement worker, signed transfer, idempotent reconciliation, HCS receipt, and network confirmation are not implemented. Lab throughput is never enough to mark a lease payable.
- Hedera's terms require account holders to be at least 18 or the age of majority. An eligible adult must own and manage any testnet account used by this project.
- An LLM provider and API key if natural-language preference interpretation is required. The current agent policy is deterministic.
- ParticleCS/Bloxchain governance and ENS discovery remain stretch integrations after the core routed-network demonstration.

Do not describe the project as a live Wi-Fi bandwidth marketplace until the router test and testnet confirmation have been completed.
