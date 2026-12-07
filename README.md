# Fatigue Risk Monitor

**AI-Based Operational Load and Fatigue Risk Assessment System** — an experimental B.Tech graduation prototype.

A fully local web application that ingests wearable sensor session logs (CSV), re-scores them with a configurable fatigue-risk engine, visualizes the results as interactive timelines, streams a simulated live sensor demo, and exposes a hardware link layer for an ESP32-WROOM-32 node.

> **Scope statement:** this is an experimental student prototype for research and demonstration only. It is **not a medical device**, **not a clinically validated model**, and **not a certified safety system**. Skin temperature is a *surface* measurement and is never core body temperature.

---

## 1. Quick start (Windows)

```bat
:: 1. Clone or download this repository, then open a terminal in the project root
cd fatigue-risk-monitor

:: 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate

:: 3. Install dependencies (local pip only — no CDN, no cloud services)
pip install -r backend\requirements.txt

:: 4. Start the app (single command; Flask serves the frontend directly)
python backend\app.py

:: 5. Open in a browser
::    http://127.0.0.1:5000
```

Linux / macOS equivalent: `python3 -m venv venv && source venv/bin/activate && pip install -r backend/requirements.txt && python backend/app.py`.

No Node.js, no build step, no framework, no internet connection is required at runtime.

## 2. Operating modes

| Mode | Tab | What it does |
| --- | --- | --- |
| **A — Offline Log Review** (default) | *A · Offline Log Review* | Upload a 16-column session CSV → strict validation → re-score every row with the fatigue engine → 4 interactive Chart.js timelines → raw data inspector with 5-level risk filter → export an annotated CSV. |
| **B — Simulated Live Demo** | *B · Simulated Live Demo* | A local engine generates one synthetic sensor packet per second through rest → warm-up → sustained work → fatigue drift → recovery. Charts, KPI cards and a clearly-labelled **Simulated Alert** banner animate in real time. |
| **Hardware Link** | *Hardware Link* | Connection status and packet preview for a real ESP32-WROOM-32 node. Supports device push (`POST /api/sensor-data`) and laptop polling (`GET /api/sensor-data?source=hardware`) with exponential-backoff reconnect. |

## 3. Folder structure

```
fatigue-risk-monitor/
├── backend/
│   ├── app.py                     # Flask entry point, serves frontend/ directly
│   ├── requirements.txt
│   ├── config/thresholds.json     # every engine threshold, externalized
│   ├── routes/api_routes.py       # REST API blueprint
│   ├── services/
│   │   ├── csv_service.py         # strict 16-column validation + export
│   │   ├── simulation_service.py  # 1 Hz synthetic sensor engine
│   │   └── esp32_service.py       # hardware link (push + poll, backoff)
│   └── ml/
│       ├── base_model.py          # ML-ready model interface (risk 0-4)
│       ├── rule_based_engine.py   # weighted rule engine v1
│       ├── feature_extractor.py   # raw reading -> model features
│       └── train_pipeline.py      # optional scikit-learn training scaffold
├── frontend/
│   ├── index.html
│   ├── css/styles.css             # light technical theme (no dark mode)
│   ├── js/
│   │   ├── main.js                # boot + mode switching
│   │   ├── apiClient.js           # fetch wrapper
│   │   ├── uiRenderer.js          # KPI cards, validation, inspector
│   │   ├── chartsManager.js       # all Chart.js charts
│   │   ├── csvController.js       # Mode A orchestration
│   │   ├── simulationController.js# Mode B orchestration
│   │   └── esp32Client.js         # Hardware Link tab
│   └── vendor/chart.umd.min.js    # Chart.js served locally (offline)
├── firmware/esp32_fatigue_monitor/
│   └── esp32_fatigue_monitor.ino  # ESP32-WROOM-32 Arduino template
├── sample-data/
│   ├── sample-session.csv         # 540-row demo session
│   └── csv-template.csv           # empty-schema template
└── documentation/
    ├── architecture.md
    ├── api-documentation.md
    ├── hardware-integration.md
    ├── algorithm-documentation.md
    └── testing-guide.md
```

## 4. CSV schema (exact, 16 columns, never renamed or reordered)

```
timestamp,participant_id,session_id,heart_rate_bpm,hr_signal_quality,motion_intensity,activity_state,ambient_temp_c,ambient_humidity_pct,skin_temp_c,skin_ambient_delta_c,active_duration_min,recovery_duration_min,predicted_risk,vibration_alert,borg_rpe
```

- `timestamp` — `YYYY-MM-DD HH:MM:SS` (other common formats tolerated).
- `heart_rate_bpm`, `hr_signal_quality` (0–1), `motion_intensity` (0–1), `ambient_temp_c`, `ambient_humidity_pct`, `skin_temp_c`, `skin_ambient_delta_c`, `active_duration_min`, `recovery_duration_min` — numeric, may be empty.
- `predicted_risk`, `vibration_alert` — engine outputs; leave blank in source files.
- `borg_rpe` — manual 6–20 rating. **Missing values are never auto-filled or fabricated**; the UI labels them as missing.

Validation rejects missing columns, extra columns, out-of-order columns, wrong field counts, unparseable timestamps and non-numeric values, and reports every error at once.

## 5. Fatigue risk levels

| Index | Level | Colour | Meaning |
| --- | --- | --- | --- |
| 0 | Insufficient Signal | grey | HR signal quality too poor to judge |
| 1 | Low | green | normal working range |
| 2 | Moderate | amber | elevated load, monitor |
| 3 | High | orange | significant strain, alert candidate |
| 4 | Critical | red | severe strain, alert candidate |

The engine is a weighted rule model (heart rate, HRV, motion, thermal load, exposure duration) with every threshold in `backend/config/thresholds.json`. It is deliberately **not** described as clinically validated AI.

## 6. API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | liveness + model name |
| POST | `/api/csv/validate` | multipart upload, strict validation + analysis |
| GET | `/api/csv/sample` | load the bundled sample session |
| GET | `/api/csv/template` | download the 16-column template |
| POST | `/api/csv/export` | export annotated rows |
| GET | `/api/sensor-data` | latest reading (`?source=hardware` for ESP32) |
| POST | `/api/sensor-data` | ESP32 push endpoint |
| GET | `/api/hardware/status` | connection state / last packet / errors |
| POST | `/api/hardware/poll` | start/stop polling an ESP32 IP |
| POST | `/api/simulation/start` / `stop` | control Mode B |
| GET | `/api/simulation/history` | rolling simulated rows |
| GET | `/api/thresholds` | current engine configuration |

Full details: `documentation/api-documentation.md`.

## 7. Testing

See `documentation/testing-guide.md` for the complete end-to-end checklist (bad headers, empty CSV, corrupted values, noisy HR, all five risk levels, missing RPE, 500+ row files, long simulations, mode switching, responsive layout, offline behaviour).

## 8. Hardware

`documentation/hardware-integration.md` covers wiring, the JSON contract, Wi-Fi setup and the push/poll decision. Firmware: `firmware/esp32_fatigue_monitor/esp32_fatigue_monitor.ino`.

## 9. Documentation index

- `documentation/architecture.md` — system design, data flow, module boundaries
- `documentation/api-documentation.md` — every endpoint with request/response examples
- `documentation/hardware-integration.md` — ESP32 wiring, JSON contract, bring-up
- `documentation/algorithm-documentation.md` — engine scoring math and rationale
- `documentation/testing-guide.md` — verification procedures and edge cases

---

*Experimental student prototype (ESP32-WROOM-32) — for research and demonstration only, not a medical or validated safety device.*
