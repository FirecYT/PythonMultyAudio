from __future__ import annotations

import pytest

from multi_audio.cli import build_parser


def test_parser_requires_a_command():
    parser = build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args([])


def test_parser_accepts_run_options():
    parser = build_parser()

    args = parser.parse_args(
        ["run", "--outputs", "10,Headphones", "--duration", "2.5"]
    )

    assert args.command == "run"
    assert args.outputs == "10,Headphones"
    assert args.duration == 2.5
    assert args.frames_per_buffer == 1024


def test_parser_accepts_list_all():
    parser = build_parser()

    args = parser.parse_args(["list", "--all"])

    assert args.command == "list"
    assert args.all is True
