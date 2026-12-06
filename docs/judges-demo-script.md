# Judges' demo: 3 minutes

**Before you start:** the server is running, the gate is **on**, and the agent is set to **15 s**. Both phones use proxy `192.168.1.12 : 8888`. Open `http://127.0.0.1:8000/app/wifi`. If a phone shows "Out of credit", click **Top up 1.000** on its card.

**Track:** Building from Scratch, Partner Prizes: **Most Profitable Agent** and **Hedera**.

| # | Show | Say |
| --- | --- | --- |
| 1 | Landing page `/` (10 s) | "At a hackathon everyone shares one Wi-Fi, and a few people on YouTube can stall the team trying to submit. BandwidthX is Wi-Fi that governs itself: you pay for what you use, and the rules decide who goes first." |
| 2 | Wi-Fi gate, top (15 s) | "This laptop is the gate. My two phones use it as their Wi-Fi proxy. That's all the setup there is." |
| 3 | Start YouTube on phone 1 and normal browsing on phone 2. Point at the **live map** (40 s) | "Each phone is on the left. The colour shows what it's doing: orange is video, purple is browsing. The thicker the line, the more speed it gets." |
| 4 | Point at the **orange coins** and the **Payments** count (30 s) | "Every coin is a payment over x402. For each megabyte the gate answers 402 Payment Required, the phone's wallet signs a payment, and the gate checks it and logs a receipt. The video phone pays more because it uses more." |
| 5 | Point at the weights row and the **#1 / ▼** tags, then the **Priority agent** panel (40 s) | "These are the room's rules: submissions ×10, browsing ×3, video ×1. So the browsing phone is first in line (#1). On top of that, the agent checks every phone every 15 seconds, and it slowed the YouTube phone even further (▼)." Click **Check now** if you need it to act right away. |
| 6 | **Earned / Spent on tokens / Net** and **AI tokens left** (25 s) | "The agent pays for itself. It keeps 25% of every payment, the teal coin, and spends it on the AI tokens it runs on, the purple coin. Its net stays positive." |
| 7 | Click **Empty wallet** on phone 1, then **Top up 1.000** (15 s) | "Run out of credit and the gate answers 402, so the video stops. Top up and it's back." |
| 8 | Close (10 s) | "Today payments are test credits checked by the gate. The Hedera x402 server is built and switches on once testnet accounts are set. Code is on GitHub." |

**If asked:**
- **What's real?** The traffic, the throttling, the x402 exchange and the receipts are all real, through the laptop. Only the money is test credits.
- **Can it see my data?** No. It sees which site a connection goes to and how many bytes it carries, never the content.
