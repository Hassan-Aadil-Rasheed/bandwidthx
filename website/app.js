(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  let state = null;
  let busy = false;
  const trafficSamples = [];
  let telemetryBusy = false;
  const networkCanvas = new window.BandwidthCanvas($("network-canvas"), $("canvas-selection"));
  for (const id of ["network-status", "device-list", "neighbor-count", "history-list",
                    "live-payment-note", "integration-status", "settlement-status", "ledger-status", "wallet-status"])
    $(id).classList.add("is-loading");
  $("canvas-zoom-in").addEventListener("click", () => networkCanvas.zoomBy(0.2));
  $("canvas-zoom-out").addEventListener("click", () => networkCanvas.zoomBy(-0.2));
  $("canvas-reset").addEventListener("click", () => networkCanvas.fit());

  function setNetworkUnavailable(message) {
    $("network-status").classList.remove("is-loading");
    $("network-status").textContent = message;
    $("network-sampled").textContent = "No current adapter sample";
    networkCanvas.setTelemetry(null);
    for (const id of ["rx-mbps", "tx-mbps", "packet-rate", "rx-packets-total",
                      "tx-packets-total", "discarded-packets", "rx-total", "tx-total"])
      $(id).textContent = "—";
    trafficSamples.length = 0;
    drawTraffic();
  }

  function drawTraffic() {
    const peak = Math.max(0.05, ...trafficSamples.flatMap((sample) => [sample.rx, sample.tx]));
    for (const [key, id] of [["rx", "rx-path"], ["tx", "tx-path"]]) {
      const points = trafficSamples.map((sample, index) => {
        const x = 3 + index * (594 / 29);
        const y = 105 - sample[key] / peak * 92;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      });
      $(id).setAttribute("d", points.length ? `M ${points.join(" L ")}` : "");
    }
  }

  async function loadTelemetry() {
    if (telemetryBusy) return;
    telemetryBusy = true;
    try {
      const data = await request("/api/telemetry");
      if (!data.available) {
        setNetworkUnavailable("Adapter data unavailable");
        return;
      }
      networkCanvas.setTelemetry(data);
      $("network-status").classList.remove("is-loading");
      $("network-status").textContent = `Live · ${data.interface}`;
      $("network-sampled").textContent = `Sampled ${new Date(data.sampled_at).toLocaleTimeString()}`;
      $("rx-mbps").textContent = data.rx_mbps.toFixed(3);
      $("tx-mbps").textContent = data.tx_mbps.toFixed(3);
      $("packet-rate").textContent = (data.rx_packets_per_second + data.tx_packets_per_second).toFixed(1);
      $("rx-packets-total").textContent = data.rx_packets_total.toLocaleString();
      $("tx-packets-total").textContent = data.tx_packets_total.toLocaleString();
      $("discarded-packets").textContent = data.discarded_packets_total.toLocaleString();
      $("rx-total").textContent = `${(data.rx_bytes_total / 1_000_000).toFixed(1)} MB`;
      $("tx-total").textContent = `${(data.tx_bytes_total / 1_000_000).toFixed(1)} MB`;
      trafficSamples.push({rx: data.rx_mbps, tx: data.tx_mbps});
      if (trafficSamples.length > 30) trafficSamples.shift();
      drawTraffic();
      $("traffic-chart").setAttribute("aria-label", `Recent laptop traffic: ${data.rx_mbps.toFixed(3)} Mbps received and ${data.tx_mbps.toFixed(3)} Mbps sent`);
    } catch {
      setNetworkUnavailable("Connection lost");
    } finally {
      telemetryBusy = false;
    }
  }

  async function loadPaymentActivity() {
    try {
      const [history, settlements, integrations] = await Promise.all([
        request("/api/history"), request("/api/settlements"), request("/api/integrations")
      ]);
      $("live-quote").textContent = `${(history.usage.quoted_millicredits / 1000).toFixed(3)} test credits`;
      $("live-settled").textContent = `${settlements.settled_leases} confirmed`;
      $("live-payment-note").textContent = integrations.payment_enabled
        ? "Payment service enabled; only confirmed transactions count as paid."
        : "No payment is enabled. Usage quotes are local test credits; no money has moved.";
    } catch {
      $("live-payment-note").textContent = "Payment status unavailable; no payment can be confirmed here.";
    } finally {
      $("live-payment-note").classList.remove("is-loading");
    }
  }

  function clearMeasurements() {
    $("meeting-measured").textContent = "—";
    $("download-measured").textContent = "—";
    $("meeting-sent").textContent = "Sender: —";
    $("download-sent").textContent = "Sender: —";
    $("measurement-status").textContent = "Measure this allocation to see real lab throughput.";
  }

  async function loadHistory() {
    let data;
    try {
      data = await request("/api/history");
    } finally {
      $("history-list").classList.remove("is-loading");
    }
    const bytes = data.usage.buyer_bytes;
    const millicredits = data.usage.quoted_millicredits;
    $("usage-gb").textContent = `${(bytes / 1_000_000_000).toFixed(3)} GB`;
    $("quoted-earnings").textContent = `${(millicredits / 1000).toFixed(3)} test credits`;
    $("live-quote").textContent = `${(millicredits / 1000).toFixed(3)} test credits`;
    const list = $("history-list");
    list.replaceChildren();
    if (!data.leases.length) {
      const empty = document.createElement("p");
      empty.textContent = "No leases recorded yet. Clear a round to create one.";
      list.append(empty);
      return;
    }
    for (const lease of data.leases.slice(0, 8)) {
      const row = document.createElement("div");
      row.className = "history-row";
      const title = document.createElement("strong");
      title.textContent = `${lease.agent_id} · ${lease.extra_mbps} extra Mbps`;
      const details = document.createElement("span");
      details.textContent = `${lease.accepted_cost} test credits · ${lease.verification_status.replaceAll("_", " ")} · ${lease.settlement_status.replaceAll("_", " ")}`;
      row.append(title, details);
      list.append(row);
    }
  }

  async function loadDevices() {
    let data;
    try {
      data = await request("/api/devices");
    } catch (error) {
      $("device-list").classList.remove("is-loading");
      $("neighbor-count").classList.remove("is-loading");
      $("device-list").textContent = "Device view unavailable. Check the local API connection.";
      throw error;
    }
    renderDevices(data);
  }

  async function scanDevices() {
    const button = $("scan-devices-button");
    button.disabled = true;
    button.textContent = "Scanning…";
    $("scan-result").textContent = "Pinging each address on this Wi-Fi subnet once…";
    try {
      const data = await request("/api/devices/scan", {});
      renderDevices(data);
    } catch (error) {
      $("scan-result").textContent = `Scan failed: ${error.message}`;
    } finally {
      button.disabled = false;
      button.textContent = "Scan Wi-Fi";
    }
  }
  $("scan-devices-button").addEventListener("click", scanDevices);

  let deviceFilter = "all";
  function applyDeviceFilter() {
    for (const row of document.querySelectorAll("#device-list .device-row"))
      row.hidden = deviceFilter !== "all" && row.dataset.group !== deviceFilter
        && !(deviceFilter === "other" && row.classList.contains("device-gateway"));
  }
  for (const button of document.querySelectorAll(".device-filters button")) {
    button.addEventListener("click", () => {
      deviceFilter = button.dataset.filter;
      for (const other of document.querySelectorAll(".device-filters button")) other.classList.toggle("active", other === button);
      applyDeviceFilter();
    });
  }

  function renderDevices(data) {
    $("device-list").classList.remove("is-loading");
    $("neighbor-count").classList.remove("is-loading");
    const list = $("device-list");
    list.replaceChildren();
    $("device-note").textContent = data.observation_source === "windows_neighbor_cache"
      ? "From this computer's network cache. Scan Wi-Fi pings each address on your subnet once so quiet devices show up. It cannot prove who owns a device."
      : "Network observation is unavailable on this computer. Virtual test agents are listed below.";
    if (data.last_scan) {
      const lan = data.devices.filter((d) => d.kind === "neighbor").length;
      $("scan-result").textContent = `Last scan probed ${data.last_scan.probed} addresses · ${lan} other device${lan === 1 ? "" : "s"} on the LAN`;
    }
    const icons = window.BandwidthIcons;
    const order = { self: 0, gateway: 1, phone: 2, computer: 3, tv: 4, unknown: 5, virtual: 6 };
    const typeOf = (d) => d.kind === "virtual" ? "virtual" : d.device_type || "unknown";
    const rank = (d) => order[d.kind] ?? order[typeOf(d)] ?? 9;
    const devices = [...data.devices].sort((a, b) => rank(a) - rank(b));
    for (const device of devices) {
      const type = typeOf(device);
      const row = document.createElement("div");
      row.className = `device-row device-${device.kind || "other"} type-${type}`;
      row.dataset.group = type === "phone" || type === "computer" || type === "virtual" ? type : "other";
      const name = document.createElement("strong");
      name.className = "device-name";
      name.innerHTML = icons.svg(type);
      name.append(device.name);
      const address = document.createElement("span");
      address.className = "device-address";
      address.textContent = device.address || "—";
      const kind = document.createElement("span");
      kind.className = "device-type-cell";
      const chip = document.createElement("span");
      chip.className = "device-kind";
      chip.textContent = device.kind === "self" ? "This laptop" : icons.label(type);
      kind.append(chip);
      if (device.type_basis && device.kind === "neighbor") {
        const basis = document.createElement("small");
        basis.textContent = `${device.type_confident ? "" : "likely · "}${device.type_basis}`;
        kind.append(basis);
      }
      const status = document.createElement("span");
      status.className = "device-status";
      status.textContent = device.status;
      row.append(name, address, kind, status);
      list.append(row);
    }
    const neighborsOf = (type) => data.devices.filter((d) => d.kind === "neighbor" && d.device_type === type).length;
    $("device-phones").textContent = neighborsOf("phone");
    $("device-computers").textContent = neighborsOf("computer") + data.devices.filter((d) => d.kind === "self").length;
    $("device-other").textContent = neighborsOf("tv") + neighborsOf("unknown");
    $("device-virtual").textContent = data.devices.filter((d) => d.kind === "virtual").length;
    applyDeviceFilter();
    networkCanvas.setDevices(data.devices);
    const neighbors = data.devices.filter((device) => device.kind === "neighbor");
    $("neighbor-count").textContent = `${neighbors.length} observed`;
    $("neighbor-addresses").textContent = neighbors.length
      ? neighbors.map((device) => device.address).join(" · ")
      : "No other device is in this laptop’s neighbor cache yet. Use Scan Wi-Fi on the Devices page.";
  }

  async function loadPricing() {
    const data = await request("/api/pricing");
    $("price-per-gb").value = data.price_per_gb;
  }

  let walletChainConfig = {
    name: "Hedera Testnet",
    chain_id: 296,
    chain_id_hex: "0x128",
    rpc_url: "https://testnet.hashio.io/api",
    explorer_url: "https://hashscan.io/testnet",
    currency_symbol: "HBAR"
  };
  let connectedWalletAddress = "";

  function shortAddress(address) {
    return address && address.length > 14 ? `${address.slice(0, 6)}…${address.slice(-4)}` : address;
  }

  function chainLabel(chainIdHex) {
    if (!chainIdHex) return "—";
    const id = parseInt(chainIdHex, 16);
    if (id === 296) return "Hedera Testnet (296)";
    if (id === 295) return "Hedera Mainnet (295)";
    if (id === 1) return "Ethereum Mainnet (1)";
    if (id === 84532) return "Base Sepolia (84532)";
    return Number.isNaN(id) ? String(chainIdHex) : `Chain ID ${id}`;
  }

  async function refreshBrowserWallet(promptUser = false) {
    const provider = window.ethereum;
    if (!provider || typeof provider.request !== "function") {
      connectedWalletAddress = "";
      $("wallet-address").textContent = "No browser wallet";
      $("wallet-network").textContent = "—";
      $("wallet-balance").textContent = "—";
      $("wallet-switch-btn").hidden = true;
      $("wallet-disconnect-btn").hidden = true;
      $("wallet-status").textContent = promptUser
        ? "No browser wallet extension detected (e.g. MetaMask or HashPack). You can still enter public Hedera IDs below."
        : "No browser wallet detected. You can enter public Hedera Testnet IDs below.";
      return;
    }
    const method = promptUser ? "eth_requestAccounts" : "eth_accounts";
    const accounts = await provider.request({ method });
    if (!Array.isArray(accounts) || !accounts.length) {
      connectedWalletAddress = "";
      $("wallet-address").textContent = "Not connected";
      $("wallet-network").textContent = "—";
      $("wallet-balance").textContent = "—";
      $("wallet-switch-btn").hidden = true;
      $("wallet-disconnect-btn").hidden = true;
      $("wallet-status").textContent = "Browser wallet detected. Click Connect browser wallet to link a public address.";
      return;
    }
    connectedWalletAddress = accounts[0];
    const [chainIdHex, balanceHex] = await Promise.all([
      provider.request({ method: "eth_chainId" }),
      provider.request({ method: "eth_getBalance", params: [connectedWalletAddress, "latest"] })
    ]);
    const onTestnet = parseInt(chainIdHex, 16) === walletChainConfig.chain_id;
    const wei = BigInt(balanceHex || "0x0");
    const whole = wei / 1000000000000000000n;
    const frac = ((wei % 1000000000000000000n) / 100000000000000n).toString().padStart(4, "0");
    const symbol = onTestnet ? "HBAR" : "native";
    $("wallet-address").textContent = shortAddress(connectedWalletAddress);
    $("wallet-address").title = connectedWalletAddress;
    $("wallet-network").textContent = chainLabel(chainIdHex);
    $("wallet-balance").textContent = `${whole}.${frac} ${symbol}`;
    $("wallet-switch-btn").hidden = onTestnet;
    $("wallet-disconnect-btn").hidden = false;
    $("wallet-status").textContent = onTestnet
      ? "Browser wallet connected on Hedera Testnet. Keys remain in your wallet; live lease settlement stays off until router delivery is verified."
      : "Browser wallet connected. Switch to Hedera Testnet (Chain 296) for x402 testnet readiness.";
    if (!$("wallet-buyer-input").value.trim()) $("wallet-buyer-input").value = connectedWalletAddress;
  }

  async function loadWallet() {
    try {
      const data = await request("/api/wallet");
      if (data.chain) walletChainConfig = data.chain;
      if (data.accounts) {
        if (data.accounts.buyer_account) $("wallet-buyer-input").value = data.accounts.buyer_account;
        if (data.accounts.seller_account) $("wallet-seller-input").value = data.accounts.seller_account;
      }
      await refreshBrowserWallet(false);
    } catch {
      $("wallet-status").textContent = "Could not load wallet configuration from the local API.";
    } finally {
      $("wallet-status").classList.remove("is-loading");
    }
  }

  async function loadIntegrations() {
    let data, settlements;
    try {
      [data, settlements] = await Promise.all([
        request("/api/integrations"), request("/api/settlements")
      ]);
    } finally {
      $("integration-status").classList.remove("is-loading");
      $("settlement-status").classList.remove("is-loading");
      $("ledger-status").classList.remove("is-loading");
    }
    const facilitator = data.hedera_facilitator;
    const merchant = data.x402_merchant;
    $("integration-status").textContent = merchant.reachable
      ? `Hedera x402 test service running. Seller account ${merchant.seller_configured ? "configured" : "not configured"}. No bandwidth payments are enabled.`
      : `Hedera x402 test service stopped. Facilitator ${facilitator.hedera_testnet_supported ? "available" : "unavailable"}.`;
    $("settlement-status").textContent =
      `${settlements.eligible_leases} router-verified leases eligible for a 60-second batch; ${settlements.settled_leases} settled. Batching is off until real service and eligible accounts are ready.`;
    $("ledger-status").textContent = typeof settlements.audit_chain_valid === "boolean"
      ? `Audit chain ${settlements.audit_chain_valid ? "verified" : "unverified"} (${settlements.audit_event_count} events) · ${settlements.settled_revenue_tinybars} tinybars settled · ${settlements.operating_costs_tinybars} operating cost.`
      : "Audit ledger summary unavailable on this running server process; restart python -m bandwidthx.server to load the latest API.";
  }

  async function request(path, body) {
    const response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store"
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
  }

  function setError(message) {
    const banner = $("error-banner");
    banner.textContent = message;
    banner.hidden = !message;
  }

  function setBusy(value) {
    busy = value;
    $("run-button").disabled = value || !state;
    $("reset-button").disabled = value;
    $("auto-button").disabled = value || !state;
    $("measure-button").disabled = value || !state;
    $("clear-agents-button").disabled = value || !state || !state.pending_agents.length;
  }

  function addLog(title, detail, className = "") {
    const entry = document.createElement("div");
    entry.className = `log-entry ${className}`;
    const dot = document.createElement("span");
    dot.className = "log-dot";
    const content = document.createElement("div");
    const heading = document.createElement("strong");
    heading.textContent = title;
    const description = document.createElement("p");
    description.textContent = detail;
    content.append(heading, description);
    entry.append(dot, content);
    $("activity-log").append(entry);
  }

  function updateControls() {
    $("meeting-bid-value").textContent = `${$("meeting-bid").value} credits`;
    $("download-bid-value").textContent = `${$("download-bid").value} credits`;
    const meetingOn = $("meeting-active").checked;
    $("meeting-state").textContent = meetingOn ? "Bidding" : "Idle";
    $("meeting-state").classList.toggle("idle", !meetingOn);
    $("next-hint").textContent = meetingOn
      ? "Meeting and download will bid for the 6 Mbps pool."
      : "Meeting keeps its baseline; download can bid for the extra pool.";
  }

  function render(data, syncControls = false) {
    state = data;
    if (syncControls) {
      $("meeting-bid").value = data.prices.meeting;
      $("download-bid").value = data.prices.download;
      $("meeting-active").checked = data.meeting_active;
    }
    updateControls();
    let used = 0;
    let cost = 0;
    for (const id of ["meeting", "download"]) {
      const allocation = data.allocations[id];
      used += allocation.total_mbps;
      cost += allocation.accepted_cost;
      $(id + "-total").textContent = allocation.total_mbps;
      $(id + "-breakdown").textContent = `${allocation.baseline_mbps} baseline + ${allocation.extra_mbps} extra`;
      $(id + "-rail-value").textContent = `${allocation.total_mbps} Mbps`;
      document.querySelector(`.rail-${id}`).style.width = `${allocation.total_mbps / data.capacity_mbps * 100}%`;
    }
    $("unused-rail-value").textContent = `${data.unused_mbps} Mbps`;
    document.querySelector(".rail-unused").style.width = `${data.unused_mbps / data.capacity_mbps * 100}%`;
    $("capacity-rail").setAttribute("aria-label", `Meeting ${data.allocations.meeting.total_mbps} Mbps, download ${data.allocations.download.total_mbps} Mbps, unused ${data.unused_mbps} Mbps`);
    $("used-value").innerHTML = `${used} <span>/ ${data.capacity_mbps} Mbps</span>`;
    $("cost-value").innerHTML = `${cost} <span>credits</span>`;
    const leaseLabel = { sample: "sample", active: "lease active", expired: "lease expired", baseline: "baseline" };
    $("round-badge").textContent = `Round ${data.round_number} · ${leaseLabel[data.lease_status] || data.lease_status}`;
    $("pending-agents").textContent = data.pending_agents.length
      ? `${data.pending_agents.join(" and ")} ${data.pending_agents.length === 1 ? "bid" : "bids"} ready`
      : "No signed bids pending";
    $("activity-log").replaceChildren();
    addLog(`Meeting: ${data.allocations.meeting.extra_mbps} extra Mbps awarded`,
      `${data.allocations.meeting.accepted_cost} test credits accepted · ${data.spent.meeting} used this session`);
    addLog(`Download: ${data.allocations.download.extra_mbps} extra Mbps awarded`,
      `${data.allocations.download.accepted_cost} test credits accepted · ${data.spent.download} used this session`);
    addLog("Baseline reserved first", "4 Mbps reserved across the two admitted agents.");
    for (const [agent, reason] of data.rejected) addLog(`${agent} bid rejected`, reason, "rejected-entry");
    for (const [agent, reason] of Object.entries(data.decision_reasons || {}))
      addLog(`${agent} decision`, reason);
    setBusy(false);
  }

  async function clearRound() {
    if (busy) return;
    setBusy(true);
    setError("");
    $("run-button").classList.add("is-loading");
    try {
      const data = await request("/api/round", {
        meeting_active: $("meeting-active").checked,
        meeting_price: Number($("meeting-bid").value),
        download_price: Number($("download-bid").value)
      });
      render(data);
      clearMeasurements();
      loadHistory().catch(() => setError("Round cleared, but history could not load."));
    } catch (error) {
      setError(`Could not clear the round: ${error.message}`);
      setBusy(false);
    } finally {
      $("run-button").classList.remove("is-loading");
    }
  }

  async function reset() {
    if (busy) return;
    setBusy(true);
    setError("");
    $("reset-button").classList.add("is-loading");
    try {
      render(await request("/api/reset", {}), true);
      clearMeasurements();
      loadHistory().catch(() => setError("Demo reset, but history could not load."));
    } catch (error) {
      setError(`Could not reset the demo: ${error.message}`);
      setBusy(false);
    } finally {
      $("reset-button").classList.remove("is-loading");
    }
  }

  async function clearSignedBids() {
    if (busy || !state?.pending_agents.length) return;
    setBusy(true);
    setError("");
    $("clear-agents-button").classList.add("is-loading");
    try {
      render(await request("/api/round", { source: "signed_agents" }), true);
      clearMeasurements();
      loadHistory().catch(() => setError("Signed bids cleared, but history could not load."));
    } catch (error) {
      setError(`Could not clear signed bids: ${error.message}`);
      setBusy(false);
    } finally {
      $("clear-agents-button").classList.remove("is-loading");
    }
  }

  async function runBuyerAgents() {
    if (busy) return;
    setBusy(true);
    setError("");
    $("auto-button").classList.add("is-loading");
    try {
      render(await request("/api/auto/round", {
        meeting_active: $("meeting-active").checked
      }), true);
      clearMeasurements();
      loadHistory().catch(() => setError("Buyer round cleared, but history could not load."));
    } catch (error) {
      setError(`Buyer agents could not run: ${error.message}`);
      setBusy(false);
    } finally {
      $("auto-button").classList.remove("is-loading");
    }
  }

  $("meeting-bid").addEventListener("input", updateControls);
  $("download-bid").addEventListener("input", updateControls);
  $("meeting-active").addEventListener("change", updateControls);
  $("run-button").addEventListener("click", clearRound);
  $("reset-button").addEventListener("click", reset);
  $("clear-agents-button").addEventListener("click", clearSignedBids);
  $("auto-button").addEventListener("click", runBuyerAgents);
  $("pricing-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = $("pricing-form").querySelector("button");
    button.disabled = true;
    button.classList.add("is-loading");
    try {
      const value = Number($("price-per-gb").value);
      const result = await request("/api/pricing", { price_per_gb: value });
      $("pricing-status").textContent = `Saved: ${result.price_per_gb} test credits per GB. No payment made.`;
    } catch (error) {
      $("pricing-status").textContent = `Could not save price: ${error.message}`;
    } finally {
      button.classList.remove("is-loading");
      button.disabled = false;
    }
  });
  $("measure-button").addEventListener("click", async () => {
    if (busy) return;
    $("measure-button").disabled = true;
    $("measure-button").classList.add("is-loading");
    $("measurement-status").textContent = "Measuring for 1.5 seconds…";
    $("measurement-status").classList.add("is-loading");
    try {
      const data = await request("/api/measurements");
      $("meeting-measured").textContent = `${data.measurements.meeting.throughput_mbps.toFixed(2)} Mbps`;
      $("download-measured").textContent = `${data.measurements.download.throughput_mbps.toFixed(2)} Mbps`;
      $("meeting-sent").textContent = `Sender: ${data.measurements.meeting.seller_throughput_mbps.toFixed(2)} Mbps`;
      $("download-sent").textContent = `Sender: ${data.measurements.download.seller_throughput_mbps.toFixed(2)} Mbps`;
      const verified = Object.values(data.verification).filter((status) => status === "lab_verified").length;
      $("measurement-status").textContent = verified
        ? `${verified} local lab lease check${verified === 1 ? "" : "s"} passed. Router service is unverified.`
        : "Measured local test streams; no active premium lease was verified.";
      loadHistory().catch(() => {});
    } catch (error) {
      $("measurement-status").textContent = `Measurement failed: ${error.message}`;
    } finally {
      $("measurement-status").classList.remove("is-loading");
      $("measure-button").classList.remove("is-loading");
      $("measure-button").disabled = false;
    }
  });
  $("wallet-connect-btn").addEventListener("click", async () => {
    const btn = $("wallet-connect-btn");
    btn.disabled = true;
    btn.classList.add("is-loading");
    $("wallet-status").classList.add("is-loading");
    try {
      await refreshBrowserWallet(true);
    } catch (error) {
      $("wallet-status").textContent = `Wallet connection cancelled or failed: ${error.message}`;
    } finally {
      $("wallet-status").classList.remove("is-loading");
      btn.classList.remove("is-loading");
      btn.disabled = false;
    }
  });
  $("wallet-switch-btn").addEventListener("click", async () => {
    const provider = window.ethereum;
    if (!provider || typeof provider.request !== "function") return;
    const btn = $("wallet-switch-btn");
    btn.disabled = true;
    btn.classList.add("is-loading");
    try {
      try {
        await provider.request({
          method: "wallet_switchEthereumChain",
          params: [{ chainId: walletChainConfig.chain_id_hex }]
        });
      } catch (err) {
        if (err && err.code === 4902) {
          await provider.request({
            method: "wallet_addEthereumChain",
            params: [{
              chainId: walletChainConfig.chain_id_hex,
              chainName: walletChainConfig.name,
              nativeCurrency: { name: "HBAR", symbol: "HBAR", decimals: 18 },
              rpcUrls: [walletChainConfig.rpc_url],
              blockExplorerUrls: [walletChainConfig.explorer_url]
            }]
          });
        } else {
          throw err;
        }
      }
      await refreshBrowserWallet(false);
    } catch (error) {
      $("wallet-status").textContent = `Could not switch network: ${error.message}`;
    } finally {
      btn.classList.remove("is-loading");
      btn.disabled = false;
    }
  });
  $("wallet-disconnect-btn").addEventListener("click", () => {
    connectedWalletAddress = "";
    $("wallet-address").textContent = "Disconnected";
    $("wallet-address").removeAttribute("title");
    $("wallet-network").textContent = "—";
    $("wallet-balance").textContent = "—";
    $("wallet-switch-btn").hidden = true;
    $("wallet-disconnect-btn").hidden = true;
    $("wallet-status").textContent = "Disconnected from dashboard view. Reconnect any time with Connect browser wallet.";
  });
  if (window.ethereum && typeof window.ethereum.on === "function") {
    window.ethereum.on("accountsChanged", () => { refreshBrowserWallet(false).catch(() => {}); });
    window.ethereum.on("chainChanged", () => { refreshBrowserWallet(false).catch(() => {}); });
  }
  $("wallet-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const btn = $("wallet-save-btn");
    btn.disabled = true;
    btn.classList.add("is-loading");
    try {
      const saved = await request("/api/wallet", {
        buyer_account: $("wallet-buyer-input").value.trim(),
        seller_account: $("wallet-seller-input").value.trim()
      });
      $("wallet-buyer-input").value = saved.accounts.buyer_account;
      $("wallet-seller-input").value = saved.accounts.seller_account;
      $("wallet-lookup-status").textContent = "Saved public testnet account IDs locally. No private keys stored.";
    } catch (error) {
      $("wallet-lookup-status").textContent = `Invalid public account: ${error.message}`;
    } finally {
      btn.classList.remove("is-loading");
      btn.disabled = false;
    }
  });
  $("wallet-lookup-btn").addEventListener("click", async () => {
    const targets = [
      ["Buyer", $("wallet-buyer-input").value.trim()],
      ["Seller", $("wallet-seller-input").value.trim()]
    ].filter(([, value]) => value.length > 0);
    const out = $("wallet-lookup-status");
    if (!targets.length) {
      out.textContent = "Enter a public Hedera Testnet ID (0.0.x) or EVM address (0x…) first.";
      return;
    }
    const btn = $("wallet-lookup-btn");
    btn.disabled = true;
    btn.classList.add("is-loading");
    out.classList.add("is-loading");
    out.textContent = "Querying Hedera Testnet Mirror Node…";
    try {
      const results = await Promise.all(targets.map(async ([label, account]) => {
        const res = await request(`/api/wallet/lookup?account=${encodeURIComponent(account)}`);
        return [label, res];
      }));
      out.replaceChildren();
      results.forEach(([label, res], idx) => {
        if (idx > 0) out.append(document.createTextNode(" · "));
        if (!res.reachable) {
          out.append(document.createTextNode(`${label}: Mirror Node unreachable (${res.error || "network error"})`));
        } else if (!res.found) {
          out.append(document.createTextNode(`${label} (${res.query}): not found on Hedera Testnet`));
        } else {
          out.append(document.createTextNode(`${label} ${res.account_id}: ${res.hbar_balance} HBAR (`));
          const link = document.createElement("a");
          link.className = "wallet-link";
          link.href = res.hashscan_url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = "HashScan ↗";
          out.append(link, document.createTextNode(")"));
        }
      });
    } catch (error) {
      out.textContent = `Lookup failed: ${error.message}`;
    } finally {
      out.classList.remove("is-loading");
      btn.classList.remove("is-loading");
      btn.disabled = false;
    }
  });
  const routes = {
    "/app": ["Overview", "overview"],
    "/app/": ["Overview", "overview"],
    "/app/network": ["Live network", "network"],
    "/app/devices": ["Devices", "devices"],
    "/app/market": ["Market", "market"],
    "/app/payments": ["Payments", "payments"],
    "/app/wifi": ["Wi-Fi gate", "wifi"],
    "/app/guardrails": ["Guardrails", "policies"]
  };
  const route = routes[location.pathname] || routes["/app"];
  document.body.classList.add(`route-${route[1]}`);
  $("route-name").textContent = route[0];
  document.title = `${route[0]} · BandwidthX`;
  const routeIntro = {
    overview: ["Overview", "Live laptop traffic, the bandwidth market and usage accounting at a glance."],
    network: ["Live network", "What this laptop is receiving and sending, from real adapter counters."],
    devices: ["Devices", "Devices on this Wi-Fi from the laptop's network cache and an optional scan, plus the virtual test agents."],
    market: ["Market", "Set bids, clear rounds and measure how the agents share extra bandwidth above a baseline."],
    payments: ["Payments", "Price per GB, local usage quotes, the Hedera Testnet wallet and confirmed settlement, kept separate."],
    policies: ["Guardrails", "The baseline, caps and budgets every market round must respect."],
    wifi: ["Wi-Fi gate", "Phones on this Wi-Fi pay per megabyte over x402, and the gate shares bandwidth by task priority."]
  }[route[1]];
  if (routeIntro) {
    $("page-title").textContent = routeIntro[0];
    document.querySelector(".intro-copy").textContent = routeIntro[1];
  }
  for (const link of document.querySelectorAll(".nav-link"))
    link.classList.toggle("active", link.getAttribute("href") === location.pathname);
  function syncKpis() {
    for (const el of document.querySelectorAll("[data-mirror]")) {
      const source = $(el.dataset.mirror);
      const text = source ? source.textContent.replace(/ test credits$/, "") : "";
      if (source && el.textContent !== text) el.textContent = text;
    }
    const used = $("used-value");
    if (used) $("kpi-capacity").textContent = used.textContent.replace(/\s*\/.*$/, "") + " Mbps";
  }
  setInterval(syncKpis, 1000);

  // ---- Wi-Fi gate -------------------------------------------------------
  const seenReceipts = new Set();
  let gateState = null;
  const credits = (milli) => (milli / 1000).toFixed(3);
  const mb = (bytes) => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${(bytes / 1e6).toFixed(1)} MB`;
  const ago = (t) => { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 60 ? `${s}s ago` : `${Math.round(s / 60)}m ago`; };

  function renderGate(data) {
    gateState = data;
    renderAgent(data.agent);
    const icons = window.BandwidthIcons;
    $("gate-toggle").textContent = data.running ? "Stop Wi-Fi gate" : "Start Wi-Fi gate";
    $("gate-toggle").classList.toggle("is-running", data.running);
    $("gate-address").textContent = data.running ? `${data.lan_ip || "this laptop"} : ${data.port}` : "Gate is off";
    if (document.activeElement !== $("gate-capacity")) {
      $("gate-capacity").value = data.capacity_mbps;
      $("gate-capacity-value").textContent = `${data.capacity_mbps} Mbps`;
    }
    const active = data.clients.filter((c) => c.connections > 0);
    $("gate-devices").textContent = data.clients.length;
    $("gate-devices-sub").textContent = active.length ? `${active.length} active now` : "none active";
    $("gate-throughput").textContent = data.throughput_mbps.toFixed(2);
    $("gate-payments").textContent = data.payments_count;
    $("gate-payments-sub").textContent = `${credits(data.payments_millicredits)} test credits`;
    $("gate-price").textContent = credits(data.price_per_mb_millicredits);
    $("gate-legend").innerHTML = Object.entries(data.tasks).map(([task, t]) =>
      `<span class="task-${task}">${t.label} <b>×${t.weight}</b></span>`).join("");

    const list = $("gate-clients");
    if (!data.clients.length) {
      list.innerHTML = `<p class="gate-empty">${data.running ? "Waiting for a phone to use the proxy…" : "Start the gate, then set a phone's Wi-Fi proxy to this laptop."}</p>`;
    } else {
      list.innerHTML = data.clients.map((c) => {
        const share = data.capacity_mbps ? Math.min(100, 100 * c.allocated_mbps / data.capacity_mbps) : 0;
        const flows = c.flows.filter((f) => f.connections > 0).map((f) => `
          <div class="gate-flow task-${f.task}">
            <span class="gate-flow-name">${f.label}</span>
            <span class="gate-flow-bar"><i style="width:${Math.min(100, 100 * f.allocated_mbps / data.capacity_mbps)}%"></i></span>
            <span class="gate-flow-rate">${f.throughput_mbps.toFixed(2)} / ${f.allocated_mbps.toFixed(2)} Mbps</span>
            <span class="gate-flow-hosts">${f.hosts.map((h) => h.replace(/[<>&"]/g, "")).join(" · ")}</span>
          </div>`).join("") || `<div class="gate-flow idle">Idle</div>`;
        const choices = [["", "Auto"], ...Object.entries(data.tasks).map(([k, t]) => [k, t.label])].map(([k, label]) =>
          `<button type="button" data-ip="${c.ip}" data-priority="${k}" class="${(c.priority || "") === k ? "active" : ""}">${label}</button>`).join("");
        return `
          <article class="gate-client type-${c.device_type}${c.blocked ? " is-blocked" : ""}">
            <header>
              ${icons.svg(c.device_type)}
              <div><strong>${c.name.replace(/[<>&"]/g, "")} <em class="agent-mult m-${String(c.multiplier).replace(".", "_")}">agent ×${c.multiplier}</em></strong><span>${c.ip} · ${c.connections} connection${c.connections === 1 ? "" : "s"} · ${c.verdict}</span></div>
              <div class="gate-share"><strong>${c.allocated_mbps.toFixed(2)}</strong><span>Mbps · ${share.toFixed(0)}% share</span></div>
            </header>
            ${flows}
            <footer>
              <span>Wallet <b>${credits(c.wallet_millicredits)}</b></span>
              <span>Paid <b>${credits(c.paid_millicredits)}</b> in ${c.payments} x402 payments</span>
              <span>Used <b>${mb(c.bytes_total)}</b></span>
              ${c.blocked ? `<span class="gate-blocked">Out of credit · HTTP 402</span>` : ""}
            </footer>
            <div class="gate-actions"><span>Priority</span>${choices}
              <button type="button" class="gate-topup" data-ip="${c.ip}" data-topup="50">+0.050 credits</button>
              <button type="button" class="gate-empty-wallet" data-ip="${c.ip}">Empty wallet</button></div>
          </article>`;
      }).join("");
    }

    const feed = $("gate-feed");
    if (!data.feed.length) {
      feed.innerHTML = `<li class="gate-empty">Waiting for the first payment…</li>`;
    } else {
      feed.innerHTML = data.feed.map((p) => {
        const fresh = !seenReceipts.has(p.receipt);
        return `<li class="${fresh && seenReceipts.size ? "fresh" : ""}">
          ${icons.svg(p.device_type)}
          <div><strong>${p.name.replace(/[<>&"]/g, "")} paid ${credits(p.amount_millicredits)}</strong>
          <span>1 MB · x402 receipt <code>${p.receipt.slice(0, 10)}…</code> · ${ago(p.time)}</span></div>
          <em>+${credits(p.amount_millicredits)}</em></li>`;
      }).join("");
      for (const p of data.feed) seenReceipts.add(p.receipt);
    }
  }

  function renderAgent(a) {
    if (!a) return;
    $("agent-next").textContent = gateState?.running ? `next review in ${a.next_run_in}s` : "start the gate first";
    $("agent-run").disabled = !gateState?.running;
    $("agent-run").title = gateState?.running ? "Review traffic now" : "Start the Wi-Fi gate to give the agent traffic to review";
    for (const b of document.querySelectorAll(".agent-interval button"))
      b.classList.toggle("active", Number(b.dataset.interval) === a.interval_seconds);
    $("agent-revenue").textContent = credits(a.revenue_millicredits);
    $("agent-fee").textContent = `${Math.round(a.fee_share * 100)}% of x402 payments`;
    $("agent-spent").textContent = credits(a.spent_millicredits);
    $("agent-net").textContent = `${a.net_millicredits >= 0 ? "+" : ""}${credits(a.net_millicredits)}`;
    $("agent-net").parentElement.classList.toggle("is-negative", a.net_millicredits < 0);
    $("agent-runs").textContent = `${a.runs} review${a.runs === 1 ? "" : "s"} · wallet ${credits(a.wallet_millicredits)}`;
    const r = a.relayer, full = Math.max(10000, r.tokens);
    $("relayer-tokens").textContent = `${r.tokens.toLocaleString()} tokens`;
    $("relayer-bar").style.width = `${Math.min(100, 100 * r.tokens / full)}%`;
    $("relayer-bar").classList.toggle("is-low", r.tokens < r.low_water);
    $("relayer-low").style.left = `${100 * r.low_water / full}%`;
    $("relayer-meta").textContent = `${credits(r.price_per_1k)} credits per 1k tokens · funded ${credits(r.funded_millicredits)} · alert below ${r.low_water.toLocaleString()}`;
    $("relayer-alerts").innerHTML = r.alerts.map((x) => `<li class="alert-${x.kind}">${x.text} <span>${ago(x.time)}</span></li>`).join("") || `<li class="gate-empty">No alerts yet.</li>`;
    $("agent-log").innerHTML = a.decisions.map((d) => `<li class="${d.status === "ran" ? "" : d.status.startsWith("idle") ? "is-idle" : "is-skipped"}">
        <strong>${d.status === "ran" ? `Reviewed ${d.reviewed} device${d.reviewed === 1 ? "" : "s"}` : d.status}</strong>
        <span>${d.tokens ? `${d.tokens} tokens` : "no tokens spent"} · fee +${credits(d.fee_millicredits)}${d.funded_tokens ? ` · bought ${d.funded_tokens.toLocaleString()} tokens` : ""} · ${ago(d.time)}</span>
        ${d.changes.length ? `<em>${d.changes.join(" · ")}</em>` : ""}</li>`).join("") || `<li class="gate-empty">No review yet.</li>`;
  }

  async function loadGate() {
    try { renderGate(await request("/api/gate")); } catch { /* gate view stays as is */ }
  }
  async function gateAction(body) {
    try { renderGate(await request("/api/gate", body)); } catch (error) { setError(error.message); }
  }
  $("agent-run").addEventListener("click", () => gateAction({ action: "agent_run" }));
  for (const b of document.querySelectorAll(".agent-interval button"))
    b.addEventListener("click", () => gateAction({ action: "agent_interval", interval_seconds: Number(b.dataset.interval) }));
  $("gate-toggle").addEventListener("click", () => gateAction({ action: gateState?.running ? "stop" : "start" }));
  $("gate-capacity").addEventListener("input", (e) => { $("gate-capacity-value").textContent = `${e.target.value} Mbps`; });
  $("gate-capacity").addEventListener("change", (e) => gateAction({ action: "capacity", capacity_mbps: Number(e.target.value) }));
  $("gate-clients").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    if (button.dataset.priority !== undefined)
      gateAction({ action: "client", ip: button.dataset.ip, priority: button.dataset.priority || null });
    else if (button.dataset.topup)
      gateAction({ action: "client", ip: button.dataset.ip, top_up: Number(button.dataset.topup) });
    else if (button.classList.contains("gate-empty-wallet"))
      gateAction({ action: "client", ip: button.dataset.ip, empty: true });
  });
  if (route[1] === "wifi") { loadGate(); setInterval(loadGate, 1000); }
  request("/api/health").then((health) => {
    if (health.hosted) $("hosted-banner").hidden = false;
  }).catch(() => {});
  setBusy(true);
  loadTelemetry();
  loadPaymentActivity();
  setInterval(loadTelemetry, 4000);
  setInterval(() => {
    loadPaymentActivity();
    if (document.body.classList.contains("route-payments") || document.body.classList.contains("route-overview"))
      loadHistory().catch(() => {});
  }, 10000);
  request("/api/state").then((data) => {
    render(data, true);
    setError("");
    loadHistory().catch(() => {});
    loadDevices().catch(() => {});
    loadPricing().catch(() => {});
    loadWallet().catch(() => {});
    loadIntegrations().catch(() => {
      $("integration-status").textContent = "Could not check Hedera payment status. Payments are not connected.";
      $("settlement-status").textContent = "Settlement eligibility unavailable.";
      $("ledger-status").textContent = "Audit ledger status unavailable.";
    });
  }).catch(() => {
    setBusy(false);
    setError("The local auction API is unavailable. Start it with: python -m bandwidthx.server");
    $("device-list").classList.remove("is-loading");
    $("neighbor-count").classList.remove("is-loading");
    $("history-list").classList.remove("is-loading");
    $("device-list").textContent = "Device view unavailable until the local API starts.";
    $("integration-status").classList.remove("is-loading");
    $("settlement-status").classList.remove("is-loading");
    $("ledger-status").classList.remove("is-loading");
    $("wallet-status").classList.remove("is-loading");
    $("wallet-status").textContent = "Wallet configuration unavailable until the local API starts.";
  });
  setInterval(async () => {
    if (busy || !state) return;
    try {
      render(await request("/api/state"));
      loadDevices().catch(() => {});
      setError("");
    } catch {
      setError("The local auction API is unavailable. Restart it with: python -m bandwidthx.server");
    }
  }, 2000);
})();
