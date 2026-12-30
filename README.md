# 虚拟边缘采集节点与 Linux 网关自动化测试平台

无硬件版补技能项目：Python 设备模拟器模拟传感器节点，Linux C 网关用 epoll 接收解析，pytest 做自动化故障注入测试。

## 第一周任务（协议与模拟器）

- [ ] 读懂 `docs/protocol.md`，能口头讲清每个字段和设计取舍
- [ ] 实现 `simulator/protocol.py` 中的 `crc16_modbus`、`encode_frame`、`FrameParser`
- [ ] 通过 `tests/test_protocol.py` 全部用例
- [ ] 实现模拟器：每秒发送一帧传感器数据 + 每 3 秒心跳，先走 TCP（127.0.0.1:9000）
- [ ] 实现故障注入开关：噪声字节、半包拆分、粘包、CRC 错误、超长帧、断线重连
- [ ] 用 socat 建虚拟串口对，模拟器改走串口发送（可选，时间够再做）
- [ ] 写模拟器使用说明，代码提交 Git（本地仓库即可）

验收：模拟器稳定发正常帧；每种异常都能按开关注入；协议文档与代码一致。

## 目录

- `docs/protocol.md`：协议规范
- `simulator/`：Python 设备模拟器
- `tests/`：协议单元测试
- `gateway/`：第二周的 C 网关（待建）
