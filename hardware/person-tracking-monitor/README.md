# 桌面人脸跟踪交互监视器

目标：把现有固定摄像头监控升级为一个可转动、可跟随、可交互的本地视觉云台。

## 推荐 V1 架构

```text
USB 摄像头
    ↓ 画面
Windows PC（检测/识别/交互大脑）
    ↓ USB 串口 JSON
ESP32-S3（运动控制与失效保护）
    ↓ I2C
PCA9685（稳定舵机 PWM）
    ↓ 独立 5V 供电
水平 MG90S + 俯仰 MG90S + 双轴支架
```

不让 ESP32 承担人脸推理：现有 PC 已能运行 YuNet/SFace，ESP32 只负责平滑、限位、看门狗和舵机输出。这样算力边界清晰，后续也容易接手势、语音和 Agent 状态。

## 当前阶段

- `spec.md`：范围、验收和隐私边界。
- `docs/BOM.md`：推荐采购清单与预算档位。
- `docs/ARCHITECTURE.md`：数据流、跟踪状态机和交互扩展。
- `docs/WIRING_AND_SAFETY.md`：供电、接线、限位和急停规则。
- `docs/ST7920_UNO_BRINGUP.md`：现有12864B液晶屏的UNO接线与实机验证。
- `protocol/serial_protocol.md`：PC 与 ESP32 的串口协议。
- `pc/tracking_controller.py`：与摄像头无关的云台控制算法。
- `tests/test_tracking_controller.py`：限位、死区、速率限制测试。
- `firmware/`：ESP32-S3 + PCA9685 固件骨架。
- `mechanical/`：保留 V1 参数化模型；`mechanical/v2/` 是包含 ST7920、UNO、ESP32-S3、PCA9685、顶部云台和集中 I/O 的当前外壳评审版。
- `reports/research_20260801_aheadform_realtime_vision_compute.md`：U航 / AheadForm 实时视觉、模型分层、公开算力证据与本项目晋级门槛。

## 最小验收顺序

1. `python -m unittest discover -s tests -v`：验证纯算法。
2. `pio run`：验证固件可编译。
3. 舵机不挂摄像头，先验证中心位、方向和软限位。
4. 装空支架低速扫动，确认没有机械干涉。
5. 安装摄像头并做好 USB 线应力释放。
6. 接入真实人脸框，只在本人被稳定识别时跟随。
7. 遮挡人脸或断开 PC 后，1 秒内停止舵机输出。

## 正式运行入口：跟踪 + 陌生人记录

接好云台 USB 摄像头、ESP32 USB 串口和独立 5V 舵机电源后运行：

```powershell
python pc\live_face_tracking.py --camera 1 --port COM7 --invert-pan --rotate none
```

摄像头已物理正放时使用 `--rotate none`；只有摄像头侧装、原始画面顺时针侧转90°时才使用 `--rotate ccw`。

这是 V1 的唯一正式摄像头入口，同时复用 `face_monitor` 的陌生人事件能力：

- 只有本地已注册的 `OWNER` 会驱动云台。
- `UNKNOWN` 绝不驱动云台；连续确认后按原约定写入桌面
  `陌生人来访记录/events.csv`、`events.jsonl` 和证据截图。
- 本人离桌后返桌，继续使用原有置顶摘要通知。
- 退出或丢失本人后关闭舵机输出；按 `q` 或 `Esc` 退出。
- 视频、人脸模板和事件默认只保存在本机，不上传。

常用事件参数保持与原监控一致：`--event-confirm-frames 5`、
`--event-cooldown 30`、`--away-seconds 15`；不需要证据截图时可加
`--no-snapshot`。不要同时启动 `face_monitor.py monitor`，否则两个进程会争用
camera 1。

当前已完成：双轴安全跟踪、OWNER-only 驱动、大 roll 识别、多角度 OWNER
模板、陌生人日志和返桌摘要的一体化入口。V1 剩余验收是连续运行 30 分钟，
记录跟踪失锁/抖动与舵机、驱动板、供电线温升；通过后再进入手势交互。

## 机械与外壳

V1 的承力运动部分继续使用成品 MG90S 双轴支架；项目自建电子舱、摄像头适配和线缆管理件。这样不会让尚未实测的舵机齿盘孔位进入自制结构的安全链。

```powershell
cd hardware\person-tracking-monitor
python mechanical\generate_models.py
python -m unittest discover -s mechanical\tests -v
```

V1 输出位于 `mechanical/exports/`；当前 V2 输出位于 `mechanical/v2/exports/`。V2 的 7 个打印件已通过封闭二流形检查，但仍需按 `mechanical/v2/MINIMUM_MEASUREMENTS.md` 复核实物孔位并完成首件打印。

## UNO 调试与正式显示协处理器

现有 Arduino UNO 既可用于早期串口与显示台架调试，也已确定在成品方案中保留为 ST7920 专用显示协处理器；它不替代负责舵机控制的 ESP32-S3。板载灯与串口自检程序位于 `tools/arduino_uno_bringup/`：

```powershell
arduino-cli compile --fqbn arduino:avr:uno tools/arduino_uno_bringup
arduino-cli upload -p COM5 --fqbn arduino:avr:uno tools/arduino_uno_bringup
```

端口号可能随 USB 插口变化，以设备管理器或 `arduino-cli board list` 的实时结果为准。

## 12864B 状态屏（正式方案：UNO 显示协处理器）

现有屏已在 UNO 上确认是 `ST7920 12864B` 串行模式。最终选择保留 Arduino
UNO 作为专用显示协处理器：屏幕继续使用已经实测成功的 5V UNO 接法，
ESP32-S3 只负责 PCA9685/舵机安全控制，两者互不影响。

UNO 与屏幕保持历史接线：`E=D13`、`R/W=D11`、`RS=D10`、`RST=D8`、
`PSB=GND`、`VCC=5V`、共地；`DB0–DB7` 和未验证的背光脚不接。UNO 还必须
用 USB 连接电脑，运行 `tools/st7920_status_display/` 固件。

双串口正式启动命令（UNO 实时端口以枚举为准，历史端口为 COM5）：

```powershell
python pc\live_face_tracking.py --camera 1 --port COM7 --display-port COM5 --invert-pan --rotate none
```

PC 每 0.5 秒向 UNO 发送状态；UNO 显示 OWNER/UNKNOWN/WAITING、pan/tilt、
camera 和 servo link，并在超过 2 秒未收到消息时显示 `LINK LOST`。UNO
显示串口断开只会让屏幕降级，不会中断摄像头、人脸识别或 ESP32 舵机安全。

此前准备的 ESP32 直驱显示代码仅保留为未采用的实验分支，当前正式路线不
使用 GPIO4–7 或 74AHCT125。

## 边界

- 默认仅在本地处理视频，不上传人脸和画面。
- V1 只做桌面低压 5V 系统，不接市电、不控制门锁。
- 未完成实机验证前，状态只能标记为 `compiled`，不能标记为 `hardware_verified`。
