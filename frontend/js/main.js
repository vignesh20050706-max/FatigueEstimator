/* ============================================================
   main.js — boot: mode switching + controller initialization.
   ============================================================ */
"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const buttons = document.querySelectorAll(".mode-btn");
  const panels = document.querySelectorAll(".mode-panel");
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.mode;
      buttons.forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-selected", b === btn ? "true" : "false");
      });
      panels.forEach((p) =>
        p.classList.toggle("active", p.id === `mode-${mode}`),
      );
      if (mode === "simulation" && !ChartsManager.charts["sim-chart-hr"]) {
        ChartsManager.initLiveCharts();
      }
      Esp32Client.setTabActive(mode === "hardware");
    });
  });

  CsvController.init();
  SimulationController.init();
  Esp32Client.init();
});
