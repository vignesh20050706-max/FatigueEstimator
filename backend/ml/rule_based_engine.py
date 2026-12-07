"""
Rule-based fatigue risk engine.

Scores five weighted domains (heart rate, HRV, motion, thermal, exposure
duration), combines them into a 0-1 score and maps it to the shared 5-level
risk scale. Every threshold is loaded from config/thresholds.json - there are
no magic numbers in this file.

This engine is an EXPERIMENTAL STUDENT PROTOTYPE, not a clinically validated
model. Its output must never be presented as a medical diagnosis.
"""
from __future__ import annotations

import json
from pathlib import Path

from .base_model import BaseFatigueModel, RISK_LEVELS

THRESHOLDS_PATH = Path(__file__).resolve().parent.parent / "config" / "thresholds.json"


def load_thresholds(path: Path = THRESHOLDS_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class RuleBasedFatigueModel(BaseFatigueModel):
    name = "rule_based_v1"
    is_trained = False

    def __init__(self, thresholds: dict | None = None):
        self.t = thresholds or load_thresholds()

    # ---- domain scores -------------------------------------------------
    def _hr_score(self, f: dict) -> tuple[float, str | None]:
        hr = f.get("heart_rate_bpm")
        q = f.get("hr_signal_quality")
        t = self.t["heart_rate"]
        if hr is None or q is None:
            return 0.0, "missing_hr"
        if not (t["min_plausible_bpm"] <= hr <= t["max_plausible_bpm"]):
            return 0.0, "implausible_hr"
        if q < t["signal_quality_floor"]:
            return 0.0, "poor_signal"
        if hr >= t["critical_bpm"]:
            return 1.0, f"critical_hr_{int(hr)}bpm"
        if hr >= t["high_bpm"]:
            return 0.8, f"high_hr_{int(hr)}bpm"
        if hr >= t["elevated_bpm"]:
            return 0.55, f"elevated_hr_{int(hr)}bpm"
        return 0.15, None

    def _hrv_score(self, f: dict) -> tuple[float, str | None]:
        rmssd = f.get("rmssd_ms")
        t = self.t["hrv"]
        if rmssd is None:
            # No HRV available in the source data: neutral score, no penalty.
            return 0.4, None
        if rmssd < t["very_low_rmssd_ms"]:
            return 1.0, f"very_low_hrv_{rmssd:.0f}ms"
        if rmssd < t["low_rmssd_ms"]:
            return 0.7, f"low_hrv_{rmssd:.0f}ms"
        return 0.2, None

    def _motion_score(self, f: dict) -> tuple[float, str | None]:
        m = f.get("motion_intensity")
        t = self.t["motion"]
        if m is None:
            return 0.3, None
        if m >= t["high_intensity"]:
            return 1.0, f"high_motion_{m:.2f}"
        if m >= t["moderate_intensity"]:
            return 0.6, f"moderate_motion_{m:.2f}"
        return 0.15, None

    def _thermal_score(self, f: dict) -> tuple[float, str | None]:
        """
        Thermal strain. Note the physiology: a LARGE skin-ambient gradient means
        the body is dumping heat efficiently (cool room). Strain rises when the
        ambient is hot, when skin surface temperature is elevated (heat storage)
        or when the gradient collapses in warm conditions (impaired heat loss).
        Skin temperature here is a surface measurement only, never core temp.
        """
        delta = f.get("skin_ambient_delta_c")
        amb = f.get("ambient_temp_c")
        hum = f.get("ambient_humidity_pct")
        skin = f.get("skin_temp_c")
        t = self.t["thermal"]
        score = 0.0
        reasons = []
        if amb is not None and amb >= t["ambient_heat_c"]:
            score = max(score, 0.7)
            reasons.append(f"hot_ambient_{amb:.0f}C")
        elif amb is not None and amb >= t["ambient_warm_c"]:
            score = max(score, 0.4)
            reasons.append(f"warm_ambient_{amb:.0f}C")
        if skin is not None and skin >= t["skin_heat_storage_c"]:
            score = max(score, 0.85)
            reasons.append(f"skin_heat_storage_{skin:.1f}C")
        if delta is not None and amb is not None and amb >= t["ambient_warm_c"] and delta <= t["narrow_gradient_c"]:
            score = min(1.0, score + 0.15)
            reasons.append(f"narrow_gradient_{delta:.1f}C")
        if hum is not None and hum >= t["ambient_humidity_high_pct"]:
            score = min(1.0, score + t["humidity_penalty"])
            reasons.append(f"high_humidity_{hum:.0f}pct")
        return score, ", ".join(reasons) if reasons else None

    def _duration_score(self, f: dict) -> tuple[float, str | None]:
        active = f.get("active_duration_min") or 0.0
        recovery = f.get("recovery_duration_min") or 0.0
        t = self.t["durations"]
        if active >= t["severe_active_min"]:
            return 1.0, f"severe_active_{active:.0f}min"
        if active >= t["prolonged_active_min"] and recovery < t["insufficient_recovery_min"]:
            return 0.8, f"prolonged_active_{active:.0f}min_low_recovery"
        if active >= t["prolonged_active_min"]:
            return 0.6, f"prolonged_active_{active:.0f}min"
        return 0.2, None

    # ---- interface -----------------------------------------------------
    def predict(self, features: dict) -> int:
        hr, _ = self._hr_score(features)
        if hr == 0.0 and (features.get("hr_signal_quality") or 0) < self.t["heart_rate"]["signal_quality_floor"]:
            # Cannot judge without a trustworthy cardiac signal.
            return 0
        w = self.t["risk_weights"]
        total = (
            w["hr_score"] * hr
            + w["hrv_score"] * self._hrv_score(features)[0]
            + w["motion_score"] * self._motion_score(features)[0]
            + w["thermal_score"] * self._thermal_score(features)[0]
            + w["duration_score"] * self._duration_score(features)[0]
        )
        bands = self.t["risk_bands"]
        if total < bands["low_max"]:
            return 1
        if total < bands["moderate_max"]:
            return 2
        if total < bands["high_max"]:
            return 3
        return 4

    def explain(self, features: dict) -> dict:
        scores = {
            "heart_rate": self._hr_score(features),
            "hrv": self._hrv_score(features),
            "motion": self._motion_score(features),
            "thermal": self._thermal_score(features),
            "duration": self._duration_score(features),
        }
        w = self.t["risk_weights"]
        weighted = {
            k: round(w[k.replace("heart_rate", "hr_score").replace("hrv", "hrv_score")
                       .replace("motion", "motion_score").replace("thermal", "thermal_score")
                       .replace("duration", "duration_score")] * v[0], 4)
            for k, v in scores.items()
        }
        reasons = [f"{k}: {v[1]}" for k, v in scores.items() if v[1]]
        return {
            "risk_index": self.predict(features),
            "risk_label": RISK_LEVELS[self.predict(features)],
            "domain_scores": {k: round(v[0], 3) for k, v in scores.items()},
            "weighted_contributions": weighted,
            "reasons": reasons,
            "model": self.name,
        }
