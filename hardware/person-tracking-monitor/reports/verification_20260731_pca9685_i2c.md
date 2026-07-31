# PCA9685 逻辑侧 I2C 实机验证

日期：2026-07-31

## 范围

仅验证 ESP32-S3 与 PCA9685 的3.3V逻辑供电和I2C通信。未连接绿色外部电源端子、`V+`或任何舵机，扫描程序不输出PWM。

## 接线

| ESP32-S3 | PCA9685 |
|---|---|
| `3V3` | `VCC` |
| `GND` | `GND` |
| `GPIO8` | `SDA` |
| `GPIO9` | `SCL` |

## 固件与结果

- 测试程序：`tools/pca9685_i2c_scan/`。
- 编译环境：PlatformIO 6.1.19、`esp32-s3-devkitc-1`、Arduino框架。
- I2C频率：100 kHz。
- 上传端口：CH340 `COM7`。
- Flash占用：281153 bytes（8.4%）。
- RAM占用：18760 bytes（5.7%）。
- 写入区段哈希校验全部通过。
- 串口实测输出：

```json
{"event":"i2c_device","address":"0x40"}
{"event":"i2c_scan_complete","sda":8,"scl":9,"devices":1,"pca9685":true}
```

- 扫描完成后已重新烧录项目正式固件，并发送 `{"v":1,"seq":31,"enabled":false}`；固件回复 `ok:true`、`pan:90`、`tilt:90`，确认板卡最终停留在正式固件和舵机禁用状态。

## 结论

- ESP32-S3逻辑供电：`hardware_verified`。
- GPIO8/GPIO9 I2C接线：`hardware_verified`。
- PCA9685默认地址 `0x40`：`hardware_verified`。
- PCA9685舵机电源与PWM输出：`not_hardware_verified`。
- 舵机动作与机械限位：`not_hardware_verified`。

下一步必须使用独立5V舵机电源，只连接一个空载舵机，先执行90°中位测试；不得从ESP32-S3给舵机供电。
