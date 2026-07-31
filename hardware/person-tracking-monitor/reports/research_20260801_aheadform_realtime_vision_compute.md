# U航 / AheadForm 实时视觉与算力路线研究

日期：2026-08-01
性质：公开资料调研，不对 AheadForm 未公开系统做逆向猜测。

## 结论

AheadForm 没有公开可直接照搬的「统一大模型 + 固定 GPU / 云服务商」配置。公开证据支持的是分层路线：

1. 终端视觉和表情「小脑」负责低延迟闭环。
2. 自监督自模型学习机器人表情与电机指令的映射。
3. LLM / VLM 负责语义、角色和高层交互；通用产品的模型厂商、参数量、GPU 和云平台未公开。
4. Origin M1 的《逆水寒》联名展示明确使用网易伏羲 AI，但不能外推为全线产品的统一后端。

本项目当前应先用现有 RTX 4060 Laptop 8 GB 完成「本地连续感知 + 事件门控 + 云端多模态理解」闭环，再依据实测瓶颈决定是否升级显存。

## Emo 公开论文中的实时视觉链

2024 年 Science Robotics 论文《Human-robot facial coexpression》公开的是窄任务、低延迟闭环：

```text
双眼内置高分辨率 RGB 摄像头
  -> 对话者人脸关键点
  -> 连续 4 组（113 x 2）关键点时序
  -> 8 层全连接预测模型
  -> 预测未来人脸关键点
  -> 3 层全连接逆模型
  -> 23 个面部执行器 + 3 个颈部执行器
```

论文报告可在笑容完全出现前约 839 ms 预测。它不是将完整视频持续送入百亿参数 VLM，而是先把画面压缩为人脸关键点，再用轻量时序预测器完成快速反射。

证据：

- [Human-robot facial coexpression](https://www.science.org/doi/10.1126/scirobotics.adi4724)
- [Columbia Technology Ventures 技术说明](https://inventions.techventures.columbia.edu/technologies/humanoid-robot-capable-of--CU24301)
- [Yuhang Hu 研究主页](http://yuhang-hu.com)

## 产品层已证实与未证实信息

AheadForm 官网公开提到自监督算法、情绪基座模型、多模态大模型和 LLM / VLM 集成，但没有给出通用产品的具体模型名称或算力平台。Origin M1 联名页明确写明双摄像头视觉用于眼神跟踪，「方承意」角色交互使用网易伏羲 AI。

证据：

- [AheadForm 中文官网](https://www.aheadform.com/zh)
- [Origin M1 官方页](https://www.aheadform.com/origin-m1)
- [深度学习算法工程师招聘页](https://www.aheadform.com/recruiting/recruitingdetails3)

以下目前不应写成事实：

- AheadForm 全线统一使用网易伏羲、DeepSeek、通义、豆包、OpenAI 或其他某一家模型。
- 机器人使用 Jetson、RTX 4090 / 5090、A100、H100 或其他特定 GPU。
- 公开视频的每次对话均是端到端实时自主生成，且无剪辑、预设脚本或展示环境辅助。

## 本项目可继承的分层架构

```text
快速本地环（15-30 FPS）
  camera -> OWNER / UNKNOWN -> 人体/姿态/视线/物体 -> 事件状态

慢速语义环（状态变化或定时）
  关键帧 + 最近状态摘要 -> 云端多模态模型 -> 高层判断

行为环
  高层意图 -> 本地安全状态机 -> 云台/屏幕/语音/日志
```

高层模型只能输出意图，不得直接输出舅机 PWM，也不得绕过角度限位、看门狗和 OWNER-only 边界。

## 算力路线与晋级门槛

本机已回读为 Intel Core i9-14900HX + NVIDIA GeForce RTX 4060 Laptop GPU 8188 MiB。它足以负责 YuNet / SFace、轻量姿态和物体检测、事件门控与云台控制。

购买前必须先用同一批可重放视频记录：

- 本地视觉 FPS 与 P95 延迟。
- GPU 显存、利用率和温度。
- 事件门控后的模型调用次数。
- 云端端到端 P50 / P95 延迟和单日成本。
- 活动识别的误报、漏报和「应保持安静」准确率。

在这些指标没有证明 8 GB 显存是主瓶颈前，不升级 GPU。NVIDIA 官方当前列出 RTX 5090 Desktop 32 GB、RTX PRO 5000 Blackwell 48 GB 和 RTX PRO 6000 Blackwell 96 GB，见 [NVIDIA GPU 对比](https://www.nvidia.com/en-us/studio/compare-gpus)。

晋级顺序：

1. 保留 RTX 4060，完成视觉闭环和可重放基准。
2. 如云端延迟或隐私成为已证实瓶颈，先租用云 GPU 评测本地 VLM。
3. 32 GB 级别面向中型量化 VLM；48/96 GB 只在更大本地模型、多模型并发或微调需求被基准证明后考虑。

## 下一阶段：实时视觉注意力桥 V1

1. 复用现有 OWNER 识别和云台跟踪。
2. 新增人体姿态、粗粒度视线和少量事先注册的活动状态。
3. 保存最近 30 分钟结构化状态，默认不保存连续原始视频。
4. 仅在状态变化、用户唤醒或定时回顾时提交关键帧。
5. 模型只输出 `respond / ask / remind / record / stay_silent` 等高层意图。
6. 必须有摄像头工作指示、一键隐私暂停和当前视觉状态回读。

本轮只定义研究结论与晋级门槛，不代表已实现、已采购或已连接云端模型。

## 验证与记录

- 公开资料已与本项目架构、BOM 和 V1 实机报告进行边界比较。
- 本轮不包含 OWNER 模板、人脸图像、来访记录、API 密钥或云端凭据。
- Token 使用估算：约 18k–28k tokens；该数值为估算，不是精确计费计数器。
