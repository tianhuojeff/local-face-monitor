#include <Arduino.h>
#include <Wire.h>

constexpr uint8_t kSdaPin = 8;
constexpr uint8_t kSclPin = 9;
constexpr uint8_t kPca9685Address = 0x40;

void scanBus() {
  uint8_t found = 0;
  bool pca9685Found = false;
  for (uint8_t address = 0x08; address <= 0x77; ++address) {
    Wire.beginTransmission(address);
    const uint8_t error = Wire.endTransmission();
    if (error == 0) {
      ++found;
      if (address == kPca9685Address) {
        pca9685Found = true;
      }
      Serial.printf("{\"event\":\"i2c_device\",\"address\":\"0x%02X\"}\n", address);
    }
  }

  Serial.printf(
      "{\"event\":\"i2c_scan_complete\",\"sda\":%u,\"scl\":%u,"
      "\"devices\":%u,\"pca9685\":%s}\n",
      kSdaPin,
      kSclPin,
      found,
      pca9685Found ? "true" : "false");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Wire.begin(kSdaPin, kSclPin);
  Wire.setClock(100000);
}

void loop() {
  scanBus();
  delay(2000);
}
