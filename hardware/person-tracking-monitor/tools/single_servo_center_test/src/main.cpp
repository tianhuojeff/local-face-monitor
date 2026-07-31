#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

constexpr uint8_t kSdaPin = 8;
constexpr uint8_t kSclPin = 9;
constexpr uint8_t kPanChannel = 0;
constexpr uint8_t kTiltChannel = 1;
constexpr uint16_t kCenterTick = 310;
constexpr uint16_t kSweepLowTick = 277;
constexpr uint16_t kSweepHighTick = 343;
constexpr uint32_t kHoldMs = 3000;
constexpr uint32_t kSweepStepMs = 1200;
constexpr float kPanMin = 20.0f;
constexpr float kPanMax = 160.0f;
constexpr float kTiltMin = 35.0f;
constexpr float kTiltMax = 135.0f;

Adafruit_PWMServoDriver pwm(0x40);

void disableOutput() {
  pwm.setPWM(kPanChannel, 0, 0);
}

void disableAllOutputs() {
  for (uint8_t channel = 0; channel < 16; ++channel) {
    pwm.setPWM(channel, 0, 0);
  }
}

void setAllOutputs(uint16_t tick) {
  for (uint8_t channel = 0; channel < 16; ++channel) {
    pwm.setPWM(channel, 0, tick);
  }
}

uint16_t angleToTick(float angle) {
  return static_cast<uint16_t>(110.0f + (angle / 180.0f) * 400.0f);
}

void moveAxes(float panStart, float panEnd, float tiltStart, float tiltEnd, uint32_t durationMs) {
  constexpr uint32_t kStepMs = 20;
  const uint32_t steps = max<uint32_t>(1, durationMs / kStepMs);
  for (uint32_t step = 0; step <= steps; ++step) {
    const float progress = static_cast<float>(step) / static_cast<float>(steps);
    const float pan = panStart + (panEnd - panStart) * progress;
    const float tilt = tiltStart + (tiltEnd - tiltStart) * progress;
    pwm.setPWM(kPanChannel, 0, angleToTick(pan));
    pwm.setPWM(kTiltChannel, 0, angleToTick(tilt));
    delay(kStepMs);
  }
}

void holdAxes(float pan, float tilt, uint32_t durationMs) {
  pwm.setPWM(kPanChannel, 0, angleToTick(pan));
  pwm.setPWM(kTiltChannel, 0, angleToTick(tilt));
  delay(durationMs);
}

void runDemo30Seconds() {
  constexpr float kCenter = 90.0f;
  holdAxes(kCenter, kCenter, 1000);
  moveAxes(kCenter, kPanMin, kCenter, kCenter, 3000);
  moveAxes(kPanMin, kPanMax, kCenter, kCenter, 7000);
  moveAxes(kPanMax, kCenter, kCenter, kCenter, 3500);
  holdAxes(kCenter, kCenter, 500);
  moveAxes(kCenter, kCenter, kCenter, kTiltMin, 3000);
  moveAxes(kCenter, kCenter, kTiltMin, kTiltMax, 6000);
  moveAxes(kCenter, kCenter, kTiltMax, kCenter, 3000);
  holdAxes(kCenter, kCenter, 3000);
  disableAllOutputs();
}

void setup() {
  Serial.begin(115200);
  delay(1200);
  Wire.begin(kSdaPin, kSclPin);

  if (!pwm.begin()) {
    Serial.println(F("{\"ready\":false,\"error\":\"pca9685_not_found\"}"));
    return;
  }

  pwm.setOscillatorFrequency(27000000);
  pwm.setPWMFreq(50);
  disableAllOutputs();
  Serial.println(F("{\"ready\":true,\"commands\":[\"CENTER\",\"SWEEP_ALL\",\"DEMO_30S\",\"OFF\"]}"));
}

void loop() {
  if (!Serial.available()) {
    delay(10);
    return;
  }

  String command = Serial.readStringUntil('\n');
  command.trim();

  if (command == "OFF") {
    disableAllOutputs();
    Serial.println(F("{\"ok\":true,\"output\":\"off\"}"));
    return;
  }

  if (command == "SWEEP_ALL") {
    Serial.println(F("{\"ok\":true,\"output\":\"sweep_all\",\"degrees\":30}"));
    setAllOutputs(kSweepLowTick);
    delay(kSweepStepMs);
    setAllOutputs(kSweepHighTick);
    delay(kSweepStepMs);
    disableAllOutputs();
    Serial.println(F("{\"ok\":true,\"output\":\"off\",\"reason\":\"sweep_complete\"}"));
    return;
  }

  if (command == "DEMO_30S") {
    Serial.println(F("{\"ok\":true,\"output\":\"demo_30s\",\"seconds\":30}"));
    runDemo30Seconds();
    Serial.println(F("{\"ok\":true,\"output\":\"off\",\"reason\":\"demo_complete\"}"));
    return;
  }

  if (command != "CENTER") {
    Serial.println(F("{\"ok\":false,\"error\":\"unknown_command\"}"));
    return;
  }

  Serial.println(F("{\"ok\":true,\"output\":\"center\",\"hold_ms\":3000}"));
  pwm.setPWM(kPanChannel, 0, kCenterTick);
  delay(kHoldMs);
  disableAllOutputs();
  Serial.println(F("{\"ok\":true,\"output\":\"off\",\"reason\":\"timeout\"}"));
}
