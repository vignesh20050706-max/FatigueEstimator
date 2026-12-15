"""
Mock ESP32 HTTP server for local Hardware Link testing.
Exposes GET http://127.0.0.1:8081/data returning one realistic JSON sensor
packet per poll, cycling through all 5 fatigue risk levels.

Usage:
    python mock_esp32_server.py
Then in the dashboard -> Hardware Link -> Poll a device, enter:
    127.0.0.1:8081
and click Connect.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime
import json
import random
import time

HOST = "127.0.0.1"
PORT = 8081
START_TIME = time.time()


def build_packet() -> dict:
    elapsed = int(time.time() - START_TIME)
    phase = (elapsed // 10) % 5  # switches phase every 10 seconds

    if phase == 0:  # Low (Resting)
        hr, q, motion, act = random.uniform(67, 74), 0.94, random.uniform(0.05, 0.14), "resting"
        amb, hum, skin = 24.5, 50.0, 33.1
        active_min, rec_min = 0.0, round((elapsed % 10) / 60.0, 2)
    elif phase == 1:  # Moderate
        hr, q, motion, act = random.uniform(106, 120), 0.92, random.uniform(0.45, 0.62), "light_task"
        amb, hum, skin = 28.5, 58.0, 34.0
        active_min, rec_min = round(elapsed / 60.0, 2), 0.0
    elif phase == 2:  # Insufficient Signal (noisy PPG)
        hr, q, motion, act = random.choice([45.0, 188.0]), 0.30, random.uniform(0.80, 0.95), "manual_handling"
        amb, hum, skin = 30.0, 62.0, 34.8
        active_min, rec_min = round(elapsed / 60.0, 2), 0.0
    elif phase == 3:  # High
        hr, q, motion, act = random.uniform(136, 148), 0.91, random.uniform(0.76, 0.88), "manual_handling"
        amb, hum, skin = 31.5, 68.0, 35.8
        active_min, rec_min = 48.0, 0.0
    else:  # Critical
        hr, q, motion, act = random.uniform(160, 170), 0.93, random.uniform(0.86, 0.96), "heavy_effort"
        amb, hum, skin = 33.5, 74.0, 36.8
        active_min, rec_min = 65.0, 0.0

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "participant_id": "P001",
        "session_id": "MOCK-ESP32-001",
        "heart_rate_bpm": round(hr, 1),
        "hr_signal_quality": round(q, 2),
        "motion_intensity": round(motion, 2),
        "activity_state": act,
        "ambient_temp_c": round(amb + random.uniform(-0.2, 0.2), 1),
        "ambient_humidity_pct": round(hum + random.uniform(-0.5, 0.5), 1),
        "skin_temp_c": round(skin + random.uniform(-0.1, 0.1), 1),
        "skin_ambient_delta_c": round(skin - amb, 2),
        "active_duration_min": active_min,
        "recovery_duration_min": rec_min,
        "predicted_risk": "",
        "vibration_alert": False,
        "borg_rpe": None,
    }


class MockEsp32Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/data":
            body = json.dumps(build_packet()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        print(f"[MOCK ESP32] {self.address_string()} - {fmt % args}")


if __name__ == "__main__":
    print(f"Mock ESP32 server running at http://{HOST}:{PORT}/data (Ctrl+C to stop)")
    HTTPServer((HOST, PORT), MockEsp32Handler).serve_forever()