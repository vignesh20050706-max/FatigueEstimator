"""
Feature extraction: converts raw sensor readings into the normalized feature
dictionary consumed by the fatigue model. Keeping this step separate means a
trained scikit-learn pipeline can reuse the exact same features later.
"""
from __future__ import annotations


def extract_features(reading: dict) -> dict:
    """
    Normalize one raw sensor reading (CSV row / ESP32 packet / simulation tick)
    into model features. Missing or non-numeric values become None and are
    treated as Insufficient Signal downstream.
    """
    def _num(key):
        v = reading.get(key)
        if v is None or v == "":
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def _text(key, default=""):
        v = reading.get(key)
        return str(v).strip() if v is not None else default

    return {
        "heart_rate_bpm": _num("heart_rate_bpm"),
        "hr_signal_quality": _num("hr_signal_quality"),
        "motion_intensity": _num("motion_intensity"),
        "activity_state": _text("activity_state", "unknown").lower(),
        "ambient_temp_c": _num("ambient_temp_c"),
        "ambient_humidity_pct": _num("ambient_humidity_pct"),
        "skin_temp_c": _num("skin_temp_c"),
        "skin_ambient_delta_c": _num("skin_ambient_delta_c"),
        "active_duration_min": _num("active_duration_min") or 0.0,
        "recovery_duration_min": _num("recovery_duration_min") or 0.0,
        # Optional derived features (None when HRV is not available in this row)
        "rmssd_ms": _num("rmssd_ms"),
        "hr_reserve_ratio": None,
    }
