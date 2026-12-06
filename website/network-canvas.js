(() => {
  "use strict";

  // 24x24 outline icons shared by the canvas (Path2D) and the device table (SVG).
  const ICONS = {
    phone: "M9.5 2.5h5a2.5 2.5 0 0 1 2.5 2.5v14a2.5 2.5 0 0 1-2.5 2.5h-5A2.5 2.5 0 0 1 7 19V5a2.5 2.5 0 0 1 2.5-2.5zM11 18.5h2",
    computer: "M5.5 5h13A1.5 1.5 0 0 1 20 6.5v8a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 14.5v-8A1.5 1.5 0 0 1 5.5 5zM2 19h20",
    router: "M5 13h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2zM7 16.5h.01M11 16.5h.01M8 9.5a6 6 0 0 1 8 0M5.5 7a9.5 9.5 0 0 1 13 0",
    tv: "M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM8 21h8M12 17v4",
    unknown: "M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.7M12 17h.01",
    internet: "M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18zM3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z",
    virtual: "M8 7h8a3 3 0 0 1 3 3v5a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3v-5a3 3 0 0 1 3-3zM12 3v4M9 12h.01M15 12h.01",
  };
  const TYPE_LABEL = {phone: "Phone", computer: "Laptop / PC", tv: "TV / media", unknown: "Unknown", router: "Router", virtual: "Virtual agent"};
  const TYPE_COLOR = {phone: "#ff9b78", computer: "#a99fff", tv: "#f4c46b", unknown: "#a7a3bb", router: "#5fd3bb", internet: "#c8bfff"};
  const TYPE_ORDER = {phone: 0, computer: 1, tv: 2, unknown: 3};
  // Drives LAN-device marks at a steady, moderate pace. Not a measurement.
  const ILLUSTRATIVE_MBPS = 0.08;
  window.BandwidthIcons = {
    svg(type) {
      return `<svg class="type-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[type] || ICONS.unknown}"/></svg>`;
    },
    label: (type) => TYPE_LABEL[type] || "Unknown",
  };

  class NetworkCanvas {
    constructor(canvas, selection) {
      this.canvas = canvas;
      this.selection = selection;
      this.ctx = canvas.getContext("2d");
      this.nodes = [];
      this.signature = "";
      this.selected = "laptop";
      this.dragged = null;
      this.zoom = 1;
      this.pan = {x: 0, y: 0};
      this.traffic = {rx: 0, tx: 0};
      this.measured = false;
      this.phase = 0;
      this.clock = 0;
      this.lastFrame = 0;
      this.reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.setupEvents();
      this.setDevices([]);
      new ResizeObserver(() => {
        if (matchMedia("(max-width: 620px)").matches !== this.mobile) this.setDevices(this.lastDevices);
        else this.draw();
      }).observe(canvas);
      requestAnimationFrame((time) => this.tick(time));
    }

    // Moving marks follow the adapter's measured rates: faster and denser as
    // Mbps rise, still when the counters read zero. They are not packets.
    // LAN device links carry teal marks at one fixed, illustrative speed: the
    // laptop cannot see other devices' traffic, so their speed never varies.
    tick(time) {
      requestAnimationFrame((next) => this.tick(next));
      const flowing = this.traffic.rx > 0 || this.traffic.tx > 0;
      const peers = this.nodes.some((node) => node.kind === "neighbor");
      if (this.reducedMotion || document.hidden || !(flowing || peers)) { this.lastFrame = time; return; }
      if (time - this.lastFrame < 33) return;
      if (flowing) this.phase += Math.min(0.1, (time - this.lastFrame) / 1000);
      this.clock = time / 1000;
      this.lastFrame = time;
      this.draw();
    }

    setDevices(devices) {
      this.lastDevices = devices;
      const mobile = matchMedia("(max-width: 620px)").matches;
      const physical = devices.filter((device) => ["self", "gateway", "neighbor"].includes(device.kind));
      const signature = JSON.stringify([mobile, ...physical.map((device) => [device.kind, device.address, device.status, device.device_type, device.name])]);
      if (signature === this.signature) return;
      const previous = mobile === this.mobile ? new Map(this.nodes.map((node) => [node.id, node])) : new Map();
      this.mobile = mobile;
      const base = [
        {id: "internet", kind: "internet", name: "Internet", address: "Upstream · unmeasured", x: mobile ? 170 : 105, y: mobile ? 90 : 135},
        {id: "gateway", kind: "gateway", name: "Gateway", address: physical.find((device) => device.kind === "gateway")?.address || "Default route unknown", x: mobile ? 170 : 350, y: mobile ? 245 : 135},
        {id: "laptop", kind: "self", name: "This laptop", address: physical.find((device) => device.kind === "self")?.address || "Wi-Fi host", x: mobile ? 260 : 650, y: mobile ? 415 : 135},
      ];
      const neighbors = physical.filter((device) => device.kind === "neighbor")
        .sort((a, b) => (TYPE_ORDER[a.device_type] ?? 9) - (TYPE_ORDER[b.device_type] ?? 9));
      for (const [index, device] of neighbors.entries()) {
        base.push({id: `peer:${device.address}`, kind: "neighbor", name: device.name || "LAN device", address: device.address,
          type: device.device_type || "unknown", basis: device.type_basis, confident: device.type_confident,
          status: device.status || "seen recently", fresh: /^(reachable|answered)/.test(device.status || ""),
          x: mobile ? (neighbors.length === 1 ? 80 : 80 + (index % 2) * 180) : 105 + (index % 5) * 145,
          y: mobile ? (neighbors.length === 1 ? 415 : 545 + Math.floor(index / 2) * 120) : 325 + Math.floor(index / 5) * 120});
      }
      this.worldWidth = mobile ? 340 : 800;
      this.worldHeight = mobile
        ? (neighbors.length <= 1 ? 520 : 660 + Math.floor((neighbors.length - 1) / 2) * 120)
        : Math.max(440, 430 + Math.floor(Math.max(0, neighbors.length - 1) / 5) * 120);
      this.canvas.style.height = `${Math.min(720, this.worldHeight)}px`;
      this.nodes = base.map((node) => ({...node,
        x: previous.get(node.id)?.x ?? node.x, y: previous.get(node.id)?.y ?? node.y}));
      if (!this.node(this.selected)) this.selected = "laptop";
      this.signature = signature;
      this.updateSelection();
      this.draw();
    }

    setTelemetry(data) {
      this.measured = Boolean(data?.available);
      this.traffic = this.measured ? {rx: data.rx_mbps, tx: data.tx_mbps} : {rx: 0, tx: 0};
      this.updateSelection();
      this.draw();
    }

    zoomBy(amount) {
      this.zoom = Math.max(0.7, Math.min(1.8, this.zoom + amount));
      this.draw();
    }

    fit() {
      this.zoom = 1;
      this.pan = {x: 0, y: 0};
      this.draw();
    }

    node(id) { return this.nodes.find((node) => node.id === id); }

    resize() {
      const box = this.canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(1, Math.round(box.width * dpr));
      const height = Math.max(1, Math.round(box.height * dpr));
      if (this.canvas.width !== width || this.canvas.height !== height) {
        this.canvas.width = width;
        this.canvas.height = height;
      }
      this.view = {width: box.width, height: box.height, dpr,
        scale: Math.min((box.width - 30) / this.worldWidth, (box.height - 30) / this.worldHeight) * this.zoom};
      this.view.offsetX = (box.width - this.worldWidth * this.view.scale) / 2 + this.pan.x;
      this.view.offsetY = (box.height - this.worldHeight * this.view.scale) / 2 + this.pan.y;
    }

    point(event) {
      const box = this.canvas.getBoundingClientRect();
      return {x: (event.clientX - box.left - this.view.offsetX) / this.view.scale,
        y: (event.clientY - box.top - this.view.offsetY) / this.view.scale};
    }

    hit(point) {
      return [...this.nodes].reverse().find((node) => Math.hypot(node.x - point.x, node.y - point.y) < 43);
    }

    setupEvents() {
      this.canvas.addEventListener("pointerdown", (event) => {
        const node = this.hit(this.point(event));
        if (!node) return;
        this.selected = node.id;
        this.dragged = node;
        this.canvas.setPointerCapture(event.pointerId);
        this.updateSelection();
        this.draw();
      });
      this.canvas.addEventListener("pointermove", (event) => {
        const point = this.point(event);
        if (this.dragged) {
          this.dragged.x = Math.max(55, Math.min(this.worldWidth - 55, point.x));
          this.dragged.y = Math.max(65, Math.min(this.worldHeight - 55, point.y));
          this.draw();
        } else {
          this.canvas.style.cursor = this.hit(point) ? "grab" : "default";
        }
      });
      for (const type of ["pointerup", "pointercancel"])
        this.canvas.addEventListener(type, () => { this.dragged = null; this.canvas.style.cursor = "default"; });
    }

    updateSelection() {
      const node = this.node(this.selected);
      if (!node) return;
      const detail = node.kind === "self"
        ? `Measured Wi-Fi traffic · ${this.traffic.rx.toFixed(3)} Mbps receive, ${this.traffic.tx.toFixed(3)} Mbps send`
        : node.kind === "neighbor" ? `${TYPE_LABEL[node.type] || "Unknown"}${node.confident ? "" : " (likely)"} · ${node.basis || "no identifying signal"} · ${node.status} · traffic not measured (teal marks are illustrative)`
        : node.kind === "gateway" ? "Default route · router-wide traffic unavailable"
        : "Upstream path · traffic unavailable";
      this.selection.textContent = `${node.name} (${node.address}) — ${detail}`;
    }

    draw() {
      if (!this.ctx) return;
      this.resize();
      const {ctx, view} = this;
      ctx.setTransform(view.dpr, 0, 0, view.dpr, 0, 0);
      ctx.clearRect(0, 0, view.width, view.height);
      ctx.fillStyle = "#242139";
      ctx.fillRect(0, 0, view.width, view.height);
      ctx.strokeStyle = "rgba(190,180,224,.14)";
      ctx.lineWidth = 1;
      for (let x = 15; x < view.width; x += 24) for (let y = 15; y < view.height; y += 24) {
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 1, y); ctx.stroke();
      }
      ctx.translate(view.offsetX, view.offsetY);
      ctx.scale(view.scale, view.scale);
      const internet = this.node("internet"), gateway = this.node("gateway"), laptop = this.node("laptop");
      this.drawLink(internet, gateway, true, "#6b647f");
      this.drawLink(gateway, laptop, !this.measured, "#9386d9");
      // Receive flows toward the laptop, send flows away from it.
      this.drawFlow(gateway, laptop, -7, this.traffic.rx, "#ff9b78", 1);
      this.drawFlow(laptop, gateway, -7, this.traffic.tx, "#a99fff", 1);
      this.drawFlow(internet, gateway, -7, this.traffic.rx, "#ff9b78", 0.45);
      this.drawFlow(gateway, internet, -7, this.traffic.tx, "#a99fff", 0.45);
      for (const [index, peer] of this.nodes.filter((node) => node.kind === "neighbor").entries()) {
        this.drawLink(gateway, peer, true, "#6b647f");
        // Fixed illustrative rate, both directions; staggered per device.
        const alpha = peer.fresh ? 0.95 : 0.6, clock = this.clock + index * 0.37;
        this.drawFlow(gateway, peer, -4, ILLUSTRATIVE_MBPS, "#5fd3bb", alpha, clock, 2);
        this.drawFlow(peer, gateway, -4, ILLUSTRATIVE_MBPS, "#b4f0e2", alpha * 0.8, clock, 2);
      }
      for (const node of this.nodes) this.drawNode(node);
      ctx.setTransform(view.dpr, 0, 0, view.dpr, 0, 0);
      ctx.fillStyle = "#aaa5c4";
      ctx.font = "11px Segoe UI, Arial, sans-serif";
      const wide = view.width >= 620;
      ctx.fillText(wide ? "Moving marks · measured laptop Wi-Fi rate (coral in, violet out), not captured packets"
        : "Moving marks · measured rate, not packets", 15, view.height - 28);
      ctx.fillText(wide ? "Teal marks · illustrative only, fixed speed · per-device traffic is not measured"
        : "Teal marks · illustrative, not measured", 15, view.height - 12);
    }

    drawLink(from, to, dashed, color) {
      const {ctx} = this;
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(to.x, to.y);
      ctx.strokeStyle = color;
      ctx.lineWidth = dashed ? 2 : 3;
      ctx.setLineDash(dashed ? [7, 8] : []);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    drawFlow(from, to, offset, mbps, color, alpha, clock = this.phase, width = 3) {
      if (!(mbps > 0)) return;
      const {ctx} = this;
      const dx = to.x - from.x, dy = to.y - from.y, length = Math.hypot(dx, dy);
      const start = 44, end = length - 44;
      if (end <= start) return;
      const ux = dx / length, uy = dy / length;
      const nx = -uy * offset, ny = ux * offset;
      const level = Math.log10(1 + mbps * 10);          // 0.01 Mbps ≈ 0.04, 10 Mbps ≈ 2
      const speed = 45 + 55 * level;                     // world units per second
      const spacing = Math.max(18, 58 - 18 * level);
      const shift = (clock * speed) % spacing;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = color;
      ctx.lineCap = "round";
      ctx.lineWidth = width;
      ctx.shadowColor = color;
      ctx.shadowBlur = 2 * width;
      ctx.beginPath();
      for (let d = start + shift; d < end - 8; d += spacing) {
        ctx.moveTo(from.x + ux * d + nx, from.y + uy * d + ny);
        ctx.lineTo(from.x + ux * (d + 8) + nx, from.y + uy * (d + 8) + ny);
      }
      ctx.stroke();
      ctx.restore();
    }

    drawNode(node) {
      const {ctx} = this;
      const active = node.id === this.selected;
      ctx.beginPath(); ctx.roundRect(node.x - 37, node.y - 34, 74, 68, 14);
      ctx.fillStyle = node.kind === "self" ? "#514569" : "#353149";
      ctx.fill();
      ctx.strokeStyle = active ? "#ff9b78" : "#706987";
      ctx.lineWidth = active ? 3 : 1.5; ctx.stroke();
      const type = node.kind === "internet" ? "internet" : node.kind === "gateway" ? "router"
        : node.kind === "self" ? "computer" : node.type || "unknown";
      ctx.save();
      ctx.translate(node.x - 16, node.y - 16);
      ctx.scale(32 / 24, 32 / 24);
      ctx.strokeStyle = node.kind === "self" ? "#ffae91" : TYPE_COLOR[type] || "#c8bfff";
      ctx.lineWidth = 1.7;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.stroke(new Path2D(ICONS[type] || ICONS.unknown));
      ctx.restore();
      ctx.textAlign = "center";
      ctx.fillStyle = "#f7f4ff";
      ctx.font = "700 14px Segoe UI, Arial, sans-serif";
      ctx.fillText(node.name, node.x, node.y + 56);
      ctx.fillStyle = "#b7b1cc";
      ctx.font = "12px Segoe UI, Arial, sans-serif";
      ctx.fillText(node.address, node.x, node.y + 74);
      ctx.textAlign = "start";
    }
  }

  window.BandwidthCanvas = NetworkCanvas;
})();
