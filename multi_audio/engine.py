"""Real-time WASAPI loopback capture and multi-output playback engine."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any

from .devices import AudioDevice, PyAudioBackend
from .mixer import BroadcastFanout

logger = logging.getLogger(__name__)


class AudioEngineError(RuntimeError):
    """Raised when audio streams cannot be opened or started."""


@dataclass(frozen=True)
class EngineOptions:
    """PCM and buffering options for :class:`MultiOutputEngine`."""

    rate: int | None = None
    channels: int = 2
    sample_width: int = 2
    frames_per_buffer: int = 1024
    queue_chunks: int = 8

    @property
    def block_align(self) -> int:
        return self.channels * self.sample_width


class MultiOutputEngine:
    """Capture the default output (loopback) and mirror it to many devices.

    This is intentionally a simple MVP:

    * PCM format is signed 16-bit, stereo, at the loopback device's sample rate.
    * Every output has its own callback and drop-oldest queue.
    * Output devices are not clock-synchronised. That is fine for casual
      listening and is much simpler than a sample-rate drift controller.
    """

    def __init__(
        self,
        backend: PyAudioBackend,
        outputs: list[AudioDevice],
        capture: AudioDevice,
        options: EngineOptions | None = None,
    ) -> None:
        if not outputs:
            raise ValueError("At least one output device is required")

        self.backend = backend
        self.outputs = list(outputs)
        self.capture = capture
        self.options = options or EngineOptions()
        self.rate = int(self.options.rate or capture.default_samplerate or 48000)
        if self.rate <= 0:
            raise ValueError("The sample rate must be positive")
        if self.options.channels != 2:
            raise ValueError("The MVP supports stereo (2-channel) audio only")
        if self.options.sample_width != 2:
            raise ValueError("The MVP supports 16-bit PCM only")
        if self.options.frames_per_buffer <= 0:
            raise ValueError("frames_per_buffer must be positive")
        if self.options.queue_chunks < 1:
            raise ValueError("queue_chunks must be >= 1")

        self.fanout = BroadcastFanout(len(self.outputs), self.options.queue_chunks)
        self._stop_event = threading.Event()
        self._output_streams: list[Any] = []
        self._capture_stream: Any = None
        self._started = False
        self._capture_status_count = 0
        self._output_status_counts = [0] * len(self.outputs)

    @property
    def stop_event(self) -> threading.Event:
        return self._stop_event

    @property
    def is_running(self) -> bool:
        return self._started

    def stats(self) -> dict[str, int]:
        """Return aggregate queue counters for diagnostics."""

        return {
            "dropped_blocks": sum(q.dropped for q in self.fanout.queues),
            "underruns": sum(q.underruns for q in self.fanout.queues),
        }

    def _capture_callback(
        self, in_data, frame_count, time_info, status
    ):  # pragma: no cover - exercised through fakes in tests
        pa = self.backend.pyaudio
        if status:
            self._capture_status_count += 1
            if self._capture_status_count <= 3:
                logger.warning("Capture stream status: %s", status)
        if self._stop_event.is_set():
            return (None, pa.paComplete)
        if in_data:
            self.fanout.push(in_data)
        return (None, pa.paContinue)

    def _make_output_callback(self, index: int):
        pa = self.backend.pyaudio
        reader = self.fanout.reader(index)
        block_align = self.options.block_align

        def callback(in_data, frame_count, time_info, status):
            if status:
                self._output_status_counts[index] += 1
                if self._output_status_counts[index] <= 3:
                    logger.warning(
                        "Output %s stream status: %s",
                        self.outputs[index].index,
                        status,
                    )
            data = reader.read(frame_count * block_align)
            if self._stop_event.is_set():
                return (data, pa.paComplete)
            return (data, pa.paContinue)

        return callback

    def start(self) -> None:
        """Open and start all streams. Raises :class:`AudioEngineError` on failure."""

        if self._started:
            return

        self._stop_event.clear()
        pa = self.backend.pyaudio
        try:
            for index, output in enumerate(self.outputs):
                stream = self.backend.open_stream(
                    format=pa.paInt16,
                    channels=self.options.channels,
                    rate=self.rate,
                    input=False,
                    output=True,
                    output_device_index=output.index,
                    frames_per_buffer=self.options.frames_per_buffer,
                    stream_callback=self._make_output_callback(index),
                    start=False,
                )
                self._output_streams.append(stream)

            self._capture_stream = self.backend.open_stream(
                format=pa.paInt16,
                channels=self.options.channels,
                rate=self.rate,
                input=True,
                output=False,
                input_device_index=self.capture.index,
                frames_per_buffer=self.options.frames_per_buffer,
                stream_callback=self._capture_callback,
                start=False,
            )
        except Exception as exc:
            self.close()
            raise AudioEngineError(f"Failed to open audio streams: {exc}") from exc

        try:
            for stream in self._output_streams:
                stream.start_stream()
            self._capture_stream.start_stream()
            self._started = True
        except Exception as exc:
            self.close()
            raise AudioEngineError(f"Failed to start audio streams: {exc}") from exc

    def close(self) -> None:
        """Stop and close every stream. Safe to call multiple times."""

        self._stop_event.set()
        if self._capture_stream is not None:
            self._close_stream(self._capture_stream)
            self._capture_stream = None
        for stream in self._output_streams:
            self._close_stream(stream)
        self._output_streams.clear()
        self._started = False

    @staticmethod
    def _close_stream(stream: Any) -> None:
        try:
            if stream.is_active():
                stream.stop_stream()
        except Exception:
            logger.debug("Error stopping audio stream", exc_info=True)
        try:
            stream.close()
        except Exception:
            logger.debug("Error closing audio stream", exc_info=True)

    def run(self, duration: float | None = None) -> None:
        """Start streaming and block until ``duration`` seconds or Ctrl+C."""

        if duration is not None and duration <= 0:
            raise ValueError("duration must be positive")
        self.start()
        try:
            self._stop_event.wait(duration)
        finally:
            self.close()
