# 桌面人脸跟踪监视器 V1 集成验证报告

日期：2026-07-31  
结论：`hardware_verified_core`（核心跟踪与 UNO 显示链路完成）

## 完成范围

- Windows PC 使用 camera 1 运行 YuNet + SFace，本地 OWNER 模板为 89 条归一化 embedding。
- 只有稳定确认的 `OWNER` 驱动云台；`UNKNOWN` 不驱动，真正丢失后约 0.6 秒禁用输出。
- 人脸大 roll 角支持 normal / CW / CCW / 180 度搜索，检测框坐标逆映射回原画面，云台轴方向不随识别方向变化。
- ESP32-S3 通过 CH340 串口接收 JSON 运动命令，PCA9685 保持 `PAN_CHANNEL=1` / `TILT_CHANNEL=0`，安全限位保持 pan 20–160° / tilt 35–135°。
- Arduino UNO 作为 ST7920 12864B 专用显示协处理器，不控制舅机。UNO 显示 OWNER / UNKNOWN / WAITING、PAN/TILT、CAM 和 SERVO LINK，超过 2 秒未收到 PC 消息显示 `LINK LOST`。
- PC 将 ESP32 运动串口与 UNO 显示串口完全分离；显示串口失败时只降级屏幕，不中断识别或舅机安全。

## ST7920 / UNO 实物连接

沿用 2026-07-30 已点屏验证的串行模式：

| ST7920 12864B | Arduino UNO |
|---|---|
| `VCC` | `5V` |
| `GND` | `GND` |
| `PSB` | `GND` |
| `E` | `D13` |
| `R/W` | `D11` |
| `RS` | `D10` |
| `RST` | `D8` |

`DB0–DB7` 与未验证的背光脚保持未接。UNO 通过 USB 连接 PC。

## 验证证据

- `tools/st7920_status_display/` 在 Arduino UNO 上编译成功：Flash 19,578 / 32,256 bytes（60%），RAM 940 / 2,048 bytes（45%）。
- UNO 实时枚举为 COM5（VID:PID `2341:0043`），固件上传成功。发送 `V1|1|WAITING|90|90|1|0` 后收到 `ACK|1`。
- ESP32 CH340 在 USB 拓扑变化后枚举为 COM9；端口号应始终以实时枚举为准。
- ESP32 安全扫动 `90/90 → 40/45 → 145/125 → 90/90`，每段停留约 3 秒，85/85 条命令收到 `ok:true` ACK，用户确认云台实际转动成功。
- PC `py_compile` 通过；人脸坐标、OwnerGate、事件状态、UNO 协议/降级、控制器等共 20 项 unittest 通过。
- 本轮没有上传人脸图像、OWNER 模板或陌生人事件数据。

## 当前运行方式

USB 端口号可能随插口变化，当前已验证的命令为：

```powershell
D:\pycharm\python.exe pc\live_face_tracking.py --camera 1 --port COM9 --display-port COM5 --invert-pan --rotate none
```

## 剩余 V1 验收

- 连续运行 30 分钟，记录失锁、抖动、舅机/PCA9685/电源线温升和 USB 端口稳定性。
- 线缆应力释放和最终固定后，再进入手势/语音交互。
