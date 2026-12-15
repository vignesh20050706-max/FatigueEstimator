/* ============================================================
   apiClient.js — thin fetch wrapper around the local Flask API.
   No external hosts, no CDN. Every call targets 127.0.0.1.
   ============================================================ */
"use strict";

const ApiClient = {
  async getJson(url) {
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(
        (body.errors && body.errors[0]) || `Request failed (${res.status})`,
      );
      err.payload = body;
      err.status = res.status;
      throw err;
    }
    return body;
  },

  async postJson(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload || {}),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(
        (body.errors && body.errors[0]) || `Request failed (${res.status})`,
      );
      err.payload = body;
      err.status = res.status;
      throw err;
    }
    return body;
  },

  async postForm(url, formData) {
    const res = await fetch(url, { method: "POST", body: formData });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(
        (body.errors && body.errors.join("; ")) ||
          `Request failed (${res.status})`,
      );
      err.payload = body;
      err.status = res.status;
      throw err;
    }
    return body;
  },

  /* --- CSV endpoints --- */
  validateCsv(file) {
    const fd = new FormData();
    fd.append("file", file);
    return this.postForm("/api/csv/validate", fd);
  },
  loadSample() {
    return this.getJson("/api/csv/sample");
  },
  downloadTemplate() {
    window.location.href = "/api/csv/template";
  },

  /* --- simulation --- */
  simStart() {
    return this.postJson("/api/simulation/start");
  },
  simStop() {
    return this.postJson("/api/simulation/stop");
  },
  simReset() {
    return this.postJson("/api/simulation/reset");
  },
  simStatus() {
    return this.getJson("/api/simulation/status");
  },
  simHistory(limit = 300) {
    return this.getJson(`/api/simulation/history?limit=${limit}`);
  },
  /* --- hardware --- */
  hwStatus() {
    return this.getJson("/api/hardware/status");
  },
  hwHistory(limit = 120) {
    return this.getJson(`/api/hardware/history?limit=${limit}`);
  },
  hwPoll(ip) {
    return this.postJson("/api/hardware/poll", { ip });
  },
  hwStopPoll() {
    return this.postJson("/api/hardware/poll", { action: "stop" });
  },
  hwClear() {
    return this.postJson("/api/hardware/clear");
  },
};
