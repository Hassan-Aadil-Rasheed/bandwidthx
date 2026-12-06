# Agentic Markets fit

The current BandwidthX website is a local prototype. The event is a venue for submitting a project, not a payment processor. A winning result cannot be promised.

## What is already built

Before this payment work, BandwidthX had an auction, virtual buyer agents, a local traffic lab, signed test bids, and a SQLite audit log. The new work adds a device-status panel and a saved per-GB **test-credit quote** based on lab-received bytes. The project has no real router accounting or Hedera settlement. Keep this distinction in the submission and demo.

## Payment design to build next

1. Connect two authorized devices through a controlled OpenWrt gateway and identify each by a registered agent identity. Meter delivered bytes per lease at the gateway and compare them with buyer observations.
2. Define the sale clearly: a priced, bounded data quota with a maximum spend and expiry. Use the auction bid for priority; use the per-GB tariff for the data charge. Show both terms before a buyer accepts.
3. Integrate a Hedera x402 facilitator for a paid quota request. Keep signing keys outside the browser, verify the payment and transaction ID server-side, and never mark a quote as paid from a browser response alone.
4. Keep an immutable revenue and cost ledger, including network costs and agent inference or compute costs. Link confirmed Hedera transactions to the lease and show the buyer what was actually delivered.
5. Ask an independent counterparty to test the service. A transfer between the builder's own wallets does not satisfy the event's Most Profitable Agent requirement.

No live transaction should be attempted until eligible account holders have created testnet identities and chosen a bounded spend plan. Real payment also needs the physical router test; otherwise the project cannot prove that purchased bandwidth was delivered.

Hedera's [Terms of Use](https://hedera.com/terms/) require an account user to be at least 18 or the age of majority. If the project team includes a minor, an eligible adult must own and manage any Hedera account and decide whether to accept the terms. Do not ask the minor to register or share private keys.

## Submission checks

- The event's [submission details](https://ethglobal.com/events/agenticmarkets/info/details) call for a repository, a short demo video, and clear disclosure of pre-existing work for continuity submissions. Use real version control history from this point forward; do not invent earlier commits.
- The [Hedera Most Profitable Agent prize](https://ethglobal.com/events/agenticmarkets/prizes) requires the agent's own Hedera account, payment from a real counterparty, at least one payment for an agent input, a revenue and cost ledger, and viewable transactions. Today's test-credit quotes meet none of those payment conditions.
- [ETHGlobal's rules](https://ethglobal.com/rules) require participants under 18 to have parent or guardian consent and a separate signed agreement before attending.
