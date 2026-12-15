/* ============================================================
   esp32Client.js — Hardware Link tab: live status, KPI cards,
   push auto-detection, poll connect/disconnect, packet preview.
   ============================================================ */
"use strict";

const Esp32Client = {
  statusTimer: null,
  tabActive: false,
  lastAlertAt: 0,

  init() {
    const btnConnect = document.getElementById("btn-hw-connect");
    const btnDisconnect = document.getElementById("btn-hw-disconnect");
    const btnClear = document.getElementById("btn-hw-clear");
    if (btnConnect) btnConnect.addEventListener("click", () => this.connect());
    if (btnDisconnect)
      btnDisconnect.addEventListener("click", () => this.disconnect());
    if (btnClear) btnClear.addEventListener("click", () => this.clearBuffer());

    const ipInput = document.getElementById("hw-ip-input");
    if (ipInput)
      ipInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") this.connect();
      });

    this.refreshStatus();
  },

  setTabActive(active) {
    this.tabActive = active;
    if (active) {
      this.refreshStatus();
      this.startStatusLoop();
    } else {
      this.stopStatusLoop();
    }
  },

  async connect() {
    const ip = (document.getElementById("hw-ip-input").value || "").trim();
    if (!ip) {
      alert("Enter a local or LAN IP address first.");
      return;
    }
    try {
      const res = await ApiClient.hwPoll(ip);
      this.renderStatus(res.status);
      this.startStatusLoop();
    } catch (err) {
      alert("Connection request failed: " + err.message);
    }
  },

  async disconnect() {
    try {
      const res = await ApiClient.hwStopPoll();
      this.renderStatus(res.status);
    } catch (err) {
      alert("Disconnect failed: " + err.message);
    }
  },

  async clearBuffer() {
    try {
      const res = await ApiClient.hwClear();
      this.lastAlertAt = 0;
      this.renderStatus(res.status);
      this.renderReading(null);
    } catch (err) {
      alert("Clear failed: " + err.message);
    }
  },

  startStatusLoop() {
    if (this.statusTimer) return;
    this.statusTimer = setInterval(() => this.refreshStatus(), 1500);
  },

  stopStatusLoop() {
    if (this.statusTimer) {
      clearInterval(this.statusTimer);
      this.statusTimer = null;
    }
  },

  async refreshStatus() {
    try {
      const res = await ApiClient.hwStatus();
      this.renderStatus(res.status);
      this.renderReading(res.latest);
    } catch (err) {
      console.warn("Hardware status poll failed:", err.message);
    }
  },

  renderStatus(status) {
    if (!status) return;
    const mode = status.mode || "disconnected";
    document.getElementById("hw-mode").textContent = mode;
    document.getElementById("hw-ip").textContent = status.esp32_ip || "—";
    document.getElementById("hw-last").textContent =
      status.last_packet_at || "—";
    document.getElementById("hw-attempts").textContent =
      status.reconnect_attempts ?? 0;
    document.getElementById("hw-push-count").textContent =
      status.push_packets_received ?? 0;
    document.getElementById("hw-error").textContent = status.last_error || "—";

    const pill = document.getElementById("hw-status-pill");
    if (mode === "polling" || mode === "push") {
      pill.textContent = mode === "push" ? "Receiving (push)" : "Polling";
      pill.className = "status-pill status-live";
    } else if (mode === "error") {
      pill.textContent = "Connection error";
      pill.className = "status-pill status-offline";
    } else {
      pill.textContent = "Disconnected";
      pill.className = "status-pill status-offline";
    }
  },

  renderReading(r) {
    const riskEl = document.getElementById("hw-risk");
    const noteEl = document.getElementById("hw-risk-note");
    const alertBox = document.getElementById("hw-alert");

    if (!r) {
      riskEl.textContent = "—";
      riskEl.className = "kpi-value";
      noteEl.textContent = "waiting for packets";
      document.getElementById("hw-hr").textContent = "—";
      document.getElementById("hw-delta").textContent = "—";
      document.getElementById("hw-motion").textContent = "—";
      document.getElementById("hw-activity").textContent = "activity state";
      document.getElementById("hw-packet").textContent = "—";
      alertBox.classList.add("hidden");
      return;
    }

    const label = r.predicted_risk || "Insufficient Signal";
    riskEl.textContent = label;
    riskEl.className = "kpi-value " + UiRenderer.riskClass(label);
    const reasons = (r.explanation && r.explanation.reasons) || [];
    noteEl.textContent = reasons.length
      ? reasons.join(" · ")
      : "no dominant stressor";

    document.getElementById("hw-hr").textContent =
      r.heart_rate_bpm != null ? `${r.heart_rate_bpm} bpm` : "—";
    document.getElementById("hw-delta").textContent =
      r.skin_ambient_delta_c != null ? `${r.skin_ambient_delta_c} °C` : "—";
    document.getElementById("hw-motion").textContent =
      r.motion_intensity != null ? String(r.motion_intensity) : "—";
    document.getElementById("hw-activity").textContent = (
      r.activity_state || "unknown"
    ).replace(/_/g, " ");
    document.getElementById("hw-packet").textContent = UiRenderer.fmtPacket(r);

    if (r.vibration_alert) this.lastAlertAt = Date.now();
    const riskIdx = r.risk_index ?? 0;
    const alertRecent =
      this.lastAlertAt && Date.now() - this.lastAlertAt < 30000;
    if (riskIdx >= 3 && alertRecent) {
      alertBox.classList.remove("hidden");
      alertBox.classList.add("simulated");
      alertBox.textContent = `Alert — ${label} fatigue risk detected on incoming hardware stream.`;
    } else {
      alertBox.classList.add("hidden");
    }
  },
};
