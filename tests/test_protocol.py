import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulator"))

from protocol import (  # noqa: E402
    CMD_HEARTBEAT,
    CMD_SENSOR_REPORT,
    FrameParser,
    crc16_modbus,
    encode_frame,
    encode_sensor_payload,
)


def test_crc16_check_vector():
    assert crc16_modbus(b"123456789") == 0x4B37


def test_encode_heartbeat_frame():
    frame = encode_frame(CMD_HEARTBEAT, seq=1)
    assert frame[:2] == b"\xaa\x55"
    assert frame[2] == 0x01          # version
    assert frame[3] == CMD_HEARTBEAT
    assert frame[4:6] == b"\x01\x00"  # seq 小端
    assert frame[6:8] == b"\x00\x00"  # len=0
    assert len(frame) == 10           # 2+1+1+2+2+0+2


def test_sensor_payload_length_and_values():
    payload = encode_sensor_payload(23.50, 60.12, 800, 2048, 123456)
    assert len(payload) == 14
    frame = encode_frame(CMD_SENSOR_REPORT, seq=7, payload=payload)
    frames = FrameParser().feed(frame)
    assert len(frames) == 1
    assert frames[0]["cmd"] == CMD_SENSOR_REPORT
    assert frames[0]["seq"] == 7
    assert frames[0]["payload"] == payload


def test_parser_handles_noise_and_sticky_packets():
    f1 = encode_frame(CMD_HEARTBEAT, seq=1)
    f2 = encode_frame(CMD_HEARTBEAT, seq=2)
    parser = FrameParser()
    frames = parser.feed(b"\x00\xff\x13" + f1 + f2)  # 噪声 + 粘包
    assert [f["seq"] for f in frames] == [1, 2]
    assert parser.stats["noise_bytes"] == 3


def test_parser_handles_half_packet():
    frame = encode_frame(CMD_SENSOR_REPORT, seq=9,
                         payload=encode_sensor_payload(-5.25, 40.0, 10, 100, 1))
    parser = FrameParser()
    assert parser.feed(frame[:5]) == []       # 半包先不输出
    frames = parser.feed(frame[5:])
    assert len(frames) == 1 and frames[0]["seq"] == 9


def test_parser_drops_crc_error_frame():
    frame = bytearray(encode_frame(CMD_HEARTBEAT, seq=3))
    frame[-1] ^= 0xFF                          # 破坏 CRC
    parser = FrameParser()
    assert parser.feed(bytes(frame)) == []
    assert parser.stats["crc_errors"] == 1


def test_parser_resyncs_after_oversize_length():
    bad = b"\xaa\x55\x01\x10\x01\x00\xff\xff"  # len=65535 超限
    good = encode_frame(CMD_HEARTBEAT, seq=4)
    parser = FrameParser()
    frames = parser.feed(bad + good)
    assert [f["seq"] for f in frames] == [4]
    assert parser.stats["oversize_frames"] == 1
