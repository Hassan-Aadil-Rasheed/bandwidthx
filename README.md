# BandwidthX

**Fair Wi-Fi for crowded rooms.** Every device pays per megabyte over x402, and a self-funding agent hands the bandwidth to whoever needs it most, like the team uploading its hackathon video at 10:29.

```mermaid
flowchart LR
  P[Phones & laptops] -- traffic via proxy --> G[Wi-Fi gate<br/>meter · throttle]
  G -- throttled relay --> I[Internet]
  G -- 1 MB used --> M[x402 merchant<br/>402 → signed → receipt]
  M -- +1 MB paid --> G
  M -- receipt --> A[(Audit chain<br/>SHA-256 · SQLite)]
  M -- 25% revenue --> PA[Priority agent<br/>re-ranks every 1–5 min]
  PA -- weights ×0.5–1.5 --> G
  PA -- pays credits --> R[Relayer<br/>credits → API tokens]
  R -- tokens · low alerts --> PA
  M -. settlement off .-> H[Hedera Testnet<br/>@x402/hedera]
```

## What it does

| | |
| --- | --- |
| **Pay per MB** | Each device pays one megabyte at a time: `402` + `PAYMENT-REQUIRED` → signed `PAYMENT-SIGNATURE` → `PAYMENT-RESPONSE` receipt. The live feed shows every payment. |
| **Priority throttling** | Submission sites ×10, calls ×6, browsing ×3, games ×1.5, streaming ×1. Unused share flows to whoever needs it. |
| **Self-funding agent** | Every 15 s, 1 min or 5 min it re-ranks devices from their traffic, keeps 25% of x402 revenue and buys API tokens from a relayer that alerts when the allowance runs low. |
| **Device scan** | Finds phones, laptops and TVs on the Wi-Fi, with the evidence for each label. |
| **Live network** | Real adapter traffic on an interactive map. |
| **Agent market** | Signed buyer agents bid for extra Mbps in a budget-capped auction. |

## Run it

```powershell
python -m bandwidthx.server
```

Open http://127.0.0.1:8000, go to **Wi-Fi gate**, click **Start**, then set a phone's Wi-Fi proxy to *Manual* with the laptop's address and port `8888`. Tests: `python -m unittest discover -s tests`.

## Honest limits

- Payments settle in **test credits** checked by the gate, not on Hedera. The `@x402/hedera` server and Testnet wallet panel are built but stay off until an eligible account holder configures accounts.
- Only traffic through the proxy is metered or throttled. The home router is not controlled.
- The agent's token use is metered by the relayer; its decisions come from a deterministic rule, not a hosted model.

<details>
<summary>Full technical notes</summary>

BandwidthX explores a market for temporary bandwidth on a shared, **authorized** network. This repository contains a deterministic auction, a local API and dashboard, signed buyer bids, a SQLite audit history, and an isolated loopback traffic lab. The lab measures actual bytes through its own test streams. It does not control a router or transfer credits.

The project is based on the supplied December 2026 blueprint. Its architecture and integrations are proposals, not completed features.

## Run the prototype

Python 3.11+ is enough; there are no external dependencies.

```powershell
python -m demo.scenario
python -m unittest discover -s tests -v
```

## Open the website

The interactive dashboard is in `website/`. Run the local auction API and website server:

```powershell
python -m bandwidthx.server
```

Then visit `http://127.0.0.1:8000` for the landing page. The app has direct routes at `/app`, `/app/network`, `/app/devices`, `/app/market`, `/app/payments`, and `/app/guardrails`. The overview brings these sections together. Change bids, end the meeting, and clear the next round to explore allocations. The page calls the tested Python auction engine through a local API. Its "Measure lab traffic" button sends real bytes through two rate-limited loopback streams and reports sender and receiver throughput separately from allocated Mbps. A cleared round has a 10-second lease; the service restores baseline lab rates when it expires, and the page polls for that change. The server binds only to this computer. Accepted obligations and lab measurements are recorded in `data/bandwidthx.sqlite3`; current allocations reset to baseline on process restart. Opening the HTML file directly or using a static file server will show an API unavailable message.

Click **Run buyer agents** to measure the two lab streams and let deterministic buyer policies choose the next bids. The meeting toggle represents the user's activity preference. The decision log explains the choices. These policies do not use an LLM.

On Windows, the **Live network** view reads the default network adapter's cumulative bytes, unicast packet counts, and discarded packet counts. It samples these counters every few seconds and derives receive/send Mbps and packet rates from consecutive samples. The throughput graph and packet-rate values come from real adapter counters. The canvas does not display individual packets because packet capture is not active. The **Device connections** panel reads this computer's default route and recent entries in its network neighbor cache. It labels this computer, the internet gateway, and any other locally observed addresses separately from the virtual meeting and download agents. This passive view may miss devices and cannot prove a complete list of Wi-Fi clients. It does not contact the router's admin interface or expose MAC addresses or Wi-Fi credentials. On other hosts, network observation is marked unavailable. The **Price per GB** panel lets you save a whole-number rate of 1–100 test credits per decimal GB. The rate is persisted in SQLite. Lab-verified premium bytes produce a usage quote with the rate saved at measurement time. Old measurements made before pricing was added are excluded from the priced-data total. Auction bid commitments and per-GB usage quotes are separate demo figures; neither is a payment. The live payment strip refreshes local quotes and confirmed settlements separately; settlement remains disabled.

For a full measured sequence in the terminal:

```powershell
python -m demo.traffic_lab
```

This traffic lab is an application-level test on the local computer. The blueprint's two-client routed-network acceptance test is still outstanding.

## Two-phone Wi-Fi traffic test

On a Windows laptop connected to the same private Wi-Fi as one phone, run:

```powershell
python -m demo.phone_lab --clients 1
```

The command binds a separate, limited traffic server to the laptop's private Wi-Fi address and prints a host results link plus a Phone A link. Open the phone link and tap **Ready for test**. The server sends 32 MiB and shows client-reported Mbps alongside the bytes sent by the laptop. Use `--clients 2` for a simultaneous two-phone round. Results stay in memory, use only A/B labels, and are not payments or router telemetry. If a phone cannot reach the laptop link, check that both are on the same Wi-Fi and whether the laptop firewall or access-point client isolation blocks local connections. Do not open this test to the internet.

This test makes the laptop a **traffic host**, not a gateway. It measures real local Wi-Fi traffic but cannot enforce auction allocations on the phones. A separate supported gateway on both phones' traffic path is required for the blueprint's router-control milestone.

## Signed buyer agents

Starting the server creates random local agent keys in `data/agent_keys.json` (ignored by Git). Keep this file private. In a second terminal, submit both example bids:

```powershell
python -m demo.signed_agents --agent both
```

The dashboard then shows two signed bids pending. Click **Clear signed bids**, or use `python -m demo.signed_agents --agent none --clear`. You can run `--agent meeting` and `--agent download` separately to represent independent clients. The API validates an HMAC signature, timestamp, and one-use nonce; the Python auction still applies budgets and caps. The operator dashboard remains a local-only demo interface without login. Do not expose this HTTP server on a LAN or internet connection: remote agents need TLS and a proper identity and key-distribution plan.

## Current implementation boundary

- Local lab measurements compare sent and received bytes and can mark a lease `lab_verified`. This is not proof of performance through a router or Wi-Fi link. Latency, jitter, and loss are not measured yet.
- SQLite stores unique lease IDs, pending settlement status, measurements, and a hash-chained audit log. No Hedera transaction is submitted or confirmed.
- The per-GB quote is a local accounting example. There is no wallet, x402 verification, payer authorization, transaction ID, or settled revenue.
- The lab controller shapes only the two synthetic local streams. Router enforcement requires a confirmed OpenWrt-capable device, traffic path, and isolated two-client test network.
- No LLM has interpreted user preferences yet; the current bids use fixed examples or manual prices.

The scenario uses a 10 Mbps link with a 2 Mbps baseline for each of two admitted clients. A meeting agent bids 6 test credits per Mbps for 3 extra Mbps. A download agent bids 2 for up to 6. The resulting allocation is 5 Mbps for each, with 24 test credits in accepted obligations. When the meeting stops bidding, the download can receive 8 Mbps.

## Current rules

- Baseline is reserved before any paid allocation. A round fails if the configured capacity cannot cover all admitted baselines.
- Bids are validated against registered agents, permitted sellers, demand, lease length, per-round cost, remaining session budget, and extra bandwidth caps.
- One Mbps units are ranked by offered price. Equal prices use a rotating agent priority based on round number and stable agent ID order.
- Accepted costs are obligations in test credits. The caller must reserve them before a later round; no payment or service verification is implied.

## Next build steps

1. Put two test clients behind an isolated Linux gateway or virtual network; confirm traffic actually crosses it.
2. Add a bounded Linux `tc`/OpenWrt controller with lease expiry and automatic baseline restoration, then measure throughput and latency with iPerf3.
3. Authenticate remote agents over TLS, record independent client and gateway measurements, and enforce a policy before any router command.
4. Add Hedera testnet settlement for verified router service, confirmation checks, and a live dashboard fed by real gateway telemetry. Keep settlement pending until network confirmation.

Only operate on a network you administer or have permission to test. Do not treat this simulator's allocations as real traffic shaping or measured service.

## Agentic Markets hackathon

See [docs/hackathon-plan.md](docs/hackathon-plan.md) for the event fit, [docs/submission.md](docs/submission.md) for track eligibility, open-source stack inventory, AI/blueprint disclosures, and the demo checklist, and [docs/resources.md](docs/resources.md) for the official router, x402 payment, and agent-account links. Form answers are in [docs/ethglobal-form.md](docs/ethglobal-form.md).

`GET /api/ledger` and `GET /api/settlements` expose the SHA-256 audit chain verification (`audit_chain_valid`, `audit_event_count`) alongside pre-settlement quote totals and fail-closed readiness counts. `python -m demo.integration_preflight` checks local open-source tool availability, Hedera testnet facilitator support, and local x402 merchant health read-only.

## Router and payment integration work

The live network route now uses an HTML canvas for the topology. It draws the default gateway, this laptop, and addresses recently observed in the laptop's neighbor cache. Nodes can be selected and dragged; zoom and Fit controls adjust the view. Moving marks follow the laptop adapter's measured receive (coral) and send (violet) Mbps, and stop when the counters read zero. They do not represent captured packets or prove which peer or router link carried the traffic. Dashed links have no per-device traffic data. Each LAN device link carries teal marks in both directions at one fixed speed. They are illustrative: the laptop cannot see other devices' traffic, so the speed never changes and the legend says so. Marks are brighter for devices that are reachable now or answered the last scan. The existing device list and scope note provide a text alternative to the canvas. On the Devices page, **Scan Wi-Fi** pings each address on the laptop's own /24 once (never wider), so devices that answer ARP land in the neighbor cache and appear in the list and on the map, with reverse-DNS names when the router provides them. MAC addresses are never shown, and the scan is disabled in the hosted demo.

The router photo shows a ZTE ZXHN F670L, so the generic OpenWrt plan must **not** be run on that device. `python -m demo.router_plan --interface br-lan --meeting-ip 192.168.50.10 --download-ip 192.168.50.11` prints candidate OpenWrt `tc` commands and baseline restore commands without executing them; the addresses are examples. `python -m demo.integration_preflight` checks official Hedera x402 testnet facilitator support without signing or paying. The separate [payments test service](payments/README.md) starts on loopback with a disabled payment route when no seller account is configured. The website reads its health and reports lease eligibility. Lab-verified leases cannot enter the blueprint's proposed 60-second payment batch; real router verification and eligible adult-owned testnet accounts are required. No transaction is submitted.

## Pay-as-you-go Wi-Fi gate

The **Wi-Fi gate** page (`/app/wifi`) turns this laptop into a metering proxy for phones on the same Wi-Fi:

- Start the gate, then set a phone's Wi-Fi proxy to Manual with the laptop's address and port 8888.
- Every byte through the proxy is counted. Each device pays one megabyte at a time over an x402 exchange: the merchant answers `402` with a `PAYMENT-REQUIRED` header, the device's wallet agent retries with a signed `PAYMENT-SIGNATURE`, and the merchant returns `PAYMENT-RESPONSE` with a receipt hash that is appended to the audit chain. The dashboard shows each payment as it arrives.
- Bandwidth is shared by task priority with weighted water-filling: hackathon submission sites ×10, video calls ×6, browsing ×3, games ×1.5, video streaming ×1. Unused share flows to whoever needs it. A phone can declare its task at `http://bandwidthx.gate`, and the operator can override priority, top up or empty a wallet.
- When a wallet is empty the gate answers `402 Payment Required`.

Limits, stated plainly: payments settle in test credits verified by the gate itself (`bandwidthx:demo-credits`), not Hedera transactions. Only traffic sent through the proxy is metered or throttled; apps that ignore the system proxy or use QUIC bypass it. HTTPS is relayed as an opaque tunnel, so the gate sees host names and byte counts, never page contents.

</details>
