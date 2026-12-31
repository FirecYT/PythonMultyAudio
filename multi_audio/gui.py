"""Tkinter GUI for python-multi-audio."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Mapping

from .devices import AudioBackendError, AudioDevice, PyAudioBackend
from .engine import AudioEngineError, EngineOptions, MultiOutputEngine


def format_status(
    rate: int, output_count: int, stats: Mapping[str, int]
) -> str:
    """Human-readable status line shown in the GUI footer."""

    return (
        f"Streaming to {output_count} output(s) at {rate} Hz | "
        f"dropped blocks: {stats.get('dropped_blocks', 0)} | "
        f"underruns: {stats.get('underruns', 0)}"
    )


class MultiAudioApp:
    """Main application window: pick outputs, start/stop the mirror engine."""

    def __init__(self, root: tk.Tk, backend: PyAudioBackend) -> None:
        self.root = root
        self.backend = backend
        self.engine: MultiOutputEngine | None = None
        self._devices: list[AudioDevice] = []
        self._device_vars: dict[int, tk.BooleanVar] = {}
        self._status_after_id: str | None = None
        self._closed = False

        self._build_ui()
        self._refresh_devices()
        self._set_running(False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.root.title("Python Multi Audio")
        self.root.geometry("640x480")
        self.root.minsize(520, 360)

        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        top = ttk.Frame(outer)
        top.pack(fill="x")

        capture_frame = ttk.LabelFrame(top, text="System audio (loopback)", padding=8)
        capture_frame.pack(side="left", fill="x", expand=True)

        self.loopback_var = tk.StringVar(value="Detecting default output...")
        ttk.Label(capture_frame, textvariable=self.loopback_var).pack(
            side="left", fill="x", expand=True
        )

        self.refresh_button = ttk.Button(
            top, text="Refresh", command=self._refresh_devices
        )
        self.refresh_button.pack(side="right", padx=(8, 0))

        devices_frame = ttk.LabelFrame(
            outer, text="Play to these outputs", padding=8
        )
        devices_frame.pack(fill="both", expand=True, pady=(12, 0))

        self._canvas = tk.Canvas(devices_frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(
            devices_frame, orient="vertical", command=self._canvas.yview
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._devices_inner = ttk.Frame(self._canvas)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._devices_inner, anchor="nw"
        )
        self._devices_inner.bind("<Configure>", self._on_inner_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)
        self._canvas.bind("<Enter>", self._bind_mousewheel)
        self._canvas.bind("<Leave>", self._unbind_mousewheel)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(12, 0))

        self.start_button = ttk.Button(
            bottom, text="Start", command=self._start
        )
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(bottom, text="Stop", command=self._stop)
        self.stop_button.pack(side="left", padx=(8, 0))

        self.status_var = tk.StringVar(value="Stopped")
        ttk.Label(bottom, textvariable=self.status_var).pack(
            side="left", padx=(12, 0)
        )

    def _on_inner_configure(self, _event: object) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self._canvas.itemconfigure(self._canvas_window, width=event.width)

    def _bind_mousewheel(self, _event: object) -> None:
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event: object) -> None:
        self._canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event: tk.Event) -> None:
        self._canvas.yview_scroll(int(-event.delta / 120), "units")

    # ------------------------------------------------------------- devices
    def _refresh_devices(self) -> None:
        previous_selection = {
            index
            for index, var in self._device_vars.items()
            if var.get()
        }

        try:
            devices = self.backend.list_outputs(stereo_only=True)
            loopback = self.backend.default_loopback()
        except AudioBackendError as exc:
            self.loopback_var.set("Unavailable")
            messagebox.showerror("Audio error", str(exc))
            return

        self._devices = devices
        self._device_vars = {}

        for child in self._devices_inner.winfo_children():
            child.destroy()

        if not devices:
            ttk.Label(
                self._devices_inner,
                text="No stereo WASAPI outputs found. Connect headphones or speakers.",
            ).pack(anchor="w", padx=4, pady=4)
        else:
            for device in devices:
                var = tk.BooleanVar(value=device.index in previous_selection)
                self._device_vars[device.index] = var
                text = (
                    f"{device.name}  "
                    f"({device.max_output_channels} ch, "
                    f"{device.default_samplerate:.0f} Hz)"
                )
                ttk.Checkbutton(
                    self._devices_inner,
                    text=text,
                    variable=var,
                    command=self._on_selection_changed,
                ).pack(anchor="w", padx=4, pady=2)

        self.loopback_var.set(
            f"[{loopback.index}] {loopback.name} "
            f"({loopback.default_samplerate:.0f} Hz)"
        )
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        self._set_running(self.engine is not None)

    def _on_selection_changed(self) -> None:
        # If the engine is running, new selection applies on next Start.
        if self.engine is not None:
            self.status_var.set(
                "Selection changed - stop and start again to apply it."
            )

    def _selected_devices(self) -> list[AudioDevice]:
        return [
            device
            for device in self._devices
            if self._device_vars.get(device.index) is not None
            and self._device_vars[device.index].get()
        ]

    # ------------------------------------------------------------- control
    def _start(self) -> None:
        if self.engine is not None:
            return

        selected = self._selected_devices()
        if not selected:
            messagebox.showinfo(
                "No outputs selected",
                "Select at least one output device first.",
            )
            return

        try:
            capture = self.backend.default_loopback()
            engine = MultiOutputEngine(
                self.backend, selected, capture, EngineOptions()
            )
            engine.start()
        except (AudioBackendError, AudioEngineError, ValueError) as exc:
            messagebox.showerror("Cannot start audio", str(exc))
            return

        self.engine = engine
        self._set_running(True)
        self._schedule_status_update()

    def _stop(self) -> None:
        self._cancel_status_update()
        engine = self.engine
        self.engine = None
        if engine is not None:
            stats = engine.stats()
            engine.close()
            self.status_var.set(
                f"Stopped | dropped blocks: {stats.get('dropped_blocks', 0)} | "
                f"underruns: {stats.get('underruns', 0)}"
            )
        else:
            self.status_var.set("Stopped")
        self._set_running(False)

    def _set_running(self, running: bool) -> None:
        self.start_button.configure(
            state="disabled" if running else "normal"
        )
        self.stop_button.configure(
            state="normal" if running else "disabled"
        )
        self.refresh_button.configure(
            state="disabled" if running else "normal"
        )
        if not running and self.engine is None and self.status_var.get() == "":
            self.status_var.set("Stopped")

    def _schedule_status_update(self) -> None:
        self._cancel_status_update()
        if self.engine is None:
            return
        self._status_after_id = self.root.after(500, self._update_status)

    def _update_status(self) -> None:
        engine = self.engine
        if engine is None:
            return
        stats = engine.stats()
        self.status_var.set(
            format_status(engine.rate, len(engine.outputs), stats)
        )
        self._schedule_status_update()

    def _cancel_status_update(self) -> None:
        if self._status_after_id is not None:
            try:
                self.root.after_cancel(self._status_after_id)
            except tk.TclError:
                pass
            self._status_after_id = None

    # ------------------------------------------------------------ shutdown
    def _on_close(self) -> None:
        self.shutdown()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._cancel_status_update()
        if self.engine is not None:
            try:
                self.engine.close()
            except Exception:
                pass
            self.engine = None
        self.backend.close()


def main() -> int:
    """Run the GUI. Returns a process exit code."""

    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - depends on display
        print(f"error: Tk is not available: {exc}", file=sys.stderr)
        return 2

    try:
        backend = PyAudioBackend()
    except AudioBackendError as exc:  # pragma: no cover - depends on audio
        root.withdraw()
        messagebox.showerror("Audio error", str(exc))
        root.destroy()
        return 2

    app = MultiAudioApp(root, backend)
    try:
        root.mainloop()
    finally:
        app.shutdown()
    return 0
