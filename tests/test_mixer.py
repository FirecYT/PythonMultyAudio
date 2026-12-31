from __future__ import annotations

import pytest

from multi_audio.mixer import BroadcastFanout, BroadcastQueue


def test_broadcast_queue_passes_data_and_pads_silence():
    q = BroadcastQueue(max_chunks=4)

    q.push(b"\x01\x02\x03\x04")

    assert q.read(4) == b"\x01\x02\x03\x04"
    assert q.read(4) == b"\x00\x00\x00\x00"
    assert q.underruns == 1


def test_broadcast_queue_joins_a_partial_read_across_chunks():
    q = BroadcastQueue(max_chunks=4)
    q.push(b"ab")
    q.push(b"cd")
    q.push(b"ef")

    assert q.read(4) == b"abcd"
    assert q.read(2) == b"ef"
    assert q.underruns == 0


def test_broadcast_queue_drops_oldest_chunk_when_full():
    q = BroadcastQueue(max_chunks=2)
    q.push(b"a")
    q.push(b"b")
    q.push(b"c")

    assert q.dropped == 1
    assert q.read(1) == b"b"
    assert q.read(1) == b"c"


def test_broadcast_queue_handles_zero_and_negative_reads():
    q = BroadcastQueue()

    assert q.read(0) == b""
    assert q.read(-5) == b""


def test_broadcast_queue_rejects_invalid_capacity():
    with pytest.raises(ValueError):
        BroadcastQueue(max_chunks=0)


def test_fanout_keeps_independent_readers():
    fanout = BroadcastFanout(output_count=2, max_chunks=4)

    fanout.push(b"1234")

    assert fanout.reader(0).read(4) == b"1234"
    assert fanout.reader(1).read(4) == b"1234"
    # reading one reader does not consume the other
    assert fanout.reader(0).read(4) == b"\x00\x00\x00\x00"
    assert fanout.reader(1).underruns == 0
