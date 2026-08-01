# 本地陌生人脸监控

本工具只区分“本人”和“陌生人”。检测到陌生人持续进入摄像头区域后，会在本机保存事件日志与证据截图，不联网、不上传。

## 桌面机器人扩展

仓库已包含基于 ESP32-S3、PCA9685、双轴云台和 UNO/ST7920 状态屏的桌面人脸跟踪机器人扩展。

- [公开项目进度](hardware/person-tracking-monitor/PUBLIC_PROGRESS.md)
- [硬件项目入口](hardware/person-tracking-monitor/README.md)
- [U航 / AheadForm 实时视觉与算力研究](hardware/person-tracking-monitor/reports/research_20260801_aheadform_realtime_vision_compute.md)

## 首次使用

双击 `首次注册本人.bat`，按窗口提示依次正视、抬头、低头、左右转头。采集 60 张后会自动生成覆盖多角度的本人模板。

然后双击 `启动监控.bat`。桌面正式入口固定选择外接 USB 摄像头 `camera 1`：本机工作区存在时优先复用其中未公开的 OWNER 模板；检测到 ESP32 舵机串口时启动完整云台跟踪；舵机未连接时降级为外接摄像头固定监控，但不会回退到笔记本内置摄像头 `camera 0`。监控窗口中：

- 绿色 `OWNER`：识别为本人，不记录事件。
- 红色 `UNKNOWN`：陌生人；连续出现达到阈值后记录一次。
- 按 `q` 退出监控。

## 日志位置

- 桌面 `陌生人来访记录/events.csv`：适合直接用 Excel 查看。
- 桌面 `陌生人来访记录/events.jsonl`：机器可读事件流。
- 桌面 `陌生人来访记录/证据截图/`：陌生人事件证据截图。
- `data/monitor.log`：运行状态和错误日志。

连续 15 秒未识别到本人后视为离桌。摄像头再次连续识别到 `OWNER` 时会弹出置顶摘要：有人来访则显示次数和最近时间并询问是否打开记录；无人来访也会明确显示“一切正常”。

返桌通知最多保留一个；新通知出现时会先关闭前一个，避免窗口堆叠。

本人特征保存在项目的私有 `data/` 下；来访记录放在桌面显眼目录，不会进入版本库。

## 命令行

```powershell
python face_monitor.py doctor
python face_monitor.py register owner --samples 60
python face_monitor.py monitor
python face_monitor.py monitor --headless
python face_monitor.py status
```

若某张证据截图确认是本人，但因低头、抬头或侧脸被误报，可在关闭监控后追加该姿态：

```powershell
python face_monitor.py add-owner-image "证据截图完整路径.jpg"
```

图片中必须只能检测到一张脸。追加前会自动备份旧模板；不要使用包含陌生人的图片学习。

常用参数：

- `--camera 0`：摄像头编号。
- `--confirm-frames 5`：陌生人连续多少个处理帧后记录。
- `--cooldown 30`：两次事件之间至少间隔多少秒。
- `--threshold 0.32`：本人余弦相似度阈值；调高更严格，调低更宽松。
- `--no-snapshot`：只写事件、不保存图片。

## 注意

首次运行会从 OpenCV 官方模型仓库下载约 37 MB 的 YuNet 与 SFace 模型到 `%USERPROFILE%\.cache\codex_face_monitor_models`。之所以使用纯英文缓存路径，是为了避开 Windows 版 OpenCV 无法稳定从中文路径加载 ONNX 的限制。人脸识别存在误判可能，不能代替专业门禁或安防系统。
