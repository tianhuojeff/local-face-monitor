# V1 采购清单

## 当前成品硬件基线（2026-07-31）

V2 外壳必须同时容纳以下部件；这部分优先于下方早期 V1 采购建议：

| 部件 | 当前作用 | 外壳约束 |
|---|---|---|
| ESP32-S3 DevKitC-1/兼容板 | 舵机控制、安全限位、PCA9685 通信 | 独立 USB；PCA9685 使用 GPIO8/9 I2C |
| PCA9685 | 两只舵机 PWM，独立 5V 3A 舵机供电 | 端子前方保留至少 18 mm 插拔/弯线空间 |
| Yahboom 两自由度云台 | 两只 YB-SG90 舵机带动 USB 摄像头 | 顶部独立台座、全限位运动包络和 USB 松弛弧 |
| USB 摄像头 | 本地人脸识别与跟踪画面 | 不遮挡视野；动态 USB 弯曲半径目标不小于 20 mm |
| Arduino UNO | ST7920 专用显示协处理器，通过自己的 USB 接电脑 | 正式保留，不再按临时板处理 |
| ST7920 12864B | 正面状态显示 | 前框嵌入；UNO 串行接线为 E D13、RW D11、RS D10、RST D8、PSB GND |
| 5V 3A 低压电源 | PCA9685 V+ 与舵机供电 | 面板低压入口；市电适配器本体留在壳外 |

当前 V2 外壳文件位于 `mechanical/v2/`。ST7920、Yahboom 孔距、摄像头、PCA9685 和实际兼容板尺寸仍按 `mechanical/v2/MINIMUM_MEASUREMENTS.md` 复核。

## 首选方案：PC 视觉 + ESP32-S3 双轴云台

| 部件 | 建议规格 | 数量 | 国内粗预算 | 说明 |
|---|---|---:|---:|---|
| 主控 | ESP32-S3 DevKitC-1 或兼容开发板 | 1 | 35–80 元 | USB 串口连接 PC；有足够 PWM/I2C 扩展空间 |
| 舵机驱动 | PCA9685 16 路 12-bit PWM 模块 | 1 | 15–35 元 | 舵机 PWM 与主控解耦，后续可扩灯/更多关节 |
| 水平舵机 | MG90S 金属齿轮 180° | 1 | 20–45 元 | 比 SG90 更适合承受摄像头与线缆阻力 |
| 俯仰舵机 | MG90S 金属齿轮 180° | 1 | 20–45 元 | 与水平轴同型号便于备件和标定 |
| 机械结构 | MG90S 双轴云台支架 | 1 | 20–60 元 | 优先金属或厚尼龙结构，确认孔位匹配 |
| 独立供电 | 5V 3A 稳压电源 | 1 | 25–60 元 | 只给舵机/PCA9685 V+；不要从 ESP32 5V 脚硬带双舵机 |
| 摄像头 | 复用现有 USB UVC 摄像头 | 1 | 0 元 | 先称重；建议含固定件低于约 100 g |
| 连接与安装 | 杜邦线、端子、扎带、防滑底座、USB 数据线 | 1 套 | 30–80 元 | USB 线要做应力释放，避免线缆拖拽云台 |
| 打印件 | 电子舱、上盖、摄像头托架、线缆减载件 | 1 套 | 自打印/按当地报价 | 参数化 STL 位于 `mechanical/exports/`；优先 PETG |
| 紧固与软垫 | M3 螺钉螺母、10–15 mm 魔术贴、1–2 mm 防滑泡棉 | 1 套 | 10–35 元 | 最终长度和孔补偿需按实物复核 |

预计：复用现有摄像头时约 **165–405 元**。价格是采购规划区间，不是实时成交承诺。

## 可选交互扩展

| 部件 | 用途 | 追加预算 |
|---|---|---:|
| M5StickC Plus / 小屏 | 显示 TRACKING、AWAY、VISITOR、ERROR | 150–300 元 |
| VL53L0X/ToF | 近距离在位确认，降低摄像头误判 | 20–80 元 |
| USB 麦克风/小音箱 | 语音唤醒与语音反馈；优先复用电脑现有设备 | 0–150 元 |
| WS2812/SK6812 灯环 | 跟踪、隐私、录制状态提示 | 20–80 元 |
| 物理急停按钮 | 立即断开舵机使能或电源 | 10–40 元 |

## 不建议作为 V1

- 直接让 ESP32-CAM 同时做人脸识别和双舵机控制：调试复杂且会退化现有 PC 端识别精度。
- 直接使用两个大扭矩 DS3218：体积、电流、噪声都明显增加，桌面小摄像头没必要。
- 从 ESP32 开发板的 5V/3.3V 引脚给两个舵机供电。
- 买封闭协议的自动跟踪云台：可能能跟随，但难以接入返桌摘要、手势和 Agent 交互。

## 采购前量三件事

1. 摄像头连同夹具的重量和底部安装孔尺寸。
2. USB 线从云台中心到电脑的余量与弯曲阻力。
3. 桌面安装位置允许的水平/俯仰角，先确定软限位再通电。

## 规格依据

- ESP32-S3 官方 LEDC 文档说明其可产生多路独立 PWM；官方 MCPWM 示例也包含 RC 舵机控制：<https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/ledc.html>
- Espressif FAQ 说明 ESP32-S3 的 MCPWM 资源足以驱动多个舵机：<https://docs.espressif.com/projects/esp-faq/en/latest/software-framework/peripherals/mcpwm.html>
- Adafruit PCA9685 指南明确要求舵机使用外部 5V 供电，不应由主控板 5V 引脚承担：<https://learn.adafruit.com/16-channel-pwm-servo-driver?view=all>
- Raspberry Pi 官方杂志的 Pan-Tilt HAT 示例验证了“双舵机云台 + 人脸跟踪软件”的基本结构：<https://magazine.raspberrypi.com/articles/pan-tilt-hat-review>
