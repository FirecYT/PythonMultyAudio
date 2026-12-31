"""Command-line interface for python-multi-audio."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Sequence

from . import __version__
from .devices import AudioBackendError, PyAudioBackend, find_output_devices
from .engine import AudioEngineError, EngineOptions, MultiOutputEngine


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="multi-audio",
        description="Mirror Windows system audio to multiple WASAPI output devices.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable debug logging"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser(
        "list", help="List WASAPI playback devices and the default loopback"
    )
    list_parser.add_argument(
        "--all",
        action="store_true",
        help="Include mono/non-stereo outputs (for example Hands-Free endpoints)",
    )

    run_parser = subparsers.add_parser(
        "run", help="Capture system audio and send it to selected outputs"
    )
    run_parser.add_argument(
        "-o",
        "--outputs",
        required=True,
        help="Comma-separated output indices or name substrings (see 'list')",
    )
    run_parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Stop automatically after N seconds (default: run until Ctrl+C)",
    )
    run_parser.add_argument(
        "--rate",
        type=int,
        default=None,
        help="Sample rate in Hz (default: loopback device rate)",
    )
    run_parser.add_argument(
        "--frames-per-buffer",
        type=int,
        default=1024,
        help="PortAudio block size in frames (default: 1024)",
    )

    subparsers.add_parser(
        "gui", help="Open the graphical interface (Tkinter)"
    )

    return parser


def _cmd_gui() -> int:
    from .gui import main as gui_main

    return gui_main()


def _hide_own_console() -> None:
    """Hide the console window created only for a double-clicked exe."""

    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def _cmd_list(backend: PyAudioBackend, args: argparse.Namespace) -> int:
    devices = backend.list_outputs(stereo_only=not args.all)
    if not devices:
        suffix = "" if args.all else " (try 'list --all' to include mono outputs)"
        print(f"No WASAPI output devices found{suffix}.")
        return 1

    title = "WASAPI output devices" if args.all else "WASAPI stereo output devices"
    print(f"{title}:")
    for device in devices:
        print(
            f"  [{device.index:>4}] {device.name} "
            f"({device.max_output_channels} ch, "
            f"{device.default_samplerate:.0f} Hz)"
        )

    try:
        loopback = backend.default_loopback()
    except AudioBackendError as exc:
        print(f"\nDefault loopback capture unavailable: {exc}")
    else:
        print(
            f"\nDefault loopback capture: [{loopback.index}] {loopback.name} "
            f"({loopback.max_input_channels} ch, "
            f"{loopback.default_samplerate:.0f} Hz)"
        )
    return 0


def _cmd_run(backend: PyAudioBackend, args: argparse.Namespace) -> int:
    if args.duration is not None and args.duration <= 0:
        raise ValueError("--duration must be positive")
    if args.rate is not None and args.rate <= 0:
        raise ValueError("--rate must be positive")
    if args.frames_per_buffer <= 0:
        raise ValueError("--frames-per-buffer must be positive")

    available_outputs = backend.list_outputs(stereo_only=True)
    selectors = [part.strip() for part in args.outputs.split(",") if part.strip()]
    if not selectors:
        raise ValueError("--outputs cannot be empty")

    selected = find_output_devices(available_outputs, selectors)
    capture = backend.default_loopback()
    options = EngineOptions(
        rate=args.rate,
        frames_per_buffer=args.frames_per_buffer,
    )
    engine = MultiOutputEngine(backend, selected, capture, options)

    print(f"Capture: [{capture.index}] {capture.name}")
    print("Outputs:")
    for device in selected:
        print(f"  [{device.index}] {device.name}")
    print(f"Streaming at {engine.rate} Hz. Press Ctrl+C to stop.")

    engine.run(duration=args.duration)
    print("Stopped.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()

    # Double-clicking the frozen executable passes no arguments: open the GUI.
    if (
        argv is None
        and getattr(sys, "frozen", False)
        and len(sys.argv) == 1
    ):
        _hide_own_console()
        return _cmd_gui()

    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    if args.command == "gui":
        return _cmd_gui()

    try:
        with PyAudioBackend() as backend:
            if args.command == "list":
                return _cmd_list(backend, args)
            if args.command == "run":
                return _cmd_run(backend, args)
    except (AudioBackendError, AudioEngineError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    return 2
