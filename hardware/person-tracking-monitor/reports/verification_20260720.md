# V1 无硬件验证记录

日期：2026-07-20

## PC 控制算法

命令：

```powershell
python -m unittest discover -s hardware\person-tracking-monitor\tests -v
```

结果：6/6 通过。

覆盖：

- 画面中心死区；
- 水平跟随方向；
- 俯仰坐标反向；
- 角速度限制；
- 机械软限位；
- 非法画面尺寸拒绝。

## ESP32-S3 固件

命令：

```powershell
runtime\electronics_toolchain\platformio-venv\Scripts\pio.exe run --project-dir hardware\person-tracking-monitor\firmware
```

结果：`SUCCESS`。

- Board：`esp32-s3-devkitc-1`
- Platform：Espressif 32 7.0.1
- Adafruit PWM Servo Driver Library：3.0.3
- ArduinoJson：7.4.3
- RAM：18,808 / 327,680 bytes（5.7%）
- Flash：294,817 / 3,342,336 bytes（8.8%）
- 输出：`C:\Users\25406\AppData\Local\Temp\codex_pio_build\person_tracking_monitor\esp32-s3-devkitc-1\firmware.bin`

首次编译暴露 ArduinoJson 7 不允许直接比较字段代理对象，已改为显式 `.as<int>()` 后通过。

## 当前证据等级

- PC 算法：`tested`
- 固件：`compiled`
- 接线：`not_connected`
- 舵机动作：`not_hardware_verified`
- 摄像头云台跟随：`not_hardware_verified`

硬件到手后必须按 `docs/WIRING_AND_SAFETY.md` 的顺序完成实机验证，不能用本次编译结果替代实测。
