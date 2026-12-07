"""
CSV ingestion service: strict 16-column schema validation, parsing,
re-analysis through the fatigue engine, and export.

Schema (exact order, exact names - never renamed/reordered/dropped):
timestamp,participant_id,session_id,heart_rate_bpm,hr_signal_quality,
motion_intensity,activity_state,ambient_temp_c,ambient_humidity_pct,
skin_temp_c,skin_ambient_delta_c,active_duration_min,recovery_duration_min,
predicted_risk,vibration_alert,borg_rpe
"""
from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path

import pandas as pd

from ml.feature_extractor import extract_features
from ml.rule_based_engine import RuleBasedFatigueModel

REQUIRED_COLUMNS = [
    "timestamp", "participant_id", "session_id", "heart_rate_bpm",
    "hr_signal_quality", "motion_intensity", "activity_state",
    "ambient_temp_c", "ambient_humidity_pct", "skin_temp_c",
    "skin_ambient_delta_c", "active_duration_min", "recovery_duration_min",
    "predicted_risk", "vibration_alert", "borg_rpe",
]

NUMERIC_COLUMNS = [
    "heart_rate_bpm", "hr_signal_quality", "motion_intensity",
    "ambient_temp_c", "ambient_humidity_pct", "skin_temp_c",
    "skin_ambient_delta_c", "active_duration_min", "recovery_duration_min",
    "borg_rpe",
]

RISK_LEVELS = ["Insufficient Signal", "Low", "Moderate", "High", "Critical"]
MAX_VALIDATION_ERRORS = 20

SAMPLE_DIR = Path(__file__).resolve().parent.parent.parent / "sample-data"


class CsvValidationError(Exception):
    def __init__(self, errors: list[str], warnings: list[str] | None = None):
        super().__init__("; ".join(errors))
        self.errors = errors
        self.warnings = warnings or []


def _parse_timestamp(value) -> datetime | None:
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        return pd.to_datetime(s).to_pydatetime()
    except Exception:
        return None


def validate_and_parse(file_bytes: bytes, filename: str = "upload.csv") -> dict:
    """
    Full validation pass. Returns {ok, errors, warnings, records}.
    Collects validation issues into CsvValidationError (capped at 20).
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not file_bytes or len(file_bytes.strip()) == 0:
        raise CsvValidationError(["The uploaded file is empty."])

    raw = file_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(raw))
    try:
        header = next(reader)
    except StopIteration:
        raise CsvValidationError(["The uploaded file has no header row."])

    header = [h.strip() for h in header]
    if header != REQUIRED_COLUMNS:
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        extra = [c for c in header if c not in REQUIRED_COLUMNS]
        if missing:
            errors.append(f"Missing required column(s): {', '.join(missing)}.")
        if extra:
            errors.append(f"Unexpected column(s) not in schema: {', '.join(extra)}.")
        if not missing and not extra:
            errors.append(
                "Columns are present but out of order. The exact 16-column order is required: "
                + ", ".join(REQUIRED_COLUMNS)
            )
        raise CsvValidationError(errors)

    rows = list(reader)
    if not rows:
        raise CsvValidationError(["The file contains a header but zero data rows."])

    records: list[dict] = []
    truncated = False
    for i, row in enumerate(rows, start=2):  # 1-based including header
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != 16:
            errors.append(f"Row {i}: expected 16 fields, found {len(row)}.")
            if len(errors) >= MAX_VALIDATION_ERRORS:
                truncated = True
                break
            continue
        rec = dict(zip(REQUIRED_COLUMNS, [c.strip() for c in row]))
        ts = _parse_timestamp(rec["timestamp"])
        if ts is None:
            errors.append(f"Row {i}: unparseable timestamp '{rec['timestamp']}'.")
            if len(errors) >= MAX_VALIDATION_ERRORS:
                truncated = True
                break
            continue
        rec["_ts"] = ts
        for col in NUMERIC_COLUMNS:
            val = rec[col]
            if val == "":
                rec[col] = None
                continue
            try:
                rec[col] = float(val)
            except ValueError:
                errors.append(f"Row {i}: column '{col}' has non-numeric value '{val}'.")
                rec[col] = None
                if len(errors) >= MAX_VALIDATION_ERRORS:
                    truncated = True
                    break
        if truncated:
            break
        records.append(rec)

    if truncated:
        errors.append(f"Too many validation errors; truncated at {MAX_VALIDATION_ERRORS}.")

    if errors:
        raise CsvValidationError(errors, warnings)

    if not records:
        raise CsvValidationError(["The file contains no non-empty data rows."])

    # Warnings (non-blocking quality notes)
    if any(r["borg_rpe"] is None for r in records):
        warnings.append("Some rows have a missing Borg RPE. Missing values are never auto-filled.")
    noisy = sum(1 for r in records if (r["hr_signal_quality"] or 0) < 0.6)
    if noisy:
        warnings.append(f"{noisy} row(s) have low HR signal quality (<0.6) and will be flagged Insufficient Signal.")

    return {"ok": True, "errors": [], "warnings": warnings, "records": records}


def analyze_records(records: list[dict], model: RuleBasedFatigueModel | None = None) -> list[dict]:
    """Re-score every row with the fatigue engine; keep original labels for comparison."""
    model = model or RuleBasedFatigueModel()
    out = []
    for rec in records:
        feats = extract_features(rec)
        explanation = model.explain(feats)
        out.append({
            **{k: rec.get(k) for k in REQUIRED_COLUMNS},
            "timestamp_iso": rec["_ts"].isoformat(),
            "risk_index": explanation["risk_index"],
            "risk_label": explanation["risk_label"],
            "engine_explanation": explanation,
        })
    return out


def compute_summary(rows: list[dict]) -> dict:
    counts = {lvl: 0 for lvl in RISK_LEVELS}
    for r in rows:
        label = r.get("risk_label", "Insufficient Signal")
        if label in counts:
            counts[label] += 1
    hrs = [r["heart_rate_bpm"] for r in rows if r.get("heart_rate_bpm") is not None]
    rpes = [r["borg_rpe"] for r in rows if r.get("borg_rpe") is not None]
    deltas = [r["skin_ambient_delta_c"] for r in rows if r.get("skin_ambient_delta_c") is not None]
    return {
        "total_rows": len(rows),
        "risk_counts": counts,
        "hr_min": round(min(hrs), 1) if hrs else None,
        "hr_max": round(max(hrs), 1) if hrs else None,
        "hr_mean": round(sum(hrs) / len(hrs), 1) if hrs else None,
        "rpe_count": len(rpes),
        "rpe_missing": len(rows) - len(rpes),
        "rpe_mean": round(sum(rpes) / len(rpes), 1) if rpes else None,
        "skin_delta_mean": round(sum(deltas) / len(deltas), 2) if deltas else None,
    }


def export_csv(rows: list[dict]) -> str:
    """Export analyzed rows with the original 16 columns plus engine outputs appended."""
    cols = REQUIRED_COLUMNS + ["risk_index", "risk_label", "engine_explanation"]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        exp = r.get("engine_explanation")
        if isinstance(exp, dict):
            reasons_text = "; ".join(exp.get("reasons", []))
        elif isinstance(exp, str):
            reasons_text = exp
        else:
            reasons_text = ""
        writer.writerow({**r, "engine_explanation": reasons_text})
    return buf.getvalue()


def load_sample(name: str = "sample-session.csv") -> bytes:
    path = SAMPLE_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Sample file not found: {path}")
    return path.read_bytes()


def template_csv() -> str:
    """Return the 16-column template so users know the exact schema."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(REQUIRED_COLUMNS)
    writer.writerow([
        "2026-01-15 09:00:00", "P001", "S001", "72", "0.95", "0.12", "resting",
        "24.5", "48", "33.1", "8.6", "0", "0", "", "", "",
    ])
    return buf.getvalue()