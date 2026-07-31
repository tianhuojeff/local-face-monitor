#include <U8g2lib.h>

// ST7920 serial mode:
// E=clock D13, R/W=data D11, RS=chip-select D10, RST=D8.
U8G2_ST7920_128X64_1_SW_SPI display(U8G2_R0, 13, 11, 10, 8);

void drawScreen() {
  display.setFont(u8g2_font_6x12_tf);
  display.drawFrame(0, 0, 128, 64);
  display.drawStr(22, 15, "FACE MONITOR");
  display.drawHLine(8, 21, 112);
  display.setFont(u8g2_font_7x14B_tf);
  display.drawStr(25, 40, "UNO READY");
  display.setFont(u8g2_font_5x8_tf);
  display.drawStr(24, 55, "DISPLAY TEST OK");
}

void setup() {
  Serial.begin(115200);
  display.begin();
  display.setContrast(160);

  display.firstPage();
  do {
    drawScreen();
  } while (display.nextPage());

  Serial.println(F("ST7920_DISPLAY_TEST_READY"));
}

void loop() {
  // Static test screen. No external output changes after initialization.
}
