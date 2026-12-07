# Hardware Integration — ESP32-WROOM-32

**Target board: ESP32-WROOM-32 (DevKit V1, 30-pin).** This is the only board this build targets.

> The Hardware Link tab shows connection status and packets only. **No physical vibration motor is driven by the web application.** The firmware template keeps the motor pin LOW by default.

---

## 1. Bill of materials

| Part | Purpose | Interface |
| --- | --- | --- |
| ESP32-WROOM-32 DevKit V1 | microcontroller + Wi-Fi | — |
| MAX30102 | heart rate + PPG signal quality | I2C `0x57`, SDA 21 / SCL 22 |
| MPU6050 | motion intensity + activity state | I2C `0x68`, shared bus |
| DHT22 | ambient temperature / humidity | GPIO 4 |
| DS18B20 | **skin surface** temperature (waterproof probe) | GPIO 5, 4.7 kΩ pull-up to 3V3 |
| microSD module | offline packet log fallback | SPI (SCK 18, MISO 19, MOSI 23, CS 15) |
| Vibration motor + N-MOSFET (or NPN) + flyback diode | haptic alert | GPIO 25 → gate/base |

**Wiring caution — vibration motor:** the motor must be driven through a transistor (MOSFET or NPN with a flyback diode). Never connect a motor directly to an ESP32 GPIO: the inrush current exceeds GPIO ratings and can damage the board.

---

## 2. Pin map

| Peripheral | Pin | Notes |
| --- | --- | --- |
| I2C SDA | 21 | MAX30102 + MPU6050 |
| I2C SCL | 22 | MAX30102 + MPU6050 |
| DHT22 data | 4 | 10 kΩ pull-up recommended |
| DS18B20 data | 5 | 4.7 kΩ pull-up to 3V3 |
| microSD CS | 15 | adjust if your module differs |
| MOSFET gate | 25 | motor driver input |
| UART0 | 1/3 | Serial debug at 115200 |

If your microSD module occupies GPIO 5, move DS18B20 to GPIO 13 and update `PIN_DS18B20` in the sketch.

---

## 3. Bring-up sequence

1. **Flash the template** — open `firmware/esp32_fatigue_monitor/esp32_fatigue_monitor.ino` in Arduino IDE, select *ESP32 Dev Module*, install `ArduinoJson`, `OneWire`, `DallasTemperature`, `DHT sensor library`, then upload.
2. **Set Wi-Fi credentials** — edit `WIFI_SSID` and `WIFI_PASS` at the top of the sketch.
3. **Set the laptop IP** — `SERVER_URL` must point at the machine running Flask, e.g. `http://192.168.1.50:5000/api/sensor-data`. Find it with `ipconfig` (Windows) on the same Wi-Fi network.
4. **Sensor placeholders** — the sketch compiles with placeholder heart-rate/motion functions so the pipeline can be tested before real drivers are wired in. Replace `readHeartRate()` and `readMotion()` with real MAX30102 / MPU6050 drivers for actual measurements. The heart-rate placeholder must be clamped to the plausible range 30–220 bpm.
5. **Open the app** — start Flask, open the **Hardware Link** tab, enter the ESP32's IP, and press **Connect**.

---

## 4. Data contract

One JSON packet per reading, POSTed to `/api/sensor-data`:

```json
{
  "timestamp": "2026-12-02 10:15:42",
  "participant_id": "P001",
  "session_id": "S001",
  "heart_rate_bpm": 96.4,
  "hr_signal_quality": 0.91,
  "motion_intensity": 0.34,
  "activity_state": "light_task",
  "ambient_temp_c": 24.8,
  "ambient_humidity_pct": 48.0,
  "skin_temp_c": 33.1,
  "skin_ambient_delta_c": 8.3,
  "active_duration_min": 12.4,
  "recovery_duration_min": 3.1,
  "predicted_risk": "",
  "vibration_alert": false,
  "borg_rpe": null
}
```

Rules:
- `predicted_risk` and `vibration_alert` are **computed server-side**; the node sends placeholders.
- `borg_rpe` is **manual entry only**. It is never generated or inferred by firmware or software.
- `skin_temp_c` is a **surface** measurement. It must never be described as core body temperature.
- Units: bpm, 0–1 normalized intensity, °C, %RH, minutes.

---

## 5. Push vs poll

| Path | Direction | When to use |
| --- | --- | --- |
| **Push** (recommended) | ESP32 → laptop `POST /api/sensor-data` | normal operation; works regardless of laptop firewall inbound rules |
| **Poll** | laptop → ESP32 `GET http://<ip>/data` | when the ESP32 also serves `/data`, or push is blocked |

Polling is started from the Hardware Link tab (`POST /api/hardware/poll`). The backend retries with exponential backoff 2 s → 30 s and reports `mode: error` plus `reconnect_attempts` while the device is unreachable; it returns to `polling` automatically when packets resume.

---

## 6. Alert policy (scope)

- The **web app never drives hardware**. The alert banner in Mode B is labelled *Simulated Alert*.
- If you later wire server-driven haptics, the firmware must apply a cooldown (the server uses 30 s), only alert on High/Critical risk, and the UI must keep the experimental-alert wording.
- The vibration motor must always be transistor-driven.

---

## 7. Safety and ethics notes

- Experimental student prototype; not a medical or validated safety device.
- No diagnosis, no core-temperature claims, no fatigue "proof" — risk levels are heuristic.
- Obtain informed consent from anyone wearing the node, and follow your institution's ethics procedures.
