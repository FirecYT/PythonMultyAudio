from __future__ import annotations

from multi_audio.devices import AudioDevice
from multi_audio.engine import EngineOptions, MultiOutputEngine


def make_device(
    index: int,
    name: str,
    *,
    inputs: int = 0,
    outputs: int = 2,
    loopback: bool = False,
) -> AudioDevice:
    return AudioDevice(
        index=index,
        name=name,
        host_api="Windows WASAPI",
        max_input_channels=inputs,
        max_output_channels=outputs,
        default_samplerate=48000.0,
        is_loopback=loopback,
    )


class FakeStream:
    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.callback = kwargs["stream_callback"]
        self.active = False
        self.stopped = False
        self.closed = False

    def start_stream(self):
        self.active = True

    def stop_stream(self):
        self.stopped = True
        self.active = False

    def close(self):
        self.closed = True

    def is_active(self):
        return self.active


class FakePyAudio:
    paInt16 = 1
    paContinue = 0
    paComplete = 1

    def __init__(self):
        self.streams = []
        self.open_calls = []

    def open(self, **kwargs):
        self.open_calls.append(kwargs)
        stream = FakeStream(kwargs)
        self.streams.append(stream)
        return stream


class FakeBackend:
    def __init__(self):
        self.pyaudio = FakePyAudio()


def test_engine_opens_all_streams_and_fans_out_capture():
    backend = FakeBackend()
    capture = make_device(46, "Loopback", inputs=2, outputs=0, loopback=True)
    outputs = [make_device(10, "Output A"), make_device(11, "Output B")]
    engine = MultiOutputEngine(
        backend,
        outputs,
        capture,
        EngineOptions(frames_per_buffer=4),
    )

    engine.start()

    output_calls = [c for c in backend.pyaudio.open_calls if c.get("output")]
    capture_calls = [c for c in backend.pyaudio.open_calls if c.get("input")]
    assert [c["output_device_index"] for c in output_calls] == [10, 11]
    assert [c["input_device_index"] for c in capture_calls] == [46]
    assert backend.pyaudio.streams[-1].active

    capture_stream = backend.pyaudio.streams[-1]
    output_a = backend.pyaudio.streams[0]
    output_b = backend.pyaudio.streams[1]

    assert capture_stream.callback(b"abcd", 1, {}, 0) == (
        None,
        FakePyAudio.paContinue,
    )

    data_a, flag_a = output_a.callback(None, 1, {}, 0)
    data_b, _ = output_b.callback(None, 1, {}, 0)
    assert data_a == b"abcd"
    assert data_b == b"abcd"
    assert flag_a == FakePyAudio.paContinue

    # Underflow is padded with silence.
    data_a2, _ = output_a.callback(None, 1, {}, 0)
    assert data_a2 == b"\x00\x00\x00\x00"

    engine.close()

    assert all(stream.stopped for stream in backend.pyaudio.streams)
    assert all(stream.closed for stream in backend.pyaudio.streams)
    assert not engine.is_running


def test_engine_requires_outputs():
    backend = FakeBackend()
    capture = make_device(46, "Loopback", inputs=2, outputs=0, loopback=True)

    try:
        MultiOutputEngine(backend, [], capture)
    except ValueError as exc:
        assert "output" in str(exc).lower()
    else:  # pragma: no cover
        raise AssertionError("expected ValueError for empty outputs")


def test_engine_uses_capture_sample_rate_by_default():
    backend = FakeBackend()
    capture = make_device(46, "Loopback", inputs=2, outputs=0, loopback=True)
    engine = MultiOutputEngine(
        backend,
        [make_device(10, "Output")],
        capture,
    )

    assert engine.rate == 48000
