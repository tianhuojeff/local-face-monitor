# ST7920 12864B 屏幕与 Arduino UNO 调试

工作状态：`hardware_verified_on_uno`。

2026-07-30 实机验证通过：Arduino UNO 在 `COM5` 完成烧录，串口返回 `ST7920_DISPLAY_TEST_READY`；12864B 屏幕完整显示 `FACE MONITOR / UNO READY / DISPLAY TEST OK`，边框和分隔线正常。

## 串行模式接线

断开 UNO 的 USB 电源后，按屏幕背面丝印连接。不要按观看照片时的左右位置猜测。

| 12864B 丝印 | Arduino UNO | 作用 |
|---|---|---|
| `GND` | `GND` | 电源地 |
| `VCC` | `5V` | 屏幕逻辑电源 |
| `RS` | `D10` | 片选 |
| `R/W` | `D11` | 串行数据 |
| `E` | `D13` | 串行时钟 |
| `PSB` | `GND` | 选择串行模式 |
| `RST` | `D8` | 复位 |

`DB0–DB7`、`V0`、`NC`、`VOUT`、`BLA`、`BLK` 第一轮均不接。第一轮不启用背光，先验证控制器和液晶内容，避免在未确认背光限流方式前直接供电。

连接使用公对母杜邦线：母头接屏幕排针，公头插入 UNO 母座。先接 `GND`，最后接 `VCC`；任何改线前先拔掉 USB。

## 编译与上传

```powershell
arduino-cli compile --fqbn arduino:avr:uno tools/st7920_display_test
arduino-cli upload -p COM5 --fqbn arduino:avr:uno tools/st7920_display_test
```

端口号以实时识别结果为准。成功后屏幕应显示 `FACE MONITOR / UNO READY / DISPLAY TEST OK`，串口输出 `ST7920_DISPLAY_TEST_READY`。

## 已验证结果

- U8g2：2.36.19。
- Arduino AVR core：1.8.8。
- 编译占用：15282 bytes Flash（47%）、757 bytes RAM（36%）。
- 控制接口：ST7920 串行模式，`D13/D11/D10/D8`。
- 实屏显示：通过。
- 本结论只覆盖 UNO 台架测试；迁移至 ESP32-S3 后仍需按 ESP32-S3 的3.3V逻辑和针脚重新验证。

## ESP32-S3 成品迁移设计（待接线实测）

现有屏已经由源码和实屏结果确认是 `ST7920 12864B` 串行模式，不是
I2C 屏，因此不能接到 PCA9685 正在使用的 `GPIO8=SDA`、`GPIO9=SCL`。
固件为它预留一组独立的软件串行引脚：

| 12864B 丝印 | 电平转换器 | ESP32-S3 | 作用 |
|---|---|---|---|
| `GND` | 共地 | `GND` | 电源地 |
| `VCC` | 不经过转换 | `5V` 电源 | 屏幕逻辑电源 |
| `E` | 3.3V → 5V | `GPIO4` | 串行时钟 |
| `R/W` | 3.3V → 5V | `GPIO5` | 串行数据 |
| `RS` | 3.3V → 5V | `GPIO6` | 片选 |
| `PSB` | 不经过转换 | `GND` | 选择串行模式 |
| `RST` | 3.3V → 5V | `GPIO7` | 复位 |

`DB0–DB7`、`V0`、`NC`、`VOUT`、`BLA`、`BLK` 继续保持未接，直到背光
限流方式另行确认。GPIO4–7 与当前 PCA9685 的 GPIO8/9 不冲突，也不改变
舵机通道或限位。

ST7920 模块在 UNO 验证时由 5V 供电；ESP32-S3 输出只有 3.3V。为了避免把
“实验中偶尔能识别 3.3V 高电平”误当成可靠成品接法，正式安装应使用
`74AHCT125`（或等效的 3.3V 输入兼容、5V 输出缓冲器）转换 `E/RW/RS/RST`
四根控制线。不要让任何 5V 信号回灌 ESP32-S3。

当前固件代码已加入待接线的显示页面，内容包括：
`OWNER / UNKNOWN / WAITING`、pan/tilt、camera 和 serial/link 状态。
此设计目前状态是 `compiled_pending_wiring`；只有完成电平转换接线、实屏
点亮后才能改成 `hardware_verified_on_esp32`。

> 路线决定（2026-07-31）：上述 ESP32 直驱方案不作为当前正式方案。正式
> 方案保留 UNO，以 `tools/st7920_status_display/` 接收 PC 第二串口状态。
> 这样沿用本页已经实测成功的 5V 接线，不需要 74AHCT125，也不占用 ESP32
> GPIO。UNO 只显示，绝不向 ESP32 或舵机发送控制命令。

## 故障排查

- 完全无显示：先检查 `PSB -> GND`、`RST -> D8`、`VCC/GND` 是否接反。
- 只有底色或字迹很淡：小幅调整屏幕背面的 `VR1`，每次不超过约八分之一圈。
- 花屏：检查 `RS/RW/E` 是否分别接到 `D10/D11/D13`，并缩短松动的杜邦线。
- UNO 反复断开：立即拔掉 USB，检查电源短路；不要带电换线。
