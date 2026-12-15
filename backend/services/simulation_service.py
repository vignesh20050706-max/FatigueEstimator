"""
Simulation service: generates realistic synthetic sensor readings once per
second for Mode B (simulated live demo).

Scenario phases (looped): rest -> warm-up -> sustained work -> fatigue drift
-> recovery. Readings use smooth random walks plus small Gaussian noise so
charts animate naturally instead of jumping.
"""
from __future__ import annotations

import random
import threading
import time
from datetime import datetime

from ml.feature_extractor import extract_features
from ml.base_model import BaseFatigueModel
from ml.ml_model import load_active_model

PHASES = [
    {"name": "rest", "duration_s": 25, "hr_base": 68, "motion": 0.08, "skin": 33.0, "ambient": 24.5, "humidity": 48, "activity": "resting"},
    {"name": "warm-up", "duration_s": 25, "hr_base": 92, "motion": 0.35, "skin": 33.4, "ambient": 26.0, "humidity": 52, "activity": "light_task"},
    {"name": "sustained_work", "duration_s": 40, "hr_base": 118, "motion": 0.62, "skin": 34.2, "ambient": 29.5, "humidity": 60, "activity": "manual_handling"},
    {"name": "fatigue_drift", "duration_s": 35, "hr_base": 148, "motion": 0.82, "skin": 36.2, "ambient": 33.5, "humidity": 71, "activity": "heavy_effort"},
    {"name": "recovery", "duration_s": 30, "hr_base": 96, "motion": 0.22, "skin": 34.3, "ambient": 28.0, "humidity": 55, "activity": "light_task"},
]


class SimulationEngine:
    def __init__(self, model: BaseFatigueModel | None = None, seed: int | None = None):
        self.model = model or load_active_model()
        self._seed = seed
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.running = False
        self.max_history = 900
        self._reset_state()

    def _reset_state(self):
        self.rng = random.Random(self._seed)
        self.tick = 0
        self.phase_idx = 0
        self.phase_tick = 0
        self.active_min = 0.0
        self.recovery_min = 0.0
        self.hr = 68.0
        self.motion = 0.08
        self.skin = 33.4
        self.ambient = 24.8
        self.history: list[dict] = []
        self.last_packet: dict | None = None
        self.alert_active = False
        self.alert_cooldown_until = 0.0

    # -- lifecycle -------------------------------------------------------
    def start(self):
        with self.lock:
            if self.running:
                return
            self.running = True
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def stop(self):
        with self.lock:
            self.running = False
            thread = self.thread
        if thread:
            thread.join(timeout=2)
        with self.lock:
            self.thread = None

    def reset(self):
        self.stop()
        with self.lock:
            self._reset_state()

    # -- generation ------------------------------------------------------
    def _current_phase(self) -> dict:
        return PHASES[self.phase_idx]

    def _advance_phase(self):
        self.phase_tick = 0
        self.phase_idx = (self.phase_idx + 1) % len(PHASES)

    def _step(self) -> dict:
        t = self.model.t["simulation"]
        with self.lock:
            phase = self._current_phase()
            if self.phase_tick >= phase["duration_s"]:
                self._advance_phase()
                phase = self._current_phase()

            # Smooth random-walk drift toward the phase target
            self.hr += (phase["hr_base"] - self.hr) * 0.12 + self.rng.gauss(0, t["hr_noise_sd"])
            self.motion += (phase["motion"] - self.motion) * 0.15 + self.rng.gauss(0, t["motion_noise_sd"])
            self.motion = max(0.0, min(1.0, self.motion))
            self.skin += (phase["skin"] - self.skin) * 0.08 + self.rng.gauss(0, t["temp_noise_sd"])
            self.ambient += (phase["ambient"] - self.ambient) * 0.06 + self.rng.gauss(0, 0.04)
            self.ambient = max(16.0, min(40.0, self.ambient))
            skin_delta = round(self.skin - self.ambient, 2)
            quality = max(0.0, min(1.0, self.rng.gauss(t["signal_quality_mean"], 0.05)))

            if phase["name"] in ("rest", "recovery"):
                self.recovery_min += 1 / 60.0
            else:
                self.active_min += 1 / 60.0

            reading = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "participant_id": "SIM-P001",
                "session_id": "SIM-SESSION",
                "heart_rate_bpm": round(self.hr, 1),
                "hr_signal_quality": round(quality, 3),
                "motion_intensity": round(self.motion, 3),
                "activity_state": phase["activity"],
                "ambient_temp_c": round(self.ambient, 2),
                "ambient_humidity_pct": round(phase["humidity"] + self.rng.gauss(0, 1.2), 1),
                "skin_temp_c": round(self.skin, 2),
                "skin_ambient_delta_c": skin_delta,
                "active_duration_min": round(self.active_min, 2),
                "recovery_duration_min": round(self.recovery_min, 2),
                "predicted_risk": None,
                "vibration_alert": False,
                "borg_rpe": None,
                "simulated": True,
                "phase": phase["name"],
            }
            feats = extract_features(reading)
            explanation = self.model.explain(feats)
            reading["predicted_risk"] = explanation["risk_label"]
            reading["risk_index"] = explanation["risk_index"]
            reading["explanation"] = explanation

            # Simulated alert policy (never claims a physical motor fired)
            now = time.time()
            should_alert = reading["predicted_risk"] in self.model.t["alerts"]["vibration_on_risk"]
            if should_alert and now >= self.alert_cooldown_until:
                self.alert_active = True
                self.alert_cooldown_until = now + self.model.t["alerts"]["cooldown_seconds"]
                reading["vibration_alert"] = True
            elif not should_alert:
                self.alert_active = False

            self.tick += 1
            self.phase_tick += 1
            self.last_packet = reading
            self.history.append(reading)
            if len(self.history) > self.max_history:
                self.history.pop(0)
            return reading

    def _loop(self):
        while self.running:
            self._step()
            time.sleep(self.model.t["simulation"]["tick_interval_ms"] / 1000.0)

    # -- queries ---------------------------------------------------------
    def latest(self) -> dict:
        with self.lock:
            if self.last_packet is None:
                return {"running": self.running, "tick": self.tick, "reading": None}
            return {
                "running": self.running,
                "tick": self.tick,
                "phase": self.last_packet["phase"],
                "reading": self.last_packet,
            }

    def get_history(self, limit: int = 300) -> list[dict]:
        with self.lock:
            return list(self.history[-limit:])


# Module-level singleton shared by the API layer
engine = SimulationEngine(seed=42)