# ESP32-S3 实机初始化记录

日期：2026-07-29

## 范围

本轮只验证 USB 摄像头、ESP32-S3 开发板、固件下载和运行串口。PCA9685、舵机及独立 5V 电源均未接入。

## 结果

- Windows 识别 USB 摄像头为 `USB2.0 HD UVC WebCam`。
- OpenCV 从索引 0 成功读取 `640x480` 画面。
- PC 云台控制算法单元测试：6/6 通过。
- ESP32-S3 原生 USB 下载/JTAG 接口枚举为 `COM6`，设备 ID 为 Espressif `VID_303A&PID_1001`。
- 固件针对 `esp32-s3-devkitc-1` 编译成功。
- 通过 `COM6` 完成固件写入，芯片识别为 ESP32-S3，所有写入区段哈希校验通过。
- 切换到 USB-UART 接口后，CH340 枚举为 `COM7`。
- 向 `COM7` 发送禁用指令：

```json
{"v":1,"seq":2,"enabled":false}
```

- 固件正常回复：

```json
{"v":1,"seq":2,"ok":true,"pan":90,"tilt":90}
```

## 当前证据等级

- USB 摄像头：`hardware_verified`
- ESP32-S3 下载：`hardware_verified`
- ESP32-S3 运行串口：`hardware_verified`
- PCA9685 接线：`not_connected`
- 舵机动作：`not_hardware_verified`
- 摄像头云台跟随：`not_hardware_verified`

## 下一步

等待正确的杜邦线或确认现有线型后，按 `docs/WIRING_AND_SAFETY.md` 只接逻辑侧并扫描 PCA9685 的 I2C 地址；确认无误后再单独接一个空载舵机做 90° 中位测试。
