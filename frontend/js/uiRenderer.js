/* ============================================================
   uiRenderer.js — DOM helpers, KPI cards, validation boxes,
   data inspector table. Kept free of chart logic.
   ============================================================ */
"use strict";

const UiRenderer = {
  el(id) {
    return document.getElementById(id);
  },

  show(id) {
    const n = this.el(id);
    if (n) n.classList.remove("hidden");
  },
  hide(id) {
    const n = this.el(id);
    if (n) n.classList.add("hidden");
  },

  riskClass(label) {
    return "risk-" + String(label || "Insufficient").replace(/\s+/g, "-");
  },

  /* Validation result box for Mode A */
  renderValidation(
    targetId,
    { ok, errors = [], warnings = [], row_count = null, filename = null },
  ) {
    const box = this.el(targetId);
    if (!box) return;
    box.classList.remove("hidden", "ok", "err");
    if (ok) {
      box.classList.add("ok");
      const warnHtml = warnings.length
        ? `<ul>${warnings.map((w) => `<li>${this.esc(w)}</li>`).join("")}</ul>`
        : "";
      box.innerHTML =
        `<strong>Validation passed</strong>${filename ? ` — <code>${this.esc(filename)}</code>` : ""}` +
        `${row_count != null ? ` · ${row_count} rows analyzed` : ""}${warnHtml}`;
    } else {
      box.classList.add("err");
      box.innerHTML =
        `<strong>Validation failed</strong>` +
        `<ul>${errors.map((e) => `<li>${this.esc(e)}</li>`).join("")}</ul>`;
    }
  },

  renderSummary(summary) {
    if (!summary) return;
    this.el("kpi-rows").textContent = summary.total_rows;
    this.el("kpi-hr").textContent =
      summary.hr_mean != null ? `${summary.hr_mean} bpm` : "—";
    this.el("kpi-hr").title =
      summary.hr_min != null
        ? `min ${summary.hr_min} / max ${summary.hr_max} bpm`
        : "";
    const dominant = Object.entries(summary.risk_counts || {}).sort(
      (a, b) => b[1] - a[1],
    )[0];
    const riskEl = this.el("kpi-risk");
    if (dominant && dominant[1] > 0) {
      riskEl.textContent = dominant[0];
      riskEl.className = "kpi-value " + this.riskClass(dominant[0]);
    } else {
      riskEl.textContent = "—";
      riskEl.className = "kpi-value";
    }
    const rpeEl = this.el("kpi-rpe");
    if (summary.rpe_count > 0) {
      rpeEl.textContent = `${summary.rpe_count} / ${summary.total_rows}`;
      rpeEl.title =
        summary.rpe_mean != null ? `mean RPE ${summary.rpe_mean}` : "";
    } else {
      rpeEl.textContent = "0 / " + summary.total_rows;
    }
  },

  /* Raw data inspector — risk filter aware, capped at 200 rows */
  renderInspectorTable(rows, filter = "all") {
    const table = this.el("inspector-table");
    if (!table) return 0;
    const head = table.querySelector("thead");
    const body = table.querySelector("tbody");
    const cols = [
      "timestamp_iso",
      "heart_rate_bpm",
      "hr_signal_quality",
      "motion_intensity",
      "activity_state",
      "ambient_temp_c",
      "ambient_humidity_pct",
      "skin_temp_c",
      "skin_ambient_delta_c",
      "active_duration_min",
      "recovery_duration_min",
      "risk_label",
      "vibration_alert",
      "borg_rpe",
    ];
    const labels = {
      timestamp_iso: "Timestamp",
      heart_rate_bpm: "HR bpm",
      hr_signal_quality: "HR quality",
      motion_intensity: "Motion",
      activity_state: "Activity",
      ambient_temp_c: "Ambient °C",
      ambient_humidity_pct: "Humidity %",
      skin_temp_c: "Skin °C",
      skin_ambient_delta_c: "Skin Δ °C",
      active_duration_min: "Active min",
      recovery_duration_min: "Recovery min",
      risk_label: "Risk",
      vibration_alert: "Vibration",
      borg_rpe: "Borg RPE",
    };
    head.innerHTML =
      "<tr>" + cols.map((c) => `<th>${labels[c]}</th>`).join("") + "</tr>";

    const filtered =
      filter === "all" ? rows : rows.filter((r) => r.risk_label === filter);
    const capped = filtered.slice(0, 200);
    body.innerHTML = capped
      .map((r) => {
        const cells = cols
          .map((c) => {
            let v = r[c];
            const isEmpty = v === null || v === undefined || v === "";
            if (c === "borg_rpe" && isEmpty) {
              return '<td><span class="muted">missing</span></td>';
            }
            if (c === "vibration_alert") {
              const truthy =
                v === true ||
                v === 1 ||
                String(v).toLowerCase() === "true" ||
                String(v) === "1";
              return `<td>${truthy ? "yes" : "no"}</td>`;
            }
            return `<td>${this.esc(isEmpty ? "—" : String(v))}</td>`;
          })
          .join("");
        return `<tr class="risk-row-${this.esc(r.risk_label || "Insufficient").replace(/\s+/g, "-")}">${cells}</tr>`;
      })
      .join("");
    if (!capped.length) {
      body.innerHTML = `<tr><td colspan="${cols.length}" class="muted">No rows match this risk level.</td></tr>`;
    }
    return filtered.length;
  },

  setInspectorVisible(visible) {
    const btn = this.el("btn-inspector-toggle");
    const wrap = this.el("mode-csv").querySelector(".table-wrap");
    if (wrap) wrap.style.display = visible ? "" : "none";
    if (btn) btn.textContent = visible ? "Collapse" : "Expand";
  },

  esc(str) {
    return String(str).replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  },

  fmtPacket(obj) {
    if (!obj) return "—";
    return JSON.stringify(obj, null, 2);
  },
};
