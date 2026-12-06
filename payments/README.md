# Hedera x402 test service

This is a separate, **testnet-only** integration check. It uses the official `@x402/hedera` resource-server scheme and the public x402 testnet facilitator. The protected route returns a clearly labeled demo response. It does not allocate bandwidth, meter a router, or count as customer revenue.

Requires Node.js 24+ and a seller Hedera **testnet account ID owned by an eligible account holder**. Hedera's [terms](https://hedera.com/terms/) state that users must be at least 18 or the age of majority in their place of residence. No private key belongs in this service. Do not run it with a mainnet account or expose it publicly.

```powershell
cd payments
npm install
$env:HEDERA_TESTNET_SELLER_ACCOUNT = "0.0.YOUR_TESTNET_ACCOUNT"
npm start
```

`GET http://127.0.0.1:4021/health` is free. `GET /api/paid-demo` should return HTTP 402 without a payment. A funded testnet buyer can later use an x402 client to pay the one-tinybar test price. Do not test settlement until the seller and buyer accounts are ready and the user chooses to make that test payment.

The [official merchant guide](https://docs.hedera.com/solutions/ai/x402/merchant-integration) and [client guide](https://docs.hedera.com/solutions/ai/x402/pay-with-x402) describe the intended payment flow. A real BandwidthX purchase endpoint must only be added after the router proves it can deliver and meter a quota, and it must link confirmed settlement to the lease record.
