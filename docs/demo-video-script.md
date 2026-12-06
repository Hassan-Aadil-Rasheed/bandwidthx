# Demo video script (about 3 minutes)

ETHGlobal rules: 2 to 4 minutes, at least 720p, your own voice, no music, no speed-up. Record the browser at http://127.0.0.1:8000 with the Windows Game Bar (Win+Alt+R) or OBS.

Before recording, in a terminal:

```powershell
python -m bandwidthx.server
```

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:20 | Landing page `/` | "BandwidthX is a market where agents bid for spare bandwidth on a shared network, with every lease measured and audited." |
| 0:20–0:50 | `/app/network` | "These are real Wi-Fi adapter counters from this laptop. The map shows the gateway and observed neighbors. There are no fake packet dots: we only draw what we measure." |
| 0:50–1:40 | `/app/market` | Change a bid, click **Clear manual round**, then **Measure lab traffic**. "The auction reserves a baseline, ranks one-Mbps units by price, and enforces budgets. The lab sends real bytes through two rate-limited streams. The lease expires after 10 seconds and returns to baseline." Click **Run buyer agents** and point at the decision log. |
| 1:40–2:30 | `/app/payments` | "Lab-verified bytes become a per-GB usage quote. The x402 server uses @x402/hedera against the Hedera testnet facilitator, and the wallet panel switches to Hedera Testnet and reads balances from the Mirror Node. The audit chain is verified live." Type `0.0.1000` and click **Check Testnet balance**. |
| 2:00–2:40 | `/app/wifi` with a phone on the proxy | Start the gate. Play YouTube on one phone and open ethglobal.com on another. "Each phone pays per megabyte over x402; the feed shows every receipt. The submission gets ten times YouTube's weight, so the video drops to a trickle while the upload flies." Click **Empty wallet** on the YouTube phone to show the 402. |
| 2:30–3:00 | `/app/guardrails` or the README | "What's next: a real OpenWrt gateway to enforce leases, then live testnet settlement. Settlement stays fail-closed until delivery is verified. Code is on GitHub at Hassan-Aadil-Rasheed/bandwidthx." |

Upload the MP4 on the ETHGlobal project's **Video** step, then tick the pledges on **Final** and click **Submit project**.
