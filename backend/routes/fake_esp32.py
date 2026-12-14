import time
import random
from datetime import datetime, timezone
import requests

API_URL = "http://127.0.0.1:5000/api/sensor-data"

def build_packet(step):
    # Cycle through realistic phases every 10 seconds so you can test all badges
    phase = (step // 10) % 5

    amb_temp = round(31.5 + random.uniform(-0.2, 0.4), 1)
    humidity = round(63.0 + random.uniform(-0.5, 0.8), 1)

    if phase == 0:  # Resting / Low
        hr, sig, motion, act = random.randint(68, 75), "Good", round(random.uniform(0.06, 0.14), 2), "Resting"
        skin_temp, risk, vib = round(amb_temp + 1.2, 1), "Low", False
        active_min, rec_min = 0.0, round((step % 10) / 60.0, 2)
    elif phase == 1:  # Moderate activity
        hr, sig, motion, act = random.randint(105, 122), "Good", round(random.uniform(0.45, 0.65), 2), "Moderate"
        skin_temp, risk, vib = round(amb_temp + 1.8, 1), "Moderate", False
        active_min, rec_min = round(step / 60.0, 2), 0.0
    elif phase == 2:  # Noisy PPG / Insufficient Signal
        hr, sig, motion, act = random.choice([45, 185, 192]), "Noisy", round(random.uniform(0.80, 0.95), 2), "High"
        skin_temp, risk, vib = round(amb_temp + 2.0, 1), "Insufficient Signal", False
        active_min, rec_min = round(step / 60.0, 2), 0.0
    elif phase == 3:  # High Exertion
        hr, sig, motion, act = random.randint(135, 148), "Good", round(random.uniform(0.75, 0.88), 2), "High"
        skin_temp, risk, vib = round(amb_temp + 2.3, 1), "High", True
        active_min, rec_min = round(step / 60.0, 2), 0.0
    else:  # Critical Strain
        hr, sig, motion, act = random.randint(154, 166), "Good", round(random.uniform(0.86, 0.96), 2), "High"
        skin_temp, risk, vib = round(amb_temp + 2.6, 1), "Critical", True
        active_min, rec_min = round(step / 60.0, 2), 0.0

    return {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "participant_id": "P-001",
        "session_id": "ESP32-TEST-001",
        "heart_rate_bpm": hr,
        "hr_signal_quality": sig,
        "motion_intensity": motion,
        "activity_state": act,
        "ambient_temp_c": amb_temp,
        "ambient_humidity_pct": humidity,
        "skin_temp_c": skin_temp,
        "skin_ambient_delta_c": round(skin_temp - amb_temp, 2),
        "active_duration_min": active_min,
        "recovery_duration_min": rec_min,
        "predicted_risk": risk,
        "vibration_alert": vib,
        "borg_rpe": None
    }

print(f"Sending fake ESP32 packets to {API_URL} ... Press Ctrl+C to stop.\n")
step = 0

try:
    while True:
        payload = build_packet(step)
        try:
            res = requests.post(API_URL, json=payload, timeout=2)
            print(f"[{step:03d}] HTTP {res.status_code} | HR: {payload['heart_rate_bpm']} | Sig: {payload['hr_signal_quality']} | Risk: {payload['predicted_risk']}")
        except requests.exceptions.ConnectionError:
            print(f"[{step:03d}] Cannot reach Flask server. Is backend/app.py running?")
        step += 1
        time.sleep(1)
except KeyboardInterrupt:
    print("\nStopped fake ESP32 stream.")