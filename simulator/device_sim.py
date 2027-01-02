"""设备模拟器：生成传感器数据帧，断线自动重连。"""
import random
import socket
import time

from simulator.protocol import CMD_HEARTBEAT, CMD_SENSOR_REPORT, encode_frame, encode_sensor_payload


def make_sensor_frame(seq: int) -> bytes:
    """生成一帧传感器上报数据。"""
    temperature = 25.0 + random.uniform(-2, 2)
    humidity = 55.0 + random.uniform(-5, 5)
    lux = random.randint(300, 800)
    adc_raw = random.randint(1800, 2200)
    timestamp_ms = int(time.time() * 1000) % (2 ** 32)
    payload = encode_sensor_payload(temperature, humidity, lux, adc_raw, timestamp_ms)
    return encode_frame(CMD_SENSOR_REPORT, seq, payload)


def connect_with_retry() -> socket.socket:
    """连接网关；连不上就等几秒重试，间隔逐步拉长（退避），上限 10 秒。"""
    delay = 1
    while True:
        try:
            sock = socket.create_connection(("127.0.0.1", 9000), timeout=3)
            print("connected to gateway 127.0.0.1:9000")
            return sock
        except OSError:
            print(f"gateway not reachable, retry in {delay}s...")
            time.sleep(delay)
            delay = min(delay * 2, 10)


def main() -> None:
    sock = connect_with_retry()
    seq = 0
    while True:
        try:
            frame = make_sensor_frame(seq)
            if seq % 7 == 3:
                sock.sendall(b"\x00\xff\x13" + frame)
                print(f"sent sensor seq={seq} with noise")
            elif seq % 11 == 5:
                bad = bytearray(frame)
                bad[-1] ^= 0xFF
                sock.sendall(bytes(bad))
                print(f"sent sensor seq={seq} with bad CRC")
            elif seq % 13 == 6:
                sock.sendall(frame[:5])
                time.sleep(0.3)
                sock.sendall(frame[5:])
                print(f"sent sensor seq={seq} in two halves")
            else:
                sock.sendall(frame)
                print(f"sent sensor seq={seq}")
            seq = (seq + 1) % 65536
            if seq % 5 == 0:
                sock.sendall(encode_frame(CMD_HEARTBEAT, seq))
                print(f"sent heartbeat seq={seq}")
            time.sleep(1)
        except OSError:
            print("connection lost, reconnecting...")
            try:
                sock.close()
            except OSError:
                pass
            sock = connect_with_retry()


if __name__ == "__main__":
    main()
