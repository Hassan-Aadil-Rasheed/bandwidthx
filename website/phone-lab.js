(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const path = location.pathname;
  const base = path.slice(0, path.lastIndexOf("/"));
  const client = path.endsWith("/a") ? "a" : path.endsWith("/b") ? "b" : null;
  let joined = false;
  let running = false;
  let finishedRun = 0;
  let seenRun = 0;

  async function request(route, body) {
    const response = await fetch(base + route, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store"
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  async function run(state) {
    try {
      $("status").classList.add("is-loading");
      $("status").textContent = "Downloading the capped local test data…";
      const started = performance.now();
      const response = await fetch(`${base}/api/data?client=${client}&run=${state.run_id}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Transfer failed (HTTP ${response.status})`);
      const bytes = (await response.arrayBuffer()).byteLength;
      const durationMs = Math.max(1, Math.round(performance.now() - started));
      const result = await request("/api/result", { client, run_id: state.run_id,
        bytes, duration_ms: durationMs });
      $("result").textContent = `${result.client_mbps.toFixed(2)} Mbps`;
      $("status").textContent = `Received ${(bytes / 1048576).toFixed(0)} MiB in ${result.client_seconds.toFixed(2)} seconds.`;
      finishedRun = state.run_id;
    } catch (error) {
      $("status").textContent = `Test could not finish: ${error.message}`;
      finishedRun = state.run_id;
    } finally {
      $("status").classList.remove("is-loading");
      running = false;
    }
  }

  async function update() {
    try {
      const state = await request("/api/state");
      if (client) {
        $("instructions").textContent = state.required_clients.length === 1
          ? "Connect this phone to the same Wi-Fi as the laptop. Tap Ready to start the 32 MiB test."
          : "Connect this phone to the same Wi-Fi as the laptop. Tap Ready on both phones to start together.";
        if (seenRun && seenRun !== state.run_id) {
          joined = false;
          running = false;
          finishedRun = 0;
          $("ready").disabled = false;
          $("result").textContent = "";
        }
        seenRun = state.run_id;
        if (joined && !running && finishedRun !== state.run_id && state.start_in_ms !== null) {
          running = true;
          $("status").textContent = state.required_clients.length === 1
            ? "Starting the test…" : "Both phones ready. Starting together…";
          setTimeout(() => run(state), state.start_in_ms);
        } else if (joined && !running && state.start_in_ms === null) {
          $("status").classList.add("is-loading");
          $("status").textContent = "Waiting for the other phone to tap Ready.";
        }
      } else {
        const single = state.required_clients.length === 1;
        $("title").textContent = single ? "One-phone test" : "Two-phone test";
        $("instructions").textContent = single
          ? "Open the Phone A link on one phone connected to the same Wi-Fi as this laptop."
          : "Open the links on two phones connected to the same Wi-Fi as this laptop.";
        $("phone-b-link").hidden = single;
        $("phone-b-row").hidden = single;
        for (const id of state.required_clients) {
          const result = state.results[id];
          const sent = state.sent[id];
          $(id + "-status").textContent = result
            ? `${result.client_mbps.toFixed(2)} Mbps · ${(sent.bytes / 1048576).toFixed(0)} MiB sent`
            : state.ready.includes(id) ? "Ready" : "Waiting";
        }
        const done = Object.keys(state.results).length === state.required_clients.length;
        $("status").classList.toggle("is-loading", !done);
        $("status").textContent = done
          ? "Local traffic test completed."
          : state.start_in_ms !== null ? "Test in progress." :
            single ? "Waiting for Phone A." : "Waiting for both phones.";
      }
    } catch (error) {
      $("status").textContent = `Cannot reach laptop test service: ${error.message}`;
    }
  }

  if (client) {
    $("title").textContent = `Phone ${client.toUpperCase()} test`;
    $("ready").addEventListener("click", async () => {
      $("ready").disabled = true;
      try {
        await request("/api/ready", { client });
        joined = true;
        await update();
      } catch (error) {
        $("ready").disabled = false;
        $("status").textContent = `Could not join: ${error.message}`;
      }
    });
  } else {
    for (const id of ["a", "b"]) {
      const link = $("link-" + id);
      link.href = `${location.origin}${base}/${id}`;
      link.textContent = link.href;
    }
    $("reset").addEventListener("click", async () => {
      try { await request("/api/reset", {}); await update(); }
      catch (error) { $("status").textContent = `Reset failed: ${error.message}`; }
    });
  }
  update();
  setInterval(update, 500);
})();
