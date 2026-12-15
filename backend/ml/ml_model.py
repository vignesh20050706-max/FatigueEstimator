"""
Trained scikit-learn fatigue model wrapper + automatic model loader.

If `backend/ml/trained_model.joblib` exists, `load_active_model()` loads the
trained RandomForest pipeline wrapped in `MLFatigueModel`. Otherwise it falls
back cleanly to `RuleBasedFatigueModel`.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np

from .base_model import BaseFatigueModel, RISK_LEVELS
from .rule_based_engine import RuleBasedFatigueModel, load_thresholds

MODEL_PATH = Path(__file__).with_name("trained_model.joblib")


class MLFatigueModel(BaseFatigueModel):
    name = "random_forest_v1"
    is_trained = True

    def __init__(self, bundle: dict, thresholds: dict | None = None):
        self.pipeline = bundle["pipeline"]
        self.feature_keys: list[str] = bundle["feature_keys"]
        self.metrics: dict = bundle.get("metrics", {})
        self.t = thresholds or load_thresholds()
        self._rule_helper = RuleBasedFatigueModel(self.t)

    def _has_valid_hr(self, features: dict) -> tuple[bool, str | None]:
        hr_score, reason = self._rule_helper._hr_score(features)
        if hr_score == 0.0:
            return False, reason
        return True, None

    def _vectorize(self, features: dict) -> np.ndarray:
        row = [
            np.nan if features.get(k) is None else float(features[k])
            for k in self.feature_keys
        ]
        return np.array([row], dtype=float)

    def predict(self, features: dict) -> int:
        valid, _ = self._has_valid_hr(features)
        if not valid:
            return 0
        X = self._vectorize(features)
        pred = int(self.pipeline.predict(X)[0])
        return max(0, min(4, pred))

    def explain(self, features: dict) -> dict:
        valid, hr_reason = self._has_valid_hr(features)
        if not valid:
            return {
                "risk_index": 0,
                "risk_label": RISK_LEVELS[0],
                "confidence": 1.0,
                "reasons": [f"heart_rate: {hr_reason}"],
                "model": self.name,
            }

        X = self._vectorize(features)
        pred = max(0, min(4, int(self.pipeline.predict(X)[0])))
        probs = {}
        confidence = None
        if hasattr(self.pipeline, "predict_proba"):
            raw_probs = self.pipeline.predict_proba(X)[0]
            classes = self.pipeline.classes_
            for cls, p in zip(classes, raw_probs):
                probs[RISK_LEVELS[int(cls)]] = round(float(p), 3)
            confidence = round(float(np.max(raw_probs)), 3)

        # Include human-readable physiological cues from the domain thresholds
        rule_exp = self._rule_helper.explain(features)
        reasons = list(rule_exp.get("reasons", []))
        if confidence is not None:
            reasons.insert(0, f"ml_confidence: {int(confidence * 100)}%")

        return {
            "risk_index": pred,
            "risk_label": RISK_LEVELS[pred],
            "confidence": confidence,
            "probabilities": probs,
            "reasons": reasons,
            "model": self.name,
        }


def load_active_model(model_path: Path = MODEL_PATH) -> BaseFatigueModel:
    """Prefer the trained ML model when present; otherwise use the rule engine."""
    if model_path.exists():
        bundle = joblib.load(model_path)
        return MLFatigueModel(bundle)
    return RuleBasedFatigueModel()