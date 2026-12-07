/* ============================================================
   csvController.js — Mode A orchestration: upload, validate,
   chart rendering, inspector filtering, export.
   ============================================================ */
"use strict";

const CsvController = {
  rows: [],
  activeFilename: null,

  init() {
    const input = document.getElementById("csv-file-input");
    if (input) {
      input.addEventListener("change", (e) => {
        const file = e.target.files[0];
        e.target.value = ""; // allow re-uploading the same filename
        this.handleFile(file);
      });
    }

    const btnSample = document.getElementById("btn-load-sample");
    if (btnSample) btnSample.addEventListener("click", () => this.loadSample());

    const btnTemplate = document.getElementById("btn-download-template");
    if (btnTemplate)
      btnTemplate.addEventListener("click", () => ApiClient.downloadTemplate());

    const btnExport = document.getElementById("btn-export-csv");
    if (btnExport)
      btnExport.addEventListener("click", () => this.exportAnnotated());

    const filter = document.getElementById("risk-filter");
    if (filter) {
      filter.addEventListener("change", () => {
        UiRenderer.renderInspectorTable(this.rows, filter.value);
      });
    }

    const toggle = document.getElementById("btn-inspector-toggle");
    if (toggle) {
      let visible = true;
      toggle.addEventListener("click", () => {
        visible = !visible;
        UiRenderer.setInspectorVisible(visible);
      });
    }
  },

  resetView() {
    ["csv-summary", "csv-charts", "csv-inspector", "csv-actions"].forEach(
      (id) => UiRenderer.hide(id),
    );
    this.rows = [];
  },

  async handleFile(file) {
    if (!file) return;
    this.resetView();
    UiRenderer.renderValidation("csv-validation", {
      ok: true,
      warnings: ["Validating…"],
    });
    try {
      const result = await ApiClient.validateCsv(file);
      if (!result.ok) {
        UiRenderer.renderValidation("csv-validation", {
          ok: false,
          errors: result.errors || ["Unknown error"],
        });
        return;
      }
      this.applyResult(result, file.name);
    } catch (err) {
      const errors = (err.payload && err.payload.errors) || [err.message];
      UiRenderer.renderValidation("csv-validation", { ok: false, errors });
    }
  },

  async loadSample() {
    this.resetView();
    UiRenderer.renderValidation("csv-validation", {
      ok: true,
      warnings: ["Loading sample session…"],
    });
    try {
      const result = await ApiClient.loadSample();
      if (!result.ok) {
        UiRenderer.renderValidation("csv-validation", {
          ok: false,
          errors: result.errors || ["Unknown error"],
        });
        return;
      }
      this.applyResult(result, "sample-session.csv");
    } catch (err) {
      const errors = (err.payload && err.payload.errors) || [err.message];
      UiRenderer.renderValidation("csv-validation", { ok: false, errors });
    }
  },

  applyResult(result, filename) {
    this.rows = result.rows || [];
    this.activeFilename = filename;
    const filter = document.getElementById("risk-filter");
    if (filter) filter.value = "all";

    UiRenderer.renderValidation("csv-validation", {
      ok: true,
      warnings: result.warnings || [],
      row_count: result.row_count,
      filename,
    });
    UiRenderer.renderSummary(result.summary);
    ["csv-summary", "csv-charts", "csv-inspector", "csv-actions"].forEach(
      (id) => UiRenderer.show(id),
    );
    ChartsManager.renderSessionCharts(this.rows);
    UiRenderer.renderInspectorTable(this.rows, "all");
  },

  async exportAnnotated() {
    if (!this.rows.length) return;
    try {
      const res = await fetch("/api/csv/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rows: this.rows }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(
          (body.errors && body.errors[0]) || `Export failed (${res.status})`,
        );
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "analyzed-session.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      UiRenderer.renderValidation("csv-validation", {
        ok: false,
        errors: [err.message],
      });
    }
  },
};
