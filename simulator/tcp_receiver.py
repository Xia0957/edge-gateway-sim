"""TCP 接收端：监听 9000 端口，解析模拟器发来的帧。"""
import socket
import struct

from simulator.protocol import FrameParser


def main() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 9000))
    server.listen(1)
    print("listening on 127.0.0.1:9000, waiting for device...")
    conn, addr = server.accept()
    print(f"device connected from {addr}")
    parser = FrameParser()
    while True:
        data = conn.recv(4096)
        if not data:
            print("device disconnected")
            break
        for frame in parser.feed(data):
            if frame["cmd"] == 0x10:
                temp, hum, lux, adc, ts = struct.unpack("<hHIHI", frame["payload"])
                print(f"seq={frame['seq']} 温度={temp / 100:.1f}°C 湿度={hum / 100:.1f}% 光照={lux} ADC={adc}")
            elif frame["cmd"] == 0x01:
                print(f"seq={frame['seq']} 心跳")


if __name__ == "__main__":
    main()