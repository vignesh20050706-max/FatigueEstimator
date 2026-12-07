/* ============================================================
   esp32Client.js — Hardware Link tab: status polling, connect /
   disconnect with backoff handled server-side, packet preview.
   ============================================================ */
'use strict';

const Esp32Client = {
  statusTimer: null,

  init() {
    const btnConnect = document.getElementById('btn-hw-connect');
    const btnDisconnect = document.getElementById('btn-hw-disconnect');
    if (btnConnect) btnConnect.addEventListener('click', () => this.connect());
    if (btnDisconnect) btnDisconnect.addEventListener('click', () => this.disconnect());
    const ipInput = document.getElementById('hw-ip-input');
    if (ipInput) ipInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') this.connect(); });
    this.refreshStatus();
  },

  async connect() {
    const ip = (document.getElementById('hw-ip-input').value || '').trim();
    if (!ip) { alert('Enter the ESP32 LAN IP address first.'); return; }
    try {
      await ApiClient.hwPoll(ip);
      this.startStatusLoop();
    } catch (err) {
      alert('Connection request failed: ' + err.message);
    }
  },

  async disconnect() {
    try {
      await ApiClient.hwStopPoll();
      this.stopStatusLoop();
      this.renderStatus((await ApiClient.hwStatus()).status);
    } catch (err) {
      alert('Disconnect failed: ' + err.message);
    }
  },

  startStatusLoop() {
    if (this.statusTimer) return;
    this.statusTimer = setInterval(() => this.refreshStatus(), 2000);
  },

  stopStatusLoop() {
    if (this.statusTimer) { clearInterval(this.statusTimer); this.statusTimer = null; }
  },

  async refreshStatus() {
    try {
      const res = await ApiClient.hwStatus();
      this.renderStatus(res.status);
      const latest = await ApiClient.latestHardware();
      if (latest && latest.reading) {
        document.getElementById('hw-packet').textContent = UiRenderer.fmtPacket(latest.reading);
      }
      if (res.status && (res.status.mode === 'polling' || res.status.mode === 'push' || res.status.mode === 'error')) {
        this.startStatusLoop();
      }
    } catch (err) {
      console.warn('Hardware status poll failed:', err.message);
    }
  },

  renderStatus(status) {
    if (!status) return;
    const mode = status.mode || 'disconnected';
    document.getElementById('hw-mode').textContent = mode;
    document.getElementById('hw-ip').textContent = status.esp32_ip || '—';
    document.getElementById('hw-last').textContent = status.last_packet_at || '—';
    document.getElementById('hw-attempts').textContent = status.reconnect_attempts ?? 0;
    document.getElementById('hw-push-count').textContent = status.push_packets_received ?? 0;
    document.getElementById('hw-error').textContent = status.last_error || '—';

    const pill = document.getElementById('hw-status-pill');
    if (mode === 'polling' || mode === 'push') {
      pill.textContent = mode === 'push' ? 'Receiving (push)' : 'Polling';
      pill.className = 'status-pill status-live';
    } else if (mode === 'error') {
      pill.textContent = 'Connection error';
      pill.className = 'status-pill status-offline';
    } else {
      pill.textContent = 'Disconnected';
      pill.className = 'status-pill status-offline';
    }
  },
};
