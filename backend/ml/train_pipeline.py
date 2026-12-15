"""
Training pipeline for the Random Forest fatigue risk classifier.

Reads a labeled CSV (containing sensor columns + `risk_index` or
`risk_label_index` with values 0-4), trains a scikit-learn RandomForest
pipeline, prints the evaluation report, and saves:
  - backend/ml/trained_model.joblib
  - backend/ml/model_metrics.json

Usage (from project root, inside activated venv):
    python backend/ml/train_pipeline.py path/to/training_data.csv
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.feature_extractor import extract_features  # noqa: E402

CANDIDATE_FEATURE_KEYS = [
    "heart_rate_bpm",
    "hr_signal_quality",
    "motion_intensity",
    "ambient_temp_c",
    "ambient_humidity_pct",
    "skin_temp_c",
    "skin_ambient_delta_c",
    "active_duration_min",
    "recovery_duration_min",
    "rmssd_ms",
]


def build_dataset(csv_path: Path) -> tuple[np.ndarray, np.ndarray, list[str]]:
    df = pd.read_csv(csv_path)
    label_col = None
    for col in ("risk_index", "risk_label_index"):
        if col in df.columns:
            label_col = col
            break
    if label_col is None:
        raise ValueError(
            "Training CSV must contain a 'risk_index' or 'risk_label_index' column (0-4)."
        )

    raw_rows, y = [], []
    for _, row in df.iterrows():
        val = row[label_col]
        if pd.isna(val):
            continue
        feats = extract_features(row.to_dict())
        raw_rows.append([np.nan if feats[k] is None else feats[k] for k in CANDIDATE_FEATURE_KEYS])
        y.append(int(val))

    X_all = np.array(raw_rows, dtype=float)
    y_arr = np.array(y, dtype=int)

    # Keep only feature columns that have at least one non-NaN value
    valid_cols = [i for i in range(X_all.shape[1]) if not np.all(np.isnan(X_all[:, i]))]
    feature_keys = [CANDIDATE_FEATURE_KEYS[i] for i in valid_cols]
    return X_all[:, valid_cols], y_arr, feature_keys


def train(csv_path: Path, out_path: Path) -> dict:
    X, y, feature_keys = build_dataset(csv_path)
    unique_classes, counts = np.unique(y, return_counts=True)
    stratify = y if len(unique_classes) > 1 and counts.min() >= 2 else None

    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=stratify
    )
    pipe = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("clf", RandomForestClassifier(
            n_estimators=300,
            max_depth=10,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])
    pipe.fit(X_tr, y_tr)
    y_pred = pipe.predict(X_te)

    acc = round(float(accuracy_score(y_te, y_pred)), 4)
    macro_f1 = round(float(f1_score(y_te, y_pred, average="macro", zero_division=0)), 4)
    report_str = classification_report(y_te, y_pred, zero_division=0)
    print(report_str)

    metrics = {
        "dataset": str(csv_path.name),
        "rows_total": int(len(y)),
        "rows_train": int(len(y_tr)),
        "rows_test": int(len(y_te)),
        "feature_keys": feature_keys,
        "accuracy": acc,
        "macro_f1": macro_f1,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipe, "feature_keys": feature_keys, "metrics": metrics}, out_path)
    metrics_path = out_path.with_name("model_metrics.json")
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print(f"Saved trained model to {out_path} (accuracy={acc}, macro_f1={macro_f1})")
    return metrics


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    train(Path(sys.argv[1]), Path(__file__).with_name("trained_model.joblib"))