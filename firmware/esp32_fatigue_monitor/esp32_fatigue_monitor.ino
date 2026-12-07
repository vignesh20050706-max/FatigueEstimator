/*
 * ============================================================
 * ESP32-WROOM-32 Fatigue Monitor Node — firmware template
 * ============================================================
 * Target board : ESP32-WROOM-32 (DevKit V1, 30-pin)
 * Role         : wearable sensor node that streams one JSON packet
 *                per second to the local Flask server.
 *
 * Sensors
 *   MAX30102  heart rate + signal quality        I2C 0x57 (SDA 21 / SCL 22)
 *   MPU6050   motion intensity + activity state  I2C 0x68 (shared bus)
 *   DHT22     ambient temperature / humidity     GPIO 4
 *   DS18B20   SKIN SURFACE temperature            GPIO 5 (4.7k pull-up)
 *   microSD   local log fallback                  SPI (VSPI: SCK18, MISO19, MOSI23, CS5)
 *                                              -> if SD and DS18B20 conflict on your
 *                                                 wiring, move DS18B20 to GPIO 13.
 *   Vibration motor: GPIO 25 through an N-MOSFET or NPN driver.
 *                     NEVER drive the motor directly from a GPIO pin.
 *
 * SAFETY / SCOPE
 *   - Skin temperature is a SURFACE measurement. It is NOT core body
 *     temperature and must never be presented as one.
 *   - This firmware is part of an experimental student prototype.
 *     It is NOT a medical or validated safety device.
 *
 * Server contract (POST http://<LAPTOP_IP>:5000/api/sensor-data):
 *   { "timestamp":"2026-01-15 09:00:00", "participant_id":"P001",
 *     "session_id":"S001", "heart_rate_bpm":72.5, "hr_signal_quality":0.93,
 *     "motion_intensity":0.42, "activity_state":"manual_handling",
 *     "ambient_temp_c":24.8, "ambient_humidity_pct":48.0,
 *     "skin_temp_c":33.1, "skin_ambient_delta_c":8.3,
 *     "active_duration_min":12.4, "recovery_duration_min":3.1,
 *     "predicted_risk":"", "vibration_alert":false, "borg_rpe":null }
 *   predicted_risk / vibration_alert are computed SERVER-SIDE; the node
 *   sends empty placeholders. borg_rpe is entered manually in the app and
 *   is never fabricated by firmware.
 *
 * Poll fallback: GET http://<ESP32_IP>/data returns the same JSON.
 * ============================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <DHT.h>
#include <SPI.h>
#include <SD.h>

// ---------------- user configuration ----------------
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASS     = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL    = "http://192.168.1.50:5000/api/sensor-data"; // laptop LAN IP
const char* PARTICIPANT_ID = "P001";
const char* SESSION_ID     = "S001";

// ---------------- pins ----------------
constexpr uint8_t PIN_DHT       = 4;
constexpr uint8_t PIN_DS18B20   = 5;
constexpr uint8_t PIN_MOTOR     = 25;   // gate of N-MOSFET / NPN driver
constexpr uint8_t PIN_SD_CS     = 15;   // choose a free CS; avoid GPIO 5 if DS18B20 uses it
constexpr uint8_t PIN_SDA       = 21;
constexpr uint8_t PIN_SCL       = 22;

// ---------------- device handles ----------------
DHT dht(PIN_DHT, DHT22);
OneWire oneWire(PIN_DS18B20);
DallasTemperature skinSensor(&oneWire);

// I2C addresses
constexpr uint8_t ADDR_MAX30102 = 0x57;
constexpr uint8_t ADDR_MPU6050  = 0x68;

// ---------------- session state ----------------
unsigned long sessionStartMs = 0;
float activeMinutes = 0.0f;
float recoveryMinutes = 0.0f;
float motionSmoothed = 0.0f;
float hrSmoothed = 0.0f;
bool  sdOk = false;

// ============================================================
// Setup
// ============================================================
void setup() {
  Serial.begin(115200);
  pinMode(PIN_MOTOR, OUTPUT);
  digitalWrite(PIN_MOTOR, LOW);        // motor OFF at boot

  Wire.begin(PIN_SDA, PIN_SCL);
  dht.begin();
  skinSensor.begin();

  // MAX30102 + MPU6050 presence check
  Wire.beginTransmission(ADDR_MAX30102);
  bool maxOk = (Wire.endTransmission() == 0);
  Wire.beginTransmission(ADDR_MPU6050);
  bool mpuOk = (Wire.endTransmission() == 0);
  Serial.printf("MAX30102: %s | MPU6050: %s\n", maxOk ? "OK" : "MISSING", mpuOk ? "OK" : "MISSING");

  // SD fallback log (optional)
  sdOk = SD.begin(PIN_SD_CS);
  Serial.printf("SD card: %s\n", sdOk ? "OK" : "not mounted");

  connectWiFi();
  sessionStartMs = millis();
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to WiFi");
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? "\nWiFi connected" : "\nWiFi FAILED (will keep logging to SD)");
}

// ============================================================
// Sensor acquisition (templates — calibrate for your hardware)
// ============================================================
bool readHeartRate(float& bpm, float& quality) {
  // TODO: replace with a real MAX30102 driver (e.g. SparkFun MAX3010x).
  // The values below are placeholders so the pipeline compiles and runs
  // before sensor drivers are wired in. bpm must be validated to 30-220.
  Wire.beginTransmission(ADDR_MAX30102);
  bool present = (Wire.endTransmission() == 0);
  if (!present) { bpm = NAN; quality = 0.0f; return false; }

  // Placeholder synthetic values — replace with real PPG processing.
  bpm = 72.0f + 6.0f * sinf(millis() / 60000.0f);
  quality = 0.92f;
  return true;
}

bool readMotion(float& intensity, String& activity) {
  // TODO: replace with real MPU6050 accelerometer RMS over a 1 s window.
  Wire.beginTransmission(ADDR_MPU6050);
  bool present = (Wire.endTransmission() == 0);
  if (!present) { intensity = NAN; activity = "unknown"; return false; }

  // Placeholder synthetic motion — replace with computed RMS magnitude.
  intensity = 0.15f + 0.25f * fabsf(sinf(millis() / 9000.0f));
  if (intensity > 0.75f)      activity = "heavy_effort";
  else if (intensity > 0.45f) activity = "manual_handling";
  else if (intensity > 0.20f) activity = "light_task";
  else                        activity = "resting";
  return true;
}

bool readEnvironment(float& ambTemp, float& humidity) {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (isnan(h) || isnan(t)) { ambTemp = NAN; humidity = NAN; return false; }
  ambTemp = t;
  humidity = h;
  return true;
}

bool readSkinTemp(float& skinTemp) {
  skinSensor.requestTemperatures();
  float t = skinSensor.getTempCByIndex(0);
  if (t == DEVICE_DISCONNECTED_C) { skinTemp = NAN; return false; }
  skinTemp = t;   // SURFACE temperature only — never label as core temperature
  return true;
}

// ============================================================
// Motor + JSON + HTTP
// ============================================================
void setMotor(bool on) {
  // Driven through a MOSFET — safe for the GPIO. Replace with PWM if desired.
  digitalWrite(PIN_MOTOR, on ? HIGH : LOW);
}

String buildJson(float bpm, float quality, float intensity, String activity,
                 float ambTemp, float humidity, float skinTemp) {
  StaticJsonDocument<512> doc;
  time_t now = time(nullptr);
  struct tm tmInfo;
  localtime_r(&now, &tmInfo);
  char ts[24];
  strftime(ts, sizeof(ts), "%Y-%m-%d %H:%M:%S", &tmInfo);

  doc["timestamp"]            = ts;
  doc["participant_id"]       = PARTICIPANT_ID;
  doc["session_id"]           = SESSION_ID;
  doc["heart_rate_bpm"]       = isnan(bpm)      ? nullptr : (double)bpm;
  doc["hr_signal_quality"]    = isnan(quality)  ? nullptr : (double)quality;
  doc["motion_intensity"]     = isnan(intensity)? nullptr : (double)intensity;
  doc["activity_state"]       = activity;
  doc["ambient_temp_c"]       = isnan(ambTemp)  ? nullptr : (double)ambTemp;
  doc["ambient_humidity_pct"] = isnan(humidity) ? nullptr : (double)humidity;
  doc["skin_temp_c"]          = isnan(skinTemp) ? nullptr : (double)skinTemp;
  if (!isnan(skinTemp) && !isnan(ambTemp)) {
    doc["skin_ambient_delta_c"] = (double)(skinTemp - ambTemp);
  } else {
    doc["skin_ambient_delta_c"] = nullptr;
  }
  doc["active_duration_min"]   = (double)activeMinutes;
  doc["recovery_duration_min"] = (double)recoveryMinutes;
  doc["predicted_risk"]        = "";      // filled server-side by the engine
  doc["vibration_alert"]       = false;   // filled server-side by the engine
  doc["borg_rpe"]              = nullptr; // manual entry only — never fabricated

  String out;
  serializeJson(doc, out);
  return out;
}

void postPacket(const String& body) {
  if (WiFi.status() != WL_CONNECTED) {
    if (sdOk) appendToSd(body);
    return;
  }
  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(2000);
  int code = http.POST(body);
  if (code <= 0 && sdOk) appendToSd(body);   // offline fallback log
  http.end();
}

void appendToSd(const String& body) {
  File f = SD.open("/packets.log", FILE_APPEND);
  if (f) { f.println(body); f.close(); }
}

// ============================================================
// Main loop — one packet per second
// ============================================================
void loop() {
  float bpm, quality, intensity, ambTemp, humidity, skinTemp;
  String activity = "unknown";

  bool hrOk    = readHeartRate(bpm, quality);
  bool moOk    = readMotion(intensity, activity);
  bool envOk   = readEnvironment(ambTemp, humidity);
  bool skinOk  = readSkinTemp(skinTemp);

  // Duration accounting
  if (activity == "resting") recoveryMinutes += 1.0f / 60.0f;
  else                        activeMinutes   += 1.0f / 60.0f;

  // Smooth the stream a little
  if (hrOk && !isnan(bpm)) hrSmoothed = 0.85f * hrSmoothed + 0.15f * bpm;
  if (moOk)                motionSmoothed = 0.8f * motionSmoothed + 0.2f * intensity;

  String body = buildJson(hrOk ? hrSmoothed : NAN, quality,
                          moOk ? motionSmoothed : NAN, activity,
                          envOk ? ambTemp : NAN, envOk ? humidity : NAN,
                          skinOk ? skinTemp : NAN);

  Serial.println(body);
  postPacket(body);

  // NOTE: the vibration motor is NOT driven automatically by this firmware.
  // If you enable server-driven haptics later, add a GET poll for
  // /api/sensor-data and call setMotor() on High/Critical risk only,
  // with a cooldown, and label it clearly as an experimental alert.
  setMotor(false);

  delay(1000);
}
