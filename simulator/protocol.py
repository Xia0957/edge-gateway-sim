"""协议编解码：帧格式见 docs/protocol.md。

第一周任务：把三个 TODO 实现出来，通过 tests/test_protocol.py。
"""
import struct

HEADER = b"\xaa\x55"
VERSION = 0x01
MAX_PAYLOAD = 256

CMD_HEARTBEAT = 0x01
CMD_SENSOR_REPORT = 0x10
CMD_ACK = 0x80
CMD_ERROR = 0x8F


def crc16_modbus(data: bytes) -> int:
    """CRC-16/MODBUS：多项式 0xA001，初值 0xFFFF。

    校验向量：crc16_modbus(b"123456789") == 0x4B37
    """
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def encode_frame(cmd: int, seq: int, payload: bytes = b"") -> bytes:
    """按协议组帧：帧头+版本+命令+seq+len+载荷+CRC16，小端。"""
    body = struct.pack("<BBHH", VERSION, cmd, seq, len(payload)) + payload
    crc = crc16_modbus(body)
    return HEADER + body + struct.pack("<H", crc)


def encode_sensor_payload(temperature_c: float, humidity_pct: float,
                          lux: int, adc_raw: int, timestamp_ms: int) -> bytes:
    """传感器载荷 14 字节：温度/湿度定点 ×100。"""
    return struct.pack(
        "<hHIHI",
        round(temperature_c * 100),
        round(humidity_pct * 100),
        lux,
        adc_raw,
        timestamp_ms,
    )


class FrameParser:
    """流式解析器：处理噪声、半包、粘包、CRC 错误、超长帧。

    feed(data) 返回解析出的完整帧列表，每帧为 dict：
    {"cmd": int, "seq": int, "payload": bytes}
    统计计数放在 self.stats：noise_bytes / crc_errors / oversize_frames
    """

    def __init__(self):
        self.buffer = bytearray()
        self.stats = {"noise_bytes": 0, "crc_errors": 0, "oversize_frames": 0}

    def feed(self, data: bytes):
        self.buffer += data
        frames = []
        while True:
            idx = self.buffer.find(HEADER)
            if idx == -1:
                keep = 1 if self.buffer.endswith(b"\xaa") else 0
                self.stats["noise_bytes"] += len(self.buffer) - keep
                del self.buffer[: len(self.buffer) - keep]
                break
            if idx > 0:
                self.stats["noise_bytes"] += idx
                del self.buffer[:idx]
            if len(self.buffer) < 8:
                break
            length = struct.unpack("<H", self.buffer[6:8])[0]
            if length > MAX_PAYLOAD:
                self.stats["oversize_frames"] += 1
                del self.buffer[0]
                continue
            total = 8 + length + 2
            if len(self.buffer) < total:
                break
            frame = bytes(self.buffer[:total])
            del self.buffer[:total]
            crc_recv = struct.unpack("<H", frame[-2:])[0]
            if crc16_modbus(frame[2:-2]) != crc_recv:
                self.stats["crc_errors"] += 1
                continue
            frames.append({
                "cmd": frame[3],
                "seq": struct.unpack("<H", frame[4:6])[0],
                "payload": frame[8:-2],
            })
        return frames
