# edge-gateway-sim

边缘采集节点与 Linux 网关：自定义二进制协议、设备模拟器与 epoll 多客户端网关。。

用 Python 设备模拟器模拟传感器节点上报数据，自定义二进制协议封装，
TCP 传输，接收端流式解析；通过故障注入验证噪声、半包、CRC 错误等异常场景下的恢复能力。

## 已完成

- 自定义协议：帧头 AA 55 + 版本 + 命令 + 序号 + 长度 + 载荷 + CRC16-MODBUS，见 `docs/protocol.md`
- 流式解析器 `FrameParser`：处理噪声字节、半包、粘包、CRC 错误、超长帧重同步，并统计异常计数
- 设备模拟器 `simulator/device_sim.py`：每秒上报一帧传感器数据（温度/湿度/光照/ADC），每 5 秒一帧心跳
- 故障注入：周期性注入噪声字节、坏 CRC、半帧拆分，验证接收端恢复行为
- TCP 接收端 `simulator/tcp_receiver.py`：监听 9000 端口，解析并打印传感器读数
- pytest 自动化测试 11 条，覆盖协议编解码与故障注入场景
- Linux C 网关 gateway/gateway_epoll.c：epoll 多客户端并发，每客户端独立流缓冲区
- 心跳超时检测（12 秒无数据断开）与传感器数据 CSV 落盘

## 运行

```bash
python -m simulator.tcp_receiver   # 终端 1：先启动接收端
python -m simulator.device_sim     # 终端 2：再启动模拟器
python -m pytest -q                # 运行测试