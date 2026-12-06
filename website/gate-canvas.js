(() => {
  "use strict";

  // Live picture of the Wi-Fi gate: who is online, what they are doing, how
  // much speed the rules give them, and every x402 payment as a moving coin.
  const TASK_COLOR = {submission: "#2fd3b0", call: "#8f7dff", browsing: "#b9b0ff", gaming: "#f4c046", streaming: "#ff8466"};
  const COIN = "#ffb547";
  const FONT = "Outfit, 'Segoe UI', sans-serif";
  const ICON = (type) => new Path2D({
    phone: "M9.5 2.5h5a2.5 2.5 0 0 1 2.5 2.5v14a2.5 2.5 0 0 1-2.5 2.5h-5A2.5 2.5 0 0 1 7 19V5a2.5 2.5 0 0 1 2.5-2.5zM11 18.5h2",
    computer: "M5.5 5h13A1.5 1.5 0 0 1 20 6.5v8a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 14.5v-8A1.5 1.5 0 0 1 5.5 5zM2 19h20",
    tv: "M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM8 21h8M12 17v4",
    internet: "M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18zM3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z",
    wifi: "M2 9a15 15 0 0 1 20 0M5.5 12.5a10 10 0 0 1 13 0M9 16a5 5 0 0 1 6 0M12 19.5h.01",
    agent: "M8 7h8a3 3 0 0 1 3 3v5a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3v-5a3 3 0 0 1 3-3zM12 3v4M9 12h.01M15 12h.01",
    wallet: "M4 7h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1zM4 7l11-3v3M16 13h.01",
    key: "M14.5 3a5.5 5.5 0 1 1-4.9 8L3 17.6V21h3.4l.6-.6V19h1.5l.5-.5V17h1.6l1.3-1.3A5.5 5.5 0 0 1 14.5 3zM16 8h.01",
  }[type] || "M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z");
  const cubic = (a, b) => {
    const dx = (b.x - a.x) * 0.5;
    const p1 = {x: a.x + dx, y: a.y}, p2 = {x: b.x - dx, y: b.y};
    return (t) => {
      const u = 1 - t;
      return {x: u * u * u * a.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * b.x,
              y: u * u * u * a.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * b.y};
    };
  };
  const line = (a, b) => (t) => ({x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t});
  const credits = (m) => (m / 1000).toFixed(3);

  class GateCanvas {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.data = null;
      this.seen = new Set();
      this.primed = false;
      this.dots = [];
      this.coins = [];
      this.floats = [];
      this.glow = {};
      this.shown = {};
      this.spawn = {};
      this.lastRuns = null;
      this.lastMult = {};
      this.last = 0;
      this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      new ResizeObserver(() => this.resize()).observe(canvas);
      this.resize();
      requestAnimationFrame((t) => this.frame(t));
    }

    resize() {
      const r = this.canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      this.w = Math.max(320, r.width);
      this.h = Math.max(300, r.height);
      this.canvas.width = Math.round(this.w * dpr);
      this.canvas.height = Math.round(this.h * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    // Layout: devices on the left, the gate in the middle, the internet on the
    // right; the money side (gate wallet, priority agent, relayer) underneath.
    layout() {
      const {w, h} = this;
      const clients = (this.data?.clients || []).slice(0, 7);
      const cardW = Math.min(250, w * 0.27), gap = 10;
      const cardH = clients.length > 4 ? Math.max(52, (h - 40 - gap * (clients.length - 1)) / clients.length) : 74;
      const total = clients.length * cardH + Math.max(0, clients.length - 1) * gap;
      let y = Math.max(16, (h - total) / 2);
      const devices = clients.map((c) => {
        const box = {c, x: 18, y, w: cardW, h: cardH};
        box.port = {x: box.x + cardW, y: y + cardH / 2};
        y += cardH + gap;
        return box;
      });
      const hub = {x: w * 0.56, y: h * 0.36, r: Math.min(58, h * 0.15)};
      const internet = {x: w - 70, y: hub.y, r: 30};
      const by = h - 52, nodeW = Math.min(168, w * 0.17);
      const wallet = {x: w - nodeW / 2 - 18, y: by, w: nodeW, h: 64};
      const agent = {x: hub.x, y: by, w: nodeW, h: 64};
      const relayer = {x: agent.x - nodeW / 2 - 44 - nodeW * 0.45, y: by, w: nodeW * 0.9, h: 64};
      return {devices, hub, internet, wallet, agent, relayer};
    }

    update(data) {
      const first = !this.primed;
      this.data = data;
      const L = this.layout();
      const byIp = Object.fromEntries(L.devices.map((d) => [d.c.ip, d]));
      for (const p of [...data.feed].reverse()) {
        if (this.seen.has(p.receipt)) continue;
        this.seen.add(p.receipt);
        if (first || !byIp[p.device]) continue;
        this.coins.push({kind: "pay", ip: p.device, t: -Math.random() * 0.25, amount: p.amount_millicredits});
      }
      const a = data.agent;
      if (a && this.lastRuns !== null && a.runs > this.lastRuns) {
        const d = a.decisions[0];
        if (d?.status === "ran") {
          this.coins.push({kind: "rule", t: 0});
          if (d.fee_millicredits) this.coins.push({kind: "fee", t: 0, amount: d.fee_millicredits});
          if (d.funded_tokens) this.coins.push({kind: "fund", t: -0.4, tokens: d.funded_tokens});
        }
        for (const c of data.clients)
          if (this.lastMult[c.ip] !== undefined && this.lastMult[c.ip] !== c.multiplier) this.glow[c.ip] = 1.6;
      }
      if (a) this.lastRuns = a.runs;
      for (const c of data.clients) this.lastMult[c.ip] = c.multiplier;
      this.primed = true;
    }

    frame(time) {
      requestAnimationFrame((t) => this.frame(t));
      const dt = Math.min(0.05, (time - this.last) / 1000 || 0);
      this.last = time;
      if (document.hidden || !this.canvas.offsetParent) return;
      this.step(dt);
      this.draw();
    }

    step(dt) {
      if (!this.data) return;
      const L = this.layout();
      for (const d of L.devices) {
        const c = d.c, s = this.shown[c.ip] || (this.shown[c.ip] = {alloc: 0, rate: 0});
        s.alloc += (c.allocated_mbps - s.alloc) * Math.min(1, dt * 3);
        s.rate += (c.throughput_mbps - s.rate) * Math.min(1, dt * 3);
        if (this.reduced || c.blocked) continue;
        this.spawn[c.ip] = (this.spawn[c.ip] || 0) + Math.min(14, c.throughput_mbps * 2.4) * dt;
        while (this.spawn[c.ip] >= 1 && this.dots.length < 260) {
          this.spawn[c.ip] -= 1;
          this.dots.push({ip: c.ip, t: 0, speed: 0.45 + Math.min(0.5, c.throughput_mbps * 0.06), color: TASK_COLOR[this.task(c)] || "#b9b0ff"});
        }
      }
      for (const dot of this.dots) dot.t += dot.speed * dt;
      this.dots = this.dots.filter((d) => d.t < 2);
      for (const coin of this.coins) {
        coin.t += dt * (coin.kind === "pay" ? 0.75 : 0.6);
        if (coin.t >= 1 && !coin.done) {
          coin.done = true;
          if (coin.kind === "pay") this.float(L.wallet.x, L.wallet.y - 40, `+${credits(coin.amount)}`, COIN);
          if (coin.kind === "fee") this.float(L.agent.x, L.agent.y - 40, `+${credits(coin.amount)} cut`, "#2fd3b0");
          if (coin.kind === "fund") this.float(L.relayer.x, L.relayer.y - 40, `+${coin.tokens.toLocaleString()} tokens`, "#b9b0ff");
        }
      }
      this.coins = this.coins.filter((c) => !c.done);
      for (const f of this.floats) { f.life -= dt; f.y -= dt * 18; }
      this.floats = this.floats.filter((f) => f.life > 0);
      for (const ip in this.glow) { this.glow[ip] -= dt; if (this.glow[ip] <= 0) delete this.glow[ip]; }
    }

    float(x, y, text, color) { this.floats.push({x, y, text, color, life: 1.4}); }

    task(c) {
      if (c.priority) return c.priority;
      const live = c.flows.filter((f) => f.connections > 0);
      if (!live.length) return null;
      return live.reduce((a, b) => (b.throughput_mbps > a.throughput_mbps ? b : a)).task;
    }

    rank(c) {
      const t = this.task(c);
      return t ? this.data.tasks[t].weight * c.multiplier : 0;
    }

    draw() {
      const ctx = this.ctx, {w, h} = this;
      ctx.clearRect(0, 0, w, h);
      const bg = ctx.createLinearGradient(0, 0, w, h);
      bg.addColorStop(0, "#1c1932"); bg.addColorStop(1, "#141226");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);
      if (!this.data) return;
      const L = this.layout(), d = this.data;

      // Links: device <-> gate, gate <-> internet, gate -> wallet, wallet -> agent -> relayer.
      for (const box of L.devices) {
        const c = box.c, s = this.shown[c.ip] || {alloc: 0};
        const share = d.capacity_mbps ? Math.min(1, s.alloc / d.capacity_mbps) : 0;
        const path = cubic(box.port, {x: L.hub.x - L.hub.r, y: L.hub.y});
        ctx.save();
        ctx.strokeStyle = c.blocked ? "#ff5d6c" : (TASK_COLOR[this.task(c)] || "#4a4570");
        ctx.globalAlpha = c.blocked ? 0.8 : 0.28 + share * 0.5;
        ctx.lineWidth = c.blocked ? 2 : 2 + share * 14;
        ctx.lineCap = "round";
        if (c.blocked) ctx.setLineDash([6, 6]);
        this.stroke(path);
        ctx.restore();
        box.path = path;
      }
      ctx.save();
      ctx.strokeStyle = "#5c5690"; ctx.lineWidth = 2 + Math.min(1, d.throughput_mbps / (d.capacity_mbps || 1)) * 10; ctx.globalAlpha = 0.45; ctx.lineCap = "round";
      this.stroke(line({x: L.hub.x + L.hub.r, y: L.hub.y}, {x: L.internet.x - L.internet.r, y: L.internet.y}));
      ctx.setLineDash([5, 7]); ctx.lineWidth = 2; ctx.strokeStyle = COIN; ctx.globalAlpha = 0.5;
      this.stroke(this.payPathTail(L));
      ctx.strokeStyle = "#2fd3b0";
      this.stroke(line({x: L.wallet.x - L.wallet.w / 2, y: L.wallet.y}, {x: L.agent.x + L.agent.w / 2, y: L.agent.y}));
      ctx.strokeStyle = "#b9b0ff";
      this.stroke(line({x: L.agent.x - L.agent.w / 2, y: L.agent.y}, {x: L.relayer.x + L.relayer.w / 2, y: L.relayer.y}));
      ctx.strokeStyle = "#2fd3b0"; ctx.globalAlpha = 0.35;
      this.stroke(line({x: L.agent.x, y: L.agent.y - L.agent.h / 2}, {x: L.hub.x, y: L.hub.y + L.hub.r}));
      ctx.restore();

      // Data dots: internet -> gate -> device, coloured by what the device is doing.
      const byIp = Object.fromEntries(L.devices.map((b) => [b.c.ip, b]));
      const inLink = line({x: L.internet.x - L.internet.r, y: L.internet.y}, {x: L.hub.x + L.hub.r, y: L.hub.y});
      for (const dot of this.dots) {
        const box = byIp[dot.ip];
        if (!box) continue;
        const p = dot.t < 1 ? inLink(dot.t) : box.path(1 - (dot.t - 1));
        ctx.fillStyle = dot.color;
        ctx.globalAlpha = 0.9;
        ctx.beginPath(); ctx.arc(p.x, p.y, 2.6, 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalAlpha = 1;

      this.drawHub(L.hub, d, L.devices);
      this.drawRound(L.internet, "internet", "Internet", `${d.throughput_mbps.toFixed(1)} Mbps`);
      for (const box of L.devices) this.drawDevice(box, d, L.devices);
      const a = d.agent || {relayer: {}};
      this.drawNode(L.wallet, "wallet", "GATE OWNER", `${credits(d.payments_millicredits)} earned`, `${d.payments_count} payments`, COIN);
      this.drawNode(L.agent, "agent", "PRIORITY AGENT", `net ${a.net_millicredits >= 0 ? "+" : ""}${credits(a.net_millicredits || 0)}`,
        d.running ? `next check ${a.next_run_in}s` : "gate is off", "#2fd3b0");
      this.drawNode(L.relayer, "key", "AI TOKENS", `${(a.relayer.tokens || 0).toLocaleString()} left`,
        (a.relayer.tokens || 0) < (a.relayer.low_water || 0) ? "running low" : "topped up by agent", "#b9b0ff");

      // Coins.
      for (const coin of this.coins) {
        if (coin.t < 0) continue;
        let p;
        if (coin.kind === "pay") {
          const box = byIp[coin.ip];
          if (!box) continue;
          p = coin.t < 0.55 ? box.path(coin.t / 0.55) : this.payPathTail(L)((coin.t - 0.55) / 0.45);
        } else if (coin.kind === "fee") p = line({x: L.wallet.x - L.wallet.w / 2, y: L.wallet.y}, {x: L.agent.x + L.agent.w / 2, y: L.agent.y})(coin.t);
        else if (coin.kind === "fund") p = line({x: L.agent.x - L.agent.w / 2, y: L.agent.y}, {x: L.relayer.x + L.relayer.w / 2, y: L.relayer.y})(coin.t);
        else p = line({x: L.agent.x, y: L.agent.y - L.agent.h / 2}, {x: L.hub.x, y: L.hub.y + L.hub.r})(coin.t);
        this.coin(p, coin.kind);
      }
      ctx.font = `700 13px ${FONT}`; ctx.textAlign = "center";
      for (const f of this.floats) { ctx.globalAlpha = Math.min(1, f.life); ctx.fillStyle = f.color; ctx.fillText(f.text, f.x, f.y); }
      ctx.globalAlpha = 1; ctx.textAlign = "left";

      if (!d.clients.length) {
        ctx.fillStyle = "#a9a4cc"; ctx.font = `600 15px ${FONT}`;
        ctx.fillText(d.running ? "Waiting for a phone to join…" : "Start the gate to bring phones online", 24, h / 2 - 40);
      }
    }

    payPathTail(L) {
      return cubic({x: L.hub.x + L.hub.r * 0.7, y: L.hub.y + L.hub.r * 0.7}, {x: L.wallet.x, y: L.wallet.y - L.wallet.h / 2});
    }

    stroke(path) {
      const ctx = this.ctx;
      ctx.beginPath();
      for (let i = 0; i <= 40; i++) { const p = path(i / 40); i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y); }
      ctx.stroke();
    }

    coin(p, kind) {
      const ctx = this.ctx;
      const color = kind === "pay" ? COIN : kind === "fee" ? "#2fd3b0" : "#b9b0ff";
      ctx.save();
      ctx.shadowColor = color; ctx.shadowBlur = 12;
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(p.x, p.y, kind === "rule" ? 5 : 7.5, 0, Math.PI * 2); ctx.fill();
      ctx.shadowBlur = 0;
      if (kind !== "rule") {
        ctx.fillStyle = "#1c1932"; ctx.font = `800 7px ${FONT}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(kind === "pay" ? "402" : kind === "fee" ? "25%" : "AI", p.x, p.y + 0.5);
      }
      ctx.restore();
    }

    icon(type, x, y, size, color) {
      const ctx = this.ctx;
      ctx.save();
      ctx.translate(x - size / 2, y - size / 2);
      ctx.scale(size / 24, size / 24);
      ctx.strokeStyle = color; ctx.lineWidth = 1.8; ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.stroke(ICON(type));
      ctx.restore();
    }

    drawHub(hub, d, devices) {
      const ctx = this.ctx;
      ctx.save();
      ctx.fillStyle = "#2a2548";
      ctx.beginPath(); ctx.arc(hub.x, hub.y, hub.r, 0, Math.PI * 2); ctx.fill();
      // Ring: each device's slice of the shared speed, in its task colour.
      ctx.lineWidth = 9; ctx.lineCap = "butt";
      ctx.strokeStyle = "#3a345f";
      ctx.beginPath(); ctx.arc(hub.x, hub.y, hub.r + 8, 0, Math.PI * 2); ctx.stroke();
      let start = -Math.PI / 2;
      for (const box of devices) {
        const s = this.shown[box.c.ip];
        if (!s || !d.capacity_mbps) continue;
        const sweep = Math.min(1, s.alloc / d.capacity_mbps) * Math.PI * 2;
        ctx.strokeStyle = box.c.blocked ? "#ff5d6c" : (TASK_COLOR[this.task(box.c)] || "#6c6694");
        ctx.beginPath(); ctx.arc(hub.x, hub.y, hub.r + 8, start, start + sweep - 0.03); ctx.stroke();
        start += sweep;
      }
      this.icon("wifi", hub.x, hub.y - hub.r * 0.42, 22, "#c9c2ff");
      ctx.fillStyle = "#fff"; ctx.textAlign = "center";
      ctx.font = `700 22px ${FONT}`; ctx.fillText(`${d.throughput_mbps.toFixed(1)}`, hub.x, hub.y + 8);
      ctx.fillStyle = "#a9a4cc"; ctx.font = `500 11px ${FONT}`; ctx.fillText(`of ${d.capacity_mbps} Mbps`, hub.x, hub.y + 24);
      ctx.fillStyle = "#fff"; ctx.font = `700 13px ${FONT}`; ctx.fillText("Wi-Fi gate", hub.x, hub.y - hub.r - 22);
      ctx.restore();
    }

    drawRound(n, type, title, sub) {
      const ctx = this.ctx;
      ctx.save();
      ctx.fillStyle = "#2a2548"; ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2); ctx.fill();
      this.icon(type, n.x, n.y, 26, "#c9c2ff");
      ctx.textAlign = "center"; ctx.fillStyle = "#fff"; ctx.font = `700 13px ${FONT}`; ctx.fillText(title, n.x, n.y + n.r + 18);
      ctx.fillStyle = "#a9a4cc"; ctx.font = `500 11px ${FONT}`; ctx.fillText(sub, n.x, n.y + n.r + 33);
      ctx.restore();
    }

    drawNode(n, type, kicker, main, sub, color) {
      const ctx = this.ctx, x = n.x - n.w / 2, y = n.y - n.h / 2;
      ctx.save();
      ctx.fillStyle = "#252142"; ctx.strokeStyle = color; ctx.globalAlpha = 1; ctx.lineWidth = 1.2;
      this.round(x, y, n.w, n.h, 12); ctx.fill(); ctx.globalAlpha = 0.6; ctx.stroke(); ctx.globalAlpha = 1;
      this.icon(type, x + 20, n.y, 20, color);
      ctx.fillStyle = color; ctx.font = `700 9.5px ${FONT}`; ctx.fillText(kicker, x + 38, y + 18);
      ctx.fillStyle = "#fff"; ctx.font = `700 14px ${FONT}`; ctx.fillText(main, x + 38, y + 36);
      ctx.fillStyle = "#a9a4cc"; ctx.font = `500 11px ${FONT}`; ctx.fillText(sub, x + 38, y + 52);
      ctx.restore();
    }

    drawDevice(box, d, devices) {
      const ctx = this.ctx, c = box.c, s = this.shown[c.ip] || {rate: 0};
      const task = this.task(c);
      const color = c.blocked ? "#ff5d6c" : (TASK_COLOR[task] || "#6c6694");
      const order = [...devices].sort((a, b) => this.rank(b.c) - this.rank(a.c));
      const place = order.indexOf(box) + 1;
      ctx.save();
      if (this.glow[c.ip]) { ctx.shadowColor = "#2fd3b0"; ctx.shadowBlur = 22 * Math.min(1, this.glow[c.ip]); }
      ctx.fillStyle = "#252142"; this.round(box.x, box.y, box.w, box.h, 12); ctx.fill();
      ctx.shadowBlur = 0;
      ctx.fillStyle = color; this.round(box.x, box.y, 4, box.h, 2); ctx.fill();
      const compact = box.h < 66;
      this.icon(c.device_type === "computer" ? "computer" : c.device_type === "tv" ? "tv" : "phone", box.x + 24, box.y + box.h / 2, 22, "#e9e6ff");
      ctx.fillStyle = "#fff"; ctx.font = `700 13.5px ${FONT}`;
      const name = `${c.name === c.ip ? "Device" : c.name} · .${c.ip.split(".").pop()}`;
      ctx.fillText(name.length > 22 ? name.slice(0, 21) + "…" : name, box.x + 44, box.y + (compact ? 20 : 22));
      ctx.fillStyle = color; ctx.font = `600 11.5px ${FONT}`;
      const doing = c.blocked ? "Out of credit · paused" : task ? d.tasks[task].label : "Idle";
      ctx.fillText(doing, box.x + 44, box.y + (compact ? 35 : 40));
      if (!compact) {
        ctx.fillStyle = "#a9a4cc"; ctx.font = `500 11px ${FONT}`;
        ctx.fillText(`paid ${credits(c.paid_millicredits)} · ${c.payments} payments`, box.x + 44, box.y + 57);
      }
      ctx.textAlign = "right";
      ctx.fillStyle = "#fff"; ctx.font = `700 16px ${FONT}`;
      ctx.fillText(s.rate.toFixed(1), box.x + box.w - 12, box.y + (compact ? 22 : 26));
      ctx.fillStyle = "#a9a4cc"; ctx.font = `500 10px ${FONT}`;
      ctx.fillText("Mbps", box.x + box.w - 12, box.y + (compact ? 34 : 39));
      if (task && !c.blocked) {
        const up = c.multiplier > 1, down = c.multiplier < 1;
        const tag = `#${place}${up ? " ▲" : down ? " ▼" : ""}`;
        ctx.font = `700 10.5px ${FONT}`;
        const tw = ctx.measureText(tag).width + 12;
        ctx.fillStyle = up ? "#1f5c50" : down ? "#5c2a33" : "#3a345f";
        this.round(box.x + box.w - 12 - tw, box.y + box.h - (compact ? 18 : 22), tw, 15, 7); ctx.fill();
        ctx.fillStyle = up ? "#7ff0d6" : down ? "#ffb0b8" : "#d6d1ff";
        ctx.fillText(tag, box.x + box.w - 18, box.y + box.h - (compact ? 7 : 11));
      }
      ctx.restore();
    }

    round(x, y, w, h, r) {
      const ctx = this.ctx;
      ctx.beginPath();
      ctx.roundRect ? ctx.roundRect(x, y, w, h, r) : ctx.rect(x, y, w, h);
    }
  }

  const el = document.getElementById("gate-canvas");
  if (el) window.gateCanvas = new GateCanvas(el);
})();
