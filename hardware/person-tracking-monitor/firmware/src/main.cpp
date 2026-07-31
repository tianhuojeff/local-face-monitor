#include <Arduino.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <U8g2lib.h>

Adafruit_PWMServoDriver pwm(0x40);
// ST7920 serial mode uses a separate software bus, not PCA9685 I2C.
constexpr uint8_t DISPLAY_CLOCK = 4;
constexpr uint8_t DISPLAY_DATA = 5;
constexpr uint8_t DISPLAY_CS = 6;
constexpr uint8_t DISPLAY_RESET = 7;
U8G2_ST7920_128X64_1_SW_SPI display(
    U8G2_R0, DISPLAY_CLOCK, DISPLAY_DATA, DISPLAY_CS, DISPLAY_RESET);

constexpr uint8_t PAN_CHANNEL = 1;
constexpr uint8_t TILT_CHANNEL = 0;
constexpr float PAN_MIN = 20.0f;
constexpr float PAN_MAX = 160.0f;
constexpr float TILT_MIN = 35.0f;
constexpr float TILT_MAX = 135.0f;
constexpr uint16_t SERVO_MIN_TICK = 110;
constexpr uint16_t SERVO_MAX_TICK = 510;
constexpr uint32_t COMMAND_TIMEOUT_MS = 1000;
constexpr float MAX_STEP_DEG = 2.0f;

float currentPan = 90.0f;
float currentTilt = 90.0f;
float targetPan = 90.0f;
float targetTilt = 90.0f;
bool enabled = false;
uint32_t lastValidCommand = 0;
uint32_t lastSequence = 0;
String displayState = "WAITING";
bool cameraOk = false;
uint32_t lastDisplayRefresh = 0;

float clampAngle(float value, float minimum, float maximum) {
  return min(max(value, minimum), maximum);
}

uint16_t angleToTick(float angle) {
  return static_cast<uint16_t>(SERVO_MIN_TICK + (angle / 180.0f) * (SERVO_MAX_TICK - SERVO_MIN_TICK));
}

float moveToward(float current, float target) {
  const float delta = target - current;
  if (fabs(delta) <= MAX_STEP_DEG) return target;
  return current + (delta > 0 ? MAX_STEP_DEG : -MAX_STEP_DEG);
}

void disableServos() {
  enabled = false;
  pwm.setPWM(PAN_CHANNEL, 0, 0);
  pwm.setPWM(TILT_CHANNEL, 0, 0);
}

void drawDisplay() {
  display.firstPage();
  do {
    display.setFont(u8g2_font_6x12_tf);
    display.drawFrame(0, 0, 128, 64);
    display.drawStr(8, 13, "FACE MONITOR");
    display.drawHLine(5, 18, 118);
    display.setFont(u8g2_font_7x14B_tf);
    display.drawStr(8, 36, displayState.c_str());
    display.setFont(u8g2_font_5x8_tf);
    char angles[32];
    snprintf(angles, sizeof(angles), "PAN %3.0f  TILT %3.0f", currentPan, currentTilt);
    display.drawStr(8, 49, angles);
    display.drawStr(8, 59, cameraOk ? "CAM OK" : "CAM --");
    display.drawStr(76, 59, enabled ? "LINK ON" : "LINK IDLE");
  } while (display.nextPage());
}

void sendReply(uint32_t seq, bool ok) {
  JsonDocument reply;
  reply["v"] = 1;
  reply["seq"] = seq;
  reply["ok"] = ok;
  reply["pan"] = currentPan;
  reply["tilt"] = currentTilt;
  serializeJson(reply, Serial);
  Serial.println();
}

void handleCommand(const String &line) {
  JsonDocument doc;
  if (deserializeJson(doc, line)) return;
  if (doc["v"].as<int>() != 1 || !doc["seq"].is<uint32_t>() || !doc["enabled"].is<bool>()) return;

  const uint32_t seq = doc["seq"];
  if (seq < lastSequence) return;
  lastSequence = seq;
  if (doc["state"].is<const char *>()) {
    displayState = doc["state"].as<const char *>();
  }
  if (doc["camera_ok"].is<bool>()) {
    cameraOk = doc["camera_ok"].as<bool>();
  }

  if (!doc["enabled"].as<bool>()) {
    disableServos();
    sendReply(seq, true);
    return;
  }
  if (!doc["pan"].is<float>() || !doc["tilt"].is<float>()) return;

  targetPan = clampAngle(doc["pan"].as<float>(), PAN_MIN, PAN_MAX);
  targetTilt = clampAngle(doc["tilt"].as<float>(), TILT_MIN, TILT_MAX);
  enabled = true;
  lastValidCommand = millis();
  sendReply(seq, true);
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  pwm.begin();
  pwm.setOscillatorFrequency(27000000);
  pwm.setPWMFreq(50);
  display.begin();
  display.setContrast(160);
  disableServos();
  drawDisplay();
}

void loop() {
  if (Serial.available()) {
    const String line = Serial.readStringUntil('\n');
    handleCommand(line);
  }

  if (enabled && millis() - lastValidCommand > COMMAND_TIMEOUT_MS) {
    disableServos();
  }

  if (enabled) {
    currentPan = moveToward(currentPan, targetPan);
    currentTilt = moveToward(currentTilt, targetTilt);
    pwm.setPWM(PAN_CHANNEL, 0, angleToTick(currentPan));
    pwm.setPWM(TILT_CHANNEL, 0, angleToTick(currentTilt));
  }
  if (millis() - lastDisplayRefresh >= 200) {
    lastDisplayRefresh = millis();
    drawDisplay();
  }
  delay(20);
}
