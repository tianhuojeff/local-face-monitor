# USB 串口协议 V1

- 波特率：115200，8N1。
- 编码：UTF-8。
- 一行一个 JSON 对象，以 `\n` 结束。

PC 到 ESP32：

```json
{"v":1,"seq":42,"enabled":true,"pan":91.5,"tilt":84.0}
```

停机：

```json
{"v":1,"seq":43,"enabled":false}
```

ESP32 回执：

```json
{"v":1,"seq":42,"ok":true,"pan":91.5,"tilt":84.0}
```

规则：

- `seq` 必须单调递增；旧序号可丢弃。
- 角度即使来自 PC，也必须在固件再次限位。
- 超过 1000 ms 没有收到有效 `enabled=true` 指令，关闭 PWM。
- 非法 JSON、未知版本或缺字段不能刷新看门狗。
