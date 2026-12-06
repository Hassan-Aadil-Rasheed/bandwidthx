# ETHGlobal Agentic Markets: form answers (draft)

Answers for the ETHGlobal project submission form. Everything here matches what the repository actually does today. Check [submission.md](submission.md) for the eligibility reasoning behind each choice.

## Project name

BandwidthX

## Short description (≤100 characters)

Agents bid for spare Wi-Fi bandwidth in a budget-capped auction with measured, auditable leases.

## Description

BandwidthX is a pay-as-you-go Wi-Fi market for shared networks like hackathon venues, where a few people streaming YouTube or gaming can stall everyone trying to upload a last-minute submission.

The Wi-Fi gate turns a laptop into a metering proxy for phones on the same Wi-Fi. Every byte a device sends or receives through it is counted and paid for one megabyte at a time over x402: the gate's merchant answers HTTP 402 with a PAYMENT-REQUIRED offer, the device's wallet agent retries with a signed PAYMENT-SIGNATURE, and the merchant verifies signature, nonce and balance, returns a PAYMENT-RESPONSE receipt, and appends it to a SHA-256 hash-chained audit log. The dashboard shows each payment arriving live. An empty wallet gets 402 Payment Required.

Bandwidth is shared by what each device is doing. The gate recognises the destination of each connection and weights it: hackathon submission sites x10, video calls x6, browsing x3, games x1.5, video streaming x1. A weighted water-filling allocator recomputes every half second and gives unused share to whoever needs it, so an upload to ethglobal.com runs at full speed while YouTube drops to a trickle. Phones can declare their task at http://bandwidthx.gate, and the operator can top up, empty a wallet or override priority.

A priority agent runs on top. Every 15 seconds, 1 minute or 5 minutes it reviews each device's recent traffic and raises its weight (x1.5) when it is mostly submitting or on a call, or lowers it (x0.5) when it is mostly streaming or gaming. The agent pays its own way: it keeps 25% of the x402 revenue and spends it buying API token allowance from a relayer, which alerts when the allowance runs low so the agent tops it up. The dashboard shows the agent's revenue, spending and net, the relayer's token gauge and alerts, and every review, all recorded in the audit chain. If the agent cannot afford tokens it skips the review and says so.

The Devices page scans the laptop's own /24, then labels each device as a phone, laptop or TV from its announced mDNS name, two service ports, ping TTL and whether its Wi-Fi address is randomized, with the evidence shown and MAC addresses kept private. The live network map draws each device with its icon and animates the laptop's measured adapter rates.

Underneath sits an agent bandwidth auction: buyer agents submit HMAC-signed bids with one-use nonces, a deterministic multi-unit auction enforces budgets and caps, and winning bids become 10-second leases checked by a loopback traffic lab that sends real bytes.

What is not done yet, stated plainly: payments settle in test credits verified by the gate itself, not on Hedera. The @x402/hedera resource server and Hedera Testnet wallet panel are built but stay fail-closed until an eligible account holder configures testnet accounts. Only traffic sent through the proxy is metered or throttled; the home router itself is not controlled. The relayer meters the agent's token use, but the agent's decisions come from a deterministic rule rather than a hosted model.

## How it's made

The core is plain Python 3 standard library with no external dependencies. The Wi-Fi gate is a socketserver proxy that relays HTTP and HTTPS CONNECT tunnels (host names and byte counts only, never contents), refuses private destinations and non-web ports, and throttles each device-and-task flow with token buckets whose rates come from a weighted water-filling allocator. The x402 exchange runs over real HTTP between a per-device wallet agent and an in-process merchant using x402 v2 headers (PAYMENT-REQUIRED, PAYMENT-SIGNATURE, PAYMENT-RESPONSE), with HMAC-signed payloads, nonce replay protection and receipts written to the sqlite3 hash-chained audit log. The priority agent is a scheduled reviewer inside the gate's allocator loop: it reads per-device bytes by task for the window, sets a weight multiplier that feeds the water-filling allocator, books a 25% fee from new x402 revenue, and buys token allowance from a relayer object priced per 1,000 tokens with a low-water alert. 53 unittest cases cover the auction, agents, store, payments, telemetry, network scan and device classification, and the gate end to end (metering, throttling to a cap, x402 payments, forged-payment rejection, the empty-wallet 402) and the agent's re-ranking, fee accounting and relayer top-ups.

Device discovery pings the subnet in parallel from PowerShell (.NET Ping), reads Get-NetNeighbor, then asks each device for its name with a hand-built unicast mDNS PTR query and checks the iPhone sync and file-sharing ports. Telemetry comes from Get-NetAdapterStatistics. The dashboard is hand-written HTML, CSS and vanilla JavaScript; the topology is an HTML canvas with draggable nodes, shared SVG/Path2D device icons, and flow marks driven by measured Mbps.

For Hedera, a separate Node service uses Express 5 with @x402/core, @x402/express and @x402/hedera against the x402.org facilitator's hedera:testnet support. It returns 503 with no seller configured and a 402 challenge when one is set. The wallet panel uses window.ethereum to add Hedera Testnet (HashIO RPC) and the Mirror Node REST API for read-only balances; anything shaped like a private key is rejected. bandwidthx/openwrt.py generates bounded tc HTB commands for a future OpenWrt gateway without running them.

## Links

- GitHub: https://github.com/Hassan-Aadil-Rasheed/bandwidthx
- Demo video: record from [demo-video-script.md](demo-video-script.md)
- Live demo: runs locally (`python -m bandwidthx.server`, then http://127.0.0.1:8000). The dashboard API binds to loopback; the Wi-Fi gate proxy listens on port 8888 only after you start it.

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
