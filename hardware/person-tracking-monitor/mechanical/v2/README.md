# 桌面人脸跟踪终端 V2 外壳

状态：`geometry_verified / pending_caliper_and_first_print`

V2 是独立新版本，V1 位于上一级目录并完整保留。V2 不再把设备做成“旁边一个项目盒”，而是把正面状态屏、内部控制板和顶部云台组织成一个低重心桌面终端。

![V2 主视图](exports/renders/00_hero.png)

## 产品结构

- 主机外包络：约 `180 × 122 × 84 mm`，不含顶部云台。
- 正面：ST7920 12864B 嵌入式窗口，显示模块从内部固定，正面无螺钉。
- 顶部：独立顶盖和 `72 × 66 mm` 云台台座；四个长孔等待 Yahboom 实际孔距回填。
- 内部：UNO、ESP32-S3、PCA9685 平铺在绝缘托盘上，不上下堆叠。
- 背面：UNO USB、ESP32 USB、摄像头 USB、5V 圆口、舵机线集中出线；接口下方独立进气。
- 检修：前屏框、后 I/O 板、顶盖和内部托盘均可独立拆卸。
- 线缆：云台后方设置 USB 活动弧导向件，目标动态弯曲半径不小于 20 mm。

## 可打印零件

| 文件 | 作用 | 建议打印方向 |
|---|---|---|
| `v2_lower_chassis.stl` | 低重心底壳、托盘轨道、侧面散热 | 底面贴平台 |
| `v2_top_deck.stl` | 可拆顶盖、排风和线缆孔 | 外观面贴平台 |
| `v2_ptz_plinth.stl` | Yahboom 云台可调台座 | 底面贴平台 |
| `v2_front_bezel.stl` | ST7920 窄边框及背面安装柱 | 正面贴平台 |
| `v2_rear_io_panel.stl` | 集中 I/O 与进气 | 外表面贴平台 |
| `v2_internal_tray.stl` | UNO/ESP32/PCA 分区托盘 | 底面贴平台 |
| `v2_usb_cable_arch.stl` | 摄像头 USB 松弛弧导向 | 平面贴平台 |

## 生成与验证

```powershell
cd hardware\person-tracking-monitor\mechanical\v2
python -m pip install -r requirements.txt
python generate_v2.py
python verify_exports.py
```

验证输出：

- `exports/validation_report.json`：Manifold CSG 状态、体积、表面积、包络和边计数。
- `exports/export_verification.json`：从最终二进制 STL 重新读取后的独立封闭性检查。
- `exports/DIMENSIONS_AND_VALIDATION.md`：人类可读尺寸报告。
- `exports/checksums.sha256`：交付文件哈希。

本轮 7 个打印件均为封闭二流形，`edges_not_shared_exactly_twice=0`。这不等于首件适配通过；待实测项见 `MINIMUM_MEASUREMENTS.md`。

## 设计源文件

- `generate_v2.py`：全部 CSG 几何、参考硬件、渲染和报告的可编辑源文件。
- `dimensions.json`：唯一尺寸源和每项尺寸的证据状态。
- `v2_assembly_reference.obj`：通用可导入装配参考格式，不用于整体打印。

## 打印参数

- 材料：PETG 优先；室内验证件可用 PLA。
- 喷嘴/层高：0.4 / 0.2 mm。
- 外壳壁线：至少 4；填充 20–30%。
- M3 通孔名义值 3.4 mm；热熔铜螺母孔名义值 4.2 mm，必须先打印孔径测试片。
- 前框和后板以外观面贴平台，可获得统一表面；底壳不需要跨越整机宽度的顶面桥接。

