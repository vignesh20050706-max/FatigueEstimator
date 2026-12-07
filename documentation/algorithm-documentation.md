# Algorithm Documentation — Fatigue Risk Engine v1

**Status: experimental heuristic. Not clinically validated.** The engine produces a 5-level risk label plus human-readable reasons. It is deliberately transparent and configurable so it can be inspected, critiqued and replaced by a trained model later.

---

## 1. Risk scale (shared contract)

| Index | Label | Meaning |
| --- | --- | --- |
| 0 | Insufficient Signal | HR signal quality below floor (default 0.6) or implausible HR — do not judge |
| 1 | Low | normal working range |
| 2 | Moderate | elevated load |
| 3 | High | significant strain |
| 4 | Critical | severe strain |

## 2. Features

`feature_extractor.extract_features(reading)` normalizes one raw reading into:

`heart_rate_bpm, hr_signal_quality, motion_intensity, activity_state, ambient_temp_c, ambient_humidity_pct, skin_temp_c, skin_ambient_delta_c, active_duration_min, recovery_duration_min, rmssd_ms (optional)`

Missing values become `None` and flow through as "no penalty" or "insufficient signal".

## 3. Domain scores

Each domain returns a score in [0, 1] plus a reason string.

### 3.1 Heart rate (weight 0.35)
| Condition | Score |
| --- | --- |
| missing HR or quality | 0 (and overall → Insufficient Signal) |
| HR outside 30–220 bpm | 0 (implausible) |
| quality < 0.6 | 0 (poor signal) |
| HR ≥ 160 | 1.0 |
| HR ≥ 130 | 0.8 |
| HR ≥ 100 | 0.55 |
| otherwise | 0.15 |

### 3.2 HRV (weight 0.15)
| Condition | Score |
| --- | --- |
| RMSSD missing | 0.4 (neutral) |
| RMSSD < 12 ms | 1.0 |
| RMSSD < 20 ms | 0.7 |
| otherwise | 0.2 |

The bundled CSV schema has no RMSSD column, so this domain is neutral unless you add one.

### 3.3 Motion (weight 0.15)
| Condition | Score |
| --- | --- |
| motion ≥ 0.75 | 1.0 |
| motion ≥ 0.45 | 0.6 |
| missing | 0.3 |
| otherwise | 0.15 |

### 3.4 Thermal (weight 0.15)
Thermal strain rises when the environment is hot, when skin surface temperature is elevated (heat storage), or when the skin–ambient gradient collapses in warm conditions (impaired heat loss). Note: a *large* gradient means the body is dumping heat efficiently — it is not itself a strain marker.

| Condition | Effect |
| --- | --- |
| ambient ≥ 32 °C | score → max(score, 0.7) |
| ambient ≥ 28 °C | score → max(score, 0.4) |
| skin surface ≥ 36.5 °C | score → max(score, 0.85) |
| ambient ≥ 28 °C and ΔT ≤ 1.5 °C | +0.15 (narrow gradient, impaired heat loss) |
| humidity ≥ 70 % | +0.15 (capped at 1.0) |

Skin temperature is a *surface* measurement and is never used as a core-temperature estimate.

### 3.5 Exposure duration (weight 0.20)
| Condition | Score |
| --- | --- |
| active ≥ 90 min | 1.0 |
| active ≥ 45 min and recovery < 5 min | 0.8 |
| active ≥ 45 min | 0.6 |
| otherwise | 0.2 |

## 4. Combination

```
score = 0.35·HR + 0.15·HRV + 0.15·Motion + 0.15·Thermal + 0.20·Duration
```

Band mapping: `< 0.20 Low`, `< 0.45 Moderate`, `< 0.70 High`, else `Critical`.
If HR signal quality is below the floor, the row is classified **Insufficient Signal** regardless of the weighted score — the engine refuses to judge on bad cardiac data.

All numbers live in `backend/config/thresholds.json`; nothing is hard-coded in the engine.

## 5. Explanation output

`explain()` returns per-domain scores, weighted contributions and reason strings (e.g. `high_hr_142bpm`, `prolonged_active_67min_low_recovery`). Mode A exposes these in the export; Mode B shows the dominant reasons under the risk KPI.

## 6. Borg RPE (6–20)

RPE is the participant's *perceived* exertion, captured manually. The system:
- plots it as an overlay on the risk chart,
- reports coverage (`reported / total` rows),
- **never auto-fills, imputes or fabricates missing RPE values**.

Missing RPE is displayed as `missing` in the inspector and excluded from the mean.

## 7. Known limitations

- Thresholds are heuristic starting points, not clinically derived cut-offs.
- HRV domain is neutral in the default schema (no RMSSD column).
- No personalization (age, resting HR, fitness level).
- Motion intensity depends on sensor placement and normalization.
- A rule engine cannot capture complex physiological interactions — hence the ML-ready interface.

## 8. Upgrading to a trained model

1. Produce labeled data (rule-engine labels or expert annotation) with a `risk_label_index` column (0–4).
2. Run `python backend/ml/train_pipeline.py <labeled.csv>` → writes `backend/ml/trained_model.joblib`.
3. Implement a model class with `predict(features) -> int` and `explain(features) -> dict`, loading the joblib pipeline.
4. Instantiate it in `routes/api_routes.py` in place of `RuleBasedFatigueModel`. No other layer changes.

Document any trained model's validation (hold-out set, class balance, confusion matrix) before drawing conclusions from it — and keep the experimental-prototype wording regardless.
