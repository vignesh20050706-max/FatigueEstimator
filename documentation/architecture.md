# Architecture

## 1. Overview

The system is a two-tier local web application:

- **Backend** — Python 3 / Flask, serving a JSON API and the static frontend from the same origin.
- **Frontend** — vanilla ES6 modules + a locally vendored Chart.js bundle. No framework, no build step, no CDN.

Everything runs on `127.0.0.1:5000`. There are no cloud dependencies, no external database, and no network calls beyond the optional ESP32 on the local LAN.

```
┌──────────────────────────── Browser ────────────────────────────┐
│  Mode A: CSV upload/validate/charts/inspect/export              │
│  Mode B: 1 Hz simulated live stream                              │
│  Hardware Link: ESP32 status + packet preview                    │
└───────────────┬─────────────────────────────────────────────────┘
                │ fetch (same origin, JSON)
┌───────────────▼─────────────────────────────────────────────────┐
│                      Flask (backend/app.py)                      │
│  routes/api_routes.py ── services/                               │
│      csv_service.py      simulation_service.py  esp32_service.py │
│              └──────────► ml/ (feature_extractor, engine) ◄──────┼── ESP32
│                          base_model.py  rule_based_engine.py     │   (LAN)
└──────────────────────────────────────────────────────────────────┘
```

## 2. Module responsibilities

### 2.1 `backend/app.py`
Application entry point. Registers the API blueprint and serves `frontend/` as the static root, so the app starts with one command and has no CORS surface.

### 2.2 `backend/routes/api_routes.py`
Thin HTTP layer: parses requests, calls services, serializes JSON. No business logic lives here.

### 2.3 `backend/services/csv_service.py`
- Enforces the exact 16-column schema (order and names).
- Collects *all* validation errors instead of failing on the first one.
- Normalizes rows, then hands them to the ML layer for re-scoring.
- Produces session summaries and the annotated CSV export.

### 2.4 `backend/services/simulation_service.py`
A background thread that advances a scenario state machine (rest → warm-up → sustained work → fatigue drift → recovery) once per second. Readings follow smooth random walks plus small Gaussian noise so charts animate naturally. It is **fully isolated** from the hardware service: the frontend only ever consumes the same JSON shape, so replacing simulated data with real packets requires no UI change.

### 2.5 `backend/services/esp32_service.py`
Two integration paths:
1. **Push** — the ESP32 POSTs a JSON packet to `/api/sensor-data`; the service buffers it and updates status.
2. **Poll** — the laptop polls `http://<esp32-ip>/data` once per second with exponential backoff (2 s → 30 s) and attempt counting.

Status (`disconnected | polling | push | error`), last packet time and last error are exposed via `/api/hardware/status`.

### 2.6 `backend/ml/`
- `base_model.py` — `BaseFatigueModel` interface with `predict(features) -> int` (risk 0–4) and `explain(features) -> dict`.
- `feature_extractor.py` — one pure function mapping raw readings (CSV row, ESP32 packet or simulation tick) to model features, missing values → `None`.
- `rule_based_engine.py` — the shipped engine: five weighted domain scores, externalized thresholds, explanation strings.
- `train_pipeline.py` — optional scikit-learn scaffold (imputer → scaler → random forest) that produces `trained_model.joblib`. It is not required for the app to run.

This layout means a trained model can replace the rule engine by implementing the same two methods; the API, services and frontend remain untouched.

## 3. Data flow

### Mode A (offline review)
1. Browser POSTs the CSV to `/api/csv/validate` (multipart).
2. `csv_service.validate_and_parse` checks the header, field counts, timestamps and numerics.
3. `analyze_records` re-scores every row through `RuleBasedFatigueModel`.
4. The response contains rows (original columns + `risk_index`, `risk_label`, `engine_explanation`), a summary and warnings.
5. The browser renders four timelines and the filterable inspector.
6. Export POSTs the analyzed rows back and downloads the annotated CSV.

### Mode B (simulated live)
1. `POST /api/simulation/start` launches the engine thread.
2. The browser polls `/api/simulation/status` and `/api/simulation/history` every second.
3. Charts are updated with `update('none')` to avoid animation jitter; KPI text is updated only when values change.
4. Alerts are computed server-side from the risk level and a 30-second cooldown; the banner is explicitly labelled **Simulated Alert**.

### Hardware Link
- Push: ESP32 → `POST /api/sensor-data` → buffer + status.
- Poll: browser → `POST /api/hardware/poll {ip}` → background poll loop with backoff → `GET /api/hardware/status` reflects state.
- Latest packet: `GET /api/sensor-data?source=hardware`.

## 4. Design decisions and constraints

| Decision | Rationale |
| --- | --- |
| Single Flask process serves API + static files | zero CORS, one command to start, easiest offline deployment |
| Vanilla JS modules | no Node/npm toolchain on the student laptop |
| Local `vendor/chart.umd.min.js` | no CDN; works with no internet |
| Thresholds in `config/thresholds.json` | tuning without code changes; auditable |
| `BaseFatigueModel` abstraction | ML-ready swap path for future trained models |
| Simulation and hardware services separated | hardware can replace simulation without UI changes |
| Skin temperature labelled *surface* | avoids any implication of core body temperature or diagnosis |
| Simulated alerts labelled as simulated | never implies a physical motor fired |
| No clinical claims | rule engine is explicitly experimental |

## 5. Non-goals

- Not a medical device, not a diagnostic tool.
- No user accounts, no cloud sync, no database.
- No production hardening (auth, rate limiting, TLS) — this is a local research prototype.
