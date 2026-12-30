"""设备模拟器：生成传感器数据帧。"""
import random
import socket
import time

from simulator.protocol import CMD_HEARTBEAT, CMD_SENSOR_REPORT, encode_frame, encode_sensor_payload


def make_sensor_frame(seq: int) -> bytes:
    """生成一帧传感器上报数据。"""
    temperature = 25.0 + random.uniform(-2, 2)   # 温度在 23~27 度之间晃
    humidity = 55.0 + random.uniform(-5, 5)      # 湿度在 50~60% 之间晃
    lux = random.randint(300, 800)               # 光照
    adc_raw = random.randint(1800, 2200)         # ADC 原始值
    timestamp_ms = int(time.time() * 1000) % (2 ** 32)
    payload = encode_sensor_payload(temperature, humidity, lux, adc_raw, timestamp_ms)
    return encode_frame(CMD_SENSOR_REPORT, seq, payload)
def main() -> None:
    sock = socket.create_connection(("127.0.0.1", 9000))
    print("connected to gateway 127.0.0.1:9000")
    seq = 0
    while True:
        frame = make_sensor_frame(seq)
        if seq % 7 == 3:
            sock.sendall(b"\x00\xff\x13" + frame)  # 帧前塞噪声字节
            print(f"sent sensor seq={seq} with noise")
        elif seq % 11 == 5:
            bad = bytearray(frame)
            bad[-1] ^= 0xFF  # 把 CRC 改坏
            sock.sendall(bytes(bad))
            print(f"sent sensor seq={seq} with bad CRC")
        elif seq % 13 == 6:
            sock.sendall(frame[:5])  # 先发半帧
            time.sleep(0.3)
            sock.sendall(frame[5:])  # 再发剩下半帧
            print(f"sent sensor seq={seq} in two halves")
        else:
            sock.sendall(frame)
            print(f"sent sensor seq={seq}")
        seq = (seq + 1) % 65536
        if seq % 5 == 0:
            sock.sendall(encode_frame(CMD_HEARTBEAT, seq))
            print(f"sent heartbeat seq={seq}")
        time.sleep(1)


if __name__ == "__main__":
    main()