# BandwidthX build status

## Working and checked locally

- Deterministic multi-unit auction with baseline reservation, budget caps, and rotating tie priority.
- Local website and Python API, including manual and deterministic automatic rounds.
- Separate signed buyer-agent bids with timestamp and nonce replay checks.
- Real, rate-limited TCP test streams on loopback; measured sender and receiver throughput.
- Ten-second lease expiry and automatic return to baseline in the local traffic lab.
- SQLite lease, measurement, and hash-chained audit history. Settlement stays pending.
- Device status distinguishes this computer from virtual agents. A saved per-GB lab usage rate and quotes are shown in the website, without collecting payment.

## Requires a controlled router test

- Identify the exact router model, firmware, and traffic path. The connected Wi-Fi's gateway may be a different device from the intended TP-Link router.
- Implement and validate a bounded per-client controller for that router, with rollback and an emergency stop.
- Measure throughput, latency, jitter, and loss for two real test clients before and after an allocation. The loopback lab currently measures throughput only.
- Authenticate remote agents over TLS before binding the API beyond loopback.

## Requires external setup

- Hedera testnet account and credentials, a seller account and HCS topic, plus verified router service before any settlement transaction.
- An LLM provider and API key if natural-language preference interpretation is required. The current agent policy is deterministic.
- ParticleCS/Bloxchain governance and ENS discovery remain stretch integrations after the core routed-network demonstration.

Do not describe the project as a live Wi-Fi bandwidth marketplace until the router test and testnet confirmation have been completed.
