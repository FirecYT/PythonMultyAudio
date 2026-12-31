"""Thread-safe fan-out buffers for one captured stream and many outputs."""

from __future__ import annotations

import queue


class BroadcastQueue:
    """A drop-oldest byte queue used by one output audio callback.

    The capture callback pushes blocks from the PortAudio input thread. Each
    output callback owns one queue and pulls from it on its own thread. The
    callback must never block, so a full queue discards the oldest block and
    an empty queue produces silence (zero bytes) rather than waiting.
    """

    def __init__(self, max_chunks: int = 8) -> None:
        if max_chunks < 1:
            raise ValueError("max_chunks must be >= 1")
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=max_chunks)
        self._pending = bytearray()
        self._dropped = 0
        self._underruns = 0

    @property
    def dropped(self) -> int:
        """Number of oldest blocks dropped because the output fell behind."""

        return self._dropped

    @property
    def underruns(self) -> int:
        """Number of reads that had to be padded with silence."""

        return self._underruns

    def push(self, data: bytes) -> None:
        """Append a captured block, dropping the oldest block if full."""

        if not data:
            return
        while True:
            try:
                self._queue.put_nowait(data)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                    self._dropped += 1
                except queue.Empty:
                    continue

    def read(self, n_bytes: int) -> bytes:
        """Return exactly ``n_bytes`` bytes, padding with silence if needed."""

        if n_bytes <= 0:
            return b""

        out = bytearray()
        while len(out) < n_bytes:
            if self._pending:
                take = min(n_bytes - len(out), len(self._pending))
                out.extend(self._pending[:take])
                del self._pending[:take]
                if len(out) == n_bytes:
                    break

            try:
                chunk = self._queue.get_nowait()
            except queue.Empty:
                break
            self._pending.extend(chunk)

        if len(out) < n_bytes:
            self._underruns += 1
            out.extend(b"\x00" * (n_bytes - len(out)))

        return bytes(out)


class BroadcastFanout:
    """Fan a single producer out to one independent :class:`BroadcastQueue`."""

    def __init__(self, output_count: int, max_chunks: int = 8) -> None:
        if output_count < 1:
            raise ValueError("output_count must be >= 1")
        self.queues = [BroadcastQueue(max_chunks) for _ in range(output_count)]

    def push(self, data: bytes) -> None:
        for output_queue in self.queues:
            output_queue.push(data)

    def reader(self, index: int) -> BroadcastQueue:
        return self.queues[index]
