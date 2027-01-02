"""协议边界与异常场景补充测试。"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulator"))

from protocol import (  # noqa: E402
    CMD_ACK,
    CMD_ERROR,
    CMD_HEARTBEAT,
    CMD_SENSOR_REPORT,
    MAX_PAYLOAD,
    FrameParser,
    crc16_modbus,
    encode_frame,
    encode_sensor_payload,
)


def test_crc16_empty_input():
    assert crc16_modbus(b"") == 0xFFFF


def test_seq_max_value_roundtrip():
    frame = encode_frame(CMD_HEARTBEAT, seq=65535)
    frames = FrameParser().feed(frame)
    assert frames[0]["seq"] == 65535


def test_max_payload_frame():
    payload = bytes(range(256))
    frame = encode_frame(CMD_SENSOR_REPORT, seq=1, payload=payload)
    frames = FrameParser().feed(frame)
    assert len(frames) == 1
    assert frames[0]["payload"] == payload
    assert len(payload) == MAX_PAYLOAD


def test_unknown_command_passes_through():
    frame = encode_frame(0x7F, seq=2, payload=b"hi")
    frames = FrameParser().feed(frame)
    assert frames[0]["cmd"] == 0x7F
    assert frames[0]["payload"] == b"hi"


def test_ack_and_error_commands():
    parser = FrameParser()
    frames = parser.feed(encode_frame(CMD_ACK, 1) + encode_frame(CMD_ERROR, 2))
    assert [f["cmd"] for f in frames] == [CMD_ACK, CMD_ERROR]


def test_byte_by_byte_feed():
    frame = encode_frame(CMD_SENSOR_REPORT, seq=5,
                         payload=encode_sensor_payload(20.0, 50.0, 100, 1000, 42))
    parser = FrameParser()
    out = []
    for i in range(len(frame)):
        out += parser.feed(frame[i:i + 1])
    assert len(out) == 1 and out[0]["seq"] == 5


def test_noise_only_input():
    parser = FrameParser()
    assert parser.feed(b"\x00\x01\x02\x03") == []
    assert parser.stats["noise_bytes"] == 4


def test_split_header_across_feeds():
    frame = encode_frame(CMD_HEARTBEAT, seq=8)
    parser = FrameParser()
    assert parser.feed(frame[:1]) == []        # 只收到 0xAA
    frames = parser.feed(frame[1:])
    assert len(frames) == 1 and frames[0]["seq"] == 8


def test_crc_error_then_valid_frame_resyncs():
    bad = bytearray(encode_frame(CMD_HEARTBEAT, seq=1))
    bad[-1] ^= 0xFF
    good = encode_frame(CMD_HEARTBEAT, seq=2)
    parser = FrameParser()
    frames = parser.feed(bytes(bad) + good)
    assert [f["seq"] for f in frames] == [2]
    assert parser.stats["crc_errors"] == 1


def test_negative_temperature_payload():
    payload = encode_sensor_payload(-12.34, 30.0, 0, 0, 0)
    temp_raw = struct.unpack("<h", payload[:2])[0]
    assert temp_raw == -1234


def test_many_frames_one_feed():
    blob = b"".join(encode_frame(CMD_HEARTBEAT, seq=i) for i in range(50))
    frames = FrameParser().feed(blob)
    assert [f["seq"] for f in frames] == list(range(50))


def test_empty_feed():
    parser = FrameParser()
    assert parser.feed(b"") == []
    assert parser.stats == {"noise_bytes": 0, "crc_errors": 0, "oversize_frames": 0}
