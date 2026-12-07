# API Documentation

Base URL: `http://127.0.0.1:5000` — all endpoints return JSON unless noted. There is no authentication; the server binds to loopback only.

---

## Health

### `GET /api/health`
Liveness probe and active model name.

```json
{ "status": "ok", "model": "rule_based_v1", "thresholds_version": "1.0.0" }
```

---

## CSV (Mode A)

### `POST /api/csv/validate`
Uploads a session CSV for strict validation and full analysis.

- **Content-Type:** `multipart/form-data`
- **Form field:** `file` (the `.csv` file)

**200 OK**
```json
{
  "ok": true,
  "filename": "session01.csv",
  "warnings": ["Some rows have a missing Borg RPE..."],
  "row_count": 540,
  "summary": {
    "total_rows": 540,
    "risk_counts": { "Insufficient Signal": 12, "Low": 210, "Moderate": 180, "High": 100, "Critical": 38 },
    "hr_min": 62.1, "hr_max": 148.3, "hr_mean": 104.7,
    "rpe_count": 502, "rpe_missing": 38, "rpe_mean": 12.4,
    "skin_delta_mean": 3.42
  },
  "rows": [
    {
      "timestamp": "2026-01-15 09:00:00",
      "participant_id": "P001", "session_id": "S001",
      "heart_rate_bpm": 69.5, "hr_signal_quality": 0.903,
      "motion_intensity": 0.115, "activity_state": "resting",
      "ambient_temp_c": 24.59, "ambient_humidity_pct": 47.7,
      "skin_temp_c": 32.72, "skin_ambient_delta_c": 8.12,
      "active_duration_min": 0.0, "recovery_duration_min": 0.02,
      "predicted_risk": "", "vibration_alert": "", "borg_rpe": 7,
      "timestamp_iso": "2026-01-15T09:00:00",
      "risk_index": 1, "risk_label": "Low",
      "engine_explanation": { "risk_index": 1, "risk_label": "Low", "reasons": ["..."], "domain_scores": {}, "weighted_contributions": {}, "model": "rule_based_v1" }
    }
  ]
}
```

**422 Unprocessable Entity** — validation failed; *every* error is listed:
```json
{
  "ok": false,
  "errors": [
    "Missing required column(s): borg_rpe.",
    "Row 7: column 'heart_rate_bpm' has non-numeric value 'abc'."
  ],
  "warnings": []
}
```

---

### `GET /api/csv/sample`
Loads the bundled `sample-data/sample-session.csv`. Same response shape as a successful validate.

---

### `GET /api/csv/template`
Downloads `csv-template.csv` (header + one example row) with `Content-Disposition: attachment`.

---

### `POST /api/csv/export`
Echoes the analyzed rows back as a downloadable CSV with two appended columns: `risk_index` and `engine_explanation`.

- **Body:** `{ "rows": [ ...analyzed row objects... ] }`
- **Response:** `text/csv` attachment `analyzed-session.csv`
- **400** when `rows` is missing or empty.

---

## Sensor data

### `GET /api/sensor-data`
Latest reading. Query parameter selects the source.

| `source` | Behaviour |
| --- | --- |
| `simulation` (default) | latest simulation tick |
| `hardware` | latest ESP32 buffer packet + connection status |

```json
{ "ok": true, "source": "simulation", "running": true, "tick": 412,
  "phase": "fatigue_drift",
  "reading": {
    "timestamp": "2026-12-02 10:15:42", "participant_id": "SIM-P001",
    "session_id": "SIM-SESSION", "heart_rate_bpm": 141.2,
    "hr_signal_quality": 0.94, "motion_intensity": 0.79,
    "activity_state": "heavy_effort", "ambient_temp_c": 24.9,
    "ambient_humidity_pct": 47.2, "skin_temp_c": 29.5,
    "skin_ambient_delta_c": 4.6, "active_duration_min": 61.3,
    "recovery_duration_min": 12.0, "predicted_risk": "Critical",
    "vibration_alert": true, "borg_rpe": null, "simulated": true,
    "phase": "fatigue_drift", "risk_index": 4, "explanation": { "..." : "..." }
  } }
```

---

### `POST /api/sensor-data`
ESP32 push endpoint. Accepts one JSON object; unknown fields are tolerated, missing optional fields become `null`.

```json
{
  "timestamp": "2026-12-02 10:15:42",
  "participant_id": "P001", "session_id": "S001",
  "heart_rate_bpm": 96.4, "hr_signal_quality": 0.91,
  "motion_intensity": 0.34, "activity_state": "light_task",
  "ambient_temp_c": 24.8, "ambient_humidity_pct": 48.0,
  "skin_temp_c": 33.1, "skin_ambient_delta_c": 8.3,
  "active_duration_min": 12.4, "recovery_duration_min": 3.1,
  "predicted_risk": "", "vibration_alert": false, "borg_rpe": null
}
```

Response: `{ "ok": true, "received": { ...packet... } }`
**400** when the body is not a JSON object.

---

## Hardware status

### `GET /api/hardware/status`
```json
{
  "ok": true,
  "status": {
    "mode": "polling", "esp32_ip": "192.168.1.42",
    "last_packet_at": "2026-12-02T10:15:42",
    "last_error": null, "reconnect_attempts": 0,
    "push_packets_received": 0, "buffer_size": 128,
    "seconds_since_packet": 1.2
  },
  "latest": { "...packet..." : "..." }
}
```

### `POST /api/hardware/poll`
Start or stop polling a device.

Start:
```json
{ "ip": "192.168.1.42" }
```
Stop:
```json
{ "action": "stop" }
```
**400** when neither `ip` nor `action=stop` is supplied. Backoff is 2 s doubling to a 30 s cap.

---

## Simulation

### `POST /api/simulation/start`
Starts the 1 Hz engine (idempotent). Returns the latest packet.

### `POST /api/simulation/stop`
Stops the engine thread.

### `GET /api/simulation/status`
`{ "ok": true, "running": true, "tick": 412, "phase": "...", "reading": { ... } }`

### `GET /api/simulation/history?limit=300`
Rolling buffer (capped at 900 rows; `limit` max 900).

---

## Configuration

### `GET /api/thresholds`
Returns the parsed `backend/config/thresholds.json`.

---

## Error conventions

| Status | Meaning |
| --- | --- |
| 200 | success |
| 400 | malformed request body |
| 404 | resource not found |
| 422 | CSV failed validation (all errors listed) |

All error bodies use `{ "ok": false, "errors": ["..."] }`.
