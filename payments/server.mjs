/** Hedera testnet x402 plumbing check. This endpoint sells only a demo response. */
import express from "express";
import { paymentMiddleware } from "@x402/express";
import { HTTPFacilitatorClient, x402ResourceServer } from "@x402/core/server";
import { ExactHederaScheme } from "@x402/hedera/exact/server";
import { fileURLToPath } from "node:url";

export function createApp(payTo = process.env.HEDERA_TESTNET_SELLER_ACCOUNT) {
  const configured = /^0\.0\.[1-9][0-9]*$/.test(payTo ?? "");
  if (payTo && !configured) {
    throw new Error("HEDERA_TESTNET_SELLER_ACCOUNT must be a valid testnet account ID");
  }
  const app = express();
  app.disable("x-powered-by");
  app.get("/health", (_request, response) => {
    response.json({ status: "ok", network: "hedera:testnet", protocol: "x402",
                    seller_configured: configured, bandwidth_delivery: false,
                    lease_payments_enabled: false });
  });

  if (configured) {
    const facilitator = new HTTPFacilitatorClient({ url: "https://x402.org/facilitator" });
    const resourceServer = new x402ResourceServer(facilitator);
    resourceServer.register("hedera:*", new ExactHederaScheme());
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
  } else {
    app.get("/api/paid-demo", (_request, response) => {
      response.status(503).json({ error: "An eligible account holder has not configured a testnet seller account." });
    });
  }
  return app;
}

const port = Number(process.env.PORT ?? 4021);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("invalid PORT");
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  createApp().listen(port, "127.0.0.1", () => {
    console.log(`BandwidthX Hedera x402 test service: http://127.0.0.1:${port}`);
  });
}
