"""Standalone entry point used by PyInstaller and by `python run_multi_audio.py`."""

from multi_audio.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
