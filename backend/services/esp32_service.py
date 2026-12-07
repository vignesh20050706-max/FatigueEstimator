"""
ESP32 hardware link service.

Two integration paths, both local-only:
1. PUSH: the ESP32 POSTs one JSON packet to POST /api/sensor-data (preferred,
   works behind any LAN, no inbound firewall rules on the laptop).
2. POLL: the laptop polls GET /api/sensor-data?hardware=1 which asks the ESP32
   at its configured IP for the latest reading (with reconnect/backoff).

The service keeps a rolling buffer and a connection status object. It is fully
separated from simulation_service so swapping simulated data for real packets
requires zero frontend changes.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from datetime import datetime

MAX_BUFFER = 900


class Esp32Service:
    def __init__(self):
        self.lock = threading.Lock()
        self.buffer: list[dict] = []
        self.status = {
            "mode": "disconnected",  # disconnected | polling | push | error
            "esp32_ip": None,
            "last_packet_at": None,
            "last_error": None,
            "reconnect_attempts": 0,
            "push_packets_received": 0,
        }
        self._poll_thread: threading.Thread | None = None
        self._poll_stop = threading.Event()
        self._backoff_s = 2

    # -- push path -------------------------------------------------------
    def ingest_push(self, packet: dict) -> dict:
        ts = datetime.now().isoformat(timespec="seconds")
        packet = dict(packet)
        packet.setdefault("timestamp", ts)
        packet["received_at"] = ts
        with self.lock:
            self.buffer.append(packet)
            if len(self.buffer) > MAX_BUFFER:
                self.buffer.pop(0)
            self.status.update({
                "mode": "push",
                "last_packet_at": ts,
                "last_error": None,
                "push_packets_received": self.status["push_packets_received"] + 1,
            })
        return packet

    # -- poll path -------------------------------------------------------
    def start_polling(self, esp32_ip: str):
        with self.lock:
            self.status["esp32_ip"] = esp32_ip
            self.status["mode"] = "polling"
            self.status["reconnect_attempts"] = 0
            self._poll_stop.clear()
        if self._poll_thread and self._poll_thread.is_alive():
            return
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

    def stop_polling(self):
        self._poll_stop.set()
        with self.lock:
            if self.status["mode"] != "push":
                self.status["mode"] = "disconnected"
            self.status["last_error"] = None

    def _poll_loop(self):
        while not self._poll_stop.is_set():
            ip = self.status["esp32_ip"]
            url = f"http://{ip}/data"
            try:
                with urllib.request.urlopen(url, timeout=3) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                self.ingest_push(payload.get("reading", payload))
                self._backoff_s = 2
            except Exception as exc:  # network down, wrong IP, ESP32 rebooting
                with self.lock:
                    self.status["mode"] = "error"
                    self.status["last_error"] = f"{type(exc).__name__}: {exc}"
                    self.status["reconnect_attempts"] += 1
                time.sleep(self._backoff_s)
                self._backoff_s = min(30, self._backoff_s * 2)
                continue
            time.sleep(1)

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
