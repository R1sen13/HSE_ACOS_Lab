import fcntl
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from client.client import PingPongClient
from server.server import PingPongServer
from shared import protocol
from shared.file_manager import FileManager


FAST_POLL = 0.01
FAST_TIMEOUT = 0.25
LOCK_HOLD_SECONDS = 0.15
LAB2_DIR = Path(__file__).resolve().parent.parent


def create_shared_file(tmp_path: Path, initial_state: dict | None = None) -> Path:
    path = tmp_path / "shared_file.json"
    content = protocol.make_empty() if initial_state is None else initial_state
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def read_raw_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def start_server_thread(path: Path, max_requests: int) -> tuple[PingPongServer, threading.Thread]:
    manager = FileManager(path)
    manager.open()
    server = PingPongServer(manager, poll_interval=FAST_POLL)

    def target() -> None:
        try:
            server.run(max_requests=max_requests)
        finally:
            manager.close()

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return server, thread


def run_client(path: Path, count: int, timeout: float = FAST_TIMEOUT) -> tuple[bool, int]:
    manager = FileManager(path)
    manager.open()
    try:
        client = PingPongClient(
            manager,
            timeout=timeout,
            poll_interval=FAST_POLL,
        )
        ok = client.run(count=count)
        return ok, client.completed
    finally:
        manager.close()


def test_single_ping_pong_exchange(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)
    server, thread = start_server_thread(path, max_requests=1)

    ok, completed = run_client(path, count=1)
    thread.join(timeout=2.0)

    assert ok is True
    assert completed == 1
    assert server.completed == 1
    assert read_raw_json(path) == protocol.make_empty()


def test_ten_sequential_exchanges(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)
    server, thread = start_server_thread(path, max_requests=10)

    ok, completed = run_client(path, count=10, timeout=1.0)
    thread.join(timeout=3.0)

    assert ok is True
    assert completed == 10
    assert server.completed == 10
    assert read_raw_json(path) == protocol.make_empty()


def test_client_timeout_when_server_not_running(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)

    ok, completed = run_client(path, count=1, timeout=0.1)

    assert ok is False
    assert completed == 0
    assert read_raw_json(path)["state"] == protocol.STATE_REQUEST


def test_process_waits_for_locked_file(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)
    fd = os.open(path, os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)

    def release_lock_later() -> None:
        time.sleep(LOCK_HOLD_SECONDS)
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

    locker = threading.Thread(target=release_lock_later, daemon=True)
    locker.start()

    server, thread = start_server_thread(path, max_requests=1)
    started_at = time.monotonic()
    ok, completed = run_client(path, count=1, timeout=1.0)
    elapsed = time.monotonic() - started_at

    thread.join(timeout=2.0)
    locker.join(timeout=2.0)

    assert ok is True
    assert completed == 1
    assert server.completed == 1
    assert elapsed >= LOCK_HOLD_SECONDS * 0.8


def test_invalid_message_detected_by_client_and_server(tmp_path: Path) -> None:
    corrupted_path = tmp_path / "corrupted.json"
    corrupted_path.write_text("{invalid json", encoding="utf-8")

    ok, completed = run_client(corrupted_path, count=1)
    assert ok is False
    assert completed == 0

    invalid_state_path = create_shared_file(tmp_path, initial_state={"state": "BROKEN"})
    server, thread = start_server_thread(invalid_state_path, max_requests=1)
    thread.join(timeout=2.0)

    assert thread.is_alive() is False
    assert server.completed == 0


def test_server_killed_triggers_client_timeout(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)
    server_script = (
        "from server.server import PingPongServer;"
        "from shared.file_manager import FileManager;"
        f"m = FileManager({str(path)!r});"
        "m.open();"
        f"PingPongServer(m, poll_interval={FAST_POLL}).run()"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", server_script],
        cwd=str(LAB2_DIR),
    )
    try:
        ok_first, completed_first = run_client(path, count=1, timeout=1.0)
        assert ok_first is True
        assert completed_first == 1

        proc.kill()
        proc.wait(timeout=2.0)

        ok_after_kill, completed_after_kill = run_client(path, count=1, timeout=0.15)
        assert ok_after_kill is False
        assert completed_after_kill == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2.0)


def test_restart_preserves_file_state(tmp_path: Path) -> None:
    path = create_shared_file(tmp_path)

    for _ in range(2):
        server, thread = start_server_thread(path, max_requests=2)
        ok, completed = run_client(path, count=2, timeout=1.0)
        thread.join(timeout=2.0)

        assert ok is True
        assert completed == 2
        assert server.completed == 2
        assert read_raw_json(path) == protocol.make_empty()


def test_missing_shared_file_raises_error(tmp_path: Path) -> None:
    missing_path = tmp_path / "does_not_exist.json"
    manager = FileManager(missing_path)

    with pytest.raises(FileNotFoundError):
        manager.open()
