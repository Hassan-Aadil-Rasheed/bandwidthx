import assert from "node:assert/strict";
import { test } from "node:test";
import { createApp } from "./server.mjs";

async function withServer(account, check) {
  const server = createApp(account).listen(0, "127.0.0.1");
  try {
    await new Promise((resolve) => server.once("listening", resolve));
    await check(`http://127.0.0.1:${server.address().port}`);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

test("unconfigured gateway has a health endpoint and refuses payments", async () => {
  await withServer(null, async (base) => {
    const health = await (await fetch(`${base}/health`)).json();
    assert.equal(health.seller_configured, false);
    assert.equal(health.lease_payments_enabled, false);
    const response = await fetch(`${base}/api/paid-demo`);
    assert.equal(response.status, 503);
  });
});

test("configured demo requests x402 payment but cannot claim bandwidth delivery", async () => {
  await withServer("0.0.1234", async (base) => {
    const health = await (await fetch(`${base}/health`)).json();
    assert.equal(health.seller_configured, true);
    assert.equal(health.bandwidth_delivery, false);
    const response = await fetch(`${base}/api/paid-demo`);
    assert.equal(response.status, 402);
  });
});

test("invalid seller account is rejected", () => {
  assert.throws(() => createApp("not-an-account"), /valid testnet account ID/);
});
