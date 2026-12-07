# Testing Guide

End-to-end verification for the prototype. Run these after any change to the backend or frontend.

---

## 1. Environment checks

- [ ] `python backend/app.py` starts without errors and prints the banner.
- [ ] `http://127.0.0.1:5000` loads the dashboard (Mode A active).
- [ ] Browser DevTools → Console shows **zero errors**; Network tab shows only same-origin requests (no CDN, no external hosts).
- [ ] Disconnect from the internet and reload — the page, styles, scripts and Chart.js still load from local files.

## 2. CSV validation (Mode A)

| Test | Input | Expected |
| --- | --- | --- |
| Valid upload | `sample-data/sample-session.csv` | green validation box, 540 rows, 4 charts, KPI cards populated |
| Sample button | *Load sample session* | same result without a file dialog |
| Template download | *CSV template* | downloads `csv-template.csv` with the exact 16-column header |
| Missing column | delete `borg_rpe` from a copy | red box: `Missing required column(s): borg_rpe.` |
| Extra column | append `notes` | red box listing the unexpected column |
| Wrong order | swap two columns | red box: columns out of order, correct order listed |
| Empty file | 0-byte `.csv` | `The uploaded file is empty.` |
| Header only | header row, no data | `The file contains a header but zero data rows.` |
| Corrupted value | `heart_rate_bpm = abc` on one row | error names the row and column |
| Bad timestamp | `timestamp = 15/01/2026 25:99` | error names the row |
| Short row | 14 fields on one line | `expected 16 fields, found 14` |
| Multiple errors | several of the above in one file | **all** errors listed, not just the first |
| 500+ rows | the sample (540) | smooth render, inspector capped at 200 visible rows |

## 3. Risk engine coverage

Verify all five levels appear somewhere in the sample (or craft rows to force them):

- [ ] **Insufficient Signal** — rows with `hr_signal_quality < 0.6` (sample has dropout patches around rows 250–258 and 388–392).
- [ ] **Low** — resting rows.
- [ ] **Moderate** — warm-up rows.
- [ ] **High** — sustained-work rows.
- [ ] **Critical** — fatigue-drift rows (HR ≈ 145, high motion, large ΔT).

Check the risk filter dropdown: each level filters the inspector correctly and the row highlight colour matches the palette.

## 4. Missing Borg RPE

- [ ] Rows with empty `borg_rpe` display `missing` in the inspector.
- [ ] KPI shows RPE coverage (e.g. `502 / 540`), and the mean excludes missing values.
- [ ] No RPE value is invented anywhere in the UI, export, or API.

## 5. Export

- [ ] *Export annotated CSV* downloads `analyzed-session.csv`.
- [ ] The file keeps the original 16 columns in order, then appends `risk_index` and `engine_explanation`.
- [ ] Re-uploading the exported file passes validation (engine outputs in `predicted_risk`/`vibration_alert` are ignored by the engine).

## 6. Mode B — simulated live demo

- [ ] *Start simulation* flips the status pill to **Running**, KPI values begin updating.
- [ ] Ticks arrive roughly once per second; charts scroll smoothly without flicker (`update('none')`).
- [ ] Phases progress: rest → warm-up → sustained work → fatigue drift → recovery.
- [ ] During High/Critical the orange **Simulated Alert** banner appears, explicitly saying no physical device is driven.
- [ ] *Stop* freezes the stream; *Start* resumes.
- [ ] Long run (10+ minutes): no memory growth in the page, buffer capped at 900 rows server-side.

## 7. Hardware Link tab

- [ ] Default state: pill **Disconnected**, mode `disconnected`, dashes for IP/last packet.
- [ ] Press **Connect** with an empty IP → validation prompt, no crash.
- [ ] Connect to an unreachable IP (e.g. `10.255.255.1`) → mode becomes `error`, `reconnect_attempts` climbs, last error populated; backoff is visible in the timing.
- [ ] `POST /api/sensor-data` with a JSON packet (curl/Postman) → mode becomes `push`, packet count increments, packet preview renders.
- [ ] `GET /api/hardware/status` reflects the same state.

## 8. Cross-cutting

- [ ] Mode switching (A → B → Hardware → A) preserves state per tab and never duplicates charts.
- [ ] Responsive: 1440 px, 1024 px, 768 px, 390 px — charts stack to one column, no horizontal scroll, KPI grid reflows.
- [ ] Browser console stays clean during a 5-minute simulation run.
- [ ] Server restart while a simulation runs → engine restarts cleanly (no stale thread).

## 9. Automated smoke test

From the project root (with the venv active and the server running):

```bash
curl -s http://127.0.0.1:5000/api/health
curl -s http://127.0.0.1:5000/api/csv/sample | python -c "import sys,json;d=json.load(sys.stdin);print(d['row_count'], d['summary']['risk_counts'])"
curl -s -X POST http://127.0.0.1:5000/api/simulation/start
curl -s http://127.0.0.1:5000/api/simulation/status
curl -s -X POST http://127.0.0.1:5000/api/sensor-data -H "Content-Type: application/json" -d "{\"heart_rate_bpm\":96.4,\"hr_signal_quality\":0.91,\"motion_intensity\":0.34,\"activity_state\":\"light_task\",\"ambient_temp_c\":24.8,\"ambient_humidity_pct\":48.0,\"skin_temp_c\":33.1,\"skin_ambient_delta_c\":8.3,\"active_duration_min\":12.4,\"recovery_duration_min\":3.1,\"participant_id\":\"P001\",\"session_id\":\"S001\"}"
curl -s http://127.0.0.1:5000/api/hardware/status
```

Each call must return `"ok": true` with the documented shape.

## 10. Acceptance summary

The build passes when: every validation case behaves as listed, all five risk levels are reachable, missing RPE is never fabricated, Mode B runs for 10+ minutes cleanly, the hardware endpoints report status correctly, and the whole application works with networking disabled.
