import fcntl
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from shared import protocol
from shared.file_manager import FileManager
from tests.conftest import FAST_POLL, LAB2_DIR, LOCK_HOLD_SECONDS


def test_single_ping_pong_exchange(shared_file, start_server, run_client, read_json) -> None:
    server, thread = start_server(shared_file, max_requests=1)
    ok, completed = run_client(shared_file, count=1)
    thread.join(timeout=2.0)

    assert ok is True
    assert completed == 1
    assert server.completed == 1
    assert read_json(shared_file) == protocol.make_empty()


def test_ten_sequential_exchanges(shared_file, start_server, run_client, read_json) -> None:
    server, thread = start_server(shared_file, max_requests=10)
    ok, completed = run_client(shared_file, count=10, timeout=1.0)
    thread.join(timeout=3.0)

    assert ok is True
    assert completed == 10
    assert server.completed == 10
    assert read_json(shared_file) == protocol.make_empty()


def test_client_timeout_when_server_not_running(shared_file, run_client, read_json) -> None:
    ok, completed = run_client(shared_file, count=1, timeout=0.1)

    assert ok is False
    assert completed == 0
    assert read_json(shared_file)["state"] == protocol.STATE_REQUEST


def test_process_waits_for_locked_file(shared_file, start_server, run_client) -> None:
    fd = os.open(shared_file, os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)

    def release_lock_later() -> None:
        time.sleep(LOCK_HOLD_SECONDS)
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

    locker = threading.Thread(target=release_lock_later, daemon=True)
    locker.start()

    server, thread = start_server(shared_file, max_requests=1)
    started_at = time.monotonic()
    ok, completed = run_client(shared_file, count=1, timeout=1.0)
    elapsed = time.monotonic() - started_at

    thread.join(timeout=2.0)
    locker.join(timeout=2.0)

    assert ok is True
    assert completed == 1
    assert server.completed == 1
    assert elapsed >= LOCK_HOLD_SECONDS * 0.8


def test_invalid_message_detected_by_client_and_server(
    tmp_path: Path,
    make_shared_file,
    start_server,
    run_client,
) -> None:
    corrupted_path = tmp_path / "corrupted.json"
    corrupted_path.write_text("{invalid json", encoding="utf-8")

    ok, completed = run_client(corrupted_path, count=1)
    assert ok is False
    assert completed == 0

    invalid_state_path = make_shared_file({"state": "BROKEN"}, "invalid_state.json")
    server, thread = start_server(invalid_state_path, max_requests=1)
    thread.join(timeout=2.0)

    assert thread.is_alive() is False
    assert server.completed == 0


def test_server_killed_triggers_client_timeout(shared_file, run_client) -> None:
    server_script = (
        "from server.server import PingPongServer;"
        "from shared.file_manager import FileManager;"
        f"m = FileManager({str(shared_file)!r});"
        "m.open();"
        f"PingPongServer(m, poll_interval={FAST_POLL}).run()"
    )
    proc = subprocess.Popen([sys.executable, "-c", server_script], cwd=str(LAB2_DIR))
    try:
        assert run_client(shared_file, count=1, timeout=1.0) == (True, 1)
        proc.kill()
        proc.wait(timeout=2.0)
        assert run_client(shared_file, count=1, timeout=0.15) == (False, 0)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2.0)


def test_restart_preserves_file_state(shared_file, start_server, run_client, read_json) -> None:
    for _ in range(2):
        server, thread = start_server(shared_file, max_requests=2)
        ok, completed = run_client(shared_file, count=2, timeout=1.0)
        thread.join(timeout=2.0)

        assert ok is True
        assert completed == 2
        assert server.completed == 2
        assert read_json(shared_file) == protocol.make_empty()


def test_missing_shared_file_raises_error(tmp_path: Path) -> None:
    manager = FileManager(tmp_path / "does_not_exist.json")

    with pytest.raises(FileNotFoundError):
        manager.open()
