"""WASAPI device discovery and selection helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


class AudioBackendError(RuntimeError):
    """Raised when the Windows audio backend is unavailable or misbehaves."""


@dataclass(frozen=True)
class AudioDevice:
    """A single Windows audio endpoint as reported by PortAudio/WASAPI."""

    index: int
    name: str
    host_api: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float
    is_loopback: bool = False

    @property
    def is_output(self) -> bool:
        return self.max_output_channels > 0 and not self.is_loopback

    @property
    def is_stereo_output(self) -> bool:
        return self.is_output and self.max_output_channels >= 2

    @property
    def is_input(self) -> bool:
        return self.max_input_channels > 0


def clean_device_name(name: Any) -> str:
    """Collapse whitespace/newlines that some Windows Bluetooth names contain."""

    return " ".join(str(name).split())


def audio_device_from_info(
    info: dict[str, Any], *, host_api: str = "Windows WASAPI"
) -> AudioDevice:
    """Build an :class:`AudioDevice` from a PortAudio device info dict."""

    return AudioDevice(
        index=int(info["index"]),
        name=clean_device_name(info.get("name", "")),
        host_api=host_api,
        max_input_channels=int(info.get("maxInputChannels", 0) or 0),
        max_output_channels=int(info.get("maxOutputChannels", 0) or 0),
        default_samplerate=float(info.get("defaultSampleRate", 0.0) or 0.0),
        is_loopback=bool(info.get("isLoopbackDevice", False)),
    )


def find_output_devices(
    devices: Sequence[AudioDevice], selectors: Sequence[str]
) -> list[AudioDevice]:
    """Resolve comma-separated user selectors to output devices.

    A selector may be an exact PortAudio/WASAPI device index or a
    case-insensitive substring of the device name. Duplicate selections are
    collapsed while preserving order. Ambiguous or missing selectors raise
    ``ValueError`` with the candidate list when useful.
    """

    if not devices:
        raise ValueError("No output devices are available")

    selected: list[AudioDevice] = []
    seen: set[int] = set()

    for raw_selector in selectors:
        selector = raw_selector.strip()
        if not selector:
            continue

        if selector.isdigit():
            matches = [d for d in devices if d.index == int(selector)]
        else:
            needle = selector.casefold()
            matches = [d for d in devices if needle in d.name.casefold()]
            if len(matches) > 1:
                exact = [d for d in matches if d.name.casefold() == needle]
                if len(exact) == 1:
                    matches = exact

        if not matches:
            raise ValueError(f"Output device not found: {selector!r}")
        if len(matches) > 1:
            candidates = ", ".join(f"[{d.index}] {d.name}" for d in matches)
            raise ValueError(
                f"Output selector {selector!r} is ambiguous: {candidates}"
            )

        device = matches[0]
        if device.index not in seen:
            seen.add(device.index)
            selected.append(device)

    if not selected:
        raise ValueError("No output devices selected")

    return selected


class PyAudioBackend:
    """Thin wrapper around PyAudioWPatch with lazy backend import.

    The import is lazy so ``multi_audio --help`` and unit tests can run on a
    machine where PyAudioWPatch is not installed yet.
    """

    def __init__(self) -> None:
        try:
            import pyaudiowpatch as pyaudio
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise AudioBackendError(
                "PyAudioWPatch is required. Install it with: "
                "python -m pip install PyAudioWPatch"
            ) from exc

        self._pyaudio = pyaudio
        try:
            self._p = pyaudio.PyAudio()
        except Exception as exc:  # pragma: no cover - depends on Windows audio
            raise AudioBackendError(f"Failed to initialize PyAudio: {exc}") from exc

    @property
    def pyaudio(self):
        """The imported ``pyaudiowpatch`` module."""

        return self._pyaudio

    def close(self) -> None:
        if self._p is not None:
            p = self._p
            self._p = None
            try:
                p.terminate()
            except Exception:  # pragma: no cover - defensive cleanup
                pass

    def __enter__(self) -> "PyAudioBackend":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _host_api(self) -> dict[str, Any]:
        if self._p is None:
            raise AudioBackendError("Audio backend is closed")
        try:
            return self._p.get_host_api_info_by_type(self._pyaudio.paWASAPI)
        except Exception as exc:  # pragma: no cover - depends on Windows audio
            raise AudioBackendError("WASAPI host API is not available") from exc

    def list_wasapi_devices(self) -> list[AudioDevice]:
        """Return every WASAPI endpoint, including loopback endpoints."""

        if self._p is None:
            raise AudioBackendError("Audio backend is closed")

        host = self._host_api()
        host_index = int(host["index"])
        host_name = str(host.get("name", "Windows WASAPI"))

        devices: list[AudioDevice] = []
        for index in range(self._p.get_device_count()):
            try:
                info = self._p.get_device_info_by_index(index)
            except Exception:
                continue
            if int(info.get("hostApi", -1)) != host_index:
                continue
            devices.append(audio_device_from_info(info, host_api=host_name))
        return devices

    def list_outputs(self, *, stereo_only: bool = True) -> list[AudioDevice]:
        """List WASAPI playback endpoints.

        By default only 2+ channel endpoints are returned. Bluetooth headsets
        usually expose a mono ``Hands-Free`` endpoint alongside a stereo A2DP
        endpoint; the mono one is not useful for music playback.
        """

        outputs = [d for d in self.list_wasapi_devices() if d.is_output]
        if stereo_only:
            outputs = [d for d in outputs if d.max_output_channels >= 2]
        return outputs

    def open_stream(self, **kwargs: Any) -> Any:
        """Open a PortAudio stream on the underlying PyAudio instance."""

        if self._p is None:
            raise AudioBackendError("Audio backend is closed")
        return self._p.open(**kwargs)

    def default_loopback(self) -> AudioDevice:
        """Return the loopback endpoint for the current default output."""

        if self._p is None:
            raise AudioBackendError("Audio backend is closed")
        try:
            info = self._p.get_default_wasapi_loopback()
        except Exception as exc:  # pragma: no cover - depends on Windows audio
            raise AudioBackendError(
                "Could not find the default WASAPI loopback endpoint. "
                "Make sure a playback device is enabled and set as default."
            ) from exc

        host = self._host_api()
        return audio_device_from_info(
            info, host_api=str(host.get("name", "Windows WASAPI"))
        )
