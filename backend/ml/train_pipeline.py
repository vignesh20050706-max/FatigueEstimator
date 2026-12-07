"""
Training pipeline template (ML-ready, optional).

Turns a labeled CSV session (16-column schema + optional `risk_label_index`
column with values 0-4) into a scikit-learn RandomForest classifier, saved as
`backend/ml/trained_model.joblib`. Once present, `load_model()` in
rule_based_engine's sibling helper will prefer it over the rule engine.

Usage (from project root, inside the activated venv):
    python backend/ml/train_pipeline.py sample-data/sample-session.csv

NOTE: This is a scaffold for future work. The shipped rule-based engine does
NOT require running this script, and no trained model is bundled.
"""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from feature_extractor import extract_features

FEATURE_KEYS = [
    "heart_rate_bpm", "hr_signal_quality", "motion_intensity",
    "ambient_temp_c", "ambient_humidity_pct", "skin_temp_c",
    "skin_ambient_delta_c", "active_duration_min", "recovery_duration_min",
    "rmssd_ms",
]


def build_dataset(csv_path: Path) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(csv_path)
    if "risk_label_index" not in df.columns:
        raise ValueError(
            "Training CSV must contain a 'risk_label_index' column (0-4). "
            "Generate labels with the rule engine or manual annotation first."
        )
    X, y = [], []
    for _, row in df.iterrows():
        feats = extract_features(row.to_dict())
        X.append([np.nan if feats[k] is None else feats[k] for k in FEATURE_KEYS])
        y.append(int(row["risk_label_index"]))
    return np.array(X, dtype=float), np.array(y, dtype=int)


def train(csv_path: Path, out_path: Path) -> None:
    X, y = build_dataset(csv_path)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    pipe = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
        ("clf", RandomForestClassifier(n_estimators=300, max_depth=8, random_state=42, n_jobs=-1)),
    ])
    pipe.fit(X_tr, y_tr)
    print(classification_report(y_te, pipe.predict(X_te), target_names=None))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipe, "feature_keys": FEATURE_KEYS}, out_path)
    print(f"Saved trained model to {out_path}")


def load_model(path: Path | None = None):
    """Return a trained model dict, or None when no model has been trained yet."""
    p = path or Path(__file__).with_name("trained_model.joblib")
    if not p.exists():
        return None
    return joblib.load(p)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    train(Path(sys.argv[1]), Path(__file__).with_name("trained_model.joblib"))
