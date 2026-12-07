/* ============================================================
   chartsManager.js — all Chart.js time-series charts.
   Chart.js is served locally from /vendor (no CDN).
   Risk palette: Insufficient #94a3b8, Low #16a34a, Moderate #d97706,
   High #ea580c, Critical #dc2626.
   ============================================================ */
"use strict";

const ChartsManager = {
  RISK_COLORS: {
    "Insufficient Signal": "#94a3b8",
    Low: "#16a34a",
    Moderate: "#d97706",
    High: "#ea580c",
    Critical: "#dc2626",
  },
  RISK_INDEX: {
    "Insufficient Signal": 0,
    Low: 1,
    Moderate: 2,
    High: 3,
    Critical: 4,
  },
  charts: {},

  _baseOptions(extra = {}) {
    return Object.assign(
      {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 200 },
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            position: "top",
            labels: { boxWidth: 12, boxHeight: 12, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: "#0f172a",
            titleFont: { size: 12 },
            bodyFont: { size: 11 },
            padding: 10,
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              font: { size: 10 },
              maxRotation: 0,
              autoSkip: true,
              maxTicksLimit: 8,
            },
          },
          y: { grid: { color: "#eef2f7" }, ticks: { font: { size: 10 } } },
        },
      },
      extra,
    );
  },

  _destroy(id) {
    if (this.charts[id]) {
      this.charts[id].destroy();
      delete this.charts[id];
    }
  },

  _labels(rows, key = "timestamp_iso") {
    return rows.map((r) => {
      const ts = r[key] || r.timestamp || "";
      return typeof ts === "string" && ts.length > 10
        ? ts.slice(11, 19)
        : String(ts);
    });
  },

  /* ---------------- Mode A session charts ---------------- */
  renderSessionCharts(rows) {
    this.renderHrChart(rows);
    this.renderMotionChart(rows);
    this.renderTempChart(rows);
    this.renderRiskChart(rows);
  },

  renderHrChart(rows) {
    const id = "chart-hr";
    this._destroy(id);
    const ctx = document.getElementById(id);
    if (!ctx) return;
    this.charts[id] = new Chart(ctx, {
      type: "line",
      data: {
        labels: this._labels(rows),
        datasets: [
          {
            label: "Heart rate (bpm)",
            data: rows.map((r) => r.heart_rate_bpm),
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.08)",
            fill: true,
            tension: 0.35,
            pointRadius: 0,
            borderWidth: 2,
          },
        ],
      },
      options: this._baseOptions({
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 10 }, maxTicksLimit: 8 },
          },
          y: {
            grid: { color: "#eef2f7" },
            ticks: { font: { size: 10 } },
            title: { display: true, text: "bpm" },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#0f172a",
            callbacks: { label: (c) => `${c.parsed.y} bpm` },
          },
        },
      }),
    });
  },

  renderMotionChart(rows) {
    const id = "chart-motion";
    this._destroy(id);
    const ctx = document.getElementById(id);
    if (!ctx) return;
    this.charts[id] = new Chart(ctx, {
      type: "line",
      data: {
        labels: this._labels(rows),
        datasets: [
          {
            label: "Motion intensity (0–1)",
            data: rows.map((r) => r.motion_intensity),
            borderColor: "#475569",
            backgroundColor: "rgba(71, 85, 105, 0.08)",
            fill: true,
            tension: 0.35,
            pointRadius: 0,
            borderWidth: 2,
          },
        ],
      },
      options: this._baseOptions({
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 10 }, maxTicksLimit: 8 },
          },
          y: {
            grid: { color: "#eef2f7" },
            ticks: { font: { size: 10 } },
            min: 0,
            max: 1,
          },
        },
        plugins: { legend: { display: false } },
      }),
    });
  },

  renderTempChart(rows) {
    const id = "chart-temp";
    this._destroy(id);
    const ctx = document.getElementById(id);
    if (!ctx) return;
    this.charts[id] = new Chart(ctx, {
      type: "line",
      data: {
        labels: this._labels(rows),
        datasets: [
          {
            label: "Skin surface temp (°C)",
            data: rows.map((r) => r.skin_temp_c),
            borderColor: "#dc2626",
            backgroundColor: "rgba(220, 38, 38, 0.06)",
            fill: true,
            tension: 0.35,
            pointRadius: 0,
            borderWidth: 2,
          },
          {
            label: "Ambient temp (°C)",
            data: rows.map((r) => r.ambient_temp_c),
            borderColor: "#0891b2",
            borderDash: [5, 4],
            fill: false,
            tension: 0.35,
            pointRadius: 0,
            borderWidth: 1.8,
          },
        ],
      },
      options: this._baseOptions({
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 10 }, maxTicksLimit: 8 },
          },
          y: {
            grid: { color: "#eef2f7" },
            ticks: { font: { size: 10 } },
            title: { display: true, text: "°C" },
          },
        },
      }),
    });
  },

  renderRiskChart(rows) {
    const id = "chart-risk";
    this._destroy(id);
    const ctx = document.getElementById(id);
    if (!ctx) return;
    const labels = this._labels(rows);
    const riskData = rows.map((r) => this.RISK_INDEX[r.risk_label] ?? 0);
    const pointColors = rows.map(
      (r) => this.RISK_COLORS[r.risk_label] || "#94a3b8",
    );
    const rpeData = rows.map((r) =>
      r.borg_rpe === null || r.borg_rpe === undefined ? null : r.borg_rpe,
    );

    this.charts[id] = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Fatigue risk (0–4)",
            data: riskData,
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.06)",
            fill: true,
            tension: 0.25,
            pointRadius: 2,
            pointBackgroundColor: pointColors,
            borderWidth: 2,
            stepped: false,
            yAxisID: "y",
          },
          {
            label: "Borg RPE (6–20)",
            data: rpeData,
            borderColor: "#7c3aed",
            backgroundColor: "rgba(124, 58, 237, 0.05)",
            borderDash: [4, 4],
            pointRadius: 2,
            borderWidth: 1.6,
            tension: 0.2,
            yAxisID: "y1",
            spanGaps: true,
          },
        ],
      },
      options: this._baseOptions({
        scales: {
          x: {
            grid: { display: false },
            ticks: { font: { size: 10 }, maxTicksLimit: 8 },
          },
          y: {
            min: 0,
            max: 4,
            grid: { color: "#eef2f7" },
            ticks: { font: { size: 10 }, stepSize: 1 },
            title: { display: true, text: "Risk index" },
          },
          y1: {
            position: "right",
            min: 6,
            max: 20,
            grid: { drawOnChartArea: false },
            ticks: { font: { size: 10 } },
            title: { display: true, text: "Borg RPE" },
          },
        },
        plugins: {
          tooltip: {
            backgroundColor: "#0f172a",
            callbacks: {
              label: (c) =>
                c.dataset.label.includes("risk")
                  ? `Risk index ${c.parsed.y}`
                  : `Borg RPE ${c.parsed.y}`,
            },
          },
        },
      }),
    });
  },

  /* ---------------- Mode B live charts ---------------- */
  initLiveCharts() {
    this._destroy("sim-chart-hr");
    this._destroy("sim-chart-risk");
    this._destroy("sim-chart-load");

    const hrCtx = document.getElementById("sim-chart-hr");
    if (hrCtx) {
      this.charts["sim-chart-hr"] = new Chart(hrCtx, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "Heart rate (bpm)",
              data: [],
              borderColor: "#2563eb",
              backgroundColor: "rgba(37, 99, 235, 0.1)",
              fill: true,
              tension: 0.35,
              pointRadius: 0,
              borderWidth: 2,
            },
          ],
        },
        options: this._baseOptions({
          animation: false,
          scales: {
            x: {
              grid: { display: false },
              ticks: { font: { size: 9 }, maxTicksLimit: 6 },
            },
            y: {
              grid: { color: "#eef2f7" },
              ticks: { font: { size: 9 } },
              suggestedMin: 50,
              suggestedMax: 170,
            },
          },
          plugins: { legend: { display: false } },
        }),
      });
    }

    const riskCtx = document.getElementById("sim-chart-risk");
    if (riskCtx) {
      this.charts["sim-chart-risk"] = new Chart(riskCtx, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "Risk index (0–4)",
              data: [],
              borderColor: "#dc2626",
              backgroundColor: "rgba(220, 38, 38, 0.08)",
              fill: true,
              tension: 0.2,
              pointRadius: 2,
              borderWidth: 2,
              stepped: true,
              yAxisID: "y",
            },
            {
              label: "HR signal quality",
              data: [],
              borderColor: "#0891b2",
              borderDash: [3, 3],
              pointRadius: 0,
              borderWidth: 1.4,
              tension: 0.3,
              yAxisID: "y1",
            },
          ],
        },
        options: this._baseOptions({
          animation: false,
          scales: {
            x: {
              grid: { display: false },
              ticks: { font: { size: 9 }, maxTicksLimit: 6 },
            },
            y: {
              min: 0,
              max: 4,
              grid: { color: "#eef2f7" },
              ticks: { font: { size: 9 }, stepSize: 1 },
            },
            y1: {
              position: "right",
              min: 0,
              max: 1,
              grid: { drawOnChartArea: false },
              ticks: { font: { size: 9 } },
            },
          },
        }),
      });
    }

    const loadCtx = document.getElementById("sim-chart-load");
    if (loadCtx) {
      this.charts["sim-chart-load"] = new Chart(loadCtx, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "Motion intensity",
              data: [],
              borderColor: "#475569",
              backgroundColor: "rgba(71, 85, 105, 0.08)",
              fill: true,
              tension: 0.3,
              pointRadius: 0,
              borderWidth: 1.8,
              yAxisID: "y",
            },
            {
              label: "Skin–ambient ΔT (°C)",
              data: [],
              borderColor: "#d97706",
              backgroundColor: "rgba(217, 119, 6, 0.06)",
              fill: true,
              tension: 0.3,
              pointRadius: 0,
              borderWidth: 1.8,
              yAxisID: "y1",
            },
          ],
        },
        options: this._baseOptions({
          animation: false,
          scales: {
            x: {
              grid: { display: false },
              ticks: { font: { size: 9 }, maxTicksLimit: 6 },
            },
            y: {
              min: 0,
              max: 1,
              grid: { color: "#eef2f7" },
              ticks: { font: { size: 9 } },
            },
            y1: {
              position: "right",
              grid: { drawOnChartArea: false },
              ticks: { font: { size: 9 } },
            },
          },
        }),
      });
    }
  },

  pushLiveTick(history) {
    const labels = history.map((r) => String(r.timestamp || "").slice(11, 19));
    const MAX = 120;

    const hr = this.charts["sim-chart-hr"];
    if (hr) {
      hr.data.labels = labels.slice(-MAX);
      hr.data.datasets[0].data = history
        .map((r) => r.heart_rate_bpm)
        .slice(-MAX);
      hr.update("none");
    }
    const risk = this.charts["sim-chart-risk"];
    if (risk) {
      risk.data.labels = labels.slice(-MAX);
      risk.data.datasets[0].data = history
        .map((r) => r.risk_index ?? 0)
        .slice(-MAX);
      risk.data.datasets[1].data = history
        .map((r) => r.hr_signal_quality)
        .slice(-MAX);
      risk.update("none");
    }
    const load = this.charts["sim-chart-load"];
    if (load) {
      load.data.labels = labels.slice(-MAX);
      load.data.datasets[0].data = history
        .map((r) => r.motion_intensity)
        .slice(-MAX);
      load.data.datasets[1].data = history
        .map((r) => r.skin_ambient_delta_c)
        .slice(-MAX);
      load.update("none");
    }
  },

  clearLiveCharts() {
    ["sim-chart-hr", "sim-chart-risk", "sim-chart-load"].forEach((id) => {
      const c = this.charts[id];
      if (c) {
        c.data.labels = [];
        c.data.datasets.forEach((ds) => {
          ds.data = [];
        });
        c.update("none");
      }
    });
  },
};
