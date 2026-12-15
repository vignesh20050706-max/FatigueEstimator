"""
Convert raw UCI PAMAP2 .dat files into a 1 Hz labeled CSV for train_pipeline.py.

Uses the arm/hand IMU (±16g 3D accelerometer + skin temperature) and heart rate
monitor from PAMAP2 so the features align with upper-arm wearable placement.

Usage (from project root, inside activated venv):
    py backend/ml/prepare_pamap2.py D:\\Downloads\\PAMAP2_Dataset D:\\Downloads\\pamap2_training.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

# PAMAP2 activityID -> (activity_state label, is_active, base_exertion_tier)
ACTIVITY_MAP = {
    1: ("resting", False, 1),       # lying
    2: ("resting", False, 1),       # sitting
    3: ("resting", False, 1),       # standing
    4: ("walking", True, 2),        # walking
    5: ("vigorous", True, 4),       # running
    6: ("vigorous", True, 3),       # cycling
    7: ("vigorous", True, 3),       # Nordic walking
    9: ("resting", False, 1),       # watching TV
    10: ("resting", False, 1),      # computer work
    11: ("resting", False, 1),      # car driving
    12: ("vigorous", True, 3),      # ascending stairs
    13: ("moderate", True, 2),      # descending stairs
    16: ("moderate", True, 2),      # vacuum cleaning
    17: ("moderate", True, 2),      # ironing
    18: ("resting", False, 1),      # folding laundry
    19: ("moderate", True, 2),      # house cleaning
    20: ("vigorous", True, 4),      # playing soccer
    24: ("vigorous", True, 4),      # rope jumping
}


def compute_risk_index(hr: float, motion: float, active_min: float, base_tier: int) -> int:
    """Derive 1-4 fatigue risk class from real HR, arm motion, duration, and PAMAP2 exertion tier."""
    # Critical (4): peak cardiovascular load or sustained high-exertion activity
    if hr >= 155 or (base_tier == 4 and hr >= 145) or (hr >= 145 and active_min >= 15):
        return 4
    # High (3): elevated cardiovascular strain or vigorous activity
    if hr >= 130 or (base_tier >= 3 and hr >= 115) or (hr >= 120 and active_min >= 12):
        return 3
    # Moderate (2): sustained light/moderate physical work or mild HR elevation
    if hr >= 105 or base_tier == 2 or motion >= 0.28:
        return 2
    # Low (1): resting / low-load state
    return 1


def process_dat_file(dat_path: Path) -> list[dict]:
    """Read one PAMAP2 subject .dat file and aggregate into 1-second rows."""
    cols = [0, 1, 2, 3, 4, 5, 6]
    names = ["timestamp", "activity_id", "hr", "hand_temp", "ax", "ay", "az"]
    df = pd.read_csv(dat_path, sep=r"\s+", header=None, usecols=cols, names=names)

    # PAMAP2 HR is sampled at ~9 Hz while IMU is 100 Hz; forward/back-fill HR within session
    df["hr"] = df["hr"].ffill().bfill()
    df["hand_temp"] = df["hand_temp"].ffill().bfill()

    # Drop transient segments (activityID == 0) and rows missing core sensors
    df = df[df["activity_id"].isin(ACTIVITY_MAP.keys())].dropna(
        subset=["timestamp", "hr", "ax", "ay", "az"]
    )
    if df.empty:
        return []

    # Dynamic arm acceleration magnitude (subtracting 1g = 9.81 m/s^2)
    acc_mag = np.sqrt(df["ax"] ** 2 + df["ay"] ** 2 + df["az"] ** 2)
    df["dyn_acc"] = np.abs(acc_mag - 9.81)
    df["sec"] = df["timestamp"].astype(int)

    grouped = (
        df.groupby("sec", sort=True)
        .agg(
            activity_id=("activity_id", "first"),
            hr=("hr", "mean"),
            hand_temp=("hand_temp", "mean"),
            dyn_acc=("dyn_acc", "mean"),
        )
        .reset_index()
    )

    subject_id = dat_path.stem
    active_min = 0.0
    recovery_min = 0.0
    rows: list[dict] = []

    for r in grouped.itertuples(index=False):
        act_id = int(r.activity_id)
        activity_state, is_active, base_tier = ACTIVITY_MAP[act_id]
        hr = round(float(r.hr), 1)
        if hr < 35 or hr > 215:
            continue

        motion = round(float(np.clip(r.dyn_acc / 12.0, 0.0, 1.0)), 3)
        skin_temp = round(float(r.hand_temp), 2) if pd.notna(r.hand_temp) else None

        if is_active or motion >= 0.20:
            active_min += 1.0 / 60.0
            recovery_min = 0.0
        else:
            recovery_min += 1.0 / 60.0
            active_min = max(0.0, active_min - 1.0 / 60.0)

        risk_idx = compute_risk_index(hr, motion, active_min, base_tier)
        rows.append({
            "participant_id": subject_id,
            "heart_rate_bpm": hr,
            "hr_signal_quality": 1.0,
            "motion_intensity": motion,
            "activity_state": activity_state,
            "skin_temp_c": skin_temp,
            "active_duration_min": round(active_min, 2),
            "recovery_duration_min": round(recovery_min, 2),
            "risk_index": risk_idx,
        })

    return rows


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    pamap2_dir = Path(sys.argv[1])
    out_csv = Path(sys.argv[2])
    dat_files = sorted(pamap2_dir.rglob("*.dat"))
    if not dat_files:
        raise FileNotFoundError(f"No .dat files found under {pamap2_dir}")

    all_rows: list[dict] = []
    for f in dat_files:
        print(f"Processing {f.name}...")
        all_rows.extend(process_dat_file(f))

    out_df = pd.DataFrame(all_rows)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False)

    print(f"\nSaved {len(out_df):,} rows to {out_csv}")
    print("Class distribution (risk_index):")
    print(out_df["risk_index"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()