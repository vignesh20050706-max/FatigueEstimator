/* ============================================================
   simulationController.js — Mode B: start/stop the 1-second
   simulated stream and animate KPI cards + charts smoothly.
   ============================================================ */
'use strict';

const SimulationController = {
  running: false,
  pollTimer: null,
  historyCache: [],
  lastAlertAt: 0,

  init() {
    document.getElementById('btn-sim-start').addEventListener('click', () => this.start());
    document.getElementById('btn-sim-stop').addEventListener('click', () => this.stop());
  },

  async start() {
    try {
      const res = await ApiClient.simStart();
      this.running = true;
      this.setRunningUi(true);
      document.getElementById('sim-status').textContent = 'Running';
      document.getElementById('sim-status').className = 'status-pill status-live';
      document.getElementById('sim-banner').classList.remove('hidden');
      ChartsManager.initLiveCharts();
      if (!this.pollTimer) this.pollTimer = setInterval(() => this.poll(), 1000);
      if (res && res.reading) this.applyPacket(res.reading);
    } catch (err) {
      alert('Could not start simulation: ' + err.message);
    }
  },

  async stop() {
    try {
      await ApiClient.simStop();
      this.running = false;
      this.setRunningUi(false);
      document.getElementById('sim-status').textContent = 'Stopped';
      document.getElementById('sim-status').className = 'status-pill status-offline';
      if (this.pollTimer) { clearInterval(this.pollTimer); this.pollTimer = null; }
    } catch (err) {
      alert('Could not stop simulation: ' + err.message);
    }
  },

  setRunningUi(on) {
    document.getElementById('btn-sim-start').disabled = on;
    document.getElementById('btn-sim-stop').disabled = !on;
  },

  async poll() {
    try {
      const status = await ApiClient.simStatus();
      if (status && status.reading) this.applyPacket(status.reading);
      const hist = await ApiClient.simHistory(120);
      if (hist && hist.rows && hist.rows.length) {
        this.historyCache = hist.rows;
        ChartsManager.pushLiveTick(this.historyCache);
      }
    } catch (err) {
      // transient: keep polling; UI keeps the last known state
      console.warn('Simulation poll failed:', err.message);
    }
  },

  applyPacket(r) {
    document.getElementById('sim-hr').textContent = r.heart_rate_bpm != null ? `${r.heart_rate_bpm} bpm` : '—';
    document.getElementById('sim-delta').textContent = r.skin_ambient_delta_c != null ? `${r.skin_ambient_delta_c} °C` : '—';
    document.getElementById('sim-active').textContent = r.active_duration_min != null ? `${r.active_duration_min} min` : '—';
    document.getElementById('sim-phase').textContent = (r.phase || 'live phase').replace(/_/g, ' ');

    const riskEl = document.getElementById('sim-risk');
    const label = r.predicted_risk || 'Insufficient Signal';
    riskEl.textContent = label;
    riskEl.className = 'kpi-value ' + UiRenderer.riskClass(label);
    const note = document.getElementById('sim-risk-note');
    if (note) {
      const reasons = (r.explanation && r.explanation.reasons) || [];
      note.textContent = reasons.length ? reasons.join(' · ') : 'no dominant stressor';
    }

    document.getElementById('sim-packet').textContent = UiRenderer.fmtPacket(r);

    const alertBox = document.getElementById('sim-alert');
    if (r.vibration_alert) this.lastAlertAt = Date.now();
    const riskIdx = r.risk_index ?? 0;
    const alertRecent = this.lastAlertAt && (Date.now() - this.lastAlertAt < 30000);
    if (riskIdx >= 3 && alertRecent) {
      alertBox.classList.remove('hidden');
      alertBox.classList.add('simulated');
      alertBox.textContent = `Simulated Alert — ${label} risk detected. In a hardware build this would pulse the vibration motor; this demo drives no physical device.`;
    } else {
      alertBox.classList.add('hidden');
    }
  },
};
