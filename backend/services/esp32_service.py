"""
ESP32 hardware link service (works with both a real ESP32-WROOM-32 and
local mock scripts like fake_esp32.py).

Two local-only integration paths:
1. PUSH: device/script POSTs one JSON packet to POST /api/sensor-data.
2. POLL: laptop polls http://<ip[:port]>/data with exponential backoff.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from datetime import datetime

from ml.feature_extractor import extract_features
from ml.base_model import BaseFatigueModel
from ml.ml_model import load_active_model

MAX_BUFFER = 900

_LOCAL_HOST_RE = re.compile(
    r"^(localhost"
    r"|127\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})"
    r"(:\d{1,5})?$"
)

_QUALITY_LABELS = {
    "good": 0.92,
    "ok": 0.85,
    "fair": 0.70,
    "moderate": 0.70,
    "noisy": 0.30,
    "poor": 0.25,
    "bad": 0.15,
}


def is_valid_local_host(host: str) -> bool:
    return bool(_LOCAL_HOST_RE.match(host.strip()))


def _normalize_quality(val):
    if isinstance(val, str):
        key = val.strip().lower()
        if key in _QUALITY_LABELS:
            return _QUALITY_LABELS[key]
    return val


class Esp32Service:
    def __init__(self, model: BaseFatigueModel | None = None):
        self.model = model or load_active_model()
        self.lock = threading.Lock()
        self.buffer: list[dict] = []
        self.status = {
            "mode": "disconnected",  # disconnected | polling | push | error
            "esp32_ip": None,
            "last_packet_at": None,
            "last_error": None,
            "reconnect_attempts": 0,
            "push_packets_received": 0,
            "poll_packets_received": 0,
        }
        self._poll_thread: threading.Thread | None = None
        self._poll_stop = threading.Event()
        self._backoff_s = 2
        self._alert_cooldown_until = 0.0

    # -- scoring & ingestion ---------------------------------------------
    def _score_packet(self, packet: dict) -> dict:
        ts = datetime.now().isoformat(timespec="seconds")
        scored = dict(packet)
        scored.setdefault("timestamp", ts)
        scored["received_at"] = ts

        if "hr_signal_quality" in scored:
            scored["hr_signal_quality"] = _normalize_quality(scored["hr_signal_quality"])

        feats = extract_features(scored)
        explanation = self.model.explain(feats)
        scored["predicted_risk"] = explanation["risk_label"]
        scored["risk_index"] = explanation["risk_index"]
        scored["explanation"] = explanation

        now = time.time()
        should_alert = scored["predicted_risk"] in self.model.t["alerts"]["vibration_on_risk"]
        if should_alert and now >= self._alert_cooldown_until:
            self._alert_cooldown_until = now + self.model.t["alerts"]["cooldown_seconds"]
            scored["vibration_alert"] = True
        else:
            scored["vibration_alert"] = False

        return scored

    def _record_packet(self, raw_packet: dict, source_mode: str) -> dict:
        packet = self._score_packet(raw_packet)
        with self.lock:
            self.buffer.append(packet)
            if len(self.buffer) > MAX_BUFFER:
                self.buffer.pop(0)
            self.status["last_packet_at"] = packet["received_at"]
            self.status["last_error"] = None
            if source_mode == "push":
                self.status["mode"] = "push"
                self.status["push_packets_received"] += 1
            else:
                self.status["mode"] = "polling"
                self.status["poll_packets_received"] += 1
        return packet

    def ingest_push(self, packet: dict) -> dict:
        return self._record_packet(packet, source_mode="push")

    # -- poll path -------------------------------------------------------
    def start_polling(self, esp32_ip: str):
        host = esp32_ip.strip()
        if not is_valid_local_host(host):
            raise ValueError("Host must be localhost, 127.x.x.x, or a private LAN IP (optional :port).")
        with self.lock:
            self.status["esp32_ip"] = host
            self.status["mode"] = "polling"
            self.status["last_error"] = None
            self.status["reconnect_attempts"] = 0
            self._backoff_s = 2
            self._poll_stop.clear()
            already_alive = self._poll_thread is not None and self._poll_thread.is_alive()
        if already_alive:
            return
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

    def stop_polling(self):
        self._poll_stop.set()
        with self.lock:
            if self.status["mode"] in ("polling", "error"):
                self.status["mode"] = "disconnected"
            self.status["last_error"] = None

    def clear(self):
        self.stop_polling()
        with self.lock:
            self.buffer.clear()
            self._alert_cooldown_until = 0.0
            self.status.update({
                "mode": "disconnected",
                "esp32_ip": None,
                "last_packet_at": None,
                "last_error": None,
                "reconnect_attempts": 0,
                "push_packets_received": 0,
                "poll_packets_received": 0,
            })

    def _poll_loop(self):
        while not self._poll_stop.is_set():
            with self.lock:
                ip = self.status["esp32_ip"]
            if not ip:
                break
            url = f"http://{ip}/data"
            try:
                with urllib.request.urlopen(url, timeout=3) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                self._record_packet(payload.get("reading", payload), source_mode="polling")
                self._backoff_s = 2
            except Exception as exc:
                with self.lock:
                    if self._poll_stop.is_set():
                        break
                    self.status["mode"] = "error"
                    self.status["last_error"] = f"{type(exc).__name__}: {exc}"
                    self.status["reconnect_attempts"] += 1
                self._poll_stop.wait(self._backoff_s)
                self._backoff_s = min(30, self._backoff_s * 2)
                continue
            self._poll_stop.wait(1)

    # -- queries ---------------------------------------------------------
    def latest(self) -> dict | None:
        with self.lock:
            return self.buffer[-1] if self.buffer else None

    def get_status(self) -> dict:
        with self.lock:
            st = dict(self.status)
            st["buffer_size"] = len(self.buffer)
            if st["last_packet_at"]:
                try:
                    last = datetime.fromisoformat(st["last_packet_at"])
                    st["seconds_since_packet"] = round((datetime.now() - last).total_seconds(), 1)
                except ValueError:
                    pass
            return st

    def get_history(self, limit: int = 300) -> list[dict]:
        with self.lock:
            return list(self.buffer[-limit:])


esp32_service = Esp32Service()