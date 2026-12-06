# ETHGlobal Agentic Markets: form answers (draft)

Answers for the ETHGlobal project submission form. Everything here matches what the repository actually does today. Check [submission.md](submission.md) for the eligibility reasoning behind each choice.

## Project name

BandwidthX

## Short description (≤100 characters)

Pay-as-you-go Wi-Fi: phones pay per MB over x402, and an agent gives urgent work the speed.

## Description

BandwidthX is pay-as-you-go Wi-Fi that governs itself. It is built for crowded shared networks like a hackathon hall, where a few people streaming or gaming can stall everyone else's last-minute upload.

Use. A laptop runs the Wi-Fi gate. Phones set it as their Wi-Fi proxy and browse as normal. The gate sees which site each connection goes to (never the content) and how many bytes it carries.

Pay. Each phone pays for exactly what it uses, one megabyte at a time, over x402: the gate answers 402 Payment Required, the phone's wallet agent signs a payment, and the gate checks it and returns a receipt. Every receipt goes into a tamper-evident log. A phone with an empty wallet gets 402 and is paused until it tops up. The dashboard's live map shows each payment as a coin moving from the phone to the gate owner.

Govern. The room has rules for who goes first: hackathon submissions x10, video calls x6, browsing x3, games x1.5, video streaming x1. The gate splits the shared speed by these weights twice a second, and unused speed goes to whoever needs it. A priority agent enforces the rules: every 15 seconds, 1 minute or 5 minutes it checks what each phone has been doing, speeds up phones that are mostly submitting or on calls, and slows those mostly streaming or gaming. Phones can also say what they are doing at http://bandwidthx.gate. The agent pays its own way: it keeps 25% of payments and spends it on the AI tokens it needs, topping up a relayer when they run low.

Tested live on a home Wi-Fi with an iPhone streaming YouTube and an Android tablet, both paying per megabyte through the gate while the agent re-ranked them.

Also included: a device scan that labels phones, laptops and TVs on the Wi-Fi, a live network map, and an agent bandwidth auction simulation.

Limits, stated plainly: payments use test credits checked by the gate, not on-chain. The Hedera x402 server and testnet wallet are built but stay off until testnet accounts are configured. Only traffic through the proxy is metered; the router itself is not controlled. The agent follows a fixed rule rather than a hosted AI model.

## How it's made

Plain Python 3 standard library, no external dependencies. The Wi-Fi gate is a threaded proxy that relays web traffic and HTTPS tunnels, only to public addresses on ports 80 and 443, and throttles each device-and-task flow with token buckets. A weighted water-filling allocator sets the rates every half second. The x402 exchange runs over real HTTP between a per-device wallet agent and a merchant inside the gate, using x402 v2 headers (PAYMENT-REQUIRED, PAYMENT-SIGNATURE, PAYMENT-RESPONSE), HMAC-signed payloads and one-use nonces. Receipts go into a SQLite log where each entry hashes the one before. The priority agent runs inside the allocator loop: it reads each device's traffic by task, sets a x0.5 to x1.5 weight, books its 25% cut and buys token allowance from a relayer with a low-water alert. A check with no traffic costs nothing.

Device discovery pings the local /24 from PowerShell, reads the neighbor table, asks devices for their names over mDNS and checks two service ports. The dashboard is hand-written HTML, CSS and JavaScript; the live gate map is an HTML canvas fed by a one-second poll. 54 unittest cases cover the gate end to end (metering, throttling, payments, forged payments, empty wallets) and the agent's rules and accounting.

For Hedera, a separate Node service uses Express 5 with @x402/core, @x402/express and @x402/hedera against the x402.org facilitator's hedera:testnet support. It stays fail-closed until a seller account is configured.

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
