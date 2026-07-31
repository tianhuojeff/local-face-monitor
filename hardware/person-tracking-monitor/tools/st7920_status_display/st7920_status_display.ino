#include <U8g2lib.h>

// Historical, hardware-verified ST7920 serial wiring:
// E=clock D13, R/W=data D11, RS=chip-select D10, RST=D8.
U8G2_ST7920_128X64_1_SW_SPI display(U8G2_R0, 13, 11, 10, 8);

constexpr unsigned long LINK_TIMEOUT_MS = 2000;
char inputLine[80];
uint8_t inputLength = 0;
char stateText[13] = "WAITING";
int panAngle = 90;
int tiltAngle = 90;
bool cameraOk = false;
bool servoLinkOn = false;
bool pcLinkLost = true;
unsigned long lastMessageAt = 0;
unsigned long lastDrawAt = 0;

bool isAllowedState(const char *value) {
  return strcmp(value, "OWNER") == 0 ||
         strcmp(value, "UNKNOWN") == 0 ||
         strcmp(value, "WAITING") == 0 ||
         strcmp(value, "CAMERA") == 0;
}

void drawScreen() {
  display.firstPage();
  do {
    display.setFont(u8g2_font_6x12_tf);
    display.drawFrame(0, 0, 128, 64);
    display.drawStr(8, 13, "FACE MONITOR");
    display.drawHLine(5, 18, 118);
    display.setFont(u8g2_font_7x14B_tf);
    display.drawStr(8, 36, pcLinkLost ? "LINK LOST" : stateText);
    display.setFont(u8g2_font_5x8_tf);
    char angles[30];
    snprintf(angles, sizeof(angles), "PAN %3d  TILT %3d", panAngle, tiltAngle);
    display.drawStr(8, 49, angles);
    display.drawStr(8, 59, cameraOk ? "CAM OK" : "CAM --");
    display.drawStr(76, 59, servoLinkOn ? "SERVO ON" : "SERVO --");
  } while (display.nextPage());
}

bool parseBool01(const char *value, bool &target) {
  if (strcmp(value, "0") == 0) {
    target = false;
    return true;
  }
  if (strcmp(value, "1") == 0) {
    target = true;
    return true;
  }
  return false;
}

void handleLine(char *line) {
  // V1|seq|STATE|pan|tilt|camera_ok|servo_link_on
  char *parts[7];
  uint8_t count = 0;
  char *token = strtok(line, "|");
  while (token != nullptr && count < 7) {
    parts[count++] = token;
    token = strtok(nullptr, "|");
  }
  if (count != 7 || strcmp(parts[0], "V1") != 0 ||
      !isAllowedState(parts[2])) {
    Serial.println(F("ERR|FORMAT"));
    return;
  }
  char *end = nullptr;
  unsigned long sequence = strtoul(parts[1], &end, 10);
  if (*parts[1] == '\0' || *end != '\0') {
    Serial.println(F("ERR|SEQ"));
    return;
  }
  long parsedPan = strtol(parts[3], &end, 10);
  if (*parts[3] == '\0' || *end != '\0') {
    Serial.println(F("ERR|PAN"));
    return;
  }
  long parsedTilt = strtol(parts[4], &end, 10);
  if (*parts[4] == '\0' || *end != '\0') {
    Serial.println(F("ERR|TILT"));
    return;
  }
  bool parsedCamera = false;
  bool parsedServo = false;
  if (!parseBool01(parts[5], parsedCamera) ||
      !parseBool01(parts[6], parsedServo)) {
    Serial.println(F("ERR|BOOL"));
    return;
  }

  strncpy(stateText, parts[2], sizeof(stateText) - 1);
  stateText[sizeof(stateText) - 1] = '\0';
  panAngle = constrain(parsedPan, 0, 180);
  tiltAngle = constrain(parsedTilt, 0, 180);
  cameraOk = parsedCamera;
  servoLinkOn = parsedServo;
  pcLinkLost = false;
  lastMessageAt = millis();
  Serial.print(F("ACK|"));
  Serial.println(sequence);
}

void setup() {
  Serial.begin(115200);
  display.begin();
  display.setContrast(160);
  drawScreen();
  Serial.println(F("ST7920_STATUS_READY"));
}

void loop() {
  while (Serial.available()) {
    char value = static_cast<char>(Serial.read());
    if (value == '\r') continue;
    if (value == '\n') {
      inputLine[inputLength] = '\0';
      if (inputLength > 0) handleLine(inputLine);
      inputLength = 0;
    } else if (inputLength < sizeof(inputLine) - 1) {
      inputLine[inputLength++] = value;
    } else {
      inputLength = 0;
      Serial.println(F("ERR|TOO_LONG"));
    }
  }

  if (!pcLinkLost && millis() - lastMessageAt > LINK_TIMEOUT_MS) {
    pcLinkLost = true;
  }
  if (millis() - lastDrawAt >= 200) {
    lastDrawAt = millis();
    drawScreen();
  }
}
