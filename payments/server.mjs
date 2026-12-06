/** Hedera testnet x402 plumbing check. This endpoint sells only a demo response. */
import express from "express";
import { paymentMiddleware } from "@x402/express";
import { HTTPFacilitatorClient, x402ResourceServer } from "@x402/core/server";
import { ExactHederaScheme } from "@x402/hedera/exact/server";

const payTo = process.env.HEDERA_TESTNET_SELLER_ACCOUNT;
if (!/^0\.0\.[1-9][0-9]*$/.test(payTo ?? "")) {
  throw new Error("Set HEDERA_TESTNET_SELLER_ACCOUNT to your own testnet account ID. No private key is needed by this server.");
}

const facilitator = new HTTPFacilitatorClient({ url: "https://x402.org/facilitator" });
const resourceServer = new x402ResourceServer(facilitator);
resourceServer.register("hedera:*", new ExactHederaScheme());

const app = express();
app.disable("x-powered-by");
app.get("/health", (_request, response) => {
  response.json({ status: "ok", network: "hedera:testnet", bandwidth_delivery: false });
});

app.use(paymentMiddleware({
  "GET /api/paid-demo": {
    accepts: {
      scheme: "exact",
      network: "hedera:testnet",
      payTo,
      price: { amount: "1", asset: "0.0.0" }, // one testnet tinybar
    },
    description: "BandwidthX x402 plumbing test; no network bandwidth is delivered",
    mimeType: "application/json",
  },
}, resourceServer));

app.get("/api/paid-demo", (_request, response) => {
  response.json({ kind: "x402_test", bandwidth_delivered: false,
                  message: "Payment plumbing test only; this is not a bandwidth lease." });
});

const port = Number(process.env.PORT ?? 4021);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("invalid PORT");
app.listen(port, "127.0.0.1", () => {
  console.log(`BandwidthX Hedera x402 test service: http://127.0.0.1:${port}`);
});
