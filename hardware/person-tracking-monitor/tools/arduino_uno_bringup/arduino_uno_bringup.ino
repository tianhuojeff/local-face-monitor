// Arduino UNO bench test for the person-tracking monitor project.
// Blinks the built-in LED and reports status over USB serial.

constexpr unsigned long kBlinkIntervalMs = 500;
unsigned long lastToggleMs = 0;
bool ledOn = false;

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);
  Serial.begin(115200);
  Serial.println(F("UNO_BRINGUP_OK"));
}

void loop() {
  const unsigned long now = millis();
  if (now - lastToggleMs >= kBlinkIntervalMs) {
    lastToggleMs = now;
    ledOn = !ledOn;
    digitalWrite(LED_BUILTIN, ledOn ? HIGH : LOW);
    Serial.println(ledOn ? F("LED_ON") : F("LED_OFF"));
  }
}
