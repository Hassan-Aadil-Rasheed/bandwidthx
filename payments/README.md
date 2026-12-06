# Hedera x402 test service

This is a separate, **testnet-only** integration check. It uses the official `@x402/hedera` resource-server scheme and the public x402 testnet facilitator. The protected route returns a clearly labeled demo response. It does not allocate bandwidth, meter a router, or count as customer revenue.

Requires Node.js 24+. It can start without an account and reports its disabled status at `/health`; its demo payment route then returns HTTP 503. A seller Hedera **testnet account ID owned by an eligible account holder** is needed to activate the demo HTTP 402 route. Hedera's [terms](https://hedera.com/terms/) state that users must be at least 18 or the age of majority in their place of residence. No private key belongs in this service. Do not run it with a mainnet account or expose it publicly.

```powershell
cd payments
npm install
npm start
```

`GET http://127.0.0.1:4021/health` is free. With no account configured, `GET /api/paid-demo` returns HTTP 503. An eligible adult can later set `HEDERA_TESTNET_SELLER_ACCOUNT` to their own testnet account ID before starting the service; the demo route then returns HTTP 402 without a payment. A funded testnet buyer could use an x402 client for the one-tinybar test price, but do not test settlement until the eligible account holders choose to make that test payment.

The Python website reads this service's health from loopback and separately reports router-verified lease eligibility. The blueprint calls for verified service, 60-second batching, idempotent lease IDs, and network-confirmed settlement. The current x402 route is a protocol demo and **not** that settlement flow. Batching and lease payments remain disabled. A real BandwidthX purchase endpoint must only be added after the router proves it can deliver and meter a quota, a payment amount is defined, and confirmed settlement can be linked to the lease record. See the [official merchant guide](https://docs.hedera.com/solutions/ai/x402/merchant-integration) and [client guide](https://docs.hedera.com/solutions/ai/x402/pay-with-x402).
