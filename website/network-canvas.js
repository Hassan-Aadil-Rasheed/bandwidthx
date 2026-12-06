(() => {
  "use strict";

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
      this.traffic = {rx: 0, tx: 0, rxPps: 0, txPps: 0};
      this.motion = !matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.lastFrame = 0;
      this.setupEvents();
      this.setDevices([]);
      new ResizeObserver(() => {
        if (matchMedia("(max-width: 620px)").matches !== this.mobile) this.setDevices(this.lastDevices);
        else this.draw(performance.now());
      }).observe(canvas);
      requestAnimationFrame((time) => this.frame(time));
    }

    setDevices(devices) {
      this.lastDevices = devices;
      const mobile = matchMedia("(max-width: 620px)").matches;
      const physical = devices.filter((device) => ["self", "gateway", "neighbor"].includes(device.kind));
      const signature = JSON.stringify([mobile, ...physical.map((device) => [device.kind, device.address, device.status])]);
      if (signature === this.signature) return;
      const previous = mobile === this.mobile ? new Map(this.nodes.map((node) => [node.id, node])) : new Map();
      this.mobile = mobile;
      const base = [
        {id: "internet", kind: "internet", name: "Internet", address: "Upstream · unmeasured", x: mobile ? 170 : 105, y: mobile ? 90 : 135},
        {id: "gateway", kind: "gateway", name: "Gateway", address: physical.find((device) => device.kind === "gateway")?.address || "Default route unknown", x: mobile ? 170 : 350, y: mobile ? 245 : 135},
        {id: "laptop", kind: "self", name: "This laptop", address: physical.find((device) => device.kind === "self")?.address || "Wi-Fi host", x: mobile ? 260 : 650, y: mobile ? 415 : 135},
      ];
      const neighbors = physical.filter((device) => device.kind === "neighbor");
      for (const [index, device] of neighbors.entries()) {
        base.push({id: `peer:${device.address}`, kind: "neighbor", name: "Observed address", address: device.address,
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
      this.draw(performance.now());
    }

    setTelemetry(data) {
      this.traffic = data?.available ? {
        rx: data.rx_mbps, tx: data.tx_mbps,
        rxPps: data.rx_packets_per_second, txPps: data.tx_packets_per_second,
      } : {rx: 0, tx: 0, rxPps: 0, txPps: 0};
      this.updateSelection();
      this.draw(performance.now());
    }

    zoomBy(amount) {
      this.zoom = Math.max(0.7, Math.min(1.8, this.zoom + amount));
      this.draw(performance.now());
    }

    fit() {
      this.zoom = 1;
      this.pan = {x: 0, y: 0};
      this.draw(performance.now());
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
        this.draw(performance.now());
      });
      this.canvas.addEventListener("pointermove", (event) => {
        const point = this.point(event);
        if (this.dragged) {
          this.dragged.x = Math.max(55, Math.min(this.worldWidth - 55, point.x));
          this.dragged.y = Math.max(65, Math.min(this.worldHeight - 55, point.y));
          this.draw(performance.now());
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
        : node.kind === "neighbor" ? "Recently reachable from this laptop · traffic unknown"
        : node.kind === "gateway" ? "Default route · router-wide traffic unavailable"
        : "Upstream path · traffic unavailable";
      this.selection.textContent = `${node.name} (${node.address}) — ${detail}`;
    }

    frame(time) {
      if (!document.hidden && this.canvas.getClientRects().length && time - this.lastFrame > 32) {
        this.lastFrame = time;
        if (this.motion && (this.traffic.rxPps > 0 || this.traffic.txPps > 0)) this.draw(time);
      }
      requestAnimationFrame((next) => this.frame(next));
    }

    draw(time) {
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
      this.drawLink(gateway, laptop, false, "#9386d9");
      for (const peer of this.nodes.filter((node) => node.kind === "neighbor"))
        this.drawLink(gateway, peer, true, "#6b647f");
      if (this.motion) {
        this.drawParticles(gateway, laptop, this.traffic.rxPps, "#b4a9ff", time, false);
        this.drawParticles(gateway, laptop, this.traffic.txPps, "#ff9b78", time, true);
      }
      for (const node of this.nodes) this.drawNode(node);
      ctx.setTransform(view.dpr, 0, 0, view.dpr, 0, 0);
      ctx.fillStyle = "#aaa5c4";
      ctx.font = "11px Segoe UI, Arial, sans-serif";
      if (!this.mobile) {
        ctx.fillText("Moving dots · laptop activity; exact path unverified", 15, view.height - 28);
        ctx.fillText("Dashed links · traffic unknown", 15, view.height - 12);
      }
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

    drawParticles(from, to, pps, color, time, reverse) {
      if (pps <= 0) return;
      const count = Math.min(5, Math.max(1, Math.ceil(Math.log2(pps + 1))));
      const {ctx} = this;
      for (let i = 0; i < count; i++) {
        const phase = ((time / 2200 + i / count) % 1);
        const progress = reverse ? phase : 1 - phase;
        const x = from.x + (to.x - from.x) * progress;
        const y = from.y + (to.y - from.y) * progress + (reverse ? -7 : 7);
        ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fillStyle = color; ctx.shadowColor = color; ctx.shadowBlur = 12; ctx.fill(); ctx.shadowBlur = 0;
      }
    }

    drawNode(node) {
      const {ctx} = this;
      const active = node.id === this.selected;
      ctx.beginPath(); ctx.roundRect(node.x - 37, node.y - 34, 74, 68, 14);
      ctx.fillStyle = node.kind === "self" ? "#514569" : "#353149";
      ctx.fill();
      ctx.strokeStyle = active ? "#ff9b78" : "#706987";
      ctx.lineWidth = active ? 3 : 1.5; ctx.stroke();
      ctx.textAlign = "center";
      ctx.fillStyle = node.kind === "self" ? "#ffae91" : "#c8bfff";
      ctx.font = "29px Segoe UI Symbol, Arial, sans-serif";
      ctx.fillText(node.kind === "internet" ? "◎" : node.kind === "gateway" ? "▣" : node.kind === "self" ? "▤" : "◈", node.x, node.y + 10);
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
