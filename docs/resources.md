# Resources for building BandwidthX

These are the most useful links from the [Agentic Markets prize page](https://ethglobal.com/events/agenticmarkets/prizes) and the official documentation it points to. The links describe possible integrations; they are not features already running in BandwidthX.

| Priority | Resource | What we would use it for |
| --- | --- | --- |
| 1 | [Hedera x402 merchant guide](https://docs.hedera.com/solutions/ai/x402/merchant-integration) | Put a payment check in front of a bounded bandwidth-quota request. The guide uses `@x402/hedera` on the resource-server side. |
| 1 | [Hedera x402 client guide](https://docs.hedera.com/solutions/ai/x402/pay-with-x402) | Let a buyer agent pay for the quota within the HTTP request flow. |
| 1 | [Hedera facilitators](https://docs.hedera.com/solutions/ai/x402/facilitators) | Select a facilitator that advertises `hedera:testnet`. The official x402 testnet facilitator needs no facilitator API key; buyer and seller identities are still needed. |
| 1 | [OpenWrt SQM](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm) | Establish a controlled gateway and measure real traffic before selling it. This is general traffic shaping guidance, not a ready-made per-device lease controller. |
| 2 | [Hedera Agent Kit](https://github.com/hashgraph/hedera-agent-kit-js) | Add an agent-owned Hedera account, transfer and HCS audit tools, with hooks and spending policies. The current package family is `@hashgraph/hedera-agent-kit`; follow its v4 docs rather than old examples. |
| 2 | [Blocky402 testnet guide](https://blocky402.com/docs/networks/) | Alternative hosted x402 facilitator. Check its live `/supported` response before configuring a network or asset. |
| 2 | [Hedera developer tooling](https://hedera.com/developer-tooling/) and [Scaffold HBAR](https://docs.hedera.com/solutions/tools/scaffold-hbar) | Start a small Hedera testnet payment service beside the existing Python auction. |
| 3 | [ENS agent identity docs](https://docs.ens.domains/ensip/25/) | Optional discovery of a seller agent, only after a working paid network-service demo. The ENS prize requires registered, resolving names and a live demo. |

## How they fit together

1. The OpenWrt gateway enforces the lease and measures delivered bytes for two real clients.
2. The Python auction decides who gets a temporary quota and records a bounded price offer.
3. A small payment service follows the Hedera x402 merchant and client guides. It verifies a paid quota request with a facilitator, then returns a confirmed transaction reference.
4. BandwidthX links that reference to the lease, checks gateway measurements, and shows actual delivered GB and cost. The current local test-credit quote must never be relabeled as a settled payment.
5. Agent Kit can later publish ledger events to HCS and let the seller agent pay its own operating inputs, with explicit spending limits.

## Event fit and limits

The [Most Profitable Agent requirements](https://ethglobal.com/events/agenticmarkets/prizes) require an agent that both earns and spends from its own Hedera account, revenue from a counterparty other than the builder, viewable transactions, and a revenue/cost ledger. The current simulator does not qualify. The “Built on Hedera” continuity prize additionally requires the project to have existed on Hedera before this event; BandwidthX did not, so do not claim that track.

The [submission guidance](https://ethglobal.com/events/agenticmarkets/info/details) asks for a public repository, a 2–4 minute video, disclosure of pre-existing work, and clear attribution of AI-assisted code. It currently lists **6 December 2026, 12:00 pm EST** as the deadline (**10:30 pm India time**). Check the Hacker Dashboard before submitting. This repository contains a first local snapshot; it has not been published or submitted.

Before live payment work, the project needs a confirmed OpenWrt-capable gateway and two-client traffic path, Hedera testnet identities owned by eligible adults, and a chosen maximum spend. The pictured gateway is a ZTE ZXHN F670L, not a TP-Link. Keep private keys and the router-label photo out of the repository and website.
