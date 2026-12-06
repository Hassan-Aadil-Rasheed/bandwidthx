# ETHGlobal Agentic Markets: form answers (draft)

Answers for the ETHGlobal project submission form. Everything here matches what the repository actually does today. Check [submission.md](submission.md) for the eligibility reasoning behind each choice.

## Project name

BandwidthX

## Short description (≤100 characters)

Agents bid for spare Wi-Fi bandwidth in a budget-capped auction with measured, auditable leases.

## Description

BandwidthX is a prototype market for temporary bandwidth on a shared, authorized network. Each device on the network is represented by a buyer agent. A meeting agent and a download agent bid test credits per Mbps for extra capacity above a reserved baseline. A deterministic multi-unit auction ranks one-Mbps units by price, enforces per-round and per-session budgets and caps, and rotates tie priority so no agent always wins. Winning bids become 10-second leases that expire and return to baseline automatically.

Agents submit HMAC-signed bids with timestamps and one-use nonces, so the market can reject forged or replayed bids. Every accepted obligation and measurement is written to a SQLite store with a SHA-256 hash-chained audit log that the dashboard verifies live.

The service is measured, not just simulated. A loopback traffic lab sends real bytes through two rate-limited streams and compares sent and received throughput before a lease is marked lab-verified. A LAN phone test served a capped 32 MiB transfer to a real phone over Wi-Fi (19.59 Mbps client-reported). On Windows, the live network view reads real adapter byte and packet counters and draws the gateway, the laptop and observed neighbors on an interactive canvas. Marks flow along the links at the measured receive and send rates, and the canvas labels them as rates, not captured packets.

For payments, a per-GB tariff turns lab-verified bytes into usage quotes. A Node x402 resource server built on @x402/hedera is wired to the Hedera testnet facilitator and stays fail-closed (HTTP 503) until a seller account is configured. The Payments page adds a browser-wallet panel that can switch to Hedera Testnet (chain 296) and read public account balances from the Mirror Node.

What is not done yet, stated plainly: no router enforces the allocations (the home gateway is a ZTE ONT with no safe control API), and no Hedera transaction has been settled. Settlement is gated on router-verified delivery and adult-owned testnet accounts.

## How it's made

The core is plain Python 3 standard library with no external dependencies: http.server for the local API and dashboard, sqlite3 for leases, measurements and the hash-chained audit log, hmac and hashlib for signed bids and the audit chain, and socket for the rate-limited loopback lab and the LAN phone test. The auction is a deterministic function covered by 40 unittest cases (auction rules, agents, store, payments, telemetry, network observation, OpenWrt plan generation, phone lab).

The dashboard is hand-written HTML, CSS and vanilla JavaScript. The live topology is drawn on an HTML canvas with draggable nodes, zoom and fit controls. Throughput and packet rates come from Windows Get-NetAdapterStatistics, and the device map from Get-NetRoute and Get-NetNeighbor, sampled every few seconds. The moving marks on the links are driven by the measured receive and send Mbps (speed and density rise with the rate, and they stop at zero), and the canvas labels them as rates, not captured packets.

Payments run in a separate Node service using Express 5 with @x402/core, @x402/express and @x402/hedera, pointed at the x402.org facilitator's hedera:testnet support (checked by python -m demo.integration_preflight). It returns 503 with no seller configured and a 402 payment challenge when one is set. The wallet panel uses window.ethereum for wallet_addEthereumChain on Hedera Testnet (HashIO RPC) and the Hedera Mirror Node REST API for read-only balance lookups. Only public account IDs or EVM addresses are accepted; anything shaped like a private key or seed phrase is rejected.

For the router milestone, bandwidthx/openwrt.py generates bounded Linux tc HTB class-change and baseline-restore commands for an OpenWrt gateway, without executing them. We checked the real router, found a ZTE ZXHN F670L GPON ONT rather than an OpenWrt device, and chose not to run anything against it.

## Links

- GitHub: https://github.com/Hassan-Aadil-Rasheed/bandwidthx
- Demo video: record from [demo-video-script.md](demo-video-script.md)
- Live demo: runs locally only (`python -m bandwidthx.server`, then http://127.0.0.1:8000). The API binds to loopback on purpose.

## Tech stack

- Languages: Python, JavaScript, HTML/CSS
- Frameworks and libraries: Express, x402 (@x402/core, @x402/express, @x402/hedera)
- Blockchain: Hedera Testnet
- Database: SQLite
- Other: Hedera Mirror Node, HashIO JSON-RPC, OpenWrt tc (plan generation only)

## AI tools and disclosure

Code, tests and docs were written with AI coding assistants (OpenAI Codex, Google Antigravity with Gemini, Claude Code) and checked against the Python unittest and Node test suites. The architecture started from an external design blueprint (a PDF spec). All repository code was written during the event, starting 6 December 2026.

## Prizes

- Selected: Hedera, Most Profitable Agent, with this disclosure: "BandwidthX is pre-settlement. The @x402/hedera resource server, hedera:testnet facilitator check, Hedera Testnet wallet panel, Mirror Node lookups and hash-chained revenue/cost ledger are built and tested, but no testnet payment has been settled yet. Settlement stays fail-closed until delivery is verified at a real gateway and adult-owned testnet accounts are configured."
- Not selected: Built on Hedera (continuity), ENS, Uniswap.

## Form state

- Track: Building from Scratch. Submission type: Partner Prizes only, because Top 10 needs a live public deployment and BandwidthX runs on loopback.
- Images: `docs/assets/` (logo, cover, four screenshots rendered from the running app).
