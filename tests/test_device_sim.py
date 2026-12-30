"""模拟器与故障注入测试。"""
from simulator.device_sim import make_sensor_frame
from simulator.protocol import CMD_SENSOR_REPORT, FrameParser


def test_sensor_frame_roundtrip():
    frames = FrameParser().feed(make_sensor_frame(42))
    assert len(frames) == 1
    assert frames[0]["cmd"] == CMD_SENSOR_REPORT
    assert frames[0]["seq"] == 42
    assert len(frames[0]["payload"]) == 14


def test_noise_before_frame_is_skipped():
    parser = FrameParser()
    frames = parser.feed(b"\x00\xff\x13" + make_sensor_frame(1))
    assert [f["seq"] for f in frames] == [1]
    assert parser.stats["noise_bytes"] == 3


def test_bad_crc_frame_is_dropped():
    bad = bytearray(make_sensor_frame(2))
    bad[-1] ^= 0xFF
    parser = FrameParser()
    assert parser.feed(bytes(bad)) == []
    assert parser.stats["crc_errors"] == 1


def test_split_frame_is_reassembled():
    frame = make_sensor_frame(3)
    parser = FrameParser()
    assert parser.feed(frame[:5]) == []
    frames = parser.feed(frame[5:])
    assert [f["seq"] for f in frames] == [3]