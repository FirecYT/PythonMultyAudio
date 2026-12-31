from __future__ import annotations

from multi_audio.cli import build_parser
from multi_audio.gui import format_status


def test_parser_accepts_gui_command():
    parser = build_parser()

    args = parser.parse_args(["gui"])

    assert args.command == "gui"


def test_format_status_includes_counters():
    line = format_status(
        48000, 2, {"dropped_blocks": 3, "underruns": 5}
    )

    assert "2 output(s)" in line
    assert "48000 Hz" in line
    assert "dropped blocks: 3" in line
    assert "underruns: 5" in line


def test_format_status_defaults_missing_counters_to_zero():
    line = format_status(44100, 1, {})

    assert "dropped blocks: 0" in line
    assert "underruns: 0" in line
