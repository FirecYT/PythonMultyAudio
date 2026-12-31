from __future__ import annotations

import pytest

from multi_audio.devices import (
    AudioDevice,
    audio_device_from_info,
    clean_device_name,
    find_output_devices,
)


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


def test_audio_device_from_info_normalizes_bluetooth_names():
    info = {
        "index": 7,
        "name": "Headphones (Bluetooth)\r\n(Stereo)",
        "hostApi": 2,
        "maxInputChannels": 0,
        "maxOutputChannels": 2,
        "defaultSampleRate": 48000.0,
        "isLoopbackDevice": False,
    }

    device = audio_device_from_info(info)

    assert device.index == 7
    assert device.name == "Headphones (Bluetooth) (Stereo)"
    assert device.is_output
    assert device.is_stereo_output
    assert not device.is_input
    assert not device.is_loopback


def test_clean_device_name_collapses_whitespace():
    assert clean_device_name("  a\n\t b  ") == "a b"


def test_loopback_is_not_output():
    device = make_device(10, "Speakers [Loopback]", inputs=2, outputs=0, loopback=True)

    assert device.is_input
    assert not device.is_output
    assert not device.is_stereo_output


def test_find_output_devices_by_index_and_name_deduplicates():
    devices = [
        make_device(10, "Bluetooth Headphones"),
        make_device(11, "USB Speakers"),
        make_device(12, "Headphones 2"),
    ]

    selected = find_output_devices(devices, ["10", "speakers", "10"])

    assert [d.index for d in selected] == [10, 11]


def test_find_output_devices_exact_name_wins_over_substring():
    devices = [
        make_device(10, "Headphones"),
        make_device(11, "Headphones Pro"),
    ]

    selected = find_output_devices(devices, ["headphones"])

    assert [d.index for d in selected] == [10]


def test_find_output_devices_ambiguous_name_raises():
    devices = [
        make_device(10, "Bluetooth Headphones A"),
        make_device(11, "Bluetooth Headphones B"),
    ]

    with pytest.raises(ValueError, match="ambiguous"):
        find_output_devices(devices, ["bluetooth"])


def test_find_output_devices_missing_raises():
    devices = [make_device(10, "Speakers")]

    with pytest.raises(ValueError, match="not found"):
        find_output_devices(devices, ["42"])


def test_find_output_devices_empty_selection_raises():
    devices = [make_device(10, "Speakers")]

    with pytest.raises(ValueError, match="No output devices selected"):
        find_output_devices(devices, ["", "  "])
