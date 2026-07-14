"""Cross-worker run signal bus: file backend ops + two-'worker' scenarios."""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))


def _bus(tmp_path):
    from run_signals import FileSignals
    return FileSignals(root=tmp_path / "_signals")


def test_cancel_roundtrip(tmp_path):
    bus = _bus(tmp_path)
    assert bus.cancel_requested("r1") is False
    bus.request_cancel("r1", by="did:privy:abc")
    assert bus.cancel_requested("r1") is True
    bus.clear("r1")
    assert bus.cancel_requested("r1") is False


def test_resolution_pop_is_consume_once(tmp_path):
    bus = _bus(tmp_path)
    assert bus.pop_resolution("r1", "node_a") is None
    bus.set_resolution("r1", "node_a", "opt-2")
    assert bus.pop_resolution("r1", "node_a") == "opt-2"
    assert bus.pop_resolution("r1", "node_a") is None   # consumed


def test_heartbeat(tmp_path):
    bus = _bus(tmp_path)
    assert bus.last_heartbeat("r1") is None
    bus.heartbeat("r1")
    hb = bus.last_heartbeat("r1")
    assert hb is not None and abs(time.time() - hb) < 5


def test_two_workers_share_the_bus(tmp_path):
    # "worker A" and "worker B" are two independent instances over the same
    # directory — exactly the multi-gunicorn-worker situation.
    a = _bus(tmp_path)
    b = _bus(tmp_path)
    b.request_cancel("run9", by="user")
    assert a.cancel_requested("run9") is True
    b.set_resolution("run9", "decision_1", "opt-x")
    assert a.pop_resolution("run9", "decision_1") == "opt-x"
    a.heartbeat("run9")
    assert b.last_heartbeat("run9") is not None


def test_run_id_is_sanitized(tmp_path):
    bus = _bus(tmp_path)
    evil = "../../etc/passwd"
    bus.request_cancel(evil)
    # nothing escaped the signals dir
    files = list((tmp_path / "_signals").iterdir())
    assert len(files) == 1 and files[0].parent == tmp_path / "_signals"
    assert bus.cancel_requested(evil) is True
